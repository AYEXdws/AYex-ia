# Patch Approval Binding v0 Core Checkpoint

Current state:
- Patch Approval Binding v0 Core is implemented.
- No patch apply path exists.
- No `/action` patch approval wiring exists yet.

Files changed:
- `backend/src/actions/approval_store.py`
- `scripts/view_action_activity.py`
- `backend/tests/test_patch_approval_binding.py`

Behavior:
- Approval records now support optional `patch_binding`.
- Helpers were added to load patch proposals, build patch bindings, validate patch binding safety, and compare patch bindings.
- Patch binding covers:
  - `patch_id`
  - `patch_sha256`
  - target path/hash fields
  - proposal status
  - safety flags
  - verification checks
- Unsafe or invalid proposals are rejected before binding.

Validation and signature:
- Approval signatures include `patch_binding` when present.
- Validation requires a matching expected binding for patch-bound approvals.
- Specific mismatch reasons are returned for:
  - `patch_id`
  - `patch_sha256`
  - target
  - `base_sha256`
  - `after_sha256_expected`
  - safety
  - `verification_plan`
- Non-patch approvals still validate unchanged.

Revoke and viewer impact:
- Revoke events preserve `patch_binding`.
- Action activity viewer surfaces compact patch binding summary fields:
  - `approval_patch_id`
  - `approval_patch_sha256`
  - `approval_patch_targets`
- Viewer does not show the full diff.

Tests:
- Valid patch proposal binding.
- Unsafe proposal rejection.
- Corrupt, missing, and invalid proposal rejection.
- Signature changes when `patch_sha256` changes.
- Validation mismatch cases.
- Non-patch compatibility.
- Revoke preservation.
- Viewer summary.

Verification:
- `py_compile` passed.
- Focused pytest passed: `77 passed, 94 warnings`.

Scope:
- `/chat` execution behavior was unchanged.
- `/action` behavior was unchanged.
- No patch apply was implemented.
- No target files were written.

Remaining risks:
- This only binds approvals to proposal metadata.
- Apply-time must still reload the proposal and verify current target base hashes before any write.
- Stale base hash detection is still apply-time only.

Next phase candidates:
- live smoke verification
- `/action` patch approval creation design
- Patch Apply v0 design
- backup/recovery design
