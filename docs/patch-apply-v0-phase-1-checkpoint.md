# Patch Apply v0 Phase 1 Checkpoint

Current state:
- Patch Apply v0 Phase 1 is implemented.
- This phase adds approval purpose, approved operation, and operation-bound patch apply approval validation.
- No patch apply path exists.
- No backups are created.
- No `patch_apply_events.jsonl` is written.
- No target files are written.
- `/chat` runtime behavior was unchanged.

Files changed:
- `backend/src/actions/approval_store.py`
- `backend/src/actions/patch_approval.py`
- `backend/src/routes/action.py`
- `scripts/view_action_activity.py`
- `backend/src/actions/audit_log.py`
- `backend/src/actions/result_report.py`
- Focused tests were updated in patch approval/binding, action route, viewer, revoke, and approval store paths.

Approval record shape:
- `approval_purpose="patch.apply"`
- `approved_operation.operation="patch.apply"`
- `approved_operation.patch_id`
- `approved_operation.patch_sha256`
- `approved_operation.apply_payload_sha256`
- `approved_operation.targets[].path`
- `approved_operation.targets[].base_sha256`
- `approved_operation.targets[].after_sha256_expected`
- `approved_operation.targets[].operation`

Signature and canonicalization:
- `approval_purpose` is included in approval signatures.
- Canonical `approved_operation` is included in approval signatures.
- Changing purpose or operation data changes signature validation.

Operation-bound validation:
- `validate_patch_apply_approval(...)` was added.
- It validates:
  - pending status
  - not expired
  - not revoked
  - not used
  - same `user_id` / `session_id`
  - valid signature
  - single-use approval
  - `approval_purpose="patch.apply"`
  - `approved_operation` matches expected operation
  - `patch_binding` matches expected binding
- It does not require future apply text to match approval creation text.
- Generic `validate_approval(...)` keeps exact-text behavior unchanged.

`/action` response and metrics:
- Patch approval creation exposes `approval_purpose`.
- Patch approval creation exposes `approved_operation.operation`.
- Existing approval patch id/hash/apply payload hash fields remain.

Viewer, audit, and result impact:
- Action activity viewer shows compact approval purpose and operation.
- Audit/result summaries include compact purpose/operation where available.
- No full payload/content is printed.

Verification:
- `py_compile` passed.
- Focused pytest passed: `102 passed, 94 warnings`.

Current write safety chain:
- Patch Proposal Create v0: done.
- Patch Proposal Viewer/List v0: done.
- Patch Proposal Apply Payload v0: done.
- Patch Approval Binding Core: done.
- `/action` Patch Approval Creation v0: done.
- Patch Apply v0 Phase 1 approval purpose/operation-bound validation: done.

Remaining closed gates:
- Patch Apply is not implemented.
- Backup/recovery is not implemented.
- Atomic target write is not implemented.
- Post-write artifact verification is not implemented.
- Apply event logging is not implemented.

Remaining risk:
- This phase only validates authorization semantics for future `patch.apply`.
- The actual apply path still needs base-hash check, backup, atomic write, after-hash verification, and apply-event logging.

Next phase candidate:
- Patch Apply v0 Phase 2: parser + boundary + dry validation path, no write.
