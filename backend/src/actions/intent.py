from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal


DOCUMENT_CREATE = "document.create"
MAX_TITLE_CHARS = 120
MAX_CONTENT_CHARS = 8_000


@dataclass(frozen=True)
class ActionProposalDraft:
    operation: Literal["document.create"]
    title: str
    content: str
    confidence: float
    reason: str
    requires_approval: bool = True


@dataclass(frozen=True)
class ActionDraftDecision:
    draft: ActionProposalDraft | None
    reason: str


_DOCUMENT_CREATE_MARKERS = (
    "belge olustur",
    "dokuman olustur",
    "create a document",
    "create document",
)

_UNSUPPORTED_MUTATION_MARKERS = (
    "delete",
    "edit",
    "overwrite",
    "remove",
    "rename",
    "replace",
    "sil",
    "duzenle",
    "degistir",
    "uzerine yaz",
    "yeniden adlandir",
    "patch",
    "diff",
)

_SHELL_MARKERS = (
    "shell",
    "terminal",
    "command",
    "komut",
    "sudo",
    "bash",
    "zsh",
    "powershell",
    "git ",
    "npm ",
    "pnpm ",
    "yarn ",
    "rm ",
)

_EXTERNAL_ACTION_MARKERS = (
    "send email",
    "send message",
    "upload",
    "deploy",
    "publish",
    "post to",
    "call api",
    "make request",
    "search web",
    "e-posta gonder",
    "eposta gonder",
    "mesaj gonder",
    "yukle",
    "yayinla",
    "api cagir",
    "webhook",
    "slack",
    "n8n",
)

_SENSITIVE_RE = re.compile(
    r"(?i)(?:"
    r"authorization\s*:\s*bearer|"
    r"(?:api[_-]?key|token|password|passwd|secret|credential|jwt[_-]?secret)\s*[:=]|"
    r"-----begin [a-z ]*private key-----|"
    r"\b(?:sk|ghp|xox[baprs])-[a-z0-9_-]{8,}"
    r")"
)

_PATH_RE = re.compile(
    r"(?:^|[\s(\[\"'])(?:"
    r"/[^\s]+|"
    r"~[/\\][^\s]+|"
    r"\.\.?[/\\][^\s]+|"
    r"[a-zA-Z]:\\[^\s]+|"
    r"[\w.-]+[/\\][\w./\\-]+"
    r")"
)

_EXPLICIT_PATTERNS = (
    re.compile(
        r"^(?:bir\s+)?(?:belge|dok[uü]man)\s+olu[sş]tur\s*:\s*"
        r"(?P<title>[^\n]+?)\s*(?:\n|\.)\s*(?:i[cç]erik|metin)\s*:\s*(?P<content>.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"^[\"“](?P<title>[^\"”]+)[\"”]\s+ba[sş]l[ıi]kl[ıi]\s+bir\s+"
        r"(?:belge|dok[uü]man)\s+olu[sş]tur\s*[.:]\s*"
        r"(?:i[cç]erik|metin)\s*:\s*(?P<content>.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"^create\s+(?:a\s+)?document\s*:\s*(?P<title>[^\n]+?)\s*"
        r"(?:\n|\.)\s*(?:content|body)\s*:\s*(?P<content>.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"^create\s+(?:a\s+)?document\s+ti(?:tled|tle)\s+[\"“]"
        r"(?P<title>[^\"”]+)[\"”]\s*[.:]\s*"
        r"(?:content|body)\s*:\s*(?P<content>.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
)


def extract_action_proposal_draft(text: str) -> ActionDraftDecision:
    """Return a non-persistent draft only for an explicit document-create request."""
    source = str(text or "").strip()
    normalized = _normalize(source)
    if not normalized:
        return ActionDraftDecision(draft=None, reason="empty_action_request")

    if _SENSITIVE_RE.search(source):
        return ActionDraftDecision(draft=None, reason="sensitive_content_rejected")
    if _PATH_RE.search(source):
        return ActionDraftDecision(draft=None, reason="file_path_rejected")
    if _contains_any(normalized, _UNSUPPORTED_MUTATION_MARKERS):
        return ActionDraftDecision(draft=None, reason="destructive_or_unsupported_mutation")
    if _contains_any(normalized, _SHELL_MARKERS):
        return ActionDraftDecision(draft=None, reason="shell_action_rejected")
    if _contains_any(normalized, _EXTERNAL_ACTION_MARKERS) or re.search(r"https?://|www\.", normalized):
        return ActionDraftDecision(draft=None, reason="external_action_rejected")

    if not _contains_any(normalized, _DOCUMENT_CREATE_MARKERS):
        return ActionDraftDecision(draft=None, reason="unsupported_or_ambiguous_action")

    fields = _extract_explicit_fields(source)
    if fields is None:
        return ActionDraftDecision(draft=None, reason="explicit_title_and_content_required")
    title, content = fields
    if len(title) > MAX_TITLE_CHARS or len(content) > MAX_CONTENT_CHARS:
        return ActionDraftDecision(draft=None, reason="document_draft_too_large")

    draft = ActionProposalDraft(
        operation=DOCUMENT_CREATE,
        title=title,
        content=content,
        confidence=0.98,
        reason="explicit_low_risk_document_create",
        requires_approval=True,
    )
    return ActionDraftDecision(draft=draft, reason=draft.reason)


def _extract_explicit_fields(text: str) -> tuple[str, str] | None:
    for pattern in _EXPLICIT_PATTERNS:
        match = pattern.fullmatch(text.strip())
        if not match:
            continue
        title = " ".join(match.group("title").split()).strip(" .")
        content = match.group("content").strip()
        if title and content:
            return title, content
    return None


def _normalize(text: str) -> str:
    out = text.lower()
    for source, target in {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }.items():
        out = out.replace(source, target)
    return " ".join(out.split())


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(
        re.search(rf"(?<!\w){re.escape(marker.strip())}(?!\w)", text) is not None
        for marker in markers
    )
