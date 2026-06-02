# AYEX-IA Current State Audit — 2026-06-01

## 1. Executive Summary

AYEX-IA is currently a private, local-first personal cognitive OS prototype for Ahmet. The implemented center of gravity is no longer a public intel/feed product: the active backend and frontend now emphasize authenticated chat, project state, context retrieval, memory-candidate review, permissioned action, patch/apply safety, self overview, and operator hygiene.

The repo is ahead of origin by 24 commits and has a large dirty worktree. Using `git status --porcelain=v1 -uall`, I counted 109 changed file entries: 32 modified, 5 deleted, and 72 untracked. The biggest changed area is `backend` with 63 entries, followed by root/docs/support files. This makes roadmap decisions risky until the current worktree is intentionally reviewed and grouped.

The honest state: backend capability has advanced substantially, but v1 product usability is still not there. The strongest implemented systems are backend safety, context-engine primitives, memory review queue scaffolding, and operator/repo hygiene CLIs. The weakest area is product surface: the frontend shows projects, sessions, profile, self overview, grants, intel, and answer traces, but it does not yet expose the memory review queue, patch proposals, approval queue, restore/integrity state, or a complete operator cockpit.

## 2. Current Product Definition

Current product definition from the root docs:

- AYEX-IA is being repositioned as a personal AI operating system for Ahmet, not a public intel product, n8n feed center, or dashboard-first product.
- Canonical Phase 0/1 runtime is defined as `backend/src`, `frontend/src`, and `esp32-client`.
- Legacy or frozen areas include `src/ayex_core`, `src/ayex_api`, `backend/src/routes/web.py`, public/feed frontend elements, `arduino/*`, and `automation/n8n` until explicitly migrated.
- The core thesis is identity, memory, decision, operator flow, action system, and project execution support.

There is a documented tension: top-level docs still say dominant phase is Phase 0 identity/spine and reset preparation, while current code contains substantial Phase 1/2-style implementation around context, memory review, safe actions, patch apply/restore, projects, self model, and operator hygiene.

## 3. Implemented Capabilities

Implemented or materially present:

- FastAPI backend entrypoint in `backend/src/index.py` with auth, metrics middleware, frontend fallback, and routers for health, auth, chat, action, actions, sessions/history, intel, projects, profile, self overview, usage, and events.
- Authenticated `/chat` with cost guard, session persistence, model routing, duplicate-response cache, context engine packet, project ingestion, memory relevance, memory candidate preview, and optional review queue enqueue behind an env flag.
- Context Engine v0 modules: typed context models, seed loading, retrieval, prompt formatting, deterministic candidate extraction, project ingestion, review queue, and validation helpers.
- Memory review queue core with JSONL append/read/filter/summarize, duplicate suppression, safe text capping/redaction, read-only viewer CLI, and manual enqueue CLI.
- Permissioned `/action` path with boundary classification, audit logging, approvals, patch approval creation, patch apply execution, backup/event recording, bounded loop support, and result reporting.
- Patch proposal/apply/backup/restore/integrity toolchain, including read-only viewers and restore-aware integrity checking.
- Operator/repo hygiene scripts for read-only status, changed-file inventory, and commit planning.
- SQLite-backed state for profile, session memory, long-term memory, project memory, projects, decision history, permission grants, and action audit.
- Private frontend operator console with login, chat, sessions, projects, profile, self overview, grants, intel summary, answer traces, and decision feedback.
- Backend test coverage is broad: 56 test files were present, with tests around chat, context engine, memory review queue, patch/apply/restore, action boundary, repo hygiene, operator status, private workspace routes, auth, model service, health, and intel.

## 4. Designed But Not Fully Implemented

Designed but incomplete or not exposed as v1 product:

- Full v1 operator cockpit: backend CLIs exist, but frontend does not expose memory queue review, patch proposal review, approval queue, apply/restore integrity status, or repo hygiene groups.
- Memory persistence workflow: candidate detection and queueing exist, but approving/editing/rejecting/applying queue items into durable memory is not visible as a complete product loop.
- Project/workspace awareness: project API, SQLite projects, seed/project ingestion, and frontend project list exist, but workspace registry and multi-project execution behavior remain partial.
- Local/API model routing: OpenAI and Anthropic direct clients exist; there is no real local model path observed. External intel in `/chat` and `/action` is disabled in code via constants.
- Public axis: docs still describe public publishing as long-term possible, but reset docs say public feed/n8n is out of current center. The public surface is not a current v1 target.
- Physical axis: ESP32/client files exist, but current product behavior is not driven by the device layer.
- Deployment and server operations: docs mention deployment flow, but the current audit did not find a complete, verified v1 deployment runbook path tied to the new operator surface.

## 5. Backend State

Backend is the strongest part of the project.

Observed backend surfaces:

- `backend/src/index.py` builds the FastAPI app, registers middleware, initializes services, includes core routers, and serves `frontend/dist` if present.
- `backend/src/config/env.py` centralizes settings for providers, model names, token/request limits, data paths, intel settings, and memory review queue config.
- `backend/src/services/container.py` wires settings, model service, chat store, SQLite state, profile/auth/style/long memory, core context, decision engine, projects, action policy, self model, intel, cost guard, and response orchestrator.
- `backend/src/memory/sqlite_state.py` initializes durable local state tables and is not just a thin cache.
- `backend/src/routes/projects.py` provides CRUD-ish project list/create/get/update.
- `backend/src/routes/self_model.py` exposes `/self/overview` from runtime state.
- `backend/src/routes/actions.py` exposes permission grants and action execute surface.

Important risk: `.env.example` is modified and appears to contain sensitive-looking credential material. I did not reproduce values in this report. This should be treated as a critical repo hygiene and secret-scrub item before any staging or sharing.

## 6. Frontend State

Frontend is a real private operator surface, but still incomplete as a product cockpit.

Current files:

- `frontend/src/App.jsx` loads `SystemPage` only.
- `frontend/src/pages/SystemPage.jsx` handles auth token, login/logout, surface loading, projects, grants, profile, self overview, intel, selected session/project, and project creation.
- `frontend/src/components/ChatPanel.jsx` handles session message loading, `/chat`, status updates, explainability trace, decision feedback, and prompt presets.
- `frontend/src/components/SessionRail.jsx` displays projects and sessions.
- `frontend/src/components/StatusPanel.jsx` displays model/latency/source, service status, profile, active project, self model, recent decisions, grants, helper context, and latest answer traces.
- `frontend/src/components/MessageBubble.jsx` renders markdown, trace blocks, and decision feedback controls.

What it exposes today:

- Login/authenticated workspace.
- Chat and session history.
- Project list and create-project action.
- Profile summary.
- Self overview counts and recent decisions/actions.
- Permission grants summary.
- Intel/context summaries.
- Explainability traces and decision feedback.

What it does not yet expose:

- Memory review queue review actions.
- Patch proposals and apply approvals.
- Action audit timeline as an operator workflow.
- Patch apply events, backups, restore planner, recovery events, or integrity state.
- Repo hygiene inventory/commit grouping.
- Seed/context bundle inspector.
- Clear v1 onboarding or first-run empty-state guidance.

## 7. Context Engine State

Context Engine is implemented as backend primitives plus `/chat` integration.

Working parts:

- `data/context/ayex_context_seed_v0.json` exists and is 12,280 bytes.
- `backend/src/context_engine/bootstrap.py` loads the default seed bundle from `data/context/ayex_context_seed_v0.json` and summarizes it.
- `models.py` defines identity, preference, behavioral pattern, temporal context, project knowledge, workspace, evidence, freshness, decay, risk, milestone, decision, and bundle schemas.
- `retrieval.py` infers retrieval intent and domains, ranks context items, returns compact context packets, and reports retrieval notes.
- `prompt.py` formats selected context into an `AYEX CONTEXT PACKET` for model prompts and marks behavioral patterns as hypotheses when candidate status is present.
- `project_ingestion.py` reads project docs/checkpoints and derives an AYEX project record at runtime.
- `/chat` builds context engine metrics, merges project ingestion fail-soft, retrieves up to 8 items, formats a prompt packet, and continues if seed/ingestion fails.

Checkpoint docs report local in-process smokes for C2 and D1: context packet integration and read-only project ingestion both passed without external models/network and without seed or `.ayex` mutation.

Main limitation: retrieval and ingestion remain deterministic and document-derived. This is useful and safe, but it is not yet a full evolving knowledge graph or user-reviewed durable memory system.

## 8. Memory / Review Queue State

Working parts:

- `candidates.py` deterministically extracts candidate memory signals from user text: stable identity, adaptive preference, behavioral pattern, temporal context, and project knowledge.
- `/chat` always runs preview extraction after receiving text, records safe metrics, and keeps extraction fail-soft.
- Auto-enqueue is disabled by default through `AYEX_MEMORY_REVIEW_AUTO_ENQUEUE_ENABLED=false` semantics.
- If enabled, `/chat` only attempts enqueue after cost guard success and only for review-required candidates with `requires_user_review=true`.
- `review_queue.py` supports queue item creation, validation, append, read, malformed-line tolerance, summary counts, filtering, item summaries, and duplicate suppression.
- `scripts/view_memory_review_queue.py` is the read-only viewer path.
- `scripts/enqueue_memory_review_candidates.py` is the explicit operator path; it is dry-run by default and writes only with `--apply`.

Runtime state summary, counts only:

- `.ayex/memory_review_queue.jsonl` exists with 1 line.
- SQLite `long_term_memory` count is 0.
- SQLite `session_memory` count is 62.
- SQLite `profile_state` count is 1.

What is missing:

- No complete UI review flow for approve/reject/edit/apply.
- No observed durable-memory apply pipeline from queue item to `long_term_memory`.
- No retention/expiry review UX.
- No human-readable memory governance screen.

## 9. Patch / Action Safety State

This area is highly developed for a local prototype.

Working parts:

- `/action` classifies requests through an action boundary and builds execution contracts.
- Action audit events are appended to `.ayex/action_audit.jsonl` by route code.
- Approval records support signatures, TTL, single-use behavior, request text hashes, redacted previews, execution contract summaries, patch binding, and approved operation metadata.
- Patch proposals are single-file, project-root confined, secret-path rejected, symlink rejected, size-limited, diff-capped, and carry apply payload hashes.
- Patch approval creation creates approval but does not apply the patch.
- Patch apply requires explicit approval id, rejects legacy `approved=true`, validates proposal binding and base hash, backs up the target, writes apply events, and uses hash validation.
- Patch backup manifests avoid absolute target path exposure by storing a hash of the absolute path.
- Restore protocol exists through CLI-oriented events/checkers; `/action` restore is intentionally unsupported.
- Restore-aware integrity checker has checkpoint evidence and treats intentionally restored targets as restored instead of drift.

Runtime/state counts only:

- `.ayex/action_approvals.jsonl`: 12 lines.
- `.ayex/action_audit.jsonl`: 52 lines.
- `.ayex/patch_apply_events.jsonl`: 1 line.
- `.ayex/patch_recovery_events.jsonl`: 1 line.
- `.ayex/patch_proposals`: 3 proposal JSON files.

Known limitations from code/checkpoints:

- File write, approval mark-used, and event append are not one atomic transaction.
- Multi-file patches are intentionally unsupported.
- Restore is CLI-only, not `/action`.
- No UI/operator surface exists yet for this safety chain.

## 10. Operator / Repo Hygiene State

Working parts:

- `scripts/operator_status.py` summarizes docs/checkpoints, `.ayex` source counts, git status, patch integrity, current phase, write core state, and open risks.
- `scripts/repo_hygiene_inventory.py` classifies changed files by area/risk and safe commit candidacy.
- `scripts/repo_hygiene_commit_plan.py` groups dirty worktree files into proposed commit buckets.
- Checkpoint docs show read-only operator/repo hygiene smokes were run previously.

Current git summary from this audit:

- Branch: `codex/unified-context-console`.
- Upstream relation: ahead 24, behind 0.
- Changed entries with `git status --porcelain=v1 -uall`: 109.
- Status counts: 32 modified, 5 deleted, 72 untracked.
- Area counts: backend 63, root/other 18, scripts 8, docs 7, frontend 6, automation 3, device 2, data 1, legacy src 1.
- Critical uncommitted areas include `/chat`, `/action`, config/env, auth middleware, state/schema/services, tests, frontend operator surface, scripts, docs, seed data, and deleted automation/public files.

This is the largest operational risk in the repo: not because the code is obviously wrong, but because the change set is too broad to safely roadmap from without a hygiene pass.

## 11. Workspace / Project Awareness State

Working parts:

- SQLite `projects` table exists and has 1 row in current runtime state.
- `/projects` supports list/create/get/update.
- Frontend lists projects, lets the operator create a project, and displays active project focus/next action/blockers when present.
- Context Engine project ingestion derives AYEX-IA project knowledge from root docs and checkpoints at runtime.
- `CoreContextBuilder`, `ProjectService`, `SelfModelService`, and query context modules provide a foundation for workspace/project-aware answers.

Missing or partial:

- No observed repository workspace registry UI.
- No clear binding between chat sessions and active project selection in the frontend payload.
- No v1 operator flow for project tasks, open loops, milestones, risks, and decisions beyond basic display/counts.
- No cross-workspace permissions model beyond context schema concepts and local services.

## 12. Runtime Data and Git State Summary

Runtime `.ayex` presence, counts only:

- `.ayex` exists.
- Key JSONL counts: action approvals 12, action audit 52, episodes 18, memory queue 1, patch apply events 1, patch recovery events 1.
- Memory JSONL files exist for multiple users/default/smoke/test variants; counts were summarized only, not contents.
- Quarantine files exist under `.ayex/quarantine_bad_memory`, each with small JSONL counts.
- SQLite state exists with tables: `action_audit`, `decision_history`, `long_term_memory`, `permission_grants`, `profile_state`, `project_memory`, `projects`, `session_memory`.
- SQLite row counts: action_audit 0, decision_history 1, long_term_memory 0, permission_grants 5, profile_state 1, project_memory 0, projects 1, session_memory 62.

Git/worktree:

- Branch is ahead of origin by 24 commits.
- Worktree is dirty with broad runtime/test/docs/frontend/script changes.
- Deleted entries include old automation/n8n workflows, `frontend/src/pages/PublicPage.jsx`, and `scripts/update_n8n_exports.py`.
- Untracked entries include major root docs, Context Engine modules, project/self-model modules, many tests, data/context seed, and memory/repo hygiene scripts.
- No diffs were printed.

## 13. v1 Gap Analysis

Missing for v1:

- Secret scrub and repo hygiene resolution before staging/publishing.
- Clear single operator home: what needs attention, what is pending review, what is safe to do next.
- Memory review queue UI with approve/reject/edit/apply lifecycle.
- Patch/action safety UI: proposals, approvals, audit, apply events, backup, restore/integrity state.
- Project cockpit: milestones, open loops, risks, decisions, next actions, session/project binding.
- First-run setup and empty-state behavior.
- Stable deployment/runbook for the new private operator product.
- Consistent top-level docs that reflect current implementation rather than older Phase 0-only wording.
- Better separation between legacy/public-intel remnants and current private cognitive OS path.
- Tests or smoke documentation for the current frontend product surface.

## 14. Biggest Risks

Biggest product gap:

- AYEX-IA has strong backend machinery, but the operator cannot yet control the most important workflows from the product surface. Memory review, patch approvals, restore/integrity, and repo hygiene remain script/checkpoint-driven instead of surfaced as a coherent v1 cockpit.

Biggest technical risk:

- The dirty worktree is too large and includes critical runtime files, tests, docs, data, deletions, and potentially sensitive `.env.example` material. This creates review, deployment, and secret exposure risk before any roadmap work.

Other risks:

- Top-level docs lag behind implementation reality.
- `/chat` and `/action` contain many responsibilities in large route files.
- Patch apply safety is mature, but the apply transaction is not fully atomic.
- Memory candidate detection is deterministic and limited; queue-to-durable-memory flow is incomplete.
- Model routing relies on external OpenAI/Anthropic APIs; local model routing is not implemented.
- Public/intel remnants still exist in code and UI copy even though reset docs demote them.

## 15. Next 5 Priorities

1. Secret and repo hygiene freeze: scrub `.env.example`, classify all 109 changed entries, separate docs/runtime/tests/data/deletions, and produce a manual commit plan before feature work.
2. Bring root docs current: update product state, architecture, phases, and handoff to reflect the actual implemented Context Engine, action safety, operator, and frontend surfaces.
3. Build read-only operator status API and frontend panel: expose current git/docs/runtime/checkpoint/integrity/memory queue counts without mutation.
4. Build memory review queue v1 workflow: list pending queue items, inspect safe summaries, approve/reject/needs-edit, and only then persist durable memory.
5. Build action/patch safety cockpit: patch proposals, approvals, audit log, apply events, backup/restore/integrity status, with explicit confirmation boundaries.

## 16. What To Postpone

Postpone:

- Public publishing surface revival.
- n8n/feed product work.
- Multi-file patch apply.
- `/action` restore support.
- More model-provider expansion before the current model path is stable.
- Physical/device UX expansion beyond keeping ESP32 artifacts documented.
- Autonomous execution beyond current approval-bound single-file safety chain.
- New public intel dashboards.
- Broad frontend redesign before operator workflows are wired.

## 17. Honest Completion Percentages

These are implementation-readiness estimates, not code-size estimates:

- Backend core: 70%. Strong service/router/state foundation exists, but route complexity, docs drift, and dirty worktree keep it below v1-ready.
- Context engine: 65%. Seed, retrieval, project ingestion, prompt packets, and smokes exist; durable evolving context and review governance remain incomplete.
- Memory system: 45%. Candidate preview and review queue are good; durable reviewed memory lifecycle is not complete.
- Project/workspace awareness: 40%. Project CRUD and basic UI exist; workspace binding, lifecycle management, and project execution surface are partial.
- Frontend product surface: 35%. Private console exists, but the highest-value operator workflows are missing.
- Local/API model routing: 45%. API routing to OpenAI/Anthropic and model selection exist; local model routing is absent and external-intel paths are disabled.
- v1 usability: 30%. The system can be used by a technical operator, but not yet as a coherent v1 product.

## 18. Recommended 30-Day Roadmap

Week 1: hygiene and truth alignment.

- Scrub sensitive-looking env/example material.
- Produce commit groups from current worktree.
- Decide what is intentionally tracked vs local/generated.
- Update top-level docs to match actual implementation.
- Run focused tests per accepted group after grouping.

Week 2: read-only operator cockpit.

- Add a read-only backend operator status endpoint, or verify an existing one if added after this audit.
- Frontend panel: git summary, docs checkpoint count, runtime counts, memory queue count, patch integrity status.
- Keep it read-only and safe-summary-only.

Week 3: memory review workflow.

- Add memory queue list/detail UI using safe summaries.
- Add explicit approve/reject/needs-edit design.
- Implement persistence only after review gates are clear.
- Keep default `/chat` preview-only unless explicit config says otherwise.

Week 4: action/patch safety workflow.

- Surface patch proposals and approval queue.
- Surface action audit and apply/recovery/integrity summaries.
- Add operator affordances for safe next step, not broad mutation.
- Document remaining limits: single-file only, restore CLI-only, non-atomic apply sequence.

## 19. Final Verdict

AYEX-IA is currently a backend-heavy, safety-conscious private cognitive OS prototype with real context, memory-candidate, project, action, patch, and operator foundations, not yet a coherent v1 operator product that Ahmet can run end-to-end from the UI.

Concise inspection log:

- Read root docs: `README.md`, `PROJECT_STATE.md`, `PHASES.md`, `ARCHITECTURE.md`, `AI_HANDOFF.md`, `IMPLEMENTATION_PLAN.md`.
- Read relevant checkpoint docs for Context Engine, memory review queue, patch/apply/restore, operator mode, and repo hygiene.
- Inspected backend routes/services/context/action/config files with bounded `sed`, `rg`, `find`, and symbol scans.
- Inspected frontend source files for current UI surface and API calls.
- Counted tests by file/function without running tests.
- Counted `.ayex` files/JSONL lines/SQLite table rows without printing raw runtime payloads.
- Ran safe git metadata commands: branch, ahead/behind, status counts, and area counts. No diffs were printed.
- Did not run external network/model calls.
- Did not run tests to avoid runtime artifact mutation during this read-only audit.
