# Patch Apply v0 Phase 3C2 Live Integrity Checkpoint

Current state:
- Phase 3C2 read-only integrity checker is implemented and live-smoked.
- `scripts/check_patch_apply_integrity.py` works.
- The checker is read-only.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- No patch apply or restore behavior was changed.

Implementation files:
- `scripts/check_patch_apply_integrity.py`
- `backend/tests/test_patch_apply_integrity.py`

Verification:
- `py_compile` passed.
- Focused pytest passed: `23 passed`.
- `git diff --check` passed.

Live integrity smoke

Command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks
```

Result:
- `OK: no integrity issues found`

JSON command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks --json
```

JSON result:
- `ok=true`
- `read_only=true`
- `event_file_exists=true`
- `backup_root_exists=true`
- `include_current_target_checks=true`
- `checked.event_count=1`
- `checked.backup_count=1`
- `checked.target_current_hash_checked_count=1`
- `issues=[]`
- `summary.issue_count=0`
- `summary.critical_count=0`
- `summary.warning_count=0`
- `summary.malformed_event_count=0`
- `summary.malformed_manifest_count=0`
- `summary.manual_review_required_count=0`
- `summary.missing_backup_file_count=0`
- `summary.missing_backup_manifest_count=0`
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

Remaining risks:
- Restore-from-backup is not implemented.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Patch Apply v0 Phase 3C3: restore-from-backup protocol design, not implementation.

Guardrails:
- Docs only.
- Runtime code was not modified.
- Tests were not modified.
- `.ayex` data was not modified.
- No patch was applied.
- No files were restored.
