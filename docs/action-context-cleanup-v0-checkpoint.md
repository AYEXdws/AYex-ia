# Action Context Cleanup v0 Checkpoint

Current state:
- `/action` now defaults to intel-free context.
- `ACTION_EXTERNAL_INTEL_ENABLED=False` is active in the `/action` route.
- `/action` calls `build_query_context(..., include_intel=False)`.
- `get_latest_events(...)` is not called while external intel is disabled.
- `build_proactive_briefing(...)` is not called while external intel is disabled.
- `proactive_brief` is `{}`.
- `explainability.intel` is `[]`.
- `explainability.briefing` is `""`.
- `/action` metrics include `action_external_intel_enabled=false`.
- Explicit `Tool kaniti` behavior is preserved.

Boundary:
- Tool / Action Boundary v0 remains unchanged.
- Boundary decisions still use the existing `direct`, `confirmation_required`, and `blocked` flow.

Live verification:
- Input: `scripts/suggest_ayex_project_state_update.py için dry-run öneri üret`
- Result:
  - `status=ok`
  - `action_scope=project_state.suggest`
  - `action_risk=direct`
  - `requires_confirmation=false`
  - `boundary_decision=direct`
  - `proactive_brief={}`
  - `explainability.intel=[]`
  - `explainability.briefing=""`
  - `action_external_intel_enabled=false`

Tests:
- `/action` + `/chat` tests: `24 passed`.
- Boundary tests: `10 passed`.

Chat:
- `/chat` was unchanged.

Remaining risks:
- `/action` still has market-decision logic structurally present, but it is fed with empty intel by default.
- Future explicit tool evidence must remain scoped and audited.

Next phase candidates:
- confirmation UX
- action audit log
- agent execution contract v0
