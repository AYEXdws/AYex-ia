# AYEX-IA V1 Implementation Report — 2026-07-14

## Verdict

AYEX-IA is now a local-first daily operator candidate with canonical project state, controlled memory, approval-bound low-risk actions and bounded repo intelligence. It is not an autonomous self-editing operating system and it is not released or pushed.

## Implemented Release Line

1. Truth Baseline: canonical `SystemSnapshot`, correct pending counters and freshness.
2. Project State v1: SQLite migration, canonical state and proposal-only updates.
3. Chat Quality v1: deterministic modes, fixed context precedence, local fast replies and NDJSON transport.
4. Memory v1: review, approve/reject, explicit apply, audit, duplicate/sensitivity guards and undo.
5. Safe Actions v1: `document.create` proposal, exact session-bound approval, separate execution and hash-guarded undo.
6. Repo Intelligence: on-demand bounded observation, optional model-assisted Reader/Architect and proposal-only direction.
7. Product hardening: resilient startup, session restore, fixed chat composer, separate scrolling panels and deferred secondary data.

## Public Interfaces

- `GET /operator/snapshot`
- `GET /projects/{id}/state`
- `POST /projects/{id}/state-proposals`
- `POST /chat` and `POST /chat/stream`
- Memory review approve/reject/apply and memory undo endpoints
- Low-risk action proposal/approve/execute/undo endpoints
- `POST /self/observations`
- `GET /self/observations/latest`
- `POST /self/change-proposals`

All operator, memory, action, project and self surfaces are bearer protected.

## Verification

- Backend full suite: `644 passed`.
- Frontend production build: passed, `603 modules transformed`.
- Python compile/import checks: passed for new state, action and self-observation modules.
- `git diff --check`: passed.
- Browser smoke: login, operator snapshot, fast local chat, session restore, on-demand repo observation and proposal-only boundary passed.
- Desktop viewport: no page-level overflow; rail, chat and status stay in one controlled workspace.
- Mobile viewport: composer remains visible; no persistent page-level horizontal overflow after layout settles.
- Browser console: no warning/error entries during the verified flow.
- Measured local reply path: below 1 ms in pure-function benchmark and 9 ms in browser smoke.
- Measured operator snapshot: about 77 ms warm pure-function median and 183 ms in isolated authenticated startup smoke, below the 800 ms target.

## Safety Evidence

- Legacy generic `filesystem.write` is blocked even when a client sends `approved=true`.
- Action execution requires a signed single-use approval bound to proposal, user, session, target and payload hash.
- Memory apply and undo are explicit and audited.
- Repo scans exclude `.env*` and `.ayex` entirely.
- Model Reader/Architect prompts use allowlisted metadata; invalid, malicious or unavailable model output falls back deterministically.
- Self-change output contains no raw file content, private payload, diff or patch.

## Remaining Risks

- `/chat/stream` is not provider-native token streaming.
- Repo observation still performs several deterministic passes and takes roughly two seconds on the current repository; it is now on demand.
- Sanitization is defense-in-depth, not complete DLP.
- Compatibility JSONL and SQLite persistence coexist.
- The legacy intel/test surface still emits `datetime.utcnow()` deprecation warnings; the v1 trust-state paths use timezone-aware timestamps.
- The current local worktree retains `tmp_patch_test/` as an untracked generated artifact and it is intentionally not committed.
- Real runtime acceptance with Ahmet's active project and rotated credentials is still required before release/push.

## Next Safe Phase

Run owner acceptance on the real local runtime, resolve the remaining secret-history/release decision, then create a release commit. After that, start goals/routines/tasks as proposal-first state domains. Do not open autonomous patch apply, commit or push in the next phase.
