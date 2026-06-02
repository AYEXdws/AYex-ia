# Patch Proposal Viewer/List v0 Checkpoint

Current state:
- Patch Proposal Viewer/List v0 is implemented as a read-only local CLI.

Files changed:
- `scripts/view_patch_proposals.py`
- `backend/tests/test_patch_proposal_viewer.py`

Behavior:
- Reads `.ayex/patch_proposals/*.json`.
- Shows compact table output by default.
- Supports structured `--json` output.
- Handles missing proposal directories gracefully.
- Skips corrupt proposal JSON and counts `corrupt_proposal_count`.
- Marks unsafe proposals from safety flags.
- Does not do stale base-hash detection.
- Explicitly labels proposals as proposal-only, not apply-ready.

CLI flags:
- `--limit`
- `--patch-id`
- `--target`
- `--status`
- `--since`
- `--json`
- `--show-diff`
- `--proposal-dir`

Safety:
- Read-only.
- Does not mutate `.ayex`.
- Does not modify proposal JSON.
- Does not apply patches.
- Does not create approvals.
- Does not execute commands.
- Caps diff previews in table and JSON output.
- Does not print huge diffs by default.

Tests added:
- Missing directory behavior.
- Valid and corrupt proposal handling.
- Filters.
- JSON summary counts.
- Diff preview caps.
- Unsafe proposal detection.
- No proposal file mutation.

Verification:
- `py_compile` passed.
- Focused tests passed: `57 passed, 94 warnings`.
- Smoke test against a missing temp proposal directory returned an empty summary cleanly.

Live verification:
- Viewed existing proposal `patch_afffda65a7454b959663f3f86f497c82`.
- Table output showed `proposal_count=1`, `proposed_count=1`, `unsafe=0`, `corrupt=0`.
- JSON output showed `proposal_only=true`, `proposal_dir_exists=true`, `status=proposed`, target `tmp_patch_test/sample.txt`, and `operation=find_replace`.
- JSON output included `base_sha256`, `after_sha256_expected`, `patch_sha256`, `diff_preview`, and `verification_plan`.
- `--patch-id` filter returned only the selected proposal.
- Safety flags showed `project_root_confined=true`, `secret_path=false`, `binary_file=false`, `symlink_safe=true`, `file_count=1`.

Scope:
- `/chat` execution behavior was unchanged.
- `/action` execution behavior was unchanged.

Remaining risks:
- Viewer safety status depends on proposal JSON safety flags.
- v0 intentionally does not re-read target files.
- Stale base hash detection is left for the apply phase.
- Diff preview formatting is compact and can be improved later.

Next phase candidates:
- Patch Approval Binding design
- Patch Apply v0 design
- backup/rollback design
- diff preview formatting polish
