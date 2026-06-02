# Execution Boundary Checkpoint

Current stable `/action` boundary:
- `backend/src/routes/action.py` owns request normalization, guard checks, session/dedup handling, context/decision/tool preparation, prompt assembly, reply enforcement, persistence, and `ActionResponse` construction.
- `backend/src/turns/orchestrator.py` owns only `/action` model execution:
  - `agent_task` calls `services.agent_mode.run(...)`
  - all other action turns call `services.model.run_action(...)`

Current stable `/chat` boundary:
- `backend/src/routes/chat.py` owns request/session handling, live inventory, duplicate behavior, context/decision/tool preparation, prompt assembly, reply enforcement, grounded-intel enforcement, persistence, memory summary trigger, and `ChatResponse` construction.
- `backend/src/routes/chat.py` also owns the route-local execution helper `_run_chat_model_execution(...)`, which contains only chat model execution behavior:
  - power pre-reasoning
  - fallback-chain attempts
  - route naming
  - used-model tracking

Intentionally local:
- `/action`: `_turn_input_from_action(...)`, `_guard_failure_action_response(...)`, `_duplicate_action_response(...)`, `_build_action_model_input(...)`, `_final_action_response(...)`, and all context/persistence/result mapping.
- `/chat`: live inventory, duplicate timing, `_run_chat_model_execution(...)`, reply fallback, `enforce_decision_reply(...)`, `_enforce_grounded_intel_reply(...)`, explainability, persistence, and memory summary.

Explicitly deferred:
- expanding `TurnOrchestrator` to `/chat`
- moving context/decision preparation into shared orchestration
- moving tool evidence or long-memory tool-event writes
- moving reply enforcement, grounding, or result finalization
- moving chat/state/decision/long-memory persistence ordering
- wiring `TurnOrchestrator` into `BackendServices`

Checkpoint tests:
- `backend/tests/test_action_route.py`
  - normal action model path
  - `agent_task` path
  - guard failure
  - duplicate response
  - reply enforcement before persistence
  - post-execution persistence ordering
- `backend/tests/test_chat_route.py`
  - guard failure
  - live inventory bypass
  - duplicate response
  - normal chat model path
  - reply enforcement and grounded reply before persistence
  - power pre-reasoning before final attempt

Targeted checkpoint command:

```bash
.venv/bin/python -m pytest backend/tests/test_action_route.py backend/tests/test_chat_route.py -q
```
