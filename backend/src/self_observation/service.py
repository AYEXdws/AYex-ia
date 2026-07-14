from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from backend.src.self_observation.model_agents import ArchitectAgent, ReaderAgent
from backend.src.self_observation.repo_scanner import (
    MAX_FILES,
    build_architect_review,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
    scan_files,
)


_SENSITIVE_VALUE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|"
    r"password\s*[:=]|secret\s*[:=]|credential\s*[:=]|"
    r"-----begin [a-z ]*private key-----)"
)
_FORBIDDEN_PATH_PARTS = {".ayex", ".git", ".venv", "node_modules", "__pycache__"}
_SCAN_COUNT_KEYS = (
    "files_seen",
    "files_indexed",
    "bytes_read",
    "max_files",
    "max_bytes",
    "elapsed_ms",
    "max_duration_ms",
)


def _utc_now() -> str:
    return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")


class RepoObservationError(ValueError):
    def __init__(self, code: str, *, status_code: int = 409):
        self.code = str(code or "repo_observation_unavailable")
        self.status_code = int(status_code)
        super().__init__(self.code)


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
        before = self._capture_repo_state()
        repo = dict(before.get("repo") or {})
        partial_reasons = list(before.get("partial_reasons") or [])

        readers: dict[str, Any] = {}
        try:
            readers = dict(build_reader_summaries(self.project_root, limit=limit) or {})
        except Exception:
            partial_reasons.append("reader_stage_unavailable")

        architect: dict[str, Any] = {}
        try:
            architect = dict(build_architect_review(self.project_root) or {})
        except Exception:
            partial_reasons.append("architect_stage_unavailable")

        model = self.model_runner if use_model else None
        reader_items = [
            self._reason_reader_item(item, model=model)
            for item in list(readers.get("items") or [])[:limit]
            if isinstance(item, dict)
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
                "area_counts": self._safe_counts(repo.get("area_counts")),
                "risk_flags": self._safe_text_list(repo.get("risk_flags"), limit=10, max_chars=240),
            }
        )
        risks = self._safe_text_list(repo.get("risk_flags"), limit=10, max_chars=240)
        scan_budget = self._scan_budget(repo, before)
        reader_scan = dict(readers.get("scan") or {}) if isinstance(readers.get("scan"), dict) else {}
        partial_reasons.extend(self._safe_reason_list(reader_scan.get("partial_reasons")))
        reader_budget = self._scan_budget(readers, {})
        for key in _SCAN_COUNT_KEYS:
            scan_budget[key] = max(self._safe_int(scan_budget.get(key)), self._safe_int(reader_budget.get(key)))
        scan_budget["exhausted"] = bool(scan_budget["exhausted"] or reader_budget["exhausted"])
        scan_budget["truncated"] = bool(scan_budget["truncated"] or reader_budget["truncated"])
        if scan_budget["exhausted"]:
            partial_reasons.append("scan_budget_exhausted")
        if scan_budget["truncated"]:
            partial_reasons.append("scan_truncated")

        after = self._capture_repo_state()
        partial_reasons.extend(list(after.get("partial_reasons") or []))
        before_fingerprint = str(before.get("fingerprint") or "")
        after_fingerprint = str(after.get("fingerprint") or "")
        if before_fingerprint and after_fingerprint and before_fingerprint != after_fingerprint:
            partial_reasons.append("repo_changed_during_observation")
        partial_reasons = self._safe_reason_list(partial_reasons)
        fingerprint = before_fingerprint or after_fingerprint or self._unavailable_fingerprint()
        freshness_status = "partial" if partial_reasons else "fresh"
        freshness_reason = partial_reasons[0] if partial_reasons else "repo_fingerprint_captured"

        result = {
            "freshness_status": freshness_status,
            "freshness_reason": freshness_reason,
            "freshness_checked_at": _utc_now(),
            "fingerprint_matches": True if freshness_status == "fresh" else None,
            "partial": bool(partial_reasons),
            "partial_reasons": partial_reasons,
            "scan_budget": scan_budget,
            "total_files_indexed": self._safe_int(repo.get("total_files_indexed")),
            "central_files_count": len(list(repo.get("central_files") or [])),
            "reader_summary_count": self._safe_int(readers.get("summary_count")),
            "risk_count": len(risks),
            "area_counts": self._safe_counts(repo.get("area_counts")),
            "risk_flags": risks,
            "architecture_label": self._safe_text(architect.get("architecture_label"), 80, "unknown"),
            "strongest_layer": self._safe_text(architect.get("strongest_layer"), 240),
            "weakest_layer": self._safe_text(architect.get("weakest_layer"), 240),
            "next_architecture_move": self._safe_text(architect_reasoning.get("recommended_change"), 320),
            "risk_level": self._safe_text(architect_reasoning.get("risk_level"), 24, "unknown"),
            "architect_reasoning_mode": self._safe_text(
                architect_reasoning.get("mode"), 40, "deterministic_fallback"
            ),
            "architect_why": self._safe_text(architect_reasoning.get("why"), 320),
            "reader_items": reader_items,
        }
        return self.state_store.create_repo_observation(
            repo_fingerprint=fingerprint,
            model_mode=("model_assisted_v1" if model is not None else "deterministic_reader_v1"),
            summary=self._safe_text(repo.get("summary"), 500, "Repository observation is partially available."),
            result=result,
            created_by=created_by,
            status="partial" if partial_reasons else "completed",
        )

    def latest(self) -> dict[str, Any] | None:
        row = self.state_store.latest_repo_observation()
        return self._with_current_freshness(row) if row else None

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
            raise RepoObservationError("repo_observation_not_found", status_code=404)
        checked = self._with_current_freshness(observation)
        self._require_fresh(checked)

        try:
            candidates = list(build_self_edit_proposals(self.project_root).get("proposals") or [])
        except Exception as exc:
            raise RepoObservationError("self_change_proposal_unavailable", status_code=503) from exc

        rechecked = self._with_current_freshness(observation)
        self._require_fresh(rechecked)
        observation_result = dict(rechecked.get("result") or {})
        selected = self._select_candidate(
            candidates,
            focus=focus,
            observation_result=observation_result,
        )
        if not selected:
            raise RepoObservationError("self_change_proposal_unavailable", status_code=409)
        architect_direction = self._safe_text(
            observation_result.get("next_architecture_move"),
            700,
        )
        architect_why = self._safe_text(
            observation_result.get("architect_why"),
            500,
        )
        proposal = {
            "why_now": architect_why or self._safe_text(selected.get("why_now"), 500),
            "proposed_change_summary": architect_direction
            or self._safe_text(selected.get("proposed_change_summary"), 700),
            "affected_files": self._safe_paths(selected.get("affected_files")),
            "verification_plan": self._safe_text_list(
                selected.get("verification_plan"), limit=12, max_chars=320
            ),
            "observation_freshness_status": "fresh",
            "requires_user_approval": True,
            "apply_allowed": False,
            "patch_content_included": False,
        }
        return self.state_store.create_self_change_proposal(
            observation_id=str(observation["id"]),
            title=self._safe_text(selected.get("title"), 160, "Self-improvement proposal"),
            intent=self._safe_text(selected.get("intent"), 80, "repo_stabilization"),
            risk_level=self._safe_text(selected.get("risk_level"), 24, "medium"),
            proposal=proposal,
            created_by=created_by,
        )

    def _capture_repo_state(self) -> dict[str, Any]:
        try:
            repo = dict(build_repo_map(self.project_root) or {})
            observed_files = list(scan_files(self.project_root) or [])
        except Exception:
            return {
                "repo": {},
                "fingerprint": "",
                "partial_reasons": ["repo_metadata_unavailable"],
                "files_indexed": 0,
            }

        file_metadata: list[tuple[str, int, int, str, str]] = []
        metadata_failures = 0
        for item in observed_files:
            rel = str(getattr(item, "path", "") or "")
            safe_rel = self._safe_relative_path(rel)
            if not safe_rel:
                continue
            area = str(getattr(item, "area", "") or "")[:40]
            kind = str(getattr(item, "kind", "") or "")[:40]
            if area in {"runtime", "generated", "local_artifact"} or kind in {"database", "log"}:
                continue
            if Path(safe_rel).suffix.lower() in {".db", ".sqlite", ".sqlite3", ".log"}:
                continue
            path = self.project_root / safe_rel
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                stat = path.stat()
            except OSError:
                metadata_failures += 1
                continue
            file_metadata.append(
                (
                    safe_rel,
                    max(0, int(stat.st_size)),
                    max(0, int(stat.st_mtime_ns)),
                    area,
                    kind,
                )
            )
        file_metadata.sort()
        partial_reasons: list[str] = []
        if metadata_failures:
            partial_reasons.append("file_metadata_partially_unavailable")
        scanner_scan = dict(repo.get("scan") or {}) if isinstance(repo.get("scan"), dict) else {}
        partial_reasons.extend(self._safe_reason_list(scanner_scan.get("partial_reasons")))
        scan_budget = self._scan_budget(repo, {"files_indexed": len(file_metadata)})
        if scan_budget["exhausted"]:
            partial_reasons.append("scan_budget_exhausted")
        if scan_budget["truncated"]:
            partial_reasons.append("scan_truncated")
        payload = {
            "version": "repo_fingerprint_v2",
            "git": self._git_metadata(),
            "scanner_git": self._safe_git_metadata(repo.get("git")),
            "files": file_metadata,
            "area_counts": self._safe_counts(repo.get("area_counts")),
            "total_files_indexed": self._safe_int(repo.get("total_files_indexed")),
        }
        encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return {
            "repo": repo,
            "fingerprint": hashlib.sha256(encoded).hexdigest(),
            "partial_reasons": self._safe_reason_list(partial_reasons),
            "files_indexed": len(file_metadata),
        }

    def _with_current_freshness(self, row: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(row)
        result = dict(enriched.get("result") or {})
        observed_partial = bool(result.get("partial")) or str(result.get("freshness_status") or "") == "partial"
        current = self._capture_repo_state()
        current_fingerprint = str(current.get("fingerprint") or "")
        if not current_fingerprint:
            result.update(
                {
                    "freshness_status": "unknown",
                    "freshness_reason": "current_repo_metadata_unavailable",
                    "fingerprint_matches": None,
                    "freshness_checked_at": _utc_now(),
                }
            )
        elif current_fingerprint != str(enriched.get("repo_fingerprint") or ""):
            result.update(
                {
                    "freshness_status": "stale",
                    "freshness_reason": "repo_changed_since_observation",
                    "fingerprint_matches": False,
                    "freshness_checked_at": _utc_now(),
                }
            )
        elif observed_partial:
            result.update(
                {
                    "freshness_status": "partial",
                    "freshness_reason": self._safe_reason(
                        result.get("freshness_reason"), "observation_was_partial"
                    ),
                    "fingerprint_matches": True,
                    "freshness_checked_at": _utc_now(),
                }
            )
        elif current.get("partial_reasons"):
            result.update(
                {
                    "freshness_status": "unknown",
                    "freshness_reason": "current_repo_metadata_unavailable",
                    "fingerprint_matches": None,
                    "freshness_checked_at": _utc_now(),
                }
            )
        else:
            result.update(
                {
                    "freshness_status": "fresh",
                    "freshness_reason": "repo_fingerprint_matches",
                    "fingerprint_matches": True,
                    "freshness_checked_at": _utc_now(),
                }
            )
        enriched["result"] = result
        return enriched

    @staticmethod
    def _require_fresh(observation: dict[str, Any]) -> None:
        status = str(dict(observation.get("result") or {}).get("freshness_status") or "unknown")
        if status == "fresh":
            return
        status_codes = {"partial": 409, "stale": 409, "unknown": 503}
        raise RepoObservationError(
            f"repo_observation_{status}",
            status_code=status_codes.get(status, 409),
        )

    @staticmethod
    def _reason_reader_item(
        item: dict[str, Any],
        *,
        model: Callable[[str], str] | None,
    ) -> dict[str, Any]:
        reasoning = ReaderAgent(model=model).run(item)
        return {
            "path": RepoObservationService._safe_relative_path(item.get("path")),
            "purpose": RepoObservationService._safe_text(reasoning.get("purpose"), 320),
            "risks": RepoObservationService._safe_text_list(reasoning.get("risks"), limit=6, max_chars=160),
            "change_sensitivity": RepoObservationService._safe_text(
                reasoning.get("change_sensitivity"), 24, "unknown"
            ),
            "confidence": RepoObservationService._safe_text(reasoning.get("confidence"), 24, "unknown"),
            "reasoning_mode": RepoObservationService._safe_text(
                reasoning.get("mode"), 40, "deterministic_fallback"
            ),
        }

    @staticmethod
    def _select_candidate(
        candidates: list[dict[str, Any]],
        *,
        focus: str,
        observation_result: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        clean_focus = " ".join(str(focus or "").lower().split())[:160]
        if clean_focus:
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                haystack = " ".join(
                    str(candidate.get(key) or "")
                    for key in ("title", "intent", "why_now", "proposed_change_summary")
                ).lower()
                if all(token in haystack for token in clean_focus.split()):
                    return candidate

        architecture = dict(observation_result or {})
        context = " ".join(
            str(architecture.get(key) or "")
            for key in (
                "next_architecture_move",
                "weakest_layer",
                "architect_why",
                "risk_level",
            )
        ).lower()
        context_tokens = {
            token
            for token in re.findall(r"[a-z0-9çğıöşü_-]{4,}", context)
            if token not in {"için", "önce", "sonra", "with", "from", "that", "this"}
        }

        ranked: list[tuple[int, int, dict[str, Any]]] = []
        for index, candidate in enumerate(candidates):
            if not isinstance(candidate, dict):
                continue
            haystack = " ".join(
                str(candidate.get(key) or "")
                for key in ("title", "intent", "why_now", "proposed_change_summary")
            ).lower()
            score = sum(1 for token in context_tokens if token in haystack)
            ranked.append((score, -index, candidate))
        if not ranked:
            return None
        return max(ranked, key=lambda item: (item[0], item[1]))[2]

    def _git_metadata(self) -> dict[str, str]:
        return {
            "head_digest": self._git_digest(["rev-parse", "--verify", "HEAD"]),
            "branch_digest": self._git_digest(["symbolic-ref", "--quiet", "--short", "HEAD"]),
            "status_digest": self._git_digest(["status", "--porcelain=v1", "-z", "--untracked-files=all"]),
        }

    def _git_digest(self, args: list[str]) -> str:
        try:
            completed = subprocess.run(
                ["git", "-C", str(self.project_root), *args],
                check=False,
                capture_output=True,
                timeout=4,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
        if completed.returncode != 0:
            return ""
        return hashlib.sha256(bytes(completed.stdout)).hexdigest()

    @staticmethod
    def _safe_git_metadata(value: Any) -> dict[str, Any]:
        source = dict(value) if isinstance(value, dict) else {}
        return {
            "branch": RepoObservationService._safe_text(source.get("branch"), 120),
            "changed_count": RepoObservationService._safe_int(source.get("changed_count")),
            "working_tree_state": RepoObservationService._safe_text(
                source.get("working_tree_state"), 16, "unknown"
            ),
            "status_counts": RepoObservationService._safe_counts(source.get("status_counts")),
            "changed_areas": RepoObservationService._safe_counts(source.get("changed_areas")),
        }

    @staticmethod
    def _scan_budget(repo: Any, capture: Any) -> dict[str, Any]:
        repo_data = dict(repo) if isinstance(repo, dict) else {}
        capture_data = dict(capture) if isinstance(capture, dict) else {}
        scan = dict(repo_data.get("scan") or {}) if isinstance(repo_data.get("scan"), dict) else {}
        nested_budget = dict(scan.get("budget") or {}) if isinstance(scan.get("budget"), dict) else {}
        nested_usage = dict(scan.get("usage") or {}) if isinstance(scan.get("usage"), dict) else {}
        sources = [
            repo_data.get("scan_budget"),
            repo_data.get("budget"),
            repo_data.get("scan_metadata"),
            repo_data.get("budget_metadata"),
        ]
        raw = next((dict(item) for item in sources if isinstance(item, dict)), {})
        raw = {**nested_budget, **nested_usage, **raw}
        if "max_total_bytes" in raw and "max_bytes" not in raw:
            raw["max_bytes"] = raw.get("max_total_bytes")
        normalized = {key: RepoObservationService._safe_int(raw.get(key)) for key in _SCAN_COUNT_KEYS}
        normalized["files_indexed"] = normalized["files_indexed"] or RepoObservationService._safe_int(
            capture_data.get("files_indexed") or repo_data.get("total_files_indexed")
        )
        exhausted = any(
            bool(raw.get(key))
            for key in ("exhausted", "budget_exhausted", "file_budget_exhausted", "byte_budget_exhausted")
        )
        scanner_partial = bool(repo_data.get("partial")) or bool(scan.get("partial"))
        reasons = set(RepoObservationService._safe_reason_list(scan.get("partial_reasons")))
        exhausted = exhausted or bool(
            reasons & {"duration_limit", "file_count_limit", "total_byte_limit", "per_file_byte_limit"}
        )
        truncated = scanner_partial or any(
            bool(raw.get(key)) for key in ("truncated", "partial", "scan_truncated")
        )
        if normalized["files_indexed"] >= MAX_FILES:
            exhausted = True
            truncated = True
        normalized["exhausted"] = exhausted
        normalized["truncated"] = truncated
        return normalized

    def _safe_paths(self, values: Any) -> list[str]:
        result: list[str] = []
        for value in list(values or [])[:24]:
            rel = self._safe_relative_path(value)
            if rel and rel not in result:
                result.append(rel)
            if len(result) >= 12:
                break
        return result

    @staticmethod
    def _safe_relative_path(value: Any) -> str:
        raw = str(value or "").strip().replace("\\", "/")
        if not raw or raw.startswith("/"):
            return ""
        path = Path(raw)
        if ".." in path.parts or any(part in _FORBIDDEN_PATH_PARTS for part in path.parts):
            return ""
        if path.name == ".env" or path.name.startswith(".env."):
            return ""
        return path.as_posix()[:240]

    @staticmethod
    def _safe_counts(value: Any) -> dict[str, int]:
        source = dict(value) if isinstance(value, dict) else {}
        output: dict[str, int] = {}
        for key, count in list(source.items())[:40]:
            clean_key = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(key or ""))[:40]
            if clean_key:
                output[clean_key] = RepoObservationService._safe_int(count)
        return output

    @staticmethod
    def _safe_int(value: Any) -> int:
        try:
            return max(0, int(value or 0))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _safe_text(value: Any, max_chars: int, default: str = "") -> str:
        text = " ".join(str(value or "").split())[:max_chars]
        if not text:
            return default
        if _SENSITIVE_VALUE_RE.search(text):
            return "sensitive-looking value detected"
        return text

    @staticmethod
    def _safe_text_list(values: Any, *, limit: int, max_chars: int) -> list[str]:
        return [
            RepoObservationService._safe_text(value, max_chars)
            for value in list(values or [])[:limit]
            if RepoObservationService._safe_text(value, max_chars)
        ]

    @staticmethod
    def _safe_reason(value: Any, default: str) -> str:
        clean = re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower()).strip("_")[:80]
        return clean or default

    @staticmethod
    def _safe_reason_list(values: Any) -> list[str]:
        output: list[str] = []
        for value in list(values or []):
            reason = RepoObservationService._safe_reason(value, "")
            if reason and reason not in output:
                output.append(reason)
            if len(output) >= 12:
                break
        return output

    @staticmethod
    def _unavailable_fingerprint() -> str:
        return hashlib.sha256(b"repo_fingerprint_unavailable_v2").hexdigest()
