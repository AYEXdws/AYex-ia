# Patch Apply v0 Phase 3C3E Live Restore-Aware Integrity Checkpoint

Current state:
- Phase 3C3E restore-aware integrity checker is implemented and live-smoked.
- `scripts/check_patch_apply_integrity.py` now understands intentionally restored target state.
- `/action` behavior was unchanged.
- `/chat` behavior was unchanged.
- No patch apply or restore behavior was changed.
- The checker remains read-only.
- No `.ayex`, proposal, apply event, backup manifest, recovery event, or target file was mutated.

Implementation files:
- `scripts/check_patch_apply_integrity.py`
- `backend/tests/test_patch_apply_integrity.py`

Verification:
- `py_compile scripts/check_patch_apply_integrity.py` passed.
- Focused pytest passed: `35 passed`.
- `git diff --check` passed.

Live restore-aware integrity smoke

Command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks
```

Result:
- `OK: no integrity issues found`
- `Restored targets: 1`

JSON command:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --patch-id patch_8b33f20fec954cbb8d6b2b538de088f9 --include-current-target-checks --json
```

JSON result:
- `ok=true`
- `read_only=true`
- `restore_aware=true`
- `event_file_exists=true`
- `backup_root_exists=true`
- `recovery_event_file_exists=true`
- `checked.event_count=1`
- `checked.backup_count=1`
- `checked.recovery_event_count=1`
- `checked.target_current_hash_checked_count=1`
- `issues=[]`
- `summary.issue_count=0`
- `summary.critical_count=0`
- `summary.warning_count=0`
- `summary.target_hash_drift_count=0`
- `summary.intentionally_restored_count=1`
- `summary.recovery_event_count=1`
- `summary.recovery_failed_count=0`
- `summary.recovery_manual_review_required_count=0`
- `target_states[0].patch_id=patch_8b33f20fec954cbb8d6b2b538de088f9`
- `target_states[0].apply_id=apply_20260430T184738Z_96087ed7`
- `target_states[0].target_path=tmp_patch_test/sample.txt`
- `target_states[0].state=restored`
- `target_states[0].current_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `target_states[0].expected_apply_after_sha256=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `target_states[0].expected_restored_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `target_states[0].recovery_id=recovery_20260503T114543Z_255107df`

Previously observed behavior before Phase 3C3E:
- The checker reported `target_hash_drift` as critical after restore.
- Apply event after hash was `hello new` / `02dc6ac2...`.
- Current target was `hello old` / `97553a86...`.
- Recovery event proved `restored_sha256=97553a86...`.
- Phase 3C3E fixed this by classifying the state as `restored` instead of drift.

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
- Patch Apply v0 Phase 3C3E restore-aware integrity checker: done.
- Patch Apply v0 Phase 3C3E live restore-aware integrity smoke: done.

Conclusion:
- Patch/apply/backup/restore/integrity v0 can now be considered a closed core.

Remaining risks:
- `/action` restore is intentionally unsupported.
- File write, approval mark-used, and event append are still not one atomic transaction.
- `already_applied` leaves fresh approval pending by design in v0.
- Multi-file patches are intentionally unsupported.
- No UI/operator surface exists yet.

Next candidate:
- Leave patch/restore core closed for now.
- Move to AYEX-IA Operator Mode v0.

Guardrails:
- Docs only.
- Runtime code was not modified.
- Tests were not modified.
- `.ayex` data was not modified.
- No patch was applied.
- No files were restored.
