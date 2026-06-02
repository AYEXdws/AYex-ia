# Patch Apply v0 Phase 3B Live Smoke Checkpoint

Current state:
- Patch Apply v0 Phase 3B live smoke passed.
- Real `/action` `patch.apply` successfully wrote the target file.
- Target changed from `hello old` to `hello new`.
- Backup was created and verified.
- Atomic write completed.
- Final after hash was verified.
- Approval was marked used only after verified write.
- Apply event was appended.
- Proposal JSON remained immutable.

Positive apply smoke:
- `patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `apply_id=apply_20260430T184738Z_96087ed7`
- `status=ok`
- `source=patch_apply`
- `reply="Patch applied successfully."`
- `patch_apply_preflight=true`
- `patch_apply_dry_run=false`
- `patch_apply_executed=true`
- `proposal_loaded=true`
- `apply_payload_validated=true`
- `patch_binding_validated=true`
- `approval_validated=true`
- `target_read=true`
- `base_hash_matched=true`
- `after_payload_hash_validated=true`
- `backup_created=true`
- `backup_verified=true`
- `atomic_write_completed=true`
- `after_hash_verified=true`
- `approval_marked_used=true`
- `apply_event_appended=true`
- `proposal_mutated=false`
- `approval_status=used`
- `result_outcome=executed`
- `verification_status=passed`
- `current_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `after_sha256_actual=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `backup_manifest_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/backup_manifest.json`
- `cat tmp_patch_test/sample.txt` returned `hello new`

Backup/apply event evidence:
- `backup_manifest_summary` was present.
- `backup_sha256` matched base/current hash.
- `patch_apply_event_summary` was present.
- `patch_apply_event_summary.status=applied`
- `approval_marked_used=true`
- `dry_run=false`
- `proposal_mutated=false`

Negative smoke 1: reused approval rejected:
- request reused `approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `status=error`
- `source=patch_apply`
- `reply="Patch apply failed: approval_not_pending:used"`
- `patch_apply_failure_reason=approval_not_pending:used`
- `approval_validated=false`
- `patch_apply_executed=false`
- `backup_created=false`
- `approval_marked_used=false`
- `apply_event_appended=false`

Negative smoke 2: already-applied target:
- new `approval_id=appr_8ff78b8a41b647bdb4fd8b0c5fe122af`
- target was already at after hash
- `status=ok`
- `source=patch_apply`
- `reply="Patch already appears applied. No patch was written."`
- `already_applied=true`
- `result_outcome=already_applied`
- `patch_apply_preflight=true`
- `approval_validated=true`
- `target_read=true`
- `current_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `after_hash_verified=true`
- `patch_apply_executed=false`
- `backup_created=false`
- `atomic_write_completed=false`
- `approval_marked_used=false`
- `apply_event_appended=false`
- `approval_status=pending`
- `cat tmp_patch_test/sample.txt` returned `hello new`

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
- Patch Apply v0 Phase 3B live smoke: done.

Remaining risks:
- File write, approval mark-used, and apply-event append are still not one atomic transaction.
- Mark-used failure after verified write still requires manual review.
- Recovery CLI/viewer is not implemented.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Patch Apply v0 Phase 3C: recovery/viewer design.
- Include backup listing.
- Include apply event viewer.
- Include optional restore-from-backup design.
- Include manual-review detector.
