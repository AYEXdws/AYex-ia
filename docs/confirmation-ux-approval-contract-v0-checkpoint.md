# Confirmation UX / Approval Contract v0 Checkpoint

Current state:
- Confirmation UX / Approval Contract v0 is implemented for `/action` only.
- `build_approval_contract(text, boundary)` was added.
- `confirmation_required` responses now include:
  - `approval_contract_version=v0`
  - `approval_required=true`
  - `approval_method=repeat_exact_request_with_approved_true`
  - `approval_text`
  - `approval_text_sha256`
  - `approval_scope`
  - `approval_risk`
  - `approval_reason`
  - `approval_warning`
- Blocked actions include `approval_possible=false`.
- Direct actions remain unchanged.
- `approved=true` cannot bypass blocked actions.

Scope:
- `/chat` was unchanged.
- No schema changes were made.
- No persistence changes were made.
- No tool changes were made.
- No model execution changes were made.

Tests:
- Targeted verification passed: `38 passed`.

Live verification:
- Project-state `--apply` request returned `status=requires_approval` with approval contract fields.
- `rm -rf .ayex` with `approved=true` still returned `status=blocked` and `approval_possible=false`.

Remaining risks:
- There is no `approval_id` yet.
- There is no signed approval token yet.
- There is no expiry yet.
- There is no server-side pending approval store yet.
- Approval is tied to exact repeated text only.

Next phase candidates:
- Agent Execution Contract v0
- action audit log
- signed approval / approval_id v1
