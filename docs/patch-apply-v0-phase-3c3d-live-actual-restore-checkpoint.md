# Patch Apply v0 Phase 3C3D Live Actual Restore Checkpoint

Current state:
- Phase 3C3D CLI-only actual restore is implemented and live-smoked.
- `scripts/restore_patch_backup.py` works after the import bootstrap fix.
- Actual restore is CLI-only.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- Restore requires `--apply` and `--expected-current-hash`.
- Dry-run remains the default.
- Original proposal JSON was not mutated.
- Original apply event was not mutated.
- Backup manifest was not mutated.
- Backup files were not deleted.

Implementation files:
- `scripts/restore_patch_backup.py`
- `backend/tests/test_patch_restore_cli.py`

Import fix:
- `scripts/restore_patch_backup.py` now adds repo root to `sys.path` before backend imports.
- Dry-run from repo root no longer raises `ModuleNotFoundError`.

Verification:
- `py_compile` passed.
- Focused pytest passed: `65 passed`.
- After import fix, `backend/tests/test_patch_restore_cli.py` passed: `12 passed`.
- `git diff --check` passed.

Live dry-run smoke

Command:

```bash
.venv/bin/python scripts/restore_patch_backup.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --apply-id apply_20260430T184738Z_96087ed7
```

Result:
- `RESTORE DRY-RUN OK: safe plan. No files were changed.`
- `patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `apply_id=apply_20260430T184738Z_96087ed7`
- `target=tmp_patch_test/sample.txt`
- `before=02dc6ac2`
- `restored=97553a86`

Live actual restore smoke

Command:

```bash
.venv/bin/python scripts/restore_patch_backup.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --apply-id apply_20260430T184738Z_96087ed7 --expected-current-hash 02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38 --reason "phase 3c3d live restore smoke" --apply --json
```

JSON result:
- `ok=true`
- `dry_run=false`
- `read_only=false`
- `restored=true`
- `manual_review_required=false`
- `issues=[]`
- `pre_restore_backup_created=true`
- `pre_restore_backup_verified=true`
- `target_write_completed=true`
- `restored_hash_verified=true`
- `recovery_event_appended=true`
- `restore_cli_version=v0`
- `recovery.recovery_id=recovery_20260503T114543Z_255107df`
- `recovery.recovery_event_path=.ayex/patch_recovery_events.jsonl`
- `recovery.before_restore_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `recovery.pre_restore_backup_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `recovery.restored_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`

Target verification after restore

Command:

```bash
cat tmp_patch_test/sample.txt
shasum -a 256 tmp_patch_test/sample.txt
```

Result:
- Target content: `hello old`
- Target sha256: `97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`

Recovery viewer verification

Command:

```bash
.venv/bin/python scripts/view_patch_recovery_events.py --json
```

Result:
- `ok=true`
- `read_only=true`
- `event_file_exists=true`
- `summary.event_count=1`
- `summary.restored_count=1`
- `summary.failed_count=0`
- `summary.manual_review_required_count=0`
- `event.status=restored`
- `event.recovery_id=recovery_20260503T114543Z_255107df`
- `event.patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `event.apply_id=apply_20260430T184738Z_96087ed7`
- `event.original_approval_id=appr_4ebfac31b0244cef9019e6d141cb63ff`
- `event.before_restore_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `event.restored_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `event.pre_restore_backup_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `event.proposal_mutated=false`
- `event.original_apply_event_mutated=false`
- `event.dry_run=false`
- `event.status=restored`
- `event.secret_path=false`
- `event.single_file=true`
- `event.symlink_safe=true`

Post-restore integrity checker behavior

Command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks --json
```

Observed result:
- `ok=false`
- `read_only=true`
- `checked.event_count=1`
- `checked.backup_count=1`
- `checked.recovery_event_count=1`
- `checked.target_current_hash_checked_count=1`
- `summary.issue_count=1`
- `summary.critical_count=1`
- `summary.target_hash_drift_count=1`
- `issue.code=target_hash_drift`
- `issue.message="Current target hash differs from recorded after hash."`

This is expected after restore because the checker is not yet restore-aware.

Restore-aware interpretation:
- Apply event after hash is `02dc6ac2...` / `hello new`.
- Current target hash is `97553a86...` / `hello old`.
- Recovery event `restored_sha256` is `97553a86...`, matching current target.
- Next phase should make the integrity checker restore-aware.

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
- Patch Apply v0 Phase 3C3D CLI-only actual restore: done.
- Patch Apply v0 Phase 3C3D live actual restore smoke: done.

Remaining risks:
- Integrity checker is not restore-aware yet.
- Post-restore target drift is reported as critical even when recovery event proves intentional restore.
- `/action` restore is intentionally unsupported.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.

Next candidate:
- Phase 3C3E: restore-aware integrity checker.

Guardrails:
- Docs only.
- Runtime code was not modified.
- Tests were not modified.
- `.ayex` data was not modified.
- No patch was applied.
- No files were restored.
