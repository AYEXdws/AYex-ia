# Patch Apply v0 Phase 3A Checkpoint

Current state:
- Patch Apply v0 Phase 3A is implemented as scaffolding only.
- Backup manifest helper was added.
- Patch apply event helper was added.
- No real patch apply is implemented.
- No target files are written.
- No backups are created by `/action`.
- No approval is marked used.
- No proposal JSON is mutated.
- No apply event wiring was added to `/action`.
- `/action` remains Phase 2 dry-run/preflight only.
- `/chat` runtime behavior was unchanged.

Files changed:
- `backend/src/actions/patch_backup.py`
- `backend/src/actions/patch_apply_events.py`
- `backend/tests/test_patch_backup.py`
- `backend/tests/test_patch_apply_events.py`

Backup helper API:
- `generate_apply_id(...)`
- `backup_directory_path(...)`
- `backup_file_path(...)`
- `backup_manifest_path(...)`
- `build_backup_manifest(...)`
- `summarize_backup_manifest(...)`
- `validate_backup_manifest(...)`
- `write_backup_artifacts_for_test(...)`
- `hash_file(...)`

Apply event helper API:
- `patch_apply_event_path(...)`
- `build_patch_apply_event(...)`
- `summarize_patch_apply_event(...)`
- `append_patch_apply_event(...)`
- `read_recent_patch_apply_events(...)`

Backup manifest behavior:
- Includes `apply_id`.
- Includes `patch_id`.
- Includes `approval_id`.
- Includes target relative path.
- Includes `absolute_path_sha256`.
- Includes base/current/after hashes.
- Includes target size and mode.
- Includes backup path/hash/size.
- Includes safety flags.
- Does not expose absolute target path.
- Does not include file content.
- Does not include `after_content_b64`.
- Validates required fields and hash consistency.

Apply event behavior:
- Supports statuses:
  - `applied`
  - `already_applied`
  - `failed`
  - `manual_review_required`
- Includes patch id/hash.
- Includes `apply_payload_sha256`.
- Includes approval id.
- Includes target base/before/after hashes.
- Includes backup manifest/path/hash summary.
- Includes `approval.marked_used`.
- Enforces `proposal_mutated=false` for v0.
- Summaries exclude file content, diffs, and payload content.
- Append/list helpers are available but are not wired into `/action` yet.

Verification:
- `py_compile` passed.
- Focused pytest passed: `34 passed, 94 warnings`.
- `git diff --check` passed.

Current write safety chain:
- Patch Proposal Create v0: done.
- Patch Proposal Viewer/List v0: done.
- Patch Proposal Apply Payload v0: done.
- Patch Approval Binding Core: done.
- `/action` Patch Approval Creation v0: done.
- Patch Apply v0 Phase 1 approval purpose/operation validation: done.
- Patch Apply v0 Phase 2 dry preflight: done.
- Patch Apply v0 Phase 3A backup/event scaffolding: done.

Remaining closed gates:
- Real patch apply is not implemented.
- `/action` does not write target files.
- `/action` does not create backups.
- Approval is not marked used by apply.
- `patch_apply_events.jsonl` is not appended by `/action`.
- Recovery CLI/viewer is not implemented.

Remaining Phase 3B risk:
- File write, approval mark-used, and apply-event append are not transactional together.
- Partial failures after write need explicit status/reporting.
- Mark-used failure after verified write needs manual review path.
- Apply event append failure after mark-used should not imply write failure.

Next phase candidate:
- Patch Apply v0 Phase 3B: real single-file controlled apply.
