# AYEX-IA Repo Hygiene & Commit Plan Audit - 2026-06-01

## Scope

This is a read-only repo hygiene and commit planning audit after Cockpit v0 Phase 1-5.5.

No files were staged, committed, pushed, deleted, moved, restored, or diff-printed. This report uses only git status/path metadata and does not include `.ayex` contents, credential values, patch diffs, private payloads, or raw runtime data.

## General Worktree State

Observed from `git status --porcelain=v1 -uall`:

- Total changed entries: `117`
- Modified entries: `32`
- Deleted entries: `5`
- Untracked entries: `80`

Area counts:

| Area | Changed entries |
| --- | ---: |
| backend | 68 |
| frontend | 6 |
| docs | 10 |
| scripts | 8 |
| data | 1 |
| .ayex/runtime | 0 |
| generated artifacts | 1 |
| root config / other | 23 |
| legacy/frozen | 0 |

This is a very dirty worktree. The cockpit work is mixed with older or broader project changes, tests, docs, embedded/ESP32 files, deleted automation exports, and local artifacts.

## File Categories

### Backend

Backend has the largest change surface: `68` entries.

Cockpit-central backend files:

- `backend/src/routes/operator.py`
- `backend/src/routes/memory_review.py`
- `backend/src/routes/actions_review.py`
- `backend/src/routes/projects_cockpit.py`
- `backend/src/routes/insights.py`
- `backend/src/index.py`
- `backend/src/middleware/auth_middleware.py`
- `backend/src/schemas.py`

Broader backend/context/state files already present in the worktree:

- `backend/src/context_engine/*`
- `backend/src/core/*`
- `backend/src/decision/*`
- `backend/src/memory/sqlite_state.py`
- `backend/src/projects/*`
- `backend/src/self_model/*`
- `backend/src/turns/*`
- `backend/src/services/*`
- `backend/src/routes/chat.py`
- `backend/src/routes/history.py`
- `backend/src/routes/intel.py`
- `backend/src/routes/projects.py`
- `backend/src/routes/self_model.py`

Backend tests are also modified or untracked. They should not be mixed blindly with Cockpit v0 commits unless their scope is reviewed.

### Frontend

Cockpit-central frontend files:

- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

Other frontend changes:

- `frontend/index.html`
- `frontend/src/App.jsx`
- `frontend/src/components/SessionRail.jsx`
- deleted: `frontend/src/pages/PublicPage.jsx`

The deleted public page is not part of Cockpit v0 read-only visibility and should be reviewed separately.

### Docs

Cockpit/stabilization docs:

- `docs/ayex-ia-current-state-audit-2026-06-01.md`
- `docs/ayex-ia-system-understanding-report-2026-06-01.md`
- `docs/ayex-ia-cockpit-v0-stabilization-2026-06-01.md`
- `docs/ayex-ia-repo-hygiene-commit-plan-2026-06-01.md`

Context engine docs already present:

- `docs/ayex-context-engine-v0-design.md`
- `docs/ayex-context-engine-v0-phase-c2-live-chat-smoke-checkpoint.md`
- `docs/ayex-context-engine-v0-phase-d1-live-project-ingestion-checkpoint.md`
- `docs/ayex-context-engine-v0-phase-e2-live-memory-candidate-preview-checkpoint.md`
- `docs/ayex-context-engine-v0-phase-e3-memory-review-queue-design.md`
- `docs/ayex-context-engine-v0-phase-e3c-live-manual-enqueue-checkpoint.md`

Other docs/root docs:

- `README.md`
- `IMPLEMENTATION_PLAN.md`
- `REPO_STRUCTURE.md`
- `AI_HANDOFF.md`
- `ARCHITECTURE.md`
- `CHANGELOG_INTERNAL.md`
- `CORE_IDENTITY.md`
- `N8N_MAP.md`
- `PHASES.md`
- `PRODUCT_THESIS.md`
- `PROJECT_STATE.md`
- `RESET_PLAN.md`
- `SYSTEM_RULES.md`
- `VISION.md`
- ` DEPLOY_RUNBOOK.md`

The leading-space filename ` DEPLOY_RUNBOOK.md` should be reviewed manually before any commit plan.

### Scripts

Untracked/new script surface:

- `scripts/clean_stale_local_memory.py`
- `scripts/enqueue_memory_review_candidates.py`
- `scripts/revoke_action_approval.py`
- `scripts/suggest_ayex_project_state_update.py`
- `scripts/update_ayex_project_state.py`
- `scripts/view_action_activity.py`
- `scripts/view_memory_review_queue.py`

Deleted script:

- `scripts/update_n8n_exports.py`

Scripts should not be bundled into Cockpit v0 UI commits unless the commit explicitly targets review tooling or previous context-engine work.

### Data

Data/context entry:

- `data/context/ayex_context_seed_v0.json`

This is seed/context data. It should be reviewed separately and not mixed into cockpit commits unless the commit message explicitly covers context seed introduction.

### .ayex/runtime

No `.ayex/runtime` changed entries were reported by git status.

Still, `.ayex/*` remains commit-excluded by policy unless explicitly reviewed. Do not stage runtime state, logs, queues, approval records, patch events, local DBs, or private runtime artifacts.

### Generated Artifacts

Generated/local artifact detected:

- `tmp_patch_test/sample.txt`

This should stay out of commits unless there is a deliberate fixture/test reason. Current classification: commit-excluded local artifact.

### Root Config / Other

Relevant root/other entries:

- `.env.example`
- `run_server.py`
- `src/ayex_api/server.py`
- `esp32-client/.gitignore`
- `esp32-client/include/device_config.h`
- deleted n8n workflow exports under `automation/n8n/workflows/*`

`.env.example` is commit-relevant only after confirming it contains placeholders, not real secrets. The deleted n8n workflows and ESP32 files are outside Cockpit v0 and need separate review.

## Cockpit v0 Central Changes

### Operator Cockpit

Likely central files:

- `.env.example`
- `backend/src/routes/operator.py`
- `backend/src/index.py`
- `backend/src/middleware/auth_middleware.py`
- `backend/src/schemas.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

### Memory Review

Likely central files:

- `backend/src/routes/memory_review.py`
- `backend/src/schemas.py`
- `backend/src/index.py`
- `backend/src/middleware/auth_middleware.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

### Action Review

Likely central files:

- `backend/src/routes/actions_review.py`
- `backend/src/schemas.py`
- `backend/src/index.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

### Project Cockpit

Likely central files:

- `backend/src/routes/projects_cockpit.py`
- `backend/src/schemas.py`
- `backend/src/index.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

### Insight Layer

Likely central files:

- `backend/src/routes/insights.py`
- `backend/src/schemas.py`
- `backend/src/index.py`
- `backend/src/middleware/auth_middleware.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

### Stabilization Docs

Likely central docs:

- `docs/ayex-ia-current-state-audit-2026-06-01.md`
- `docs/ayex-ia-system-understanding-report-2026-06-01.md`
- `docs/ayex-ia-cockpit-v0-stabilization-2026-06-01.md`
- `docs/ayex-ia-repo-hygiene-commit-plan-2026-06-01.md`

## Risky Files / Entries

Do not stage without manual inspection:

- `.env.example`
- any `.env*` file if present
- any `.ayex/*` file if present
- `data/context/ayex_context_seed_v0.json`
- `tmp_patch_test/sample.txt`
- ` DEPLOY_RUNBOOK.md`
- deleted files:
  - `automation/n8n/workflows/Cyber Feed v2.json`
  - `automation/n8n/workflows/Macro Economy Feed v2.json`
  - `automation/n8n/workflows/World News Feed v2.json`
  - `frontend/src/pages/PublicPage.jsx`
  - `scripts/update_n8n_exports.py`
- credential-sensitive-looking paths or docs, including:
  - `CORE_IDENTITY.md`
  - `SYSTEM_RULES.md`
  - `backend/src/config/env.py`
  - `esp32-client/include/device_config.h`

No `__pycache__`, `.pyc`, or `.DS_Store` entries were present in the final status sample for this audit, but they should remain commit-excluded if they reappear.

## Recommended Commit Plan

Use pathspecs and patch staging carefully. Several shared files span multiple commits, especially:

- `backend/src/schemas.py`
- `backend/src/index.py`
- `backend/src/middleware/auth_middleware.py`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

For shared files, prefer manual hunk review with `git add -p`.

### Commit 1: Secret / Env Hygiene

Intent:

- Keep `.env.example` safe and placeholder-only.

Candidate files:

- `.env.example`

Manual command suggestion, not executed:

```bash
git add -p .env.example
git commit -m "chore: sanitize example environment values"
```

Manual check before staging:

- Confirm no real API keys, tokens, passwords, URLs with secrets, private credentials, or local-only values are present.

### Commit 2: Read-only Operator Cockpit Backend

Intent:

- Add `/operator/status` read-only status and meaning metadata.

Candidate files / hunks:

- `backend/src/routes/operator.py`
- relevant hunks in `backend/src/schemas.py`
- relevant hunks in `backend/src/index.py`
- relevant hunks in `backend/src/middleware/auth_middleware.py`

Manual command suggestion, not executed:

```bash
git add backend/src/routes/operator.py
git add -p backend/src/schemas.py backend/src/index.py backend/src/middleware/auth_middleware.py
git commit -m "feat: add read-only operator status cockpit endpoint"
```

### Commit 3: Cockpit Frontend Panels

Intent:

- Add read-only cockpit panels to the system surface.

Candidate files / hunks:

- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/StatusPanel.jsx`

Manual command suggestion, not executed:

```bash
git add -p frontend/src/pages/SystemPage.jsx frontend/src/components/StatusPanel.jsx
git commit -m "feat: expose read-only cockpit panels"
```

Manual caution:

- Do not accidentally include unrelated frontend changes in `frontend/index.html`, `frontend/src/App.jsx`, `frontend/src/components/SessionRail.jsx`, or deleted `frontend/src/pages/PublicPage.jsx` unless intentionally reviewed.

### Commit 4: Memory / Action / Project / Insight Review Endpoints

Intent:

- Add read-only review/cockpit endpoints for memory, actions, projects, and insight overview.

Candidate files:

- `backend/src/routes/memory_review.py`
- `backend/src/routes/actions_review.py`
- `backend/src/routes/projects_cockpit.py`
- `backend/src/routes/insights.py`
- relevant hunks in `backend/src/schemas.py`
- relevant hunks in `backend/src/index.py`
- relevant hunks in `backend/src/middleware/auth_middleware.py`

Manual command suggestion, not executed:

```bash
git add backend/src/routes/memory_review.py backend/src/routes/actions_review.py backend/src/routes/projects_cockpit.py backend/src/routes/insights.py
git add -p backend/src/schemas.py backend/src/index.py backend/src/middleware/auth_middleware.py
git commit -m "feat: add read-only cockpit review endpoints"
```

### Commit 5: Docs / Stabilization Reports

Intent:

- Preserve audit, system understanding, stabilization, and commit-plan reports.

Candidate files:

- `docs/ayex-ia-current-state-audit-2026-06-01.md`
- `docs/ayex-ia-system-understanding-report-2026-06-01.md`
- `docs/ayex-ia-cockpit-v0-stabilization-2026-06-01.md`
- `docs/ayex-ia-repo-hygiene-commit-plan-2026-06-01.md`

Manual command suggestion, not executed:

```bash
git add docs/ayex-ia-current-state-audit-2026-06-01.md docs/ayex-ia-system-understanding-report-2026-06-01.md docs/ayex-ia-cockpit-v0-stabilization-2026-06-01.md docs/ayex-ia-repo-hygiene-commit-plan-2026-06-01.md
git commit -m "docs: document cockpit v0 state and commit plan"
```

## Commit-Excluded / Separate Review Set

Keep out of Cockpit v0 commits:

- `tmp_patch_test/sample.txt`
- all `.ayex/*` runtime state if it appears
- `data/context/ayex_context_seed_v0.json`, unless reviewed as a context seed commit
- deleted n8n workflow exports under `automation/n8n/workflows/*`
- deleted `scripts/update_n8n_exports.py`
- deleted `frontend/src/pages/PublicPage.jsx`
- ESP32 changes under `esp32-client/*`
- broader context engine, decision, turns, self-model, and test surfaces unless intentionally committing earlier Context Engine work
- root docs unrelated to Cockpit v0 unless reviewed individually
- leading-space file ` DEPLOY_RUNBOOK.md` until its filename and intent are confirmed

## Manual Commands To Consider Later

These are suggestions only. They were not executed in this phase.

Inspect status safely:

```bash
git status --short -uall
```

Review only file names by area:

```bash
git status --porcelain=v1 -uall
```

Interactively stage shared files:

```bash
git add -p backend/src/schemas.py backend/src/index.py backend/src/middleware/auth_middleware.py
git add -p frontend/src/pages/SystemPage.jsx frontend/src/components/StatusPanel.jsx
```

Check what would be committed after staging:

```bash
git diff --cached --name-status
```

Do not run commit commands until the staging set has been manually reviewed.

## Current Risks

1. Worktree is too broad for a single commit.
2. Cockpit v0 changes are mixed with older backend, context engine, test, docs, ESP32, automation, and data changes.
3. Deleted files need explicit owner confirmation before any commit.
4. Shared files require hunk-level staging to avoid mixing unrelated changes.
5. `.env.example` must be manually verified before staging.
6. Seed/context data and root identity/system docs may contain private or project-sensitive text and should be reviewed separately.
7. No tests were run in this phase by design.

## Recommended Next Safe Phase

Next phase should be `Phase 6B: Manual Staging Plan Execution`.

Strict scope:

- No commit yet unless explicitly requested.
- Use `git add -p` for shared cockpit files.
- Start with docs-only or env-only commit candidates if the user wants lowest risk.
- Confirm deleted files separately before staging any deletion.
- Keep runtime/generated/private/local artifacts out of git.
