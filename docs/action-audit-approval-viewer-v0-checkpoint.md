# Action / Audit / Approval Viewer v0 Checkpoint

Current state:
- Action / Audit / Approval Viewer v0 is implemented as a read-only local CLI.

Script added:
- `scripts/view_action_activity.py`

Tests added:
- `backend/tests/test_action_activity_viewer.py`

Data sources:
- `.ayex/action_audit.jsonl`
- `.ayex/action_approvals.jsonl`

Behavior:
- Handles missing files gracefully.
- Skips corrupt JSONL lines and counts them.
- Summarizes recent action attempts.
- Groups approval lifecycle events by `approval_id`.
- Derives latest approval state, including expired pending approvals.
- Links audit events to approvals where `approval_id` is present.
- Default output is a compact table.
- `--json` returns structured machine-readable output.

CLI flags:
- `--limit`
- `--status`
- `--scope`
- `--approval-status`
- `--approval-id`
- `--event-id`
- `--session-id`
- `--user-id`
- `--since`
- `--json`
- `--show approvals|actions|all`

Safety:
- Read-only only.
- Does not mutate `.ayex`.
- Does not expose approval signatures by default.
- Does not show raw prompts, full tool evidence, or raw nested audit JSON.
- Re-applies capped/redacted preview safety.
- Table previews cap at 160 chars.
- JSON previews cap at 300 chars.

Verification:
- `py_compile` passed.
- Focused tests passed: `44 passed, 94 warnings`.
- Smoke-ran CLI against missing temp files and it returned an empty summary without touching `.ayex`.

Live verification:
- `scripts/view_action_activity.py --limit 10` showed recent actions, blocked count, used/expired approval counts, and corrupt line counts.
- `--show actions --limit 10` listed only action attempts.
- `--show approvals --limit 10` grouped approvals and showed used/expired status.
- `--show actions --status blocked` listed blocked filesystem/shell actions with sensitive previews redacted.
- `--json --limit 10` returned structured actions, approvals, and summary.
- `--approval-id appr_ea53ddcadb614f90ad2eef7384396ab0 --json` returned one approval with linked audit event IDs and related action attempts.

Scope:
- `/chat` execution behavior was unchanged.
- `/action` execution behavior was unchanged.

Remaining risks:
- JSONL can grow; no archive/index exists yet.
- Approval/audit linking depends on `approval_id` being present in audit events.
- CLI-only; no viewer UI exists yet.

Next phase candidates:
- approval revocation/expire command
- JSONL archive/index v0
- local HTML viewer later
- safer write/patch proposal system
