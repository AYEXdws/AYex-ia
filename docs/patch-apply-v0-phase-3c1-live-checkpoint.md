# Patch Apply v0 Phase 3C1 Live Viewer Checkpoint

Current state:
- Phase 3C1 read-only viewers are implemented and live-smoked.
- `scripts/view_patch_apply_events.py` works.
- `scripts/view_patch_backups.py` works.
- Both viewers are read-only.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- No patch apply or restore behavior was changed.

Implementation files:
- `scripts/view_patch_backups.py`
- `scripts/view_patch_apply_events.py`
- `backend/tests/test_patch_apply_viewers.py`

Verification:
- `py_compile` passed.
- Focused pytest passed: `48 passed, 94 warnings`.
- `git diff --check` passed.

Live viewer smoke: apply events

Command:

```bash
.venv/bin/python scripts/view_patch_apply_events.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --correlate-backups --json
```

Result:
- `ok=true`
- `read_only=true`
- `event_file_exists=true`
- `correlate_backups=true`
- `newest_first=true`
- `event_count=1`
- `applied_count=1`
- `manual_review_required_count=0`
- `missing_backup_manifest_count=0`
- `malformed_event_count=0`
- `status=applied`
- `patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `apply_id=apply_20260430T184738Z_96087ed7`
- `approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `target_path=tmp_patch_test/sample.txt`
- `backup_manifest_exists=true`
- `backup_manifest_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/backup_manifest.json`
- `proposal_mutated=false`
- `dry_run=false`

Live viewer smoke: backups

Command:

```bash
.venv/bin/python scripts/view_patch_backups.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --json
```

Result:
- `ok=true`
- `read_only=true`
- `backup_root_exists=true`
- `backup_count=1`
- `malformed_manifest_count=0`
- `patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `apply_id=apply_20260430T184738Z_96087ed7`
- `approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `target_path=tmp_patch_test/sample.txt`
- `backup_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/target.backup`
- `manifest_path=.ayex/patch_backups/patch_8b33f20fec954cbb8d6b2b538de088f9/apply_20260430T184738Z_96087ed7/backup_manifest.json`
- `backup_sha256` matched base/current hash.
- `safety.project_root_confined=true`
- `safety.secret_path=false`
- `safety.single_file=true`
- `safety.symlink_safe=true`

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

Remaining risks:
- Integrity checker/manual-review detector is not implemented.
- Restore-from-backup is not implemented.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Patch Apply v0 Phase 3C2: integrity checker / manual-review detector.
