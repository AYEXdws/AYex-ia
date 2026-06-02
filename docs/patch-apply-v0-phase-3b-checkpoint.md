# Patch Apply v0 Phase 3B Checkpoint

Current state:
- Patch Apply v0 Phase 3B is implemented.
- This is the first real controlled single-file target-write path through `/action`.
- `/chat` runtime behavior was unchanged.
- Proposal JSON remains immutable.

Files changed:
- `backend/src/actions/patch_apply.py`
- `backend/src/actions/patch_backup.py`
- `backend/src/actions/patch_apply_events.py`
- `backend/src/actions/execution_contract.py`
- `backend/src/routes/action.py`
- `backend/src/actions/result_report.py`
- `backend/src/actions/audit_log.py`
- `backend/tests/test_patch_apply.py`
- `backend/tests/test_patch_backup.py`
- `backend/tests/test_patch_apply_events.py`

Behavior implemented:
- `/action` `patch.apply` executes only after operation-bound approval validation.
- Structured `approval_id` is required.
- Legacy `approved=true` is rejected.
- Approval id in free text is rejected.
- Writes only decoded `after_content_b64` from proposal `apply_payload`.
- Creates backup before write.
- Validates backup before write.
- Uses same-directory temp file and `os.replace(...)` for atomic replacement.
- Verifies final target hash before marking approval used.
- Marks approval used only after verified write.
- Appends `patch_apply_events.jsonl` event after mark-used.
- Keeps proposal JSON immutable.
- Raw/audit/report output excludes file content, diffs, and payload content.

Safety and failure behavior:
- Rejects stale base hash.
- Rejects missing structured `approval_id`.
- Rejects expired/used/revoked approvals.
- Rejects invalid `apply_payload`.
- Rejects symlink target.
- Rejects binary target.
- Handles backup failure conservatively.
- Handles replace failure conservatively.
- Handles after-hash mismatch as `manual_review_required`.
- Handles mark-used failure after verified write as `manual_review_required`.
- Handles apply-event append failure after mark-used with warning/status behavior.

Success ordering:
1. parse `patch_id`
2. require `approval_id`
3. load proposal
4. validate `apply_payload`
5. build `patch_binding`
6. validate operation-bound approval
7. verify current target hash equals base
8. create backup
9. verify backup hash
10. decode and verify after payload
11. atomic replace target
12. verify final target hash
13. mark approval used
14. append apply event
15. return executed result

Expected success metrics:
- `source=patch_apply`
- `patch_apply_preflight=true`
- `patch_apply_dry_run=false`
- `patch_apply_executed=true`
- `approval_validated=true`
- `base_hash_matched=true`
- `after_payload_hash_validated=true`
- `backup_created=true`
- `backup_verified=true`
- `atomic_write_completed=true`
- `after_hash_verified=true`
- `approval_marked_used=true`
- `apply_event_appended=true`
- `proposal_mutated=false`
- `result_outcome=executed`
- `verification_status=passed`

Verification:
- `py_compile` passed.
- Focused pytest passed: `106 passed, 94 warnings`.
- `git diff --check` passed.
- Tests did not create `.ayex/patch_backups` or `.ayex/patch_apply_events.jsonl` in the real workspace.

Current write safety chain:
- Patch Proposal Create v0: done.
- Patch Proposal Viewer/List v0: done.
- Patch Proposal Apply Payload v0: done.
- Patch Approval Binding Core: done.
- `/action` Patch Approval Creation v0: done.
- Patch Apply v0 Phase 1 approval purpose/operation validation: done.
- Patch Apply v0 Phase 2 dry preflight: done.
- Patch Apply v0 Phase 3A backup/event scaffolding: done.
- Patch Apply v0 Phase 3B real controlled single-file apply: done.

Remaining risks:
- File write, approval mark-used, and apply-event append are not transactional as one unit.
- Partial failures still require explicit manual-review handling.
- Recovery CLI/viewer is not implemented.
- Multi-file patches are intentionally unsupported.
- Proposal JSON is immutable and apply history is event-based.

Next candidates:
- Live smoke: create fresh proposal + approval + apply.
- Patch Apply v0 Phase 3B live checkpoint.
- Phase 3C recovery/viewer design.
