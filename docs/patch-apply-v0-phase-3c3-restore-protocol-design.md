# Patch Apply v0 Phase 3C3 Restore Protocol Design

Status: design only.

Phase 3B real controlled single-file apply is live. Phase 3C1 read-only viewers are live. Phase 3C2 read-only integrity checking is live.

Current capabilities:
- Create apply-ready patch proposals.
- Create patch-bound approvals.
- Apply a single-file patch through `/action` with structured `approval_id`.
- Create and verify backup before write.
- Atomically replace the target.
- Verify after hash.
- Mark approval used.
- Append apply event.
- View apply events and backups.
- Check integrity and target hash drift.

This document designs restore-from-backup protocol for Phase 3C3. It does not implement restore.

## 1. Restore Principles

- Restore is a write operation.
- Restore must be more restrictive than apply.
- Restore must be explicit.
- Restore must be auditable.
- Restore should be reversible where possible.
- Restore must never be automatic in v0.
- Restore must never mutate the original patch proposal.
- Restore must never mutate the original apply event.
- Restore must never delete backup files.
- Restore must be single-file only in v0.

## 2. Restore Inputs

Required or derived restore inputs:
- `patch_id`
- `apply_id`
- `backup_manifest_path`
- `target_path` from manifest
- `expected_current_hash` before restore
- `backup_sha256` / `restored_hash`
- optional `reason`
- operator or user id if available

The restore request should bind to exact backup and target state. A restore must not proceed from vague intent such as "undo last patch" in v0.

## 3. Restore Preflight Checks

Restore preflight must verify:
- Backup manifest exists.
- Backup file exists.
- Manifest is valid.
- Target path is project-root confined.
- Target path is safe.
- Target is not secret, binary, or symlink unsafe.
- Backup hash matches manifest `backup_sha256`.
- Current target exists.
- Current target hash matches `expected_current_hash`.
- Current target hash normally matches apply event `after_sha256_actual`.
- Associated apply event exists.
- Associated apply event has `status=applied`.
- Integrity checker passes or reports only explicitly acknowledged known issues.
- Restore remains single-file.

No restore should proceed when the current target hash is unknown or drifting unexpectedly.

## 4. Restore Approval Model Options

Option A: CLI-only explicit `--apply` flag
- Simple and local/dev friendly.
- Avoids adding another `/action` write path immediately.
- Requires strong CLI safeguards and exact hash input.
- Best fit for first restore implementation.

Option B: `/action` restore approval flow
- Consistent with patch apply authorization model.
- Requires new approval purpose, for example `patch.restore`.
- Adds complexity before restore behavior is proven.
- More appropriate after CLI planner and restore semantics are stable.

Option C: Hybrid: CLI dry-run first, `/action` approval later
- Planner creates a safe restore plan.
- Later `/action` approval could bind to restore plan hash.
- Strongest long-term model, but too much for the first v0 restore step.

Recommended v0:
- Build a CLI dry-run restore planner first.
- Do not implement actual restore until planner and tests exist.
- If actual restore is later implemented, require:
  - explicit `--apply`
  - exact `apply_id`
  - exact target current hash
  - backup of current target before restore
  - appended recovery event

## 5. Restore Write Order If Implemented Later

Future write order:
1. Load backup manifest.
2. Load associated apply event.
3. Validate hashes and safety.
4. Read current target.
5. Verify current hash equals `expected_current_hash`.
6. Create pre-restore backup of current target.
7. Write backup content to a temp file in the target directory.
8. Use `os.replace(...)` to atomically replace the target.
9. Verify restored hash equals `backup_sha256`.
10. Append recovery event.
11. Do not mutate original apply event.
12. Do not mark the old approval differently.

## 6. Recovery Event Schema

Path:

```text
.ayex/patch_recovery_events.jsonl
```

Event fields:
- `recovery_event_version`
- `recovery_id`
- `ts`
- `status`: `planned | restored | failed | manual_review_required`
- `patch_id`
- `apply_id`
- `original_approval_id`
- `target_path`
- `backup_manifest_path`
- `backup_path`
- `backup_sha256`
- `expected_current_hash`
- `before_restore_sha256`
- `restored_sha256`
- `pre_restore_backup_path`
- `pre_restore_backup_sha256`
- `restored_from_apply_event_status`
- `operator_reason`
- `dry_run`
- `project_root_confined`
- `symlink_safe`
- `secret_path`
- `single_file`
- `error_code`
- `error_message`
- `proposal_mutated=false`
- `original_apply_event_mutated=false`

Recovery events must not include file content, diffs, or payloads.

## 7. Restore Planner CLI Design

Future script:

```text
scripts/plan_patch_restore.py
```

Behavior:
- Read-only.
- Outputs a restore plan.
- Verifies manifest, event, and current target hash.
- Does not write.
- Does not restore.

Flags:
- `--patch-id`
- `--apply-id`
- `--manifest-path`
- `--expected-current-hash`
- `--reason`
- `--json`

Exit codes:
- `0` if plan is safe.
- `1` if unsafe.
- `2` if checker error.

## 8. Future Restore CLI Design

Future script:

```text
scripts/restore_patch_backup.py
```

Behavior:
- Dry-run by default.
- Requires `--apply` to write.
- Requires exact `--apply-id`.
- Requires exact `--expected-current-hash`.
- Creates pre-restore backup.
- Performs atomic write.
- Verifies restored hash.
- Appends recovery event.
- Never deletes backup.
- Never mutates proposal or apply event.
- Refuses if integrity checker has critical unresolved issues unless `--allow-known-issue` with exact issue code is provided.

## 9. Failure Modes

Fail-closed cases:
- Missing manifest.
- Missing backup file.
- Backup hash mismatch.
- Target missing.
- Target current hash mismatch.
- Apply event missing.
- Apply event is not `applied`.
- Integrity checker reports critical issues.
- Pre-restore backup failure.
- Atomic replace failure.
- Restored hash mismatch.
- Recovery event append failure.

## 10. Manual Review States

Manual review states:
- `restore_preflight_failed`
- `restore_write_completed_event_failed`
- `restore_hash_mismatch`
- `restore_backup_failed`
- `restore_target_drift`
- `restore_integrity_blocked`

Manual review states must include enough metadata to locate the manifest, event, target path, expected hash, observed hash, and backup path without exposing file content.

## 11. Tests Needed Later

Planner tests:
- Planner clean case.
- Planner missing manifest.
- Planner missing backup file.
- Planner target hash mismatch.
- Planner apply event missing.
- Planner blocks multi-file.
- Planner JSON excludes content, diff, and payload.

Future restore tests:
- Restore dry-run performs no writes.
- Restore requires `--apply`.
- Restore creates pre-restore backup.
- Restore verifies hash.
- Restore appends recovery event.
- Restore failure modes are reported without mutating original proposal or apply event.

## 12. Non-Goals

- No automatic rollback.
- No multi-file restore.
- No remote restore.
- No restoring secrets or binary files.
- No mutation of original proposal or apply events.
- No UI.
- No `/chat` integration.

## 13. Recommended Next Implementation Split

- Phase 3C3A: restore protocol design checkpoint.
- Phase 3C3B: read-only restore planner.
- Phase 3C3C: recovery event viewer and integrity checker extension.
- Phase 3C3D: actual restore CLI with `--apply`, only after planner is proven.

Recommended next step:
- Implement Phase 3C3B read-only restore planner first.
