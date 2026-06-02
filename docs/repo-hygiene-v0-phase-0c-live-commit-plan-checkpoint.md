# Repo Hygiene v0 Phase 0C Live Commit Plan Checkpoint

Status: implemented and live-smoked as a read-only commit grouping planner.

## Summary

Repo Hygiene v0 Phase 0C adds a read-only commit grouping planner for turning the large working tree inventory into proposed commit buckets before any manual staging or commits.

Implemented files:

- `scripts/repo_hygiene_commit_plan.py`
- `backend/tests/test_repo_hygiene_commit_plan.py`

Confirmed unchanged:

- `/action` unchanged
- `/chat` unchanged
- runtime behavior unchanged
- `.ayex` data unchanged
- patch/apply/restore state unchanged
- no staging, commits, deletes, moves, or renames
- no file contents, diffs, payloads, secrets, or absolute project-root paths printed

## Behavior

The commit planner:

- imports and uses Repo Hygiene 0B inventory data
- groups changed files into proposed commit buckets
- supports `--json`, `--group`, `--include-review-only` / `--no-include-review-only`, and `--limit-per-group`
- includes a repo-level warning for the known unrelated `backend/tests/test_intel_route.py` whitespace issue
- does not print diffs, file contents, payloads, secrets, or absolute project-root paths

## Verification

Passed:

- `py_compile scripts/repo_hygiene_commit_plan.py`
- focused pytest: `16 passed`
- inventory regression tests: `17 passed`
- scoped `git diff --check` for the new commit-plan files

Known unrelated issue:

- repo-wide `git diff --check` still reports:
  - `backend/tests/test_intel_route.py:184 new blank line at EOF`

That issue remains separate from Phase 0C and should be resolved or explicitly deferred during a later cleanup/commit hygiene phase.

## Live Compact Smoke

Command:

```bash
.venv/bin/python scripts/repo_hygiene_commit_plan.py --limit-per-group 8
```

Result summary:

- Repo Hygiene Commit Plan
- Changed files: `154`
- Commit candidates: `123`
- Review required: `123`
- Repo warnings: `1`
- repo-level warning: `repo_wide_diff_check_has_known_issue: backend/tests/test_intel_route.py`

Groups included:

- `patch_core_runtime`: risk `high`, files `3`, review `2`
- `patch_core_tests`: risk `medium`, files `8`, review `14`
- `patch_tools_scripts`: risk `medium`, files `5`, review `5`
- `restore_tests`: risk `medium`, files `5`, review `5`
- `restore_tools_scripts`: risk `medium`, files `3`, review `3`
- `operator_runtime`: risk `medium`, files `1`, review `1`
- `operator_tests`: risk `medium`, files `3`, review `3`
- `repo_hygiene_tools`: risk `medium`, files `2`, review `2`
- `repo_hygiene_docs`: risk `low`, files `2`, review `2`
- `docs_checkpoints`: risk `low`, files `8`, review `43`
- `frontend`: risk `medium`, files `5`, review `0`
- `cleanup_review`: risk `medium`, files `5`, review `5`
- `unknown_review`: risk `special`, files `8`, review `38`

## Live JSON Smoke

Command:

```bash
.venv/bin/python scripts/repo_hygiene_commit_plan.py --json
```

Result:

- `ok=true`
- `read_only=true`
- `commit_plan_version=v0`
- `summary.changed_count=154`
- `summary.commit_candidate_count=123`
- `summary.review_required_count=123`
- `summary.group_count=13`
- `summary.high_risk_group_count=1`
- `summary.repo_level_warning_count=1`
- `repo_level_warnings` includes `repo_wide_diff_check_has_known_issue: backend/tests/test_intel_route.py`

Groups included:

- `patch_core_runtime`
- `patch_core_tests`
- `patch_tools_scripts`
- `restore_tests`
- `restore_tools_scripts`
- `operator_runtime`
- `operator_tests`
- `repo_hygiene_tools`
- `repo_hygiene_docs`
- `docs_checkpoints`
- `frontend`
- `cleanup_review`
- `unknown_review`

Next steps included:

- Review all warning-bearing files before staging.
- Keep runtime changes and docs-only checkpoints in separate commits when practical.
- Run focused tests for each selected group before manual staging.
- Resolve or explicitly defer the known repo-wide diff check issue.

## Operator Status After 0C

Command:

```bash
.venv/bin/python scripts/operator_status.py --include-integrity
```

Result:

- Project status: `warning`
- Safety state: `read_only`
- Write core: `closed_core`
- Integrity: `ok`
- Restored targets: `1`
- Integrity issues: `0`
- Git state: `dirty`
- Changed files: `154`
- Top areas: `docs=46`, `backend/tests=37`, `backend/src=24`
- Latest checkpoint: `docs/repo-hygiene-v0-phase-0b-live-inventory-checkpoint.md`
- Open risks: `1 item(s)`

## Observations

- Commit grouping is now available, but `review_required=123` remains high.
- `unknown_review` is large and special-risk.
- `cleanup_review` includes deletion review and must not be committed blindly.
- `patch_core_runtime` is the only high-risk group.
- `frontend` has 5 files and no review warning in current grouping.
- The repo-wide whitespace issue remains known and separate.
- Latest checkpoint pointed to Phase 0B during smoke because this Phase 0C checkpoint had not yet been created.

## Roadmap

Current repo hygiene roadmap:

- Repo Hygiene v0 plan: complete
- Repo Hygiene 0B read-only changed-file inventory: complete
- Repo Hygiene 0B live smoke: complete
- Repo Hygiene 0C read-only commit grouping planner: complete
- Repo Hygiene 0C live smoke: complete
- Repo Hygiene 0D manual staging/commit execution plan: next

Recommended next candidate:

- Repo Hygiene 0D: manual staging/commit execution plan
- Before actual commits, review `unknown_review` and `cleanup_review` groups carefully

## Guardrails

This checkpoint is docs-only.

No runtime code, tests, `.ayex` data, staging, commits, deletes, moves, renames, patch apply, or restore behavior were changed by this checkpoint.
