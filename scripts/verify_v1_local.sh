#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/ayex-v1-gate.XXXXXX")"
SANDBOX_PROFILE="$TMP_ROOT/release-gate.sb"
MODE="${1:-run}"

if [[ $# -gt 1 ]] || [[ "$MODE" != "run" && "$MODE" != "--check" ]]; then
  printf 'Usage: %s [--check]\n' "$0" >&2
  exit 2
fi

cleanup() {
  rm -rf "$TMP_ROOT"
}
trap cleanup EXIT INT TERM

mkdir -p "$TMP_ROOT/data/chats"
printf '{}\n' >"$TMP_ROOT/data/profile.json"

# Isolate runtime state and fail closed on accidental provider traffic.
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPYCACHEPREFIX="$TMP_ROOT/pycache"
export AYEX_DATA_DIR="$TMP_ROOT/data"
export AYEX_STATE_DB_PATH="$TMP_ROOT/data/state.db"
export AYEX_PROFILE_PATH="$TMP_ROOT/data/profile.json"
export AYEX_CHAT_DIR="$TMP_ROOT/data/chats"
export AYEX_MEMORY_REVIEW_QUEUE_PATH="$TMP_ROOT/data/memory_review_queue.jsonl"
export AYEX_MEMORY_REVIEW_AUTO_ENQUEUE_ENABLED=false
export AYEX_API_BASE_URL="http://127.0.0.1:9"
export HTTP_PROXY="http://127.0.0.1:9"
export HTTPS_PROXY="http://127.0.0.1:9"
export ALL_PROXY="http://127.0.0.1:9"
export NO_PROXY="localhost,127.0.0.1"
unset OPENAI_API_KEY ANTHROPIC_API_KEY AYEX_API_KEY AYEX_PASS AYEX_JWT_SECRET AYEX_INTEL_INGEST_TOKEN

if [[ ! -x /usr/bin/sandbox-exec ]]; then
  printf 'macOS sandbox-exec is required; refusing to run without privacy isolation.\n' >&2
  exit 2
fi

ROOT_REGEX="${ROOT//./\\.}"
printf '%s\n' \
  '(version 1)' \
  '(allow default)' \
  '(deny network*)' \
  "(deny file-read* (subpath \"$ROOT/.ayex\"))" \
  "(deny file-read* (regex #\"^$ROOT_REGEX/\\.env($|\\.)\"))" \
  >"$SANDBOX_PROFILE"

run_isolated() {
  /usr/bin/sandbox-exec -f "$SANDBOX_PROFILE" "$@"
}

PYTHON="${AYEX_VERIFY_PYTHON:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || true)"
fi
if [[ -z "$PYTHON" ]] || ! run_isolated "$PYTHON" -c 'import pytest' >/dev/null 2>&1; then
  printf 'Release gate requires an existing Python interpreter with pytest.\n' >&2
  printf 'Create the repo virtual environment first; this script does not install dependencies.\n' >&2
  exit 2
fi

if [[ "$MODE" == "--check" ]]; then
  run_isolated /usr/bin/true
  command -v npm >/dev/null
  command -v git >/dev/null
  printf 'AYEX-IA local v1 gate prerequisites and sandbox profile are valid.\n'
  exit 0
fi

printf '\n[1/5] Python compile\n'
run_isolated "$PYTHON" -m compileall -q "$ROOT/backend/src"

printf '\n[2/5] Backend tests\n'
run_isolated "$PYTHON" -m pytest -q "$ROOT/backend/tests"

printf '\n[3/5] Frontend tests\n'
run_isolated npm --prefix "$ROOT/frontend" test

printf '\n[4/5] Frontend production build\n'
run_isolated npm --prefix "$ROOT/frontend" run build

printf '\n[5/5] Git whitespace check\n'
GIT_CHECK_OUTPUT="$(
  run_isolated git -C "$ROOT" diff --check -- . ':(exclude).env' ':(exclude).env.*' 2>&1
)" || {
  printf '%s\n' "$GIT_CHECK_OUTPUT" >&2
  exit 1
}
if [[ -n "$GIT_CHECK_OUTPUT" ]]; then
  printf '%s\n' "$GIT_CHECK_OUTPUT" >&2
  exit 1
fi

printf '\nAYEX-IA local v1 gate passed. Browser and owner acceptance remain separate.\n'
