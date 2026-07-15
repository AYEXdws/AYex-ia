from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from backend.src.personal_state.service import personal_state_has_sensitive_value


_COMMAND_SOURCES = {
    "task": (
        r"(?:yeni\s+)?g[oö]revi?\s+(?:ekle|olu[sş]tur|planla)",
        r"(?:add|create|plan|schedule)\s+(?:(?:a\s+new|a|new)\s+)?task",
    ),
    "goal": (
        r"(?:yeni\s+)?hedefi?\s+(?:ekle|olu[sş]tur|belirle|koy|planla)",
        r"(?:add|create|set|plan)\s+(?:(?:a\s+new|a|new)\s+)?goal",
    ),
    "routine": (
        r"(?:yeni\s+)?rutini?\s+(?:ekle|olu[sş]tur|planla|programla)",
        r"(?:add|create|plan|schedule)\s+(?:(?:a\s+new|a|new)\s+)?routine",
    ),
}
_COMMAND_PATTERNS = tuple(
    (
        item_type,
        re.compile(
            rf"^\s*(?:(?:lütfen|lutfen|please)\s+)?(?:{'|'.join(sources)})"
            r"\s*(?:(?P<separator>:|[-–—])\s*(?P<title>.*))?\s*$",
            re.IGNORECASE,
        ),
    )
    for item_type, sources in _COMMAND_SOURCES.items()
)
_EMBEDDED_COMMAND_RE = re.compile(
    rf"(?:{'|'.join(source for sources in _COMMAND_SOURCES.values() for source in sources)})\s*(?::|[-–—])",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
_IBAN_RE = re.compile(r"(?i)\b[A-Z]{2}\d{2}(?:[\s-]?[A-Z0-9]){11,30}\b")
_PRIVATE_LABEL_RE = re.compile(
    r"(?i)\b(?:şifre|sifre|parola|iban|tc\s*kimlik|tckn|telefon(?:um)?|e-?posta(?:m)?|email)\b\s*[:=]"
)
_SECRET_TOKEN_RE = re.compile(r"(?i)\b(?:sk|ghp|github_pat|xox[baprs])[-_][a-z0-9_-]{12,}\b")
_LONG_DIGIT_CLUSTER_RE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{8,}\d(?!\w)")
_QUESTION_PREFIXES = (
    "acaba ",
    "can ",
    "could ",
    "how ",
    "nasil ",
    "neden ",
    "ne demek",
    "nicin ",
    "should ",
    "what ",
    "why ",
)
_DISCUSSION_MARKERS = (
    " ifadesi",
    " nasil calisir",
    " nasil kullanilir",
    " ne anlama gelir",
    " what does ",
)
_QUOTE_PAIRS = (("\"", "\""), ("'", "'"), ("“", "”"), ("‘", "’"), ("«", "»"))
_TYPE_LABELS = {"goal": "hedef", "task": "görev", "routine": "rutin"}
_TYPE_REASONS = {
    "goal": "Açık sohbet komutuyla hedef oluşturma teklifi.",
    "task": "Açık sohbet komutuyla görev oluşturma teklifi.",
    "routine": "Açık sohbet komutuyla rutin oluşturma teklifi.",
}


@dataclass(frozen=True)
class PersonalStateChatIntent:
    matched: bool
    accepted: bool
    item_type: str = ""
    title: str = ""
    rejection: str = ""


@dataclass(frozen=True)
class PersonalStateChatProposalResult:
    created: bool
    proposal_id: str = ""
    item_type: str = ""
    status: str = ""


def detect_personal_state_chat_intent(text: object) -> PersonalStateChatIntent:
    raw = str(text or "").strip()
    if not raw or raw[0] in {'"', "'", "“", "‘", "«"}:
        return PersonalStateChatIntent(matched=False, accepted=False)

    for item_type, pattern in _COMMAND_PATTERNS:
        match = pattern.fullmatch(raw)
        if match is None:
            continue
        title = " ".join(str(match.group("title") or "").split())
        if not match.group("separator") or not title:
            return _rejected_intent(item_type, "ambiguous")
        if _is_ambiguous_title(title, raw):
            return _rejected_intent(item_type, "ambiguous")
        if _is_private_looking(title):
            return _rejected_intent(item_type, "sensitive")
        return PersonalStateChatIntent(
            matched=True,
            accepted=True,
            item_type=item_type,
            title=title,
        )

    return PersonalStateChatIntent(matched=False, accepted=False)


def build_personal_state_chat_proposal_payload(intent: PersonalStateChatIntent) -> dict[str, Any]:
    if not intent.matched or not intent.accepted or intent.item_type not in _TYPE_LABELS:
        raise ValueError("personal_state_chat_intent_not_accepted")
    return {
        "item_type": intent.item_type,
        "operation": "create",
        "target_id": "",
        "expected_version": None,
        "changes": {"title": intent.title},
        "reason": _TYPE_REASONS[intent.item_type],
        "source": "chat",
    }


def create_personal_state_chat_proposal(
    personal_state_service: Any,
    intent: PersonalStateChatIntent,
) -> PersonalStateChatProposalResult:
    if not intent.accepted:
        return PersonalStateChatProposalResult(created=False)
    try:
        proposal = personal_state_service.create_proposal(build_personal_state_chat_proposal_payload(intent))
    except Exception:
        return PersonalStateChatProposalResult(created=False)
    if not isinstance(proposal, dict):
        return PersonalStateChatProposalResult(created=False)

    proposal_id = str(proposal.get("id") or "").strip()
    item_type = str(proposal.get("item_type") or "").strip().lower()
    status = str(proposal.get("status") or "").strip().lower()
    if (
        not re.fullmatch(r"psprop_[A-Za-z0-9_-]{1,96}", proposal_id)
        or item_type != intent.item_type
        or status != "pending_review"
    ):
        return PersonalStateChatProposalResult(created=False)
    return PersonalStateChatProposalResult(
        created=True,
        proposal_id=proposal_id,
        item_type=item_type,
        status=status,
    )


def personal_state_chat_success_reply(intent: PersonalStateChatIntent) -> str:
    label = _TYPE_LABELS[intent.item_type]
    return (
        f'"{intent.title}" için {label} teklifi oluşturdum. '
        "Asıl plan değişmedi, çünkü sohbetten gelen teklifler otomatik uygulanmıyor. "
        "Plan > İnceleme bölümünden değerlendirebilirsin."
    )


def personal_state_chat_failure_reply(intent: PersonalStateChatIntent) -> str:
    label = _TYPE_LABELS.get(intent.item_type, "plan")
    return (
        f"{label.capitalize()} teklifini oluşturamadım. "
        "Planında hiçbir değişiklik yapılmadı; lütfen daha sonra tekrar dene."
    )


def personal_state_chat_rejection_reply() -> str:
    return (
        "Bu içerikten plan teklifi oluşturmadım. Komut belirsiz veya özel bilgi içeriyor olabilir; "
        "planında hiçbir değişiklik yapılmadı."
    )


def _rejected_intent(item_type: str, rejection: str) -> PersonalStateChatIntent:
    return PersonalStateChatIntent(
        matched=True,
        accepted=False,
        item_type=item_type,
        rejection=rejection,
    )


def _is_ambiguous_title(title: str, raw: str) -> bool:
    if len(title) < 2 or len(title) > 240 or "\n" in raw or "\r" in raw:
        return True
    if "?" in title or ";" in title or not title.isprintable():
        return True
    folded = _fold_text(title)
    if folded.startswith(_QUESTION_PREFIXES) or any(marker in f" {folded} " for marker in _DISCUSSION_MARKERS):
        return True
    if any(title.startswith(opening) and title.endswith(closing) for opening, closing in _QUOTE_PAIRS):
        return True
    return bool(_EMBEDDED_COMMAND_RE.search(title))


def _is_private_looking(title: str) -> bool:
    if personal_state_has_sensitive_value(title):
        return True
    if any(pattern.search(title) for pattern in (_EMAIL_RE, _IBAN_RE, _PRIVATE_LABEL_RE, _SECRET_TOKEN_RE)):
        return True
    for match in _LONG_DIGIT_CLUSTER_RE.finditer(title):
        if len(re.sub(r"\D", "", match.group(0))) >= 10:
            return True
    return False


def _fold_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    return " ".join("".join(char for char in normalized if not unicodedata.combining(char)).split())


__all__ = [
    "PersonalStateChatIntent",
    "PersonalStateChatProposalResult",
    "build_personal_state_chat_proposal_payload",
    "create_personal_state_chat_proposal",
    "detect_personal_state_chat_intent",
    "personal_state_chat_failure_reply",
    "personal_state_chat_rejection_reply",
    "personal_state_chat_success_reply",
]
