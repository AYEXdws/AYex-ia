# Approval Revocation CLI v0 Checkpoint

Current state:
- Approval Revocation CLI v0 is implemented.

Script added:
- `scripts/revoke_action_approval.py`

Code support:
- `approval_store.py` was extended with revoke helper(s).

Tests added:
- `backend/tests/test_revoke_action_approval.py`

CLI behavior:
- Requires `--approval-id`.
- Defaults to dry-run.
- Requires `--apply` to append a revoked lifecycle event.
- Optional `--reason`, default `manual_local_revoke`.
- Optional `--approval-path` for local/test override.
- Outputs compact JSON.

Status policy:
- Missing approvals are refused.
- Used approvals are refused.
- Expired pending approvals are refused.
- Already revoked approvals are refused.
- Pending, not-expired approvals can be revoked.

Apply behavior:
- Appends exactly one `event=revoked` / `status=revoked` row.
- Does not edit previous events.

Safety:
- Does not execute action text.
- Does not run boundary/model/tool code.
- Does not touch `.ayex/state.db`.
- Does not write `.ayex/action_audit.jsonl`.
- Only writes `action_approvals.jsonl` when `--apply` is explicitly set.
- Does not print `approval_signature` by default.
- Skips corrupt JSONL lines and reports `corrupt_line_count`.

Verification:
- `py_compile` passed.
- Focused tests passed: `63 passed, 94 warnings`.
- Smoke-ran dry-run against a temp approval store; `would_append=true` and file remained one line.

Live verification:
- Fake `approval_id` returned `ok=false`, `status=not_found`, `revoke_allowed=false`.
- Real pending approval dry-run returned `ok=true`, `dry_run=true`, `status=pending`, `revoke_allowed=true`, `would_append=true`, `appended=false`.
- Real pending approval with `--apply` returned `ok=true`, `dry_run=false`, `status=revoked`, `appended=true`.
- Viewer showed the approval as `status=revoked`, `event_count=2`, `revoked_approval_count=1`.
- Using the revoked `approval_id` in `/action` returned `status=requires_approval`, `approval_validated=false`, `approval_status=revoked`, `approval_failure_reason=approval_not_pending:revoked`.

Scope:
- `/chat` execution behavior was unchanged.
- `/action` execution behavior was unchanged.

Remaining risks:
- Revocation is local JSONL lifecycle state only; no UI exists yet.
- Corrupt approval logs are tolerated but indicate store hygiene issues.
- Expiry depends on local clock.

Next phase candidates:
- JSONL archive/index v0
- safer write/patch proposal system
- approved project-state apply executor later
- local HTML viewer later
