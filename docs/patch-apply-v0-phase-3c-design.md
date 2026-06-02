# Patch Apply v0 Phase 3C Design

Purpose:
- Add recovery and visibility around Patch Apply v0 Phase 3B.
- Keep the first Phase 3C work read-only.
- Make manual-review states visible before adding any restore path.
- Preserve proposal immutability and single-file-only patch recovery.

Current state:
- `/action` `patch.apply` can perform a real controlled single-file apply.
- Patch apply requires structured `approval_id`.
- Patch apply validates operation-bound approval.
- Patch apply writes only decoded `after_content_b64` from proposal `apply_payload`.
- Patch apply creates and verifies backup before write.
- Patch apply uses same-directory temp file plus `os.replace(...)`.
- Patch apply verifies final after hash.
- Patch apply marks approval used after verified write.
- Patch apply appends `.ayex/patch_apply_events.jsonl` after mark-used.
- Proposal JSON remains immutable.

Live Phase 3B evidence:
- Positive apply succeeded.
- Target changed from `hello old` to `hello new`.
- `backup_created=true`
- `backup_verified=true`
- `atomic_write_completed=true`
- `after_hash_verified=true`
- `approval_marked_used=true`
- `apply_event_appended=true`
- Reused approval was rejected as `approval_not_pending:used`.
- Already-applied target returned `already_applied` without writing, backup, mark-used, or apply event.

## Phase 3C Scope

Phase 3C should add:
- read-only backup viewer
- read-only apply event viewer
- manual-review / integrity checker
- restore-from-backup design
- recovery event schema

Phase 3C should not immediately add:
- automatic restore
- multi-file recovery
- proposal JSON mutation
- broad write executor
- `/chat` behavior changes
- automatic repair of suspicious states

## Read-Only Backup Viewer

Candidate script:
- `scripts/view_patch_backups.py`

Data source:
- `.ayex/patch_backups/<patch_id>/<apply_id>/backup_manifest.json`

Default behavior:
- Read backup manifests only.
- Show compact table output by default.
- Support structured `--json`.
- Handle missing backup root gracefully.
- Skip corrupt manifests and count warnings.
- Never print backup file content by default.

Filters:
- `--patch-id patch_...`
- `--approval-id appr_...`
- `--apply-id apply_...`
- `--target tmp_patch_test/sample.txt`
- `--status` only if future manifest status exists
- `--limit 20`
- `--json`
- `--show-content`

Default table fields:
- `created_at`
- `patch_id`
- `apply_id`
- `approval_id`
- `target.path`
- `target.base_sha256`
- `target.current_sha256`
- `target.after_sha256_expected`
- `backup.path`
- `backup.sha256`
- safety summary

JSON fields:
- `ok`
- `backup_root_exists`
- `corrupt_manifest_count`
- `summary.backup_count`
- `summary.unsafe_count`
- `backups[]`

`--show-content` rules:
- Must be explicit.
- Must be capped.
- Must reject secret-looking paths.
- Must reject binary content.
- Must only show backup file content if manifest is valid and backup hash matches manifest.
- Must not show content by default.

## Read-Only Apply Event Viewer

Candidate script:
- `scripts/view_patch_apply_events.py`

Data source:
- `.ayex/patch_apply_events.jsonl`

Default behavior:
- Read apply events only.
- Show compact table output by default.
- Support structured `--json`.
- Handle missing event file gracefully.
- Skip corrupt JSONL lines and count warnings.
- Correlate event with backup manifest when present.

Filters:
- `--patch-id patch_...`
- `--approval-id appr_...`
- `--apply-id apply_...`
- `--target tmp_patch_test/sample.txt`
- `--status applied|already_applied|failed|manual_review_required`
- `--limit 20`
- `--json`

Default table fields:
- `ts`
- `status`
- `patch_id`
- `apply_id`
- `approval_id`
- `target.path`
- `before_sha256`
- `after_sha256_expected`
- `after_sha256_actual`
- `backup_manifest_exists`
- `approval.marked_used`
- `dry_run`

JSON fields:
- `ok`
- `event_file_exists`
- `corrupt_event_count`
- `summary.event_count`
- `summary.applied_count`
- `summary.failed_count`
- `summary.manual_review_required_count`
- `summary.missing_backup_manifest_count`
- `events[]`

Correlation behavior:
- If `backup.manifest_path` is present, check whether that manifest exists.
- If present and parseable, include compact `backup_manifest_summary`.
- If missing/corrupt, mark event with `backup_manifest_status=missing|corrupt`.
- Do not mutate event or manifest files.

## Manual-Review Detector

Candidate script:
- `scripts/check_patch_apply_integrity.py`

Inputs:
- `.ayex/patch_apply_events.jsonl`
- `.ayex/patch_backups/**/backup_manifest.json`
- `.ayex/action_approvals.jsonl`
- target files under project root, read-only

Checks:
- Apply event with `status=manual_review_required`.
- Apply event with `status=failed`.
- Backup exists but no matching apply event.
- Apply event references missing backup manifest.
- Apply event references corrupt backup manifest.
- Backup manifest references missing backup file.
- Backup file hash differs from manifest `backup.sha256`.
- Target current hash does not match event `target.after_sha256_actual`.
- Target current hash does not match event `target.after_sha256_expected` for successful `applied` event.
- Approval still pending for an `applied` event.
- Approval is missing for an `applied` event.
- Approval still pending for `already_applied` cases, reported as informational by default because this is intentional in v0.

Severity model:
- `critical`: target hash drift after applied event, missing backup for applied event, corrupt backup manifest for applied event
- `warning`: apply event append missing for known backup, approval state mismatch, backup hash mismatch
- `info`: pending approval for `already_applied`

Output:
- compact table by default
- `--json` structured findings
- exit code:
  - `0` no warning/critical findings
  - `1` warnings only
  - `2` critical findings

No automatic repair:
- The checker must not restore files.
- The checker must not mark approvals used.
- The checker must not append recovery events.
- The checker must not mutate proposal JSON.

## Restore-From-Backup Design

Candidate future script:
- `scripts/restore_patch_backup.py`

This is design-only for Phase 3C unless explicitly requested later.

Restore requirements:
- Single-file only in v0.
- Require explicit `--apply`.
- Default to dry-run.
- Require `--apply-id` or exact `--backup-manifest`.
- Require a new explicit approval or, for local-only emergency CLI, an explicit dangerous flag such as `--confirm-restore`.
- Create a backup of the current target before restoring the old backup.
- Verify current target hash before restore.
- Verify backup file hash before restore.
- Restore only from validated `backup_manifest.json`.
- Write through same-directory temp file and `os.replace(...)`.
- Verify restored target hash after restore.
- Append recovery event.
- Never mutate original apply event.
- Never mutate proposal JSON.

Restore refusal cases:
- missing manifest
- corrupt manifest
- backup hash mismatch
- target outside project root
- secret path
- binary target display request without explicit safe mode
- symlink target
- current target hash mismatch unless explicit manual-review override is provided
- multi-file manifest or event

## Recovery Event Schema

Path:
- `.ayex/patch_recovery_events.jsonl`

Event shape:

```json
{
  "patch_recovery_event_version": "v0",
  "recovery_id": "recovery_...",
  "ts": "...",
  "status": "restored|failed|manual_review_required",
  "apply_id": "apply_...",
  "patch_id": "patch_...",
  "approval_id": "appr_...",
  "backup_manifest_path": ".ayex/patch_backups/.../backup_manifest.json",
  "target": {
    "path": "tmp_patch_test/sample.txt",
    "before_restore_hash": "...",
    "restored_hash": "...",
    "expected_backup_hash": "..."
  },
  "backup": {
    "backup_path": ".ayex/patch_backups/.../target.backup",
    "backup_sha256": "..."
  },
  "pre_restore_backup": {
    "manifest_path": ".ayex/patch_recovery_backups/.../backup_manifest.json",
    "backup_path": ".ayex/patch_recovery_backups/.../target.backup",
    "backup_sha256": "..."
  },
  "proposal_mutated": false,
  "original_apply_event_mutated": false
}
```

Rules:
- No file content.
- No diff.
- No `after_content_b64`.
- Append-only JSONL.
- One target only.

## Safety Rules

Global Phase 3C rules:
- Read-only tools first.
- No automatic restore.
- No proposal JSON mutation.
- No original apply event mutation.
- No raw file content in summaries.
- No secret/binary content display.
- Project-root confinement.
- Fail closed on missing/invalid manifests.
- No multi-file recovery in v0.
- Backup viewers and event viewers must tolerate missing files.
- Corrupt JSON/manifest lines are skipped and counted, not silently ignored.

## Implementation Phases

Phase 3C1: read-only viewers
- Add `scripts/view_patch_apply_events.py`.
- Add `scripts/view_patch_backups.py`.
- Add tests for listing, filtering, JSON output, corrupt file handling, and summary redaction.
- No restore behavior.
- No mutation.

Phase 3C2: integrity checker / manual-review detector
- Add `scripts/check_patch_apply_integrity.py`.
- Detect manual-review events.
- Detect missing backup manifest.
- Detect backup hash mismatch.
- Detect target hash drift.
- Detect approval state mismatch.
- Emit severity-coded findings.
- No mutation.

Phase 3C3: restore-from-backup design or implementation
- Start with design-only checkpoint if needed.
- If implemented later, default dry-run.
- Require explicit apply flag and approval/confirmation.
- Backup current target before restoring.
- Append recovery event.

## Tests Needed

Viewer tests:
- missing backup root returns empty summary
- valid backup manifest summarized
- corrupt backup manifest skipped and counted
- filter by `patch_id`
- filter by `approval_id`
- filter by `apply_id`
- filter by target path
- summaries exclude file content, payload, and diff
- `--show-content` rejects secret path
- `--show-content` rejects binary backup

Apply event viewer tests:
- missing event file returns empty summary
- valid apply event summarized
- corrupt JSONL skipped and counted
- filter by `patch_id`
- filter by `approval_id`
- filter by `apply_id`
- filter by target path
- filter by status
- event links to existing backup manifest
- missing backup manifest is reported
- summaries exclude file content, payload, and diff

Integrity checker tests:
- detects `manual_review_required` event
- detects missing backup manifest
- detects corrupt backup manifest
- detects missing backup file
- detects backup hash mismatch
- detects target hash drift
- detects applied event with approval not used
- reports pending approval for `already_applied` as info

Restore tests, if implemented later:
- dry-run does not write
- restore requires explicit apply flag
- restore requires approval/confirmation
- restore backs up current target before writing
- restore verifies backup hash before writing
- restore verifies restored hash after writing
- restore appends recovery event
- restore does not mutate original apply event
- restore rejects symlink/secret/outside-root paths

## Risk Matrix

| Risk | Severity | Mitigation |
| --- | --- | --- |
| Backup exists but apply event missing | Medium | Integrity checker reports warning and correlates by `patch_id`/`apply_id`. |
| Apply event references missing backup manifest | High | Viewer and checker report critical finding for applied events. |
| Target drift after successful apply | High | Checker compares current hash to recorded after hash. |
| Mark-used failure after write | High | Existing apply path returns manual-review; checker highlights event/state mismatch. |
| Event append failure after mark-used | Medium | Existing apply path returns warning; checker can detect backup without event if possible. |
| Restore from wrong backup | High | Future restore must require manifest validation and hash verification. |
| Secret file content exposure | High | Viewers never show content by default and reject secret paths for `--show-content`. |
| Multi-file recovery complexity | Medium | v0 remains single-file only. |

## Non-Goals

- No automatic restore.
- No multi-file patch apply or recovery.
- No broad write executor.
- No shell restore.
- No proposal JSON mutation.
- No original apply event mutation.
- No `/chat` changes.
- No raw backup content display by default.
