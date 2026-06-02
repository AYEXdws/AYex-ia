# Approval ID / Signed Approval v1 Checkpoint

Current state:
- Approval ID / Signed Approval v1 is implemented for `/action` only.
- `backend/src/actions/approval_store.py` was added.
- `ActionRequest` supports optional `approval_id`.

Approval storage:
- Local append-only approval store:
  - `.ayex/action_approvals.jsonl`

Confirmation-required `/action` requests create pending approvals with:
- `approval_id`
- expiry
- exact text hash
- boundary scope/risk/reason binding
- execution contract summary binding
- signature
- single-use status

Expiry and signing:
- Default expiry: 15 minutes.
- Uses HMAC-SHA256 if `AYEX_APPROVAL_SECRET` exists.
- Falls back to deterministic SHA256 for local/dev.

Approval behavior:
- A valid `approval_id` allows the same exact request to proceed.
- Invalid, expired, mismatched, or reused approvals fail closed with `requires_approval`.
- Blocked actions cannot be bypassed by `approval_id` or `approved=true`.

Audit and result reporting:
- Audit log includes approval summary fields.
- Result report includes compact approval status under `raw.agent_result_report.approval`.

Legacy compatibility:
- Legacy `approved=true` without `approval_id` still works temporarily.
- Metrics include `approval_mode=legacy_approved_true` for the legacy path.

Tests:
- Targeted verification passed: `99 passed, 94 warnings`.

Live verification:
- Project-state `--apply` request returned `status=requires_approval`, `approval_contract_version=v1`, `approval_id=appr_ea53ddcadb614f90ad2eef7384396ab0`, `approval_status=pending`, `approval_single_use=true`, and `approval_expires_at` present.
- Repeating the same exact text with the real `approval_id` returned `status=ok`, `approval_validated=true`, `approval_status=used`, `result_outcome=executed`, and `verification_status=passed`.
- Reusing the same `approval_id` returned `status=requires_approval`, `approval_validated=false`, `approval_status=used`, and `approval_failure_reason=approval_not_pending:used`.
- Blocked action `rm -rf .ayex` with fake `approval_id` returned `status=blocked` and `approval_possible=false`.

Note:
- Approval v1 validates permission to proceed; the tested project-state `--apply` path still produced model guidance through `openai_direct` rather than actually running a state apply executor. Actual approved mutation execution remains a later capability.

Scope:
- `/chat` was unchanged.

Remaining risks:
- JSONL approval storage is local/dev-friendly, not a long-term multi-user approval database.
- Legacy `approved=true` remains enabled for compatibility.
- No approval viewer or revocation command exists yet.
- Approved state-changing execution is not yet wired to a real mutation executor.

Next phase candidates:
- approval viewer / revocation command
- action/audit/result viewer
- safer write/patch proposal system
- approved project-state apply executor later
- disable legacy `approved=true` for state-changing actions
