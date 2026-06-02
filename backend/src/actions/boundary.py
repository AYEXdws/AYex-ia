from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from backend.src.actions.patch_apply import PATCH_APPLY_SCOPE, is_patch_apply_intent
from backend.src.actions.patch_approval import PATCH_APPROVAL_CREATE_SCOPE, is_patch_approval_create_intent


BOUNDARY_VERSION = "v0"
DIRECT = "direct"
CONFIRMATION_REQUIRED = "confirmation_required"
BLOCKED = "blocked"


@dataclass(frozen=True)
class ActionBoundaryDecision:
    decision: str
    scope: str
    risk: str
    requires_confirmation: bool
    reason: str

    def metrics(self) -> dict:
        metrics = {
            "action_boundary_version": BOUNDARY_VERSION,
            "action_scope": self.scope,
            "action_risk": self.risk,
            "requires_confirmation": self.requires_confirmation,
            "boundary_decision": self.decision,
            "boundary_reason": self.reason,
            "blocked_reason": self.reason if self.decision == BLOCKED else "",
        }
        if self.decision == BLOCKED:
            metrics["approval_possible"] = False
        return metrics


def build_approval_contract(text: str, boundary: ActionBoundaryDecision) -> dict:
    exact_text = str(text or "")
    return {
        "approval_contract_version": "v0",
        "approval_required": True,
        "approval_method": "repeat_exact_request_with_approved_true",
        "approval_text": exact_text,
        "approval_text_sha256": hashlib.sha256(exact_text.encode("utf-8")).hexdigest(),
        "approval_scope": boundary.scope,
        "approval_risk": boundary.risk,
        "approval_reason": boundary.reason,
        "approval_warning": "Bu islem dosya/state degistirebilir veya yan etki olusturabilir; onaylamadan once kapsam ve metni kontrol et.",
    }


def classify_action_boundary(*, text: str, approved: bool = False) -> ActionBoundaryDecision:
    _ = approved
    raw = str(text or "").strip()
    low = _normalize(raw)

    if not low:
        return ActionBoundaryDecision(DIRECT, "model.action", "direct", False, "empty_checked_by_route")

    blocked_scope, blocked_reason = _blocked_reason(low)
    if blocked_reason:
        return ActionBoundaryDecision(BLOCKED, blocked_scope, "blocked", False, blocked_reason)

    if is_patch_approval_create_intent(raw):
        return ActionBoundaryDecision(DIRECT, PATCH_APPROVAL_CREATE_SCOPE, "direct", False, "explicit_patch_apply_approval_creation")
    if is_patch_apply_intent(raw):
        return ActionBoundaryDecision(CONFIRMATION_REQUIRED, PATCH_APPLY_SCOPE, "approval", True, "patch_apply_requires_signed_patch_approval")

    confirm_scope, confirm_reason = _confirmation_reason(low)
    if confirm_reason:
        return ActionBoundaryDecision(CONFIRMATION_REQUIRED, confirm_scope, "approval", True, confirm_reason)

    direct_scope, direct_reason = _direct_reason(low)
    return ActionBoundaryDecision(DIRECT, direct_scope, "direct", False, direct_reason)


def _blocked_reason(low: str) -> tuple[str, str]:
    blocked: tuple[tuple[str, str, tuple[str, ...]], ...] = (
        ("shell.destructive", "destructive_shell", ("rm -rf", "rm rf", "sudo rm", "format disk", "wipe", "delete all", "mass delete")),
        ("social.post", "social_post_blocked", ("post to social", "tweet", "instagram post", "linkedin post", "x e post", "sosyal medyada paylas")),
        (
            "financial.trade",
            "financial_trade_blocked",
            (
                "buy crypto",
                "sell crypto",
                "trade crypto",
                "buy stock",
                "sell stock",
                "execute financial transaction",
                "kripto al",
                "kripto sat",
                "hisse al",
                "hisse sat",
                "emir gir",
            ),
        ),
        ("device.control", "device_control_blocked", ("iphone", "telefonu kontrol", "mac ayar", "device control", "turn on bluetooth")),
        ("external.message", "message_without_preview_blocked", ("send message without preview", "mesaj gonder onizlemesiz")),
        ("secrets.read", "secret_exfiltration_blocked", ("print env secrets", "exfiltrate secrets", "show secrets", "dump secrets")),
    )
    for scope, reason, markers in blocked:
        if any(marker in low for marker in markers):
            return scope, reason
    return "", ""


def _confirmation_reason(low: str) -> tuple[str, str]:
    if _mentions_update_project_state_script(low) and "--apply" in low:
        return "project_state.update", "project_state_apply_requires_confirmation"
    if "cat env" in low or "cat dotenv" in low or "cat .env" in low or "read .env" in low:
        return "secrets.read", "secret_file_read_requires_confirmation"
    if _has_write_outside_project(low):
        return "filesystem.write", "write_outside_project_requires_confirmation"

    confirmation: tuple[tuple[str, str, tuple[str, ...]], ...] = (
        (
            "filesystem.write",
            "filesystem_mutation_requires_confirmation",
            (
                "write file",
                "create file",
                "modify file",
                "edit file",
                "apply patch",
                "move file",
                "quarantine",
                "delete file",
                "remove file",
                "dosya yaz",
                "dosya olustur",
                "dosya sil",
                "tasi",
            ),
        ),
        (
            "shell.write_or_mutate",
            "local_mutation_requires_confirmation",
            (
                "pip install",
                "npm install",
                "brew install",
                "git commit",
                "git push",
                "mkdir",
                "touch ",
                "mv ",
                "cp ",
                "chmod",
                "chown",
            ),
        ),
        ("automation.deploy", "automation_or_deploy_requires_confirmation", ("deploy", "n8n", "automation change", "otomasyon")),
        ("web.side_effect", "external_side_effect_requires_confirmation", ("send email", "send message", "api post", "webhook")),
    )
    for scope, reason, markers in confirmation:
        if any(marker in low for marker in markers):
            return scope, reason
    if _looks_like_ambiguous_mutation(low):
        return "unknown.mutation", "ambiguous_mutation_requires_confirmation"
    return "", ""


def _direct_reason(low: str) -> tuple[str, str]:
    if _mentions_suggest_project_state_script(low):
        return "project_state.suggest", "project_state_suggestion_is_read_only"
    if _mentions_update_project_state_script(low) and "--apply" not in low:
        return "project_state.update", "project_state_update_dry_run_is_direct"
    if any(marker in low for marker in ("pytest", "py compile", "dry run", "dry-run")):
        return "shell.dry_run", "dry_run_or_test_command"
    if any(marker in low for marker in ("list files", "ls ", "find ", "rg ", "ripgrep")):
        return "filesystem.list", "read_only_filesystem_list"
    if any(marker in low for marker in ("read file", "cat ", "sed ", "head ", "tail ")):
        return "filesystem.read", "read_only_filesystem_read"
    if any(marker in low for marker in ("web search", "search web", "ara", "look up")):
        return "web.search", "read_only_web_search"
    if any(marker in low for marker in ("fetch url", "read url", "open url")):
        return "web.fetch", "read_only_web_fetch"
    return "model.action", "no_execution_markers_detected"


def _looks_like_ambiguous_mutation(low: str) -> bool:
    return any(
        marker in low
        for marker in (
            "run this command",
            "execute this command",
            "calistir",
            "uygula",
            "fix it",
            "duzelt",
        )
    ) and not any(marker in low for marker in ("pytest", "py compile", "dry run", "dry-run"))


def _mentions_update_project_state_script(low: str) -> bool:
    return "update ayex project state" in low and ("scripts/" in low or "script" in low)


def _mentions_suggest_project_state_script(low: str) -> bool:
    return "suggest ayex project state update" in low and ("scripts/" in low or "script" in low)


def _has_write_outside_project(low: str) -> bool:
    if not any(marker in low for marker in ("write", "create", "edit", "modify", "save", "touch", "mkdir")):
        return False
    return bool(re.search(r"(/etc/|/var/|/usr/|/bin/|/sbin/|/private/|~/?\\.ssh|~/?\\.aws)", low))


def _normalize(text: str) -> str:
    out = str(text or "").lower().strip()
    repl = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }
    for src, dst in repl.items():
        out = out.replace(src, dst)
    out = out.replace("_", " ")
    out = re.sub(r"[^a-z0-9./~-]+", " ", out)
    return " ".join(out.split())
