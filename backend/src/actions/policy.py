from __future__ import annotations

from pathlib import Path
from typing import Any


class ActionPolicyService:
    SUPPORTED_ACTION_TYPES = {
        "filesystem.read": "filesystem.read",
        "filesystem.list": "filesystem.list",
        "filesystem.write": "filesystem.write",
        "web.fetch": "web.fetch",
        "web.search": "web.search",
    }
    DEFAULT_GRANTS = (
        {"scope": "filesystem.read", "level": "direct", "granted": True, "requires_approval": False},
        {"scope": "filesystem.list", "level": "direct", "granted": True, "requires_approval": False},
        {"scope": "filesystem.write", "level": "approval", "granted": True, "requires_approval": True},
        {"scope": "web.fetch", "level": "direct", "granted": True, "requires_approval": False},
        {"scope": "web.search", "level": "direct", "granted": True, "requires_approval": False},
    )

    def __init__(self, *, state_store: Any, tools: Any, execution_enabled: bool = False):
        self.state_store = state_store
        self.tools = tools
        self.execution_enabled = bool(execution_enabled)
        for row in self.DEFAULT_GRANTS:
            self.state_store.upsert_permission_grant(**row)

    def list_grants(self) -> list[dict[str, Any]]:
        return self.state_store.list_permission_grants()

    def check(self, scope: str, *, approved: bool = False) -> dict[str, Any]:
        grant = self.state_store.get_permission_grant(scope)
        if not grant or not grant.get("granted"):
            return {"allowed": False, "requires_approval": False, "scope": scope, "reason": "scope_denied", "grant": grant}
        if scope == "filesystem.write":
            return {
                "allowed": False,
                "requires_approval": True,
                "scope": scope,
                "reason": "use_approval_bound_action_proposal",
                "grant": grant,
            }
        requires_approval = bool(grant.get("requires_approval"))
        if requires_approval and not approved:
            return {"allowed": False, "requires_approval": True, "scope": scope, "reason": "approval_required", "grant": grant}
        return {"allowed": True, "requires_approval": False, "scope": scope, "reason": "ok", "grant": grant}

    def execute(
        self,
        *,
        action_type: str,
        target: str = "",
        content: str = "",
        approved: bool = False,
    ) -> dict[str, Any]:
        scope = self._scope_for_action(action_type)
        if scope is None:
            return self._blocked_execution(
                action_type=action_type,
                scope="legacy.action",
                reason="action_type_not_allowed",
            )
        if not self.execution_enabled:
            return self._blocked_execution(
                action_type=action_type,
                scope=scope,
                reason="action_execution_not_available",
            )
        decision = self.check(scope, approved=approved)
        if not decision["allowed"]:
            self.state_store.append_action_audit(
                action_type=action_type,
                target=target,
                scope=scope,
                status="blocked",
                approval_state="required" if decision["requires_approval"] else "denied",
                summary=decision["reason"],
                metadata={"target": target},
            )
            return {
                "status": "blocked",
                "scope": scope,
                "reason": decision["reason"],
                "requires_approval": decision["requires_approval"],
                "result": None,
            }

        result = self._perform(action_type=action_type, target=target, content=content)
        self.state_store.append_action_audit(
            action_type=action_type,
            target=target,
            scope=scope,
            status="ok" if result.get("ok") else "error",
            approval_state="approved" if approved else "direct",
            summary=str(result.get("summary") or "")[:240],
            metadata={"target": target, "action_type": action_type},
        )
        return {
            "status": "ok" if result.get("ok") else "error",
            "scope": scope,
            "reason": "ok" if result.get("ok") else "execution_error",
            "requires_approval": False,
            "result": result,
        }

    def _scope_for_action(self, action_type: str) -> str | None:
        return self.SUPPORTED_ACTION_TYPES.get(action_type)

    def _blocked_execution(self, *, action_type: str, scope: str, reason: str) -> dict[str, Any]:
        audit_action_type = action_type if action_type in self.SUPPORTED_ACTION_TYPES else "unsupported"
        self.state_store.append_action_audit(
            action_type=audit_action_type,
            target="",
            scope=scope,
            status="blocked",
            approval_state="denied",
            summary=reason,
            metadata={"compatibility_route": True},
        )
        return {
            "status": "blocked",
            "scope": scope,
            "reason": reason,
            "requires_approval": False,
            "result": None,
        }

    def _perform(self, *, action_type: str, target: str, content: str) -> dict[str, Any]:
        try:
            if action_type == "filesystem.read":
                path = Path(target).expanduser().resolve()
                text = path.read_text(encoding="utf-8")
                return {"ok": True, "summary": f"Dosya okundu: {path.name}", "data": {"path": str(path), "text": text[:4000]}}
            if action_type == "filesystem.list":
                path = Path(target or ".").expanduser().resolve()
                items = sorted([p.name for p in path.iterdir()][:100])
                return {"ok": True, "summary": f"Dizin listelendi: {path.name}", "data": {"path": str(path), "items": items}}
            if action_type == "filesystem.write":
                path = Path(target).expanduser().resolve()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                return {"ok": True, "summary": f"Dosya yazildi: {path.name}", "data": {"path": str(path), "bytes": len(content.encode('utf-8'))}}
            if action_type == "web.fetch":
                tool_result = self.tools.route_and_run(intent="url_read", text=target)
                return {"ok": bool(tool_result.has_data), "summary": tool_result.evidence_text()[:240] or "Web icerigi alindi.", "data": {"evidence": tool_result.evidence_text()}}
            if action_type == "web.search":
                tool_result = self.tools.route_and_run(intent="search", text=target or content)
                return {"ok": bool(tool_result.has_data), "summary": tool_result.evidence_text()[:240] or "Arama tamamlandi.", "data": {"evidence": tool_result.evidence_text()}}
            return {"ok": False, "summary": "action_type_not_allowed", "data": {}}
        except Exception as exc:
            return {"ok": False, "summary": str(exc), "data": {}}
