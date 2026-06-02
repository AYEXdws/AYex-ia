# Repo Hygiene v0 Phase 0B Live Inventory Checkpoint

Status: implemented and live-smoked as a read-only changed-file inventory.

## Summary

Repo Hygiene v0 Phase 0B adds a read-only inventory command for understanding the large working tree before any staging, commit, cleanup, or Operator 0E work.

Implemented files:

- `scripts/repo_hygiene_inventory.py`
- `backend/tests/test_repo_hygiene_inventory.py`

Confirmed unchanged:

- `/action` unchanged
- `/chat` unchanged
- runtime behavior unchanged
- `.ayex` data unchanged
- patch/apply/restore state unchanged
- no staging, commits, deletes, moves, or renames
- no file contents, diffs, payloads, secrets, or absolute project-root paths printed

## Behavior

The inventory command:

- uses `git status --porcelain=v1` with `shell=False`
- records safe `git diff --name-status` metadata counts without printing diffs
- classifies changed files by status, area, risk, suggested group, commit candidacy, and review warnings
- supports `--json`, `--area`, `--status`, `--limit`, and `--include-risk` / `--no-include-risk`
- does not read file contents, diffs, payloads, or `.ayex` data

## Verification

Passed:

- `py_compile scripts/repo_hygiene_inventory.py`
- focused pytest: `17 passed`
- scoped `git diff --check` for:
  - `scripts/repo_hygiene_inventory.py`
  - `backend/tests/test_repo_hygiene_inventory.py`

Known unrelated issue:

- repo-wide `git diff --check` still reports:
  - `backend/tests/test_intel_route.py:184: new blank line at EOF`

That whitespace issue predates this checkpoint and should be handled in a later cleanup/commit hygiene phase, not silently folded into Phase 0B.

## Live Compact Smoke

Command:

```bash
.venv/bin/python scripts/repo_hygiene_inventory.py --limit 20
```

Result summary:

- Changed files: `151`
- Commit candidates: `120`
- Review required: `120`
- top areas included `docs`, `backend/tests`, `backend/src`, and `scripts`

## Live JSON Smoke

Command:

```bash
.venv/bin/python scripts/repo_hygiene_inventory.py --json --area docs --status untracked
```

Result:

- `ok=true`
- `read_only=true`
- `inventory_version=v0`
- status, area, risk, and group summaries present
- relative paths only
- no file content, diff, payload, or absolute path leakage

## Observation

The working tree is large and still risky.

The high `review_required` count means commit grouping needs explicit review before staging. The known repo-wide whitespace issue in `backend/tests/test_intel_route.py` should be addressed deliberately in a later cleanup phase.

## Roadmap

Current repo hygiene roadmap:

- Repo Hygiene v0 plan: complete
- Repo Hygiene 0B read-only changed-file inventory: complete
- Repo Hygiene 0B live smoke: complete
- Repo Hygiene 0C commit grouping plan: next
- Repo Hygiene 0D manual staging/commit execution: pending
- Operator 0E read-only API endpoint: pending

Recommended next candidate:

- Repo Hygiene 0C: read-only commit grouping plan based on inventory output

## Guardrails

This checkpoint is docs-only.

No runtime code, tests, `.ayex` data, staging, commits, deletes, moves, renames, patch apply, or restore behavior were changed by this checkpoint.
