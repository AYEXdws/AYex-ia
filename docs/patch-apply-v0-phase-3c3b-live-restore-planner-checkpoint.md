# Patch Apply v0 Phase 3C3B Live Restore Planner Checkpoint

Current state:
- Phase 3C3B read-only restore planner is implemented and live-smoked.
- `scripts/plan_patch_restore.py` works.
- The planner is read-only.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- No patch apply or restore behavior was changed.
- No recovery event was created.
- No target file was written.

Implementation files:
- `scripts/plan_patch_restore.py`
- `backend/tests/test_patch_restore_planner.py`

Verification:
- `py_compile` passed.
- Focused pytest passed: `38 passed`.
- `git diff --check` passed.

Live restore planner smoke

Command:

```bash
.venv/bin/python scripts/plan_patch_restore.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --apply-id apply_20260430T184738Z_96087ed7
```

Result:
- `RESTORE PLAN OK: safe to restore in dry-run only. No files were changed.`
- `patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `apply_id=apply_20260430T184738Z_96087ed7`
- `target=tmp_patch_test/sample.txt`
- `current=02dc6ac2`
- `restore=97553a86`

JSON command:

```bash
.venv/bin/python scripts/plan_patch_restore.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --apply-id apply_20260430T184738Z_96087ed7 --reason "phase 3c3b live restore planner smoke" --json
```

JSON result:
- `ok=true`
- `read_only=true`
- `restore_planner_version=v0`
- `safe_to_restore=true`
- `requires_manual_review=false`
- `issues=[]`
- `reason="phase 3c3b live restore planner smoke"`
- `plan.patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `plan.apply_id=apply_20260430T184738Z_96087ed7`
- `plan.original_approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `plan.target_path=tmp_patch_test/sample.txt`
- `plan.backup_manifest_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/backup_manifest.json`
- `plan.backup_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/target.backup`
- `plan.current_target_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `plan.restore_to_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `plan.pre_restore_backup_required=true`
- `plan.would_write_target=false`
- `plan.would_create_recovery_event=false`
- `plan.dry_run=true`

Checks passed:
- `manifest_exists`
- `project_root_confined`
- `single_file`
- `symlink_safe`
- `secret_path`
- `backup_file_exists`
- `backup_hash_matches_manifest`
- `target_path_safe`
- `target_exists`
- `apply_event_file_read`
- `apply_event_exists`
- `apply_event_status_applied`
- `apply_event_manifest_path_matches`
- `current_hash_matches_apply_event_after`
- `restored_hash_known`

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
- Patch Apply v0 Phase 3C design: done.
- Patch Apply v0 Phase 3C1 read-only viewers: done.
- Patch Apply v0 Phase 3C1 live viewer smoke: done.
- Patch Apply v0 Phase 3C2 integrity checker: done.
- Patch Apply v0 Phase 3C2 live integrity smoke: done.
- Patch Apply v0 Phase 3C3 restore protocol design: done.
- Patch Apply v0 Phase 3C3B read-only restore planner: done.
- Patch Apply v0 Phase 3C3B live restore planner smoke: done.

Remaining risks:
- Actual restore-from-backup is not implemented.
- Recovery event viewer/checker extension is not implemented.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Phase 3C3C: recovery event schema/viewer and integrity checker extension.
- Then Phase 3C3D: actual restore CLI with `--apply`, only after recovery event visibility exists.

Guardrails:
- Docs only.
- Runtime code was not modified.
- Tests were not modified.
- `.ayex` data was not modified.
- No patch was applied.
- No files were restored.
