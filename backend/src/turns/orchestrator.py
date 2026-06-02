from __future__ import annotations

from typing import Any

from backend.src.services.container import BackendServices


class TurnOrchestrator:
    def run_action_model(
        self,
        *,
        services: BackendServices,
        text: str,
        workspace: str | None,
        model: str | None,
        history: Any,
        intent_category: str,
        response_mode: str,
        merged_memory: str,
        response_style: str,
        model_input: str,
        profile_context: str,
    ) -> Any:
        if intent_category == "agent_task":
            agent_res = services.agent_mode.run(
                text=text,
                workspace=workspace,
                model=model,
                profile_context=profile_context,
                memory_context="" if response_mode == "decision" else merged_memory,
                response_style=response_style,
            )
            return agent_res.final
        return services.model.run_action(
            model_input,
            workspace=workspace,
            model=model,
            history=history,
            profile_context=profile_context,
            memory_context="" if response_mode == "decision" else merged_memory,
            response_style=response_style,
            route_name="action",
        )
