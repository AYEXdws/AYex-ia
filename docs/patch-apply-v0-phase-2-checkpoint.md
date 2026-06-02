# Patch Apply v0 Phase 2 Checkpoint

Current state:
- Patch Apply v0 Phase 2 is implemented as dry validation/preflight only.
- No real patch apply is implemented.
- No target files are written.
- No backups are created.
- No approval is marked used.
- No proposal JSON is mutated.
- No `patch_apply_events.jsonl` is written.
- `/chat` runtime behavior was unchanged.

Files changed:
- `backend/src/actions/patch_apply.py`
- `backend/src/actions/boundary.py`
- `backend/src/actions/execution_contract.py`
- `backend/src/routes/action.py`
- `backend/src/actions/result_report.py`
- `backend/src/actions/audit_log.py`
- `backend/tests/test_patch_apply.py`

Behavior added:
- Parser accepts:
  - `apply patch patch_<hex>`
  - `apply approved patch patch_<hex>`
  - `patch patch_<hex> uygula`
  - `patch patch_<hex> apply et`
- Boundary classifies patch apply as:
  - `decision=confirmation_required`
  - `scope=patch.apply`
  - `risk=approval`
  - `reason=patch_apply_requires_signed_patch_approval`
- `/action` runs patch apply preflight when:
  - request text is a patch apply request
  - `approval_id` is provided as a structured field

Preflight validates:
- proposal loaded
- proposal status/version/safety
- `apply_payload`
- `patch_binding`
- operation-bound approval
- target path safety
- current base hash
- decoded after-content hash and size

Successful preflight returns:
- `status=ok`
- `source=patch_apply_preflight`
- `reply="Patch apply preflight passed. No patch was applied."`

Metrics, raw, and report behavior:
- Metrics include:
  - `patch_apply_preflight`
  - `patch_apply_dry_run`
  - `patch_apply_executed=false`
  - `approval_validated`
  - `base_hash_matched`
  - `after_payload_hash_validated`
  - `backup_created=false`
  - `approval_marked_used=false`
  - `apply_event_appended=false`
- Raw response includes:
  - `patch_binding`
  - `approved_operation`
  - `execution_contract`
  - `agent_result_report`
- Audit/result reports include compact patch dry-run evidence.
- No file content, diff, or payload content is printed.

Verification:
- `py_compile` passed.
- Focused pytest passed: `103 passed, 94 warnings`.
- `git diff --check` passed.

Live smoke verification:
- Expired approval smoke:
  - request used `approval_id=appr_1eba530b591245c7a41b2bb8c008947d`
  - result: `status=error`
  - `source=patch_apply_preflight`
  - failure reason: `approval_expired`
  - `proposal_loaded=true`
  - `apply_payload_validated=true`
  - `patch_binding_validated=true`
  - `approval_validated=false`
  - `target_read=false`
  - `patch_apply_executed=false`
  - `backup_created=false`
  - `approval_marked_used=false`
  - `apply_event_appended=false`
- Placeholder/fake approval smoke:
  - request used `approval_id=YENI_APPROVAL_ID`
  - result: `status=error`
  - failure reason: `approval_not_found`
  - `approval_validated=false`
  - `patch_apply_executed=false`
  - no write, no backup, no mark-used, no apply event
- Fresh approval creation smoke:
  - `patch_id=patch_90d5125dca2f41edaa7d942717726251`
  - `approval_id=appr_f26f28593bcf4a68820802629c5400e5`
  - `approval_purpose=patch.apply`
  - `approved_operation.operation=patch.apply`
  - `approval_patch_sha256=f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af`
  - `approval_apply_payload_sha256=fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35`
- Successful preflight smoke:
  - request text: `apply patch patch_90d5125dca2f41edaa7d942717726251`
  - `approval_id=appr_f26f28593bcf4a68820802629c5400e5`
  - `status=ok`
  - `source=patch_apply_preflight`
  - `reply="Patch apply preflight passed. No patch was applied."`
  - `patch_apply_preflight=true`
  - `patch_apply_dry_run=true`
  - `patch_apply_executed=false`
  - `approval_validated=true`
  - `target_read=true`
  - `base_hash_matched=true`
  - `after_payload_hash_validated=true`
  - `current_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
  - `base_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
  - `after_sha256_expected=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
  - `backup_created=false`
  - `approval_marked_used=false`
  - `apply_event_appended=false`
  - `result_outcome=preflight_passed`
  - `verification_status=passed`
- Target unchanged confirmation:
  - `cat tmp_patch_test/sample.txt` returned `hello old`

Current write safety chain:
- Patch Proposal Create v0: done.
- Patch Proposal Viewer/List v0: done.
- Patch Proposal Apply Payload v0: done.
- Patch Approval Binding Core: done.
- `/action` Patch Approval Creation v0: done.
- Patch Apply v0 Phase 1 approval purpose/operation validation: done.
- Patch Apply v0 Phase 2 dry preflight: done.

Remaining closed gates:
- Real patch apply is not implemented.
- Backup/recovery is not implemented.
- Atomic target write is not implemented.
- Post-write artifact verification is not implemented.
- Apply event logging is not implemented.

Next phase candidate:
- Patch Apply v0 Phase 3 design: backup + atomic write + after hash + mark approval used + apply event.
