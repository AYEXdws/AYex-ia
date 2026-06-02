# Safer Write / Patch Proposal System v0 Phase A Checkpoint

Current state:
- Patch Proposal v0 Phase A is implemented as proposal-only.

Files changed:
- `backend/src/actions/patch_proposal.py`
- `scripts/create_patch_proposal.py`
- `backend/tests/test_patch_proposal.py`

Behavior:
- Builds reviewable patch proposals without mutating target files.
- Supports full-file replacement via `--replacement-text` or `--replacement-file`.
- Supports simple exact single `--find` / `--replace`.
- Computes `base_sha256`.
- Computes `after_sha256_expected`.
- Computes `patch_sha256`.
- Records target sizes.
- Generates compact unified diff.
- Writes proposal JSON only with `--apply` or `--write-proposal`.
- Default is dry-run and prints compact JSON.

Storage:
- Proposals are stored under `.ayex/patch_proposals/<patch_id>.json`.

Safety:
- Project-root confined.
- Rejects absolute paths.
- Rejects path traversal.
- Rejects outside-root targets.
- Rejects secret paths.
- Rejects binary files.
- Rejects symlink targets.
- Rejects oversized targets.
- Rejects oversized patches.
- Exactly one target file in v0.
- Does not execute commands.
- Does not call model.
- Does not apply patches.
- Does not modify `.ayex/state.db`.
- Does not modify action audit logs.
- Does not modify approval logs.

Verification:
- `py_compile` passed.
- Focused tests passed: `47 passed, 94 warnings`.
- Smoke-ran CLI against a temp project.
- Dry-run produced proposal summary, wrote no proposal file, and left target unchanged.
- Write-proposal created `.ayex/patch_proposals/patch_afffda65a7454b959663f3f86f497c82.json` and still left target unchanged.
- Target file remained `hello old`.
- Proposal JSON was inspected and contained:
  - `patch_proposal_version=v0`
  - `status=proposed`
  - `created_by=create_patch_proposal_cli`
  - target `tmp_patch_test/sample.txt`
  - `operation=find_replace`
  - `base_sha256`
  - `after_sha256_expected`
  - `patch_sha256`
  - `diff`
  - safety flags showing `project_root_confined=true`, `secret_path=false`, `binary_file=false`, `symlink_safe=true`, `file_count=1`
  - verification plan checks for `base_hash_matches_before_apply`, `patch_hash_matches_before_apply`, `after_hash_matches_after_apply`

Scope:
- `/chat` execution behavior was unchanged.
- `/action` execution behavior was unchanged.

Remaining risks:
- No apply path exists yet.
- Diff is for review/hash binding only.
- Arbitrary patch parsing is not supported.
- Large legitimate patches are intentionally rejected by v0 caps.

Next phase candidates:
- Patch Proposal Viewer/List v0
- Patch Apply v0 design
- approval binding to patch hash
- backup/rollback design
