from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from backend.src.self_observation.model_agents import ArchitectAgent, ReaderAgent

from backend.src.self_observation.repo_scanner import (
    build_architect_review,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
)


class RepoObservationError(ValueError):
    pass


class RepoObservationService:
    def __init__(
        self,
        *,
        state_store: Any,
        project_root: str | Path,
        model_runner: Callable[[str], str] | None = None,
    ):
        self.state_store = state_store
        self.project_root = Path(project_root).resolve()
        self.model_runner = model_runner if callable(model_runner) else None

    def observe(
        self,
        *,
        max_reader_summaries: int = 8,
        use_model: bool = False,
        created_by: str = "operator",
    ) -> dict[str, Any]:
        limit = max(1, min(12, int(max_reader_summaries or 8)))
        repo = build_repo_map(self.project_root)
        readers = build_reader_summaries(self.project_root, limit=limit)
        architect = build_architect_review(self.project_root)
        model = self.model_runner if use_model else None
        reader_items = [
            self._reason_reader_item(item, model=model)
            for item in list(readers.get("items") or [])[:limit]
        ]
        architect_reasoning = ArchitectAgent(model=model).run(
            {
                "system_state": str(architect.get("architecture_summary") or ""),
                "top_risk": str(architect.get("biggest_risk") or ""),
                "next_architecture_move": str(architect.get("next_architecture_move") or ""),
                "strongest_layer": str(architect.get("strongest_layer") or ""),
                "weakest_layer": str(architect.get("weakest_layer") or ""),
                "risk_level": str(architect.get("risk_level") or "unknown"),
                "total_files_indexed": int(repo.get("total_files_indexed") or 0),
                "central_files_count": len(list(repo.get("central_files") or [])),
                "reader_summary_count": int(readers.get("summary_count") or 0),
                "changed_count": int(dict(repo.get("git") or {}).get("changed_count") or 0),
                "area_counts": dict(repo.get("area_counts") or {}),
                "risk_flags": list(repo.get("risk_flags") or []),
            }
        )
        central_count = len(list(repo.get("central_files") or []))
        risks = [str(item)[:240] for item in list(repo.get("risk_flags") or [])[:10]]
        result = {
            "total_files_indexed": int(repo.get("total_files_indexed") or 0),
            "central_files_count": central_count,
            "reader_summary_count": int(readers.get("summary_count") or 0),
            "risk_count": len(risks),
            "area_counts": dict(repo.get("area_counts") or {}),
            "risk_flags": risks,
            "architecture_label": str(architect.get("architecture_label") or "unknown")[:80],
            "strongest_layer": str(architect.get("strongest_layer") or "")[:240],
            "weakest_layer": str(architect.get("weakest_layer") or "")[:240],
            "next_architecture_move": str(architect_reasoning.get("recommended_change") or "")[:320],
            "risk_level": str(architect_reasoning.get("risk_level") or "unknown")[:24],
            "architect_reasoning_mode": str(architect_reasoning.get("mode") or "deterministic_fallback")[:40],
            "architect_why": str(architect_reasoning.get("why") or "")[:320],
            "reader_items": reader_items,
        }
        fingerprint = self._fingerprint(repo=repo, result=result)
        return self.state_store.create_repo_observation(
            repo_fingerprint=fingerprint,
            model_mode=("model_assisted_v1" if model is not None else "deterministic_reader_v1"),
            summary=str(repo.get("summary") or "Repository observation completed.")[:500],
            result=result,
            created_by=created_by,
        )

    def latest(self) -> dict[str, Any] | None:
        return self.state_store.latest_repo_observation()

    def propose_change(
        self,
        *,
        observation_id: str = "",
        focus: str = "",
        created_by: str = "operator",
    ) -> dict[str, Any]:
        observation = (
            self.state_store.get_repo_observation(observation_id)
            if observation_id
            else self.state_store.latest_repo_observation()
        )
        if not observation:
            observation = self.observe(created_by=created_by)
        candidates = list(build_self_edit_proposals(self.project_root).get("proposals") or [])
        selected = self._select_candidate(candidates, focus=focus)
        if not selected:
            raise RepoObservationError("self_change_proposal_unavailable")
        proposal = {
            "why_now": str(selected.get("why_now") or "")[:500],
            "proposed_change_summary": str(selected.get("proposed_change_summary") or "")[:700],
            "affected_files": [str(path)[:240] for path in list(selected.get("affected_files") or [])[:12]],
            "verification_plan": [str(step)[:320] for step in list(selected.get("verification_plan") or [])[:12]],
            "requires_user_approval": True,
            "apply_allowed": False,
            "patch_content_included": False,
        }
        return self.state_store.create_self_change_proposal(
            observation_id=str(observation["id"]),
            title=str(selected.get("title") or "Self-improvement proposal")[:160],
            intent=str(selected.get("intent") or "repo_stabilization")[:80],
            risk_level=str(selected.get("risk_level") or "medium")[:24],
            proposal=proposal,
            created_by=created_by,
        )

    @staticmethod
    def _reason_reader_item(
        item: dict[str, Any],
        *,
        model: Callable[[str], str] | None,
    ) -> dict[str, Any]:
        reasoning = ReaderAgent(model=model).run(item)
        return {
            "path": str(item.get("path") or "")[:240],
            "purpose": str(reasoning.get("purpose") or "")[:320],
            "risks": [str(risk)[:160] for risk in list(reasoning.get("risks") or [])[:6]],
            "change_sensitivity": str(reasoning.get("change_sensitivity") or "unknown")[:24],
            "confidence": str(reasoning.get("confidence") or "unknown")[:24],
            "reasoning_mode": str(reasoning.get("mode") or "deterministic_fallback")[:40],
        }

    @staticmethod
    def _select_candidate(candidates: list[dict[str, Any]], *, focus: str) -> dict[str, Any] | None:
        clean_focus = " ".join(str(focus or "").lower().split())[:160]
        if clean_focus:
            for candidate in candidates:
                haystack = " ".join(
                    str(candidate.get(key) or "") for key in ("title", "intent", "why_now", "proposed_change_summary")
                ).lower()
                if all(token in haystack for token in clean_focus.split()):
                    return candidate
        return candidates[0] if candidates else None

    @staticmethod
    def _fingerprint(*, repo: dict[str, Any], result: dict[str, Any]) -> str:
        git = dict(repo.get("git") or {})
        payload = {
            "branch": str(git.get("branch") or ""),
            "changed_count": int(git.get("changed_count") or 0),
            "area_counts": result["area_counts"],
            "total_files_indexed": result["total_files_indexed"],
            "reader_summary_count": result["reader_summary_count"],
        }
        encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()
