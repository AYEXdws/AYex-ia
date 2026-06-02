from __future__ import annotations

import re
from dataclasses import dataclass


PATCH_APPROVAL_CREATE_SCOPE = "patch.approval_create"
PATCH_ID_PATTERN = re.compile(r"\bpatch_[a-fA-F0-9]{16,64}\b")


@dataclass(frozen=True)
class PatchApprovalRequest:
    matched: bool
    patch_id: str = ""
    reason: str = ""


def parse_patch_approval_request(text: str) -> PatchApprovalRequest:
    raw = str(text or "").strip()
    low = _normalize(raw)
    patch_ids = PATCH_ID_PATTERN.findall(raw)
    if len(patch_ids) > 1:
        return PatchApprovalRequest(False, reason="multiple_patch_ids")
    if _looks_like_direct_apply_without_approval(low):
        return PatchApprovalRequest(False, reason="direct_patch_apply_not_approval_create")
    if not _has_explicit_approval_create_intent(low):
        return PatchApprovalRequest(False, reason="missing_explicit_patch_approval_intent")
    if len(patch_ids) != 1:
        if "patch" in low:
            return PatchApprovalRequest(False, reason="patch_id_missing_or_malformed")
        return PatchApprovalRequest(False, reason="patch_id_missing")
    return PatchApprovalRequest(True, patch_id=patch_ids[0], reason="explicit_patch_apply_approval_creation")


def is_patch_approval_create_request(text: str) -> bool:
    return parse_patch_approval_request(text).matched


def is_patch_approval_create_intent(text: str) -> bool:
    low = _normalize(str(text or ""))
    return _has_explicit_approval_create_intent(low) and not _looks_like_direct_apply_without_approval(low)


def patch_binding_summary(binding: dict | None) -> dict:
    data = binding if isinstance(binding, dict) else {}
    targets = data.get("targets") if isinstance(data.get("targets"), list) else []
    return {
        "patch_binding_version": str(data.get("patch_binding_version") or ""),
        "approval_patch_id": str(data.get("patch_id") or ""),
        "approval_patch_sha256": str(data.get("patch_sha256") or ""),
        "approval_apply_payload_sha256": str(data.get("apply_payload_sha256") or ""),
        "approval_patch_targets": [str((target if isinstance(target, dict) else {}).get("path") or "") for target in targets],
    }


def _has_explicit_approval_create_intent(low: str) -> bool:
    if "patch" not in low:
        return False
    english = (
        "approve patch" in low
        or "approval for patch" in low
        or "apply approval for patch" in low
        or "create apply approval for patch" in low
        or "create approval for patch" in low
    )
    turkish = (
        "apply approval olustur" in low
        or "approval olustur" in low
        or "onay olustur" in low
        or "apply onayi olustur" in low
    )
    return bool(english or turkish)


def _looks_like_direct_apply_without_approval(low: str) -> bool:
    if "patch" not in low:
        return False
    if "approval" in low or "approve" in low or "onay" in low:
        return False
    return "apply patch" in low or low.startswith("apply ") or "patch uygula" in low or "uygula" in low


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
    out = out.replace("_", "_")
    out = re.sub(r"[^a-z0-9_./~-]+", " ", out)
    return " ".join(out.split())
