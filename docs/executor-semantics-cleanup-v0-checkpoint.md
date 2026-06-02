# Executor Semantics Cleanup v0 Checkpoint

Current state:
- Executor Semantics Cleanup v0 is implemented for `/action` bounded-loop only.

Files changed:
- `backend/src/actions/bounded_loop.py`
- `backend/src/actions/artifact_verification.py`
- `backend/src/routes/action.py`
- focused tests

Bounded-loop metadata:
- `bounded_loop.py` now passes `executor_operation` and `executor_status` into artifact verification.

Artifact parsing semantics:
- `artifact_verification.py` now scopes parsing:
  - `test_summary` only for `pytest`
  - `compile_summary` only for `py_compile`
  - `command_exit` only for `pytest` / `py_compile` with non-null exit code
  - `file_read` / `file_list` previews no longer produce test summaries

Route status semantics:
- `routes/action.py` maps bounded-loop statuses explicitly:
  - `blocked -> status=blocked`
  - `approval_required -> status=requires_approval`
  - `completed/skipped/stopped -> status=ok`
  - `failed -> status=error`

Tests:
- Targeted verification passed: `70 passed, 94 warnings`.

Live verification:
- `bounded loop read file docs/artifact-based-verification-v0-checkpoint.md` returned `status=ok` and `verification_evidence_types` included `path_scope` / `redacted_preview`, with no `test_summary` even though the file contains test-like text.
- `bounded loop read file .env` returned top-level `status=blocked`, `bounded_loop_status=blocked`, `result_outcome=blocked`, `executor_statuses=["blocked"]`, `blocked_reason=secret_path_rejected`, and no raw secret content was returned.

Scope:
- `/chat` was unchanged.

Remaining risks:
- Output parsing is intentionally simple.
- Future executor operations must explicitly opt into parser semantics.
- Clients that assumed executor-blocked loops return `error` should now handle `blocked`.

Next phase candidates:
- approval_id / signed approval v1
- action/audit/result viewer
- bounded executor live verification checkpoint
- safer write/patch proposal system later
