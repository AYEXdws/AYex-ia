# Repo Hygiene v0 Phase 0D Manual Commit Execution Plan

Status: design-only manual staging and commit plan. No staging or commits have been performed.

## 1. Purpose

Repo Hygiene v0 Phase 0D defines a safe manual path for converting the large current working tree into reviewable commits.

Goals:

- Convert the large working tree into safe, reviewable commits.
- Preserve the patch/apply/backup/restore/integrity closed core.
- Avoid mixing unrelated changes in the same commit.
- Keep risky, deleted, local, and unknown files out of blind commits.
- Prepare the repository for Operator 0E without hiding review risk.

Current commit plan summary:

- `changed_count=154`
- `commit_candidate_count=123`
- `review_required_count=123`
- `group_count=13`
- `high_risk_group_count=1`
- `repo_level_warning_count=1`

Known repo-wide check issue:

- `backend/tests/test_intel_route.py:184 new blank line at EOF`

## 2. Non-Goals

This phase does not do any of the following:

- stage files
- commit files
- push
- delete files
- move or rename files
- restore files
- apply patches
- edit runtime code
- edit tests
- mutate `.ayex`
- commit `.ayex` runtime data unless explicitly reviewed in a later phase

## 3. Pre-Flight Checks Before Any Future Commit

Before any future manual staging or commit, run read-only status and planning checks:

```bash
git status --short
.venv/bin/python scripts/operator_status.py --include-integrity
.venv/bin/python scripts/repo_hygiene_inventory.py --json
.venv/bin/python scripts/repo_hygiene_commit_plan.py --json
git diff --check
```

The known `git diff --check` issue in `backend/tests/test_intel_route.py` must be resolved or explicitly deferred before the final clean commit sequence.

If it is resolved separately, keep that as a tiny cleanup commit rather than folding it into unrelated runtime or docs work.

## 4. Recommended Commit Order

Use one group at a time. After staging each group, inspect staged file names before committing.

### Commit 1: Patch Core Runtime

Purpose:

- Commit the high-risk patch core runtime changes separately for focused review.

Include groups:

- `patch_core_runtime`

Do not include:

- tests
- docs checkpoints
- restore-only tools
- `.ayex`
- `unknown_review`
- `cleanup_review`

Future git add template:

```bash
git add -- <patch_core_runtime_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_patch_apply.py backend/tests/test_patch_approval_binding.py -q
```

Suggested commit message:

```text
Implement patch core runtime
```

Risk level:

- high

Stop condition:

- staged set includes unexpected files, `.ayex`, unknown paths, or deletion changes.
- focused tests fail.
- staged diff check fails for an unexplained reason.

### Commit 2: Patch Core Tests

Purpose:

- Commit patch core tests separately so runtime and test coverage can be reviewed independently.

Include groups:

- `patch_core_tests`

Do not include:

- runtime files
- docs checkpoints
- `.ayex`
- unknown or cleanup files

Future git add template:

```bash
git add -- <patch_core_tests_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_patch_apply.py backend/tests/test_patch_proposal.py -q
```

Suggested commit message:

```text
Add patch core tests
```

Risk level:

- medium

Stop condition:

- staged set includes runtime files or unrelated tests.
- focused tests fail.

### Commit 3: Patch Tools Scripts

Purpose:

- Commit read-only and patch-support CLI scripts separately from backend runtime.

Include groups:

- `patch_tools_scripts`

Do not include:

- backend runtime
- backend tests
- docs checkpoints
- `.ayex`

Future git add template:

```bash
git add -- <patch_tools_scripts_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_patch_apply_viewers.py backend/tests/test_patch_proposal_viewer.py -q
```

Suggested commit message:

```text
Add patch tooling scripts
```

Risk level:

- medium

Stop condition:

- any script prints content, diffs, payloads, secrets, or absolute project-root paths unexpectedly.

### Commit 4: Restore Tooling and Runtime Support

Purpose:

- Commit restore/recovery support code and CLI tooling as a coherent restore layer.

Include groups:

- `restore_runtime`
- `restore_tools_scripts`

Do not include:

- restore tests
- patch core runtime
- docs checkpoints
- `.ayex`
- recovery event data

Future git add template:

```bash
git add -- <restore_runtime_paths> <restore_tools_scripts_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_recovery_events.py -q
```

Suggested commit message:

```text
Add restore tooling and recovery support
```

Risk level:

- high if runtime helpers are present
- medium if scripts only

Stop condition:

- staged set includes `.ayex` recovery events, backup manifests, or target files.
- restore behavior appears wired into `/action`.

### Commit 5: Restore Tests

Purpose:

- Commit restore planner, recovery, and restore CLI tests separately.

Include groups:

- `restore_tests`

Do not include:

- runtime code
- scripts
- docs checkpoints
- `.ayex`

Future git add template:

```bash
git add -- <restore_tests_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_restore_planner.py -q
```

Suggested commit message:

```text
Add restore and recovery tests
```

Risk level:

- medium

Stop condition:

- tests write outside temp fixtures.
- tests depend on live `.ayex` state.

### Commit 6: Operator Tooling

Purpose:

- Commit read-only Operator Mode CLI tooling.

Include groups:

- `operator_runtime`

Do not include:

- operator tests
- repo hygiene tools
- docs checkpoints
- `.ayex`

Future git add template:

```bash
git add -- <operator_runtime_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_operator_status.py -q
.venv/bin/python scripts/operator_status.py --include-integrity
```

Suggested commit message:

```text
Add read-only operator status tooling
```

Risk level:

- medium

Stop condition:

- operator output includes secrets, file content, diffs, payloads, or absolute project-root paths.

### Commit 7: Operator Tests

Purpose:

- Commit tests for operator and related read-only status behavior.

Include groups:

- `operator_tests`

Do not include:

- runtime tooling
- docs checkpoints
- `.ayex`

Future git add template:

```bash
git add -- <operator_tests_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_operator_status.py backend/tests/test_repo_hygiene_inventory.py -q
```

Suggested commit message:

```text
Add operator mode tests
```

Risk level:

- medium

Stop condition:

- tests rely on the live dirty working tree rather than fixtures or mocks.

### Commit 8: Repo Hygiene Tooling

Purpose:

- Commit the read-only repo hygiene inventory and commit-plan tooling.

Include groups:

- `repo_hygiene_tools`

Do not include:

- docs checkpoints
- unrelated scripts
- `.ayex`

Future git add template:

```bash
git add -- <repo_hygiene_tools_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python -m pytest backend/tests/test_repo_hygiene_inventory.py backend/tests/test_repo_hygiene_commit_plan.py -q
```

Suggested commit message:

```text
Add repo hygiene tooling
```

Risk level:

- medium

Stop condition:

- tools read file contents, print diffs, stage files, or mutate `.ayex`.

### Commit 9: Repo Hygiene Docs

Purpose:

- Commit repo hygiene design and checkpoint docs separately from tooling.

Include groups:

- `repo_hygiene_docs`

Do not include:

- runtime code
- tests
- general checkpoint batch

Future git add template:

```bash
git add -- <repo_hygiene_docs_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python scripts/operator_status.py --include-integrity
```

Suggested commit message:

```text
Document repo hygiene plan
```

Risk level:

- low

Stop condition:

- docs include secrets, file content dumps, diffs, payloads, or absolute project-root paths.

### Commit 10: Checkpoint Docs Batch

Purpose:

- Commit implementation checkpoint docs as a docs-only batch after runtime/test groups are reviewed.

Include groups:

- `docs_checkpoints`

Do not include:

- runtime code
- tests
- `.ayex`
- repo hygiene docs if already committed separately

Future git add template:

```bash
git add -- <docs_checkpoints_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
.venv/bin/python scripts/operator_status.py --include-integrity
```

Suggested commit message:

```text
Add implementation checkpoint docs
```

Risk level:

- low

Stop condition:

- checkpoint docs include file content dumps, secrets, payloads, or misleading claims.

### Commit 11: Frontend Changes After Review

Purpose:

- Commit frontend changes only after they are understood and verified.

Include groups:

- `frontend`

Do not include:

- backend runtime
- backend tests
- docs checkpoints
- `.ayex`

Future git add template:

```bash
git add -- <frontend_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
<frontend_check_command>
```

Suggested commit message:

```text
Update frontend surface
```

Risk level:

- medium

Stop condition:

- frontend purpose is unclear.
- no relevant frontend verification command has been identified.
- staged frontend changes include unrelated generated artifacts.

### Commit 12: Cleanup and Deletion Review

Purpose:

- Handle deleted or cleanup files only after explicit review confirms intent.

Include groups:

- `cleanup_review`

Do not include:

- anything else

Future git add template:

```bash
git add -- <confirmed_cleanup_paths>
```

Verification:

```bash
git diff --cached --name-status
git diff --cached --check
```

Suggested commit message:

```text
Remove obsolete files after review
```

Risk level:

- medium

Stop condition:

- any deletion is not explicitly approved.
- deleted file belongs to a subsystem whose replacement is not committed.

### Commit 13: Unknown Review Analysis

Purpose:

- Do not commit `unknown_review` as a single batch. Split it into classified groups first.

Include groups:

- none by default

Do not include:

- `unknown_review` until manually classified
- secret-looking paths
- local temp files

Future command template:

```bash
git status --short
git diff --name-status
```

Verification:

```bash
git diff --check
```

Suggested commit message:

```text
Classify remaining working tree changes
```

Risk level:

- special

Stop condition:

- any file remains unclear.
- any secret-looking path is present.
- any local/generated file appears in the candidate set.

## 5. Explicit Exclusion List

Do not stage or commit these without explicit later approval:

- `.ayex` runtime data
- local temp files
- `unknown_review` files until manually classified
- `cleanup_review` files until deletion intent is confirmed
- secret-looking paths
- files with unresolved or unexplained diff-check problems

## 6. Review Required Policy

- Any item with `untracked_review_required` must be checked before staging.
- Any deleted file must be confirmed before staging.
- Any `unknown_review` file requires manual classification.
- Any secret-looking path is blocked.
- Any `.ayex` runtime data is blocked unless deliberately approved for tracking.
- Review warnings must be acknowledged per group before any commit.

## 7. Suggested Manual Command Style

The following are future commands only. They must not be run as part of this design phase.

Use explicit path staging:

```bash
git add -- <path1> <path2>
```

Inspect staged file names:

```bash
git diff --cached --name-status
```

Check staged whitespace:

```bash
git diff --cached --check
```

Run focused verification:

```bash
.venv/bin/python -m pytest <focused-tests> -q
```

Commit only after the staged set and tests are correct:

```bash
git commit -m "<message>"
```

## 8. Verification Matrix

Patch runtime and patch tests:

```bash
.venv/bin/python -m pytest backend/tests/test_patch_apply.py backend/tests/test_patch_approval_binding.py -q
.venv/bin/python -m pytest backend/tests/test_patch_proposal.py -q
```

Patch tools:

```bash
.venv/bin/python -m pytest backend/tests/test_patch_apply_viewers.py backend/tests/test_patch_proposal_viewer.py -q
```

Restore tools and tests:

```bash
.venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_restore_planner.py -q
.venv/bin/python -m pytest backend/tests/test_patch_recovery_events.py backend/tests/test_patch_recovery_viewer.py -q
```

Operator tests:

```bash
.venv/bin/python -m pytest backend/tests/test_operator_status.py -q
```

Repo hygiene tests:

```bash
.venv/bin/python -m pytest backend/tests/test_repo_hygiene_inventory.py backend/tests/test_repo_hygiene_commit_plan.py -q
```

Frontend placeholder:

```bash
<frontend_check_command>
```

Operator status smoke:

```bash
.venv/bin/python scripts/operator_status.py --include-integrity
```

Integrity checker smoke:

```bash
.venv/bin/python scripts/check_patch_apply_integrity.py --include-current-target-checks
```

## 9. Stop Conditions

Stop immediately if any of these occur:

- `git diff --cached --name-status` includes an unexpected file.
- `.ayex` appears staged.
- a secret-looking path appears staged.
- any focused test fails.
- `git diff --cached --check` fails and the failure is not understood.
- `unknown_review` is accidentally staged.
- a deletion is staged without explicit intent.
- staged output includes file contents, diffs, payloads, secrets, or absolute project-root paths in generated artifacts.

## 10. Next Phase

Recommended next options:

- Repo Hygiene 0E: manual supervised staging, one group at a time.
- Or first resolve the known whitespace issue in `backend/tests/test_intel_route.py` as a tiny cleanup.

Before any actual commit sequence, run the pre-flight checks again and compare the inventory and commit plan to this document.

## Acceptance Criteria

This plan is acceptable when:

- it remains docs-only
- it gives a safe commit sequence
- it keeps review-only groups out of blind commits
- it names tests and stop conditions
- it does not execute any git commands
- it does not mutate runtime code, tests, `.ayex`, patch/apply/restore state, `/action`, or `/chat`
