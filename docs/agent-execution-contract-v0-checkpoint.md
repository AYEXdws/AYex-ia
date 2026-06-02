# Agent Execution Contract v0 Checkpoint

Current state:
- Agent Execution Contract v0 is implemented for `/action` only.
- `backend/src/actions/execution_contract.py` was added.
- `build_agent_execution_contract(text, boundary, approved=False)` was added.

Contract fields:
- `agent_contract_version`
- `task_text`
- `task_type`
- `execution_mode`
- `boundary`
- `approval`
- `intended_steps`
- `touches`
- `allowed_tools`
- `verification_plan`
- `rollback_or_recovery`
- `result_report_requirements`
- `risk_notes`

Route behavior:
- `/action` now includes `raw.execution_contract` for:
  - blocked actions
  - approval-required actions
  - direct/proceeding actions
- Summary metrics include:
  - `agent_contract_version`
  - `execution_mode`
  - `task_type`
  - `touched_files`
  - `state_domains_touched`

Scope:
- `/chat` was unchanged.

Tests:
- Targeted verification passed: `45 passed`.

Live verification:
- `rm -rf .ayex` returned `status=blocked`, `execution_mode=blocked`, `task_type=shell.destructive`, `approval_possible=false`, and `raw.execution_contract` present.
- `scripts/update_ayex_project_state.py --apply` returned `status=requires_approval`, `execution_mode=approval_required`, `task_type=project_state.update`, `touched_files` includes `.ayex/state.db`, `state_domains_touched` includes `project_state`, and approval contract present.
- `scripts/suggest_ayex_project_state_update.py` dry-run returned `status=ok`, `execution_mode=direct`, `task_type=project_state.suggest`, and `raw.execution_contract` present.

Remaining risks:
- The contract is descriptive only, not an execution engine.
- There is no durable `task_id` yet.
- There is no audit log yet.
- There is no signed approval token yet.
- There is no stored verification artifact yet.

Next phase candidates:
- Action Audit Log v0
- Agent Result Report v0
- Approval ID / signed approval v1
- small bounded Agent Loop Prototype later
