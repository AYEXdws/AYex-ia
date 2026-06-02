# AYEX-IA Cockpit v0 Stabilization Audit - 2026-06-01

## Scope

This audit covers the read-only cockpit surfaces added across Phase 1-5:

- Operator Cockpit: `GET /operator/status`
- Memory Review: `GET /memory/review`
- Action Review: `GET /actions/review`
- Project Cockpit: `GET /projects/cockpit`
- Insight Layer: `GET /insights/overview`

No approve, reject, apply, restore, edit, delete, project mutation, memory apply, patch action, staging, commit, or push was added.

## Phase 1-5 Summary

Phase 1 added a human-readable meaning layer to `GET /operator/status`, including health label, reason, recommended next step, risk level, and pending summary.

Phase 2 added a read-only Memory Review surface over pending memory candidates. It exposes count, type, confidence, redacted summary, and reason only.

Phase 3 added a read-only Action Review surface over approvals, action audit counts, patch proposals, patch apply events, and patch recovery events.

Phase 4 added a read-only Project Cockpit over project state metadata, active project, project counts, and redacted project summaries.

Phase 5 added Insight Layer v0, combining operator, memory, action, and project metadata into system state, focus, top risk, next best step, pending attention, and insight cards.

## Added Endpoints

| Endpoint | Route file | Auth protected | Read-only flag | Notes |
| --- | --- | --- | --- | --- |
| `/operator/status` | `backend/src/routes/operator.py` | Yes, `/operator` prefix | Yes | Safe counts and operator metadata only |
| `/memory/review` | `backend/src/routes/memory_review.py` | Yes, `/memory` prefix | Yes | Pending memory candidates only, max 10 |
| `/actions/review` | `backend/src/routes/actions_review.py` | Yes, `/actions` prefix | Yes | Approval/action/patch summaries only, max 10 each |
| `/projects/cockpit` | `backend/src/routes/projects_cockpit.py` | Yes, `/projects` prefix | Yes | SQLite opened with `mode=ro`, max 10 projects |
| `/insights/overview` | `backend/src/routes/insights.py` | Yes, `/insights` prefix | Yes | Synthesizes existing safe metadata only |

Auth protection is enforced in `backend/src/middleware/auth_middleware.py`. SPA fallback API protection includes the route prefixes in `backend/src/index.py`.

## Added UI Panels

Primary cockpit panels now appear in this order in `frontend/src/components/StatusPanel.jsx`:

1. `AYEX INSIGHT`
2. `OPERATOR COCKPIT`
3. `PROJECT COCKPIT`
4. `MEMORY REVIEW`
5. `ACTION REVIEW`

Support panels remain below the cockpit stack:

- `PROFIL`
- `AKTIF PROJE`
- `SELF MODEL`
- `SON KARARLAR`
- `YETKILER`
- `YARDIMCI CONTEXT`
- `SON CEVAP IZLERI`

`frontend/src/pages/SystemPage.jsx` loads the read-only cockpit endpoints with isolated `.catch(() => null)` calls, so one failed cockpit endpoint does not break the rest of the surface.

## Read-only Boundaries

The cockpit surfaces intentionally expose only:

- Counts
- Status labels
- Risk labels
- Redacted summaries
- Human-readable next-step guidance
- Safe metadata field names

They intentionally do not expose:

- Raw memory evidence
- Raw user message payloads
- Raw action payloads
- Patch diff
- Patch content
- Patch apply payload
- Raw project notes
- File contents
- Credential values
- Tokens or private payloads

## Conscious Non-Features

The cockpit does not add:

- Approve button
- Reject button
- Apply button
- Restore button
- Delete button
- Project edit/archive/complete control
- Memory apply flow
- Patch execution flow
- Any new write endpoint

Existing project creation UI predates this cockpit stabilization work and was not expanded here.

## Findings

### Backend Route Consistency

All five cockpit endpoints are mounted and protected by bearer auth prefixes.

All five endpoint functions returned `read_only=True` during direct read-only verification.

The endpoints use safe summaries and do not intentionally return raw payload, raw memory evidence, patch diff/content, or credentials.

### Frontend Consistency

`SystemPage.jsx` loads all cockpit endpoints and keeps failures isolated to each optional cockpit request.

`StatusPanel.jsx` is null-tolerant for missing cockpit responses and falls back to safe placeholder text.

Panel order was adjusted to put the insight and cockpit decision surfaces above supporting profile/self-model panels.

### Schema Consistency

Backend response models in `backend/src/schemas.py` match the fields consumed by `StatusPanel.jsx`.

Lists default to empty arrays and primitive fields default to safe placeholders. `active_project` is nullable, matching frontend optional access.

### Privacy / Safety Consistency

No cockpit panel renders raw memory evidence, raw action payload, patch diff/content, raw project note, credential, token, or private payload.

Search checks found only explanatory references to apply/restore/approve/reject in guidance text and metric labels, not action controls.

## Small Fixes Made

1. `backend/src/routes/insights.py`
   - Added fail-soft wrappers around the underlying read-only source functions.
   - If one source fails, `/insights/overview` still returns a read-only degraded response.

2. `frontend/src/components/StatusPanel.jsx`
   - Reordered the primary cockpit panels to the recommended sequence:
     `AYEX INSIGHT`, `OPERATOR COCKPIT`, `PROJECT COCKPIT`, `MEMORY REVIEW`, `ACTION REVIEW`.

No large refactor was performed.

## Verification Summary

Commands run:

- Python AST check over cockpit route/schema files.
- Direct read-only endpoint function calls for all five cockpit endpoints.
- Frontend JSX parse check with local esbuild.
- Scoped `git diff --check`.
- Targeted privacy/action keyword scan over cockpit route and frontend files.

Observed direct endpoint results:

- `/operator/status`: `ok=True`, `read_only=True`
- `/memory/review`: `ok=True`, `read_only=True`
- `/actions/review`: `ok=True`, `read_only=True`
- `/projects/cockpit`: `ok=True`, `read_only=True`
- `/insights/overview`: `ok=True`, `read_only=True`

Observed safe counts:

- memory pending: `1`
- pending approvals: `0`
- patch proposals: `3`
- projects: `1`
- insight cards: `4`

No raw `.ayex` content, credential value, raw payload, patch diff, patch content, or project note was printed.

## Current Risks

1. The worktree is dirty, so roadmap/product decisions should account for repo hygiene before adding write-capable cockpit actions.
2. Insight heuristics are intentionally simple. They clarify the operator surface but are not a durable planning engine.
3. Project Cockpit open-loop counts depend on metadata shape because the current SQLite project model does not have first-class open-loop tables.
4. Existing project creation UI still exists outside the cockpit panels. It was not changed in this stabilization phase.
5. No full test suite was run; validation was scoped to AST, endpoint function calls, JSX parse, and diff checks.

## Recommended Next Phase

Next phase should be `Cockpit v0 QA / Visual Verification`.

Recommended scope:

- Start the local app.
- Verify login and cockpit panel rendering in browser.
- Confirm the five primary cockpit panels are visible in order.
- Confirm null/failure fallbacks render cleanly.
- Do not add write actions yet.

After that, the next product phase can define a separate, explicit approval design for any future approve/reject/apply/restore controls.
