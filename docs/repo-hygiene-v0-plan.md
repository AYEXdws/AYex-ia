# Repo Hygiene v0 Plan

Status: docs-only plan.

Operator Mode v0 Phase 0D reports:
- `project_status=warning`
- `integrity.status=ok`
- `write_core_state=closed_core`
- `git_summary.working_tree_state=dirty`
- `git_summary.changed_count=147`
- `git_summary.status_counts.modified=32`
- `git_summary.status_counts.deleted=5`
- `git_summary.status_counts.untracked=110`
- top areas include `docs=43`, `backend/tests=35`, `backend/src=24`, `scripts=15`
- `open_risks` includes `large_working_tree_change_set`

Before Operator 0E API work, the current working tree needs read-only inspection and a safe commit grouping plan.

## 1. Purpose

Repo Hygiene v0 exists to:
- Reduce operational risk from a large working tree.
- Preserve the patch/apply/backup/restore/integrity closed core.
- Make pending changes understandable before staging or committing.
- Prepare for Operator 0E safely.
- Separate runtime, test, script, and docs changes into reviewable groups.

## 2. Non-Goals

Repo Hygiene v0 does not:
- Stage files.
- Commit files.
- Push files.
- Delete files.
- Move or rename files.
- Restore files.
- Apply patches.
- Change runtime behavior.
- Modify `/action`.
- Modify `/chat`.
- Mutate `.ayex` data.

## 3. Safety Boundaries

Rules:
- Read-only inspection first.
- No `.ayex` mutation.
- No secret printing.
- No file content dumping.
- No diff dumping in summaries.
- No payload dumping.
- Use repository-relative paths only.
- Treat untracked files as unknown until reviewed.
- Treat generated/local artifacts as suspect until categorized.

## 4. Proposed Inspection Commands

Safe inspection commands:

```bash
git status --short
git status --porcelain=v1
git diff --name-status
git ls-files --others --exclude-standard
git diff --stat
git diff --check
.venv/bin/python scripts/operator_status.py --include-integrity
```

Known focused verification commands from recent phases:

```bash
.venv/bin/python -m pytest backend/tests/test_patch_apply_integrity.py -q
.venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py -q
.venv/bin/python -m pytest backend/tests/test_operator_status.py -q
```

Use focused tests per commit group later. Do not run broad workflows until groups are understood.

## 5. Proposed Commit Groups

Likely logical buckets:

1. Patch proposal / approval binding core
   - Proposal creation.
   - Patch binding in approvals.
   - Patch approval creation flow.

2. Patch apply Phase 3B
   - Controlled single-file apply.
   - Backup before write.
   - Atomic replace.
   - Apply event append.

3. Patch viewers / integrity checker
   - Apply event viewer.
   - Backup viewer.
   - Initial integrity checker.

4. Restore planner / recovery events / restore CLI
   - Restore protocol design.
   - Restore planner.
   - Recovery event schema/viewer.
   - CLI-only restore.

5. Restore-aware integrity checker
   - Intentional restore classification.
   - Target state summaries.

6. Operator Mode design / CLI skeleton
   - Operator Mode v0 design.
   - Operator 0B CLI skeleton.

7. Operator integrity integration
   - Operator 0C `--include-integrity`.

8. Operator git/docs summarizer
   - Operator 0D `docs_summary`.
   - Operator 0D `git_summary`.

9. Docs checkpoints
   - Phase checkpoints.
   - Live smoke notes.
   - Architecture notes.

10. Cleanup / obsolete files / generated artifacts review
   - Deleted files.
   - Untracked files.
   - Local temp files.
   - Generated artifacts.
   - Anything under `.ayex`.

## 6. Risk Classification

High risk:
- `backend/src` action, approval, apply, restore, audit, boundary, and route code.
- Any code that can write target files.
- Any code that marks approvals used or appends apply/recovery events.

Medium risk:
- `scripts/` CLIs.
- `backend/tests/`.
- Read-only viewers/checkers.
- Operator status CLI.

Low risk:
- `docs/` checkpoints.
- Design notes.
- Live smoke notes.

Special handling:
- `.ayex` runtime data should normally not be committed unless deliberately intended.
- Untracked files need explicit review before staging.
- Deleted files need explicit explanation before committing.
- Local temp directories and generated outputs should be excluded unless intentionally tracked.

## 7. Decision Rules

Commit hygiene rules:
- Do not commit `.ayex` runtime data unless deliberately intended.
- Do not include secrets.
- Do not include local temp files.
- Do not mix unrelated runtime changes and docs-only checkpoints in one commit if avoidable.
- Keep tests with the implementation they verify.
- Every runtime commit should have matching tests and a checkpoint when practical.
- Verify `/chat` unchanged and `/action` behavior unchanged where relevant.
- Keep patch/apply/restore behavior grouped by phase so review can follow the safety chain.

## 8. Suggested Order

Recommended sequence:
1. Inspect untracked files.
2. Identify `.ayex`, temp, generated, and local-only files.
3. Separate docs-only checkpoints from runtime code.
4. Group tests with the implementation they verify.
5. Group scripts with their backend helper modules.
6. Run focused tests per group.
7. Run `git diff --check`.
8. Produce a manual staging plan.
9. Only then stage and commit in a later phase.

## 9. Acceptance Criteria

Repo Hygiene v0 is complete when:
- All changed files are categorized.
- `.ayex`, local, and generated files are identified.
- Commit groups are proposed.
- No code mutation occurs during planning.
- Operator status risk is understood.
- The repo is ready for a later manual commit plan.

## 10. Next Phase Proposal

Recommended next phases:

1. Repo Hygiene 0B: read-only changed-file inventory script or command report.
2. Repo Hygiene 0C: manual staging/commit plan.
3. Operator 0E: read-only API status endpoint.

Repo Hygiene should happen before Operator 0E unless the large working tree is intentionally accepted and documented.
