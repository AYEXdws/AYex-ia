# Patch Apply v0 Phase 3C3C Live Recovery Visibility Checkpoint

Current state:
- Phase 3C3C recovery event schema/viewer and integrity checker extension are implemented and live-smoked.
- `backend/src/actions/patch_recovery_events.py` exists.
- `scripts/view_patch_recovery_events.py` works.
- `scripts/check_patch_apply_integrity.py` now includes recovery event summary.
- Recovery visibility is read-only.
- Actual restore is still not implemented.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- No patch apply or restore behavior was changed.
- No recovery event was created in the live workspace.
- No target file was written.

Implementation files:
- `backend/src/actions/patch_recovery_events.py`
- `scripts/view_patch_recovery_events.py`
- `scripts/check_patch_apply_integrity.py`
- `backend/tests/test_patch_recovery_events.py`
- `backend/tests/test_patch_recovery_viewer.py`
- `backend/tests/test_patch_apply_integrity.py`

Verification:
- `py_compile` passed.
- Focused pytest passed: `53 passed`.
- `git diff --check` passed.

Live recovery viewer smoke

Command:

```bash
.venv/bin/python scripts/view_patch_recovery_events.py
```

Result:
- Patch recovery event viewer is read-only.
- Summary: `events=0 planned=0 restored=0 failed=0 manual_review=0 malformed=0`

JSON command:

```bash
.venv/bin/python scripts/view_patch_recovery_events.py --json
```

JSON result:
- `ok=true`
- `read_only=true`
- `event_file_exists=false`
- `newest_first=true`
- `events=[]`
- `summary.event_count=0`
- `summary.planned_count=0`
- `summary.restored_count=0`
- `summary.failed_count=0`
- `summary.manual_review_required_count=0`
- `summary.malformed_event_count=0`

Live integrity checker smoke with recovery extension

Command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks --json
```

JSON result:
- `ok=true`
- `read_only=true`
- `event_file_exists=true`
- `backup_root_exists=true`
- `recovery_event_file_exists=false`
- `include_current_target_checks=true`
- `checked.event_count=1`
- `checked.backup_count=1`
- `checked.recovery_event_count=0`
- `checked.target_current_hash_checked_count=1`
- `issues=[]`
- `summary.issue_count=0`
- `summary.critical_count=0`
- `summary.warning_count=0`
- `summary.malformed_event_count=0`
- `summary.malformed_manifest_count=0`
- `summary.malformed_recovery_event_count=0`
- `summary.manual_review_required_count=0`
- `summary.missing_backup_file_count=0`
- `summary.missing_backup_manifest_count=0`
- `summary.recovery_event_count=0`
- `summary.recovery_failed_count=0`
- `summary.recovery_manual_review_required_count=0`
- `summary.target_hash_drift_count=0`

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
- Patch Apply v0 Phase 3C3C recovery visibility: done.
- Patch Apply v0 Phase 3C3C live recovery visibility smoke: done.

Remaining risks:
- Actual restore-from-backup is not implemented.
- Recovery event append will be part of the future restore write path.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Phase 3C3D: actual restore CLI with `--apply`.
- Dry-run default.
- Require exact `apply_id`.
- Require `expected-current-hash` for real restore.
- Create pre-restore backup before restore.
- Atomic restore write.
- Verify restored hash.
- Append recovery event.
- Never mutate proposal or apply event.

Guardrails:
- Docs only.
- Runtime code was not modified.
- Tests were not modified.
- `.ayex` data was not modified.
- No patch was applied.
- No files were restored.
