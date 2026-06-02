# /action Refactor Checkpoint

Current stable boundary:
- `backend/src/routes/action.py` owns request normalization, guard checks, session/dedup handling, context and decision preparation, tool evidence, prompt assembly, reply enforcement, persistence, and response DTO construction.
- `backend/src/turns/orchestrator.py` owns only the `/action` model execution fork:
  - `agent_task` calls `services.agent_mode.run(...)`
  - all other `/action` turns call `services.model.run_action(...)`

Intentionally local for now:
- `_turn_input_from_action(...)`
- `_guard_failure_action_response(...)`
- `_duplicate_action_response(...)`
- `_build_action_model_input(...)`
- `_final_action_response(...)` and `_ActionResponseArtifacts`
- `build_query_context(...)`, proactive brief, market decision, core context, decision engine, tool evidence, reply enforcement, explainability, and all persistence writes

Explicitly deferred:
- moving context/decision preparation into `TurnOrchestrator`
- moving tool evidence or long-memory tool-event writes
- moving reply/result finalization
- moving chat/state/decision/long-memory persistence ordering
- wiring `TurnOrchestrator` into `BackendServices`
- modifying `/chat`

Checkpoint tests:
- `backend/tests/test_action_route.py`
  - normal `/action` model path
  - `agent_task` path
  - guard failure short-circuit
  - duplicate-response short-circuit
  - reply enforcement before persistence
  - post-execution persistence ordering

Targeted test command:

```bash
.venv/bin/python -m pytest backend/tests/test_action_route.py -q
```
