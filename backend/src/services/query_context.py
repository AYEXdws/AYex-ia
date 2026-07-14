from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from backend.src.intel.intel_service import get_intel_summary, select_relevant_intel_context
from backend.src.services.chat_context_packet import (
    ChatContextPacket,
    build_chat_context_packet,
    sanitize_context_text,
)
from backend.src.services.intent_router import ChatMode, classify_chat_mode
from backend.src.services.market_decision import is_market_decision_query


@dataclass(frozen=True)
class QueryContextBundle:
    intent_category: str
    chat_mode: ChatMode
    response_style: str
    response_mode: str
    profile_data: dict[str, Any]
    profile_context: str
    memory_context: str
    long_memory_text: str
    merged_memory: str
    memory_hits: int
    intel_context: dict[str, Any]
    intel_context_text: str
    response_policy: str
    memory_preview: tuple[str, ...]
    intel_preview: tuple[str, ...]
    context_packet: ChatContextPacket
    context_packet_text: str
    active_project_context: str
    approved_memory_context: str


@dataclass(frozen=True)
class ToolEvidence:
    selected_tool: str = ""
    text: str = ""
    has_data: bool = False


@dataclass(frozen=True)
class MessageUnderstanding:
    domain: str
    intent: str
    mode: str
    confidence: float
    reasons: tuple[str, ...]


def build_answer_specificity_policy(message_understanding: MessageUnderstanding) -> str:
    domain = str(getattr(message_understanding, "domain", "") or "").strip().lower()
    intent = str(getattr(message_understanding, "intent", "") or "").strip().lower()
    mode = str(getattr(message_understanding, "mode", "") or "").strip().lower()
    if domain != "project" or mode != "project_work":
        return ""
    if intent not in {"next_step", "project_status", "explanation"}:
        return ""
    return "\n".join(
        (
            "Proje cevabi kurali: Proje sorularinda Proje durumu, yakin oturum baglami ve ilgili hafizayi birlikte kullan.",
            "Varsa mevcut faz/asama, son teknik is, dogrulanan davranis, ilgili dosya/script/checkpoint, siradaki adimlar ve acik risk/eksikleri kapsa.",
            "Eksik detayi uydurma; mevcut baglamda yoksa bunu acikca soyle.",
            "Bu tamamlayiciligi sadece proje/teknik sorularda uygula; normal sohbeti kisa tut.",
        )
    )


def build_query_context(
    services: Any,
    *,
    text: str,
    session_id: str,
    user_id: str,
    use_profile: bool = True,
    max_intel_events: int = 6,
    include_intel: bool = True,
    active_project_id: str = "",
) -> QueryContextBundle:
    profile_data = {}
    profile_context = ""
    if use_profile:
        try:
            profile_data = dict(getattr(services.profile, "load")() or {})
        except Exception:
            profile_data = {}
        try:
            profile_context = str(getattr(services.profile, "prompt_context")() or "").strip()
        except Exception:
            profile_context = ""
    profile_context = sanitize_context_text(profile_context, limit=1800)

    profile_style = str(profile_data.get("response_style") or "")
    style_service = getattr(services, "style", None)
    if style_service and hasattr(style_service, "detect"):
        style_decision = getattr(style_service, "detect")(text, profile_style=profile_style)
    else:
        style_decision = SimpleNamespace(style="normal", reason="fallback")
    response_style = str(getattr(style_decision, "style", "normal") or "normal")

    intent_service = getattr(services, "intents", None)
    if intent_service and hasattr(intent_service, "route"):
        intent_result = getattr(intent_service, "route")(text)
    else:
        intent_result = SimpleNamespace(category="chat")
    intent_category = str(getattr(intent_result, "category", "chat") or "chat")
    detected_mode, _, _ = classify_chat_mode(text)
    chat_mode = getattr(intent_result, "mode", detected_mode)
    if chat_mode not in {
        "smalltalk",
        "personal",
        "project_work",
        "operator_status",
        "action_request",
        "live_data",
    }:
        chat_mode = detected_mode
    message_understanding = classify_message_v0(text)
    response_mode = detect_response_mode(
        text,
        intent_category=intent_category,
        response_style=response_style,
    )
    if not include_intel and response_mode == "inventory":
        response_mode = "normal"
    if not include_intel and message_understanding.mode == "project_work" and response_mode == "decision":
        response_mode = "analysis"

    memory_context = ""
    try:
        memory_context = str(
            getattr(services.chat_store, "recall_context_text")(
                query=text,
                exclude_session_id=session_id,
                limit=4,
            )
            or ""
        ).strip()
    except Exception:
        memory_context = ""
    memory_context = sanitize_context_text(memory_context, limit=2800)

    long_memory_text = ""
    long_memory_hits = 0
    try:
        long_memory_ctx = getattr(services.long_memory, "build_context")(query=text, limit=4, user_id=user_id)
        long_memory_text = str(getattr(long_memory_ctx, "as_text")() or "").strip()
        long_memory_hits = len(getattr(long_memory_ctx, "conversation_hits", []) or []) + len(
            getattr(long_memory_ctx, "event_hits", []) or []
        )
    except Exception:
        long_memory_text = ""
        long_memory_hits = 0
    long_memory_text = sanitize_context_text(long_memory_text, limit=2800)

    memory_hits = 0 if not memory_context else max(1, memory_context.count("\n"))
    if long_memory_text:
        memory_hits += long_memory_hits

    intel_context: dict[str, Any] = {}
    intel_context_text = ""
    if include_intel:
        try:
            intel_context = (
                select_relevant_intel_context(
                    getattr(services, "intel"),
                    text,
                    user_id=user_id,
                    max_events=max(3, min(10, int(max_intel_events or 6))),
                )
                or {}
            )
        except Exception:
            intel_context = {}

        try:
            daily_intel = str(get_intel_summary(getattr(services, "intel"), user_id=user_id, max_chars=1000) or "").strip()
        except Exception:
            daily_intel = ""
    else:
        daily_intel = ""

    intel_parts: list[str] = []
    if intel_context:
        summary = str(intel_context.get("summary") or "").strip()
        signals = ", ".join([str(x).strip() for x in (intel_context.get("signals") or []) if str(x).strip()][:6])
        events = list(intel_context.get("key_events") or [])[:6]
        rows: list[str] = []
        for item in events:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            row = f"- {title}"
            item_summary = str(item.get("summary") or "").strip()
            if item_summary:
                row += f": {item_summary[:180]}"
            rows.append(row)
        if summary:
            intel_parts.append(f"Intel ozeti:\n{summary[:900]}")
        if rows:
            intel_parts.append("Sorguya en ilgili eventler:\n" + "\n".join(rows))
        if signals:
            intel_parts.append(f"Intel sinyalleri: {signals}")
    if daily_intel:
        intel_parts.append(f"Guncel brief:\n{daily_intel[:1000]}")
    intel_context_text = sanitize_context_text(
        "\n\n".join([part for part in intel_parts if part.strip()]),
        limit=2200,
    )

    context_packet = build_chat_context_packet(
        services,
        current_message=text,
        session_id=session_id,
        user_id=user_id,
        mode=chat_mode,
        profile_context=profile_context,
        active_project_id=active_project_id,
        repo_intel_context=intel_context_text if include_intel else "",
    )
    active_project_context = context_packet.active_project.as_text() if context_packet.active_project else ""
    approved_memory_context = "\n".join(item.as_text() for item in context_packet.approved_memory)
    canonical_memory = context_packet.canonical_memory_text()
    legacy_memory = "\n\n".join([x for x in [memory_context, long_memory_text] if x.strip()])
    if legacy_memory:
        legacy_memory = "Legacy recalled context (supporting evidence, lowest precedence):\n" + legacy_memory
    merged_memory = "\n\n".join([x for x in [canonical_memory, legacy_memory] if x.strip()])
    memory_hits += len(context_packet.approved_memory)
    memory_preview = _memory_preview(approved_memory_context, legacy_memory)
    intel_preview = _intel_preview(intel_context)
    response_policy = build_response_policy(
        text,
        intent_category=intent_category,
        response_style=response_style,
        response_mode=response_mode,
        profile_data=profile_data,
        intel_context=intel_context,
        include_intel=include_intel,
        suppress_market_decision=not include_intel and message_understanding.mode == "project_work",
    )
    if context_packet.source_trust_policy:
        response_policy = "\n".join((response_policy, context_packet.source_trust_policy))

    return QueryContextBundle(
        intent_category=intent_category,
        chat_mode=chat_mode,
        response_style=response_style,
        response_mode=response_mode,
        profile_data=profile_data,
        profile_context=profile_context,
        memory_context=memory_context,
        long_memory_text=long_memory_text,
        merged_memory=merged_memory,
        memory_hits=memory_hits,
        intel_context=intel_context,
        intel_context_text=intel_context_text,
        response_policy=response_policy,
        memory_preview=memory_preview,
        intel_preview=intel_preview,
        context_packet=context_packet,
        context_packet_text=context_packet.render(),
        active_project_context=active_project_context,
        approved_memory_context=approved_memory_context,
    )


def collect_tool_evidence(services: Any, *, intent_category: str, text: str) -> ToolEvidence:
    try:
        tool_result = getattr(services.tools, "route_and_run")(intent=intent_category, text=text)
    except Exception:
        return ToolEvidence()

    try:
        evidence_text = str(getattr(tool_result, "evidence_text")() or "").strip()
    except Exception:
        evidence_text = ""
    has_data = bool(getattr(tool_result, "has_data", False))
    selected_tool = str(getattr(tool_result, "selected_tool", "") or "")
    return ToolEvidence(selected_tool=selected_tool, text=evidence_text, has_data=has_data)


def build_explainability_trace(
    *,
    query_ctx: QueryContextBundle,
    proactive_brief: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
    route: str = "",
    model: str = "",
    tool: str = "",
) -> dict[str, Any]:
    proactive_brief = dict(proactive_brief or {})
    decision = dict(decision or {})
    return {
        "route": route,
        "model": model,
        "intent": query_ctx.intent_category,
        "response_mode": query_ctx.response_mode,
        "tool": tool,
        "memory": list(query_ctx.memory_preview),
        "intel": list(query_ctx.intel_preview),
        "briefing": str(proactive_brief.get("summary") or "").strip()[:320],
        "decision": str(decision.get("summary") or "").strip()[:260],
        "decision_asset": str(decision.get("asset") or "").strip(),
        "decision_stance": str(decision.get("stance") or "").strip(),
        "reasons": list(decision.get("reasons") or [])[:3],
        "risks": list(decision.get("risks") or [])[:2],
    }


def build_response_policy(
    text: str,
    *,
    intent_category: str,
    response_style: str,
    response_mode: str,
    profile_data: dict[str, Any] | None = None,
    intel_context: dict[str, Any] | None = None,
    include_intel: bool = True,
    suppress_market_decision: bool = False,
) -> str:
    profile_data = dict(profile_data or {})
    intel_context = dict(intel_context or {})
    low = _normalize(text)
    conversation_repair = _is_conversation_repair_query(low)
    parts = [
        "Yanit kurali: insani konus. Ahmet'in son mesajina dogrudan cevap ver; once onu duydugunu goster, sonra net yon ver.",
        "Asistan gibi rol yapma. 'Memnuniyet duyarim', 'size yardimci olabilirim', 'elbette' gibi steril kaliplar kullanma.",
        "Ic sistem jargonu, trace, kaynak durumu, skor, mode, endpoint, metadata veya hafiza teknigi anlatma; kullanici sormadikca bunlari sakla.",
        "Teknik jargon varsa sadeleştir; 'ne oldu, neden onemli, Ahmet icin sonucu ne' mantigi ile acikla.",
    ]

    if conversation_repair:
        parts.extend(
            [
                "Bu bir conversation repair mesaji. Kullanici cevaptan tatmin olmuyor veya kafasi karisik.",
                "Savunmaya gecme, rapor yazma, plan sisme. Once sorunu kabul et: cevaplar yapay geliyorsa bu urun problemidir.",
                "Cevap yapisi: 1) Kisa ve samimi kabul, 2) sorunun net teshisi, 3) hemen uygulanacak tek duzeltme veya iki net secenek.",
                "Bu modda baslik, uzun madde listesi, motivasyon konusmasi ve teknik mimari dokumu kullanma.",
            ]
        )
    else:
        parts.append("Yanitin omurgasi kararli olsun. Ozellikle analiz ve secim sorularinda belirsiz gevezelik yapma.")

    if response_mode == "inventory":
        parts.append(
            "Bu bir canli durum envanteri sorusu. Feed bazli cevap ver: Kripto, Hisse, Makro, World, Cyber. "
            "Her satirda aktif/pasif durumu, freshness ve son eventi belirt."
        )
    elif response_mode == "decision":
        if include_intel:
            parts.append(
                "Bu bir karar modu cevabi. Ilk satirda tek hukum ver. Sonra en fazla 2 neden ve 1 risk yaz. "
                "Eski sohbeti gereksiz yere tasima; canli sinyali oncele."
            )
        else:
            parts.append(
                "Bu bir karar modu cevabi. Ilk satirda tek hukum ver. Sonra en fazla 2 neden ve 1 risk yaz. "
                "Mevcut mesaj, oturum baglami, proje baglami ve ilgili hafizaya dayan."
            )
    elif response_mode == "analysis":
        parts.append(
            "Bu bir analiz modu cevabi. Gerekirse hedef, varsayim, plan, risk ve alternatif sirasi ile ilerle."
        )

    if response_style == "brief":
        parts.append("Cevap boyu: kisa. Gerekirse 2-4 cumle.")
    elif response_style == "deep":
        parts.append("Cevap boyu: detayli ama hala sonucu ilk kisimda ver.")

    market_decision = any(
        token in low
        for token in (
            "hangi coin",
            "hangi kripto",
            "hangi token",
            "hangi hisse",
            "almaliyim",
            "alayim",
            "almam lazim",
            "satmaliyim",
            "kisa vade",
            "kisa vadede",
            "1 ay",
            "2 ay",
            "bir ay",
            "iki ay",
            "en mantikli",
            "en guclu secenek",
            "ne alinur",
            "ne alinmali",
        )
    )
    if not suppress_market_decision and (market_decision or intent_category == "market"):
        parts.append(
            "Bu bir karar sorgusu. Ilk cumlede tek bir ana secenek ver. Ardindan en fazla 3 kisa gerekce ve 1 temel risk ver. "
            "Net edge yoksa bunu acikca soyle ve beklemeyi oner."
        )

    if any(token in low for token in ("neden", "acikla", "anlat", "yorumla", "analiz")):
        parts.append("Analiz yaparken karsilastirma ve neden-sonuc zinciri kur.")

    if intel_context:
        parts.append("Elindeki intel verisini once kendi icinde karsilastir, sonra cevapla.")
        if intel_context.get("timeframe_mode") == "compare":
            parts.append("Eski ve yeni veriyi ayir; degisimi tek cizgide ozetle.")

    feedback_style = str(profile_data.get("feedback_style") or "").strip().lower()
    if feedback_style in {"sert", "sert ve net", "net"}:
        parts.append("Ton: net, direkt, yumusatma yok; ama bos sertlik de yok.")

    work_framework = [str(item).strip() for item in (profile_data.get("work_framework") or []) if str(item).strip()]
    if response_mode == "analysis" and work_framework:
        parts.append("Ahmet'in tercih ettigi analiz sirasi: " + " > ".join(work_framework[:6]) + ".")

    return "\n".join(parts).strip()


def classify_message_v0(text: str) -> MessageUnderstanding:
    low = _normalize(text)
    reasons: list[str] = []

    project_domain_hits = _hits(
        low,
        (
            "ayex-ia",
            "ayex ia",
            "ayex",
            "proje",
            "project",
            "cekirdek",
            "corecontext",
            "chat",
            "/chat",
            "/action",
            "memory relevance",
            "memory relevance fazi",
            "memory relevance fazini",
            "hafiza alaka",
        ),
    )
    technical_hits = _hits(low, ("kod", "test", "pytest", "backend", "frontend", "route", "context", "schema", "db", "sqlite", "endpoint"))
    personal_hits = _hits(low, ("ben", "bana", "beni", "ahmet", "hedefim", "planim", "hayatim"))

    project_status_hits = _hits(
        low,
        (
            "hangi asama",
            "su an hangi asamada",
            "ayex-ia su an",
            "proje durumu",
            "ne durumdayiz",
            "neredeyiz",
            "bugunku ilerleme",
            "ilerlemeyi ozetle",
            "teknik olarak ozetle",
        ),
    )
    next_step_hits = _hits(
        low,
        (
            "siradaki adim",
            "sonraki adim",
            "ne kaldi",
            "ne yapmaliyiz",
            "en mantikli adim",
            "ne eksik",
            "eksikler",
            "fazina gecmeden once",
            "neyi dogrulamaliyiz",
            "dogrulamamiz gereken",
            "gecmeden once",
            "dogrulamak icin",
            "kontrol listesi",
            "teknik kontrol",
            "madde madde ve teknik",
            "fazini dogrulamak",
        ),
    )
    last_work_hits = _hits(
        low,
        (
            "son yaptigimiz",
            "son teknik is",
            "ne yaptik",
            "az once ne yaptik",
        ),
    )
    action_hits = _hits(low, ("ekle", "duzelt", "sil", "calistir", "deploy et", "commit", "push"))
    explanation_hits = _hits(low, ("neden", "acikla", "anlat", "yorumla"))
    decision_hits = _hits(
        low,
        (
            "hangi coin",
            "hangi kripto",
            "hangi token",
            "hangi hisse",
            "almaliyim",
            "almam lazim",
            "en mantikli",
            "kisa vade",
            "kisa vadede",
        ),
    )

    project_intent_hits = project_status_hits + next_step_hits + last_work_hits
    if project_domain_hits or project_intent_hits:
        domain = "project"
        reasons.extend(project_domain_hits[:2])
    elif technical_hits:
        domain = "technical"
        reasons.extend(technical_hits[:2])
    elif personal_hits:
        domain = "personal"
        reasons.extend(personal_hits[:2])
    else:
        domain = "general"

    if next_step_hits:
        intent = "next_step"
        mode = "project_work" if domain == "project" else "normal_chat"
        reasons.extend(next_step_hits[:3])
    elif project_status_hits:
        intent = "project_status"
        mode = "project_work"
        reasons.extend(project_status_hits[:3])
    elif last_work_hits:
        intent = "project_status"
        mode = "project_work"
        reasons.extend(last_work_hits[:3])
    elif action_hits:
        intent = "action_request"
        mode = "coding_assistant" if domain == "technical" else "normal_chat"
        reasons.extend(action_hits[:2])
    elif decision_hits:
        intent = "decision"
        mode = "normal_chat"
        reasons.extend(decision_hits[:2])
    elif explanation_hits:
        intent = "explanation"
        mode = "coding_assistant" if domain == "technical" else "normal_chat"
        reasons.extend(explanation_hits[:2])
    else:
        intent = "general_chat"
        mode = "personal_chat" if domain == "personal" else "normal_chat"

    confidence = 0.56
    if mode == "project_work":
        confidence = 0.9 if project_domain_hits else 0.78
    elif reasons:
        confidence = 0.72
    return MessageUnderstanding(
        domain=domain,
        intent=intent,
        mode=mode,
        confidence=confidence,
        reasons=tuple(_dedupe(reasons)),
    )


def detect_response_mode(text: str, *, intent_category: str, response_style: str) -> str:
    low = _normalize(text)
    if _is_conversation_repair_query(low):
        return "conversation_repair"
    if _is_live_inventory_query(low):
        return "inventory"
    if is_market_decision_query(low):
        return "decision"
    if intent_category in {"search", "url_read", "agent_task"}:
        return "analysis"
    if any(token in low for token in ("analiz", "strateji", "plan", "karsilastir", "karşılaştır", "neden", "niye", "risk", "varsayim", "varsayım")):
        return "analysis"
    if response_style == "brief":
        return "brief"
    return "normal"


def _is_conversation_repair_query(text: str) -> bool:
    dissatisfaction = _hits(
        text,
        (
            "tatmin etmiyor",
            "tatmin edici degil",
            "yapay geliyor",
            "robot gibi",
            "bos sohbet",
            "cevaplari iyi degil",
            "cevaplar iyi degil",
            "hicbir seyi tatmin etmiyor",
            "hicbir şeyi tatmin etmiyor",
            "kafam karisiyor",
            "kafam karışıyor",
            "karmasiklik",
            "karmaşıklık",
            "anlamiyorum",
            "anlamıyorum",
        ),
    )
    product_scope = _hits(text, ("ia", "ayex", "chat", "cevap", "cevaplar", "sistem", "proje"))
    return bool(dissatisfaction and product_scope)


def _normalize(text: str) -> str:
    out = (text or "").strip().lower()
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
    out = out.replace("\u0307", "")
    return " ".join(out.split())


def _hits(text: str, markers: tuple[str, ...]) -> list[str]:
    return [marker for marker in markers if marker in text]


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def _is_live_inventory_query(text: str) -> bool:
    markers = (
        "su an elinde",
        "şu an elinde",
        "elindeki canli veriler",
        "elindeki canlı veriler",
        "hangi canli veriler",
        "hangi canlı veriler",
        "guncel veriler neler",
        "güncel veriler neler",
        "canli veriler neler",
        "canlı veriler neler",
        "hangi feedler",
        "hangi feed'ler",
        "hangi veriler var",
        "neler goruyorsun",
        "neler görüyorsun",
    )
    return any(marker in text for marker in markers)


def _memory_preview(memory_context: str, long_memory_text: str) -> tuple[str, ...]:
    rows: list[str] = []
    for block in (memory_context, long_memory_text):
        for line in str(block or "").splitlines():
            clean = line.strip().lstrip("-").strip()
            if not clean:
                continue
            redacted = _redacted_memory_preview_line(clean)
            if redacted:
                rows.append(redacted[:140])
            if len(rows) >= 3:
                return tuple(rows)
    return tuple(rows)


def _redacted_memory_preview_line(clean: str) -> str:
    lowered = clean.lower()
    if "profil memory" in lowered or "profile memory" in lowered:
        return "Profil hafızası kullanıldı (redacted)."
    if "conversation memory" in lowered:
        return "Konuşma hafızası kullanıldı (redacted)."
    if "event memory" in lowered:
        return "Event hafızası kullanıldı (redacted)."
    if any(marker in clean for marker in ("{", "}", "[", "]", "token", "secret", "password", "/Users/")):
        return "Hafıza sinyali kullanıldı (redacted)."
    return clean


def _intel_preview(intel_context: dict[str, Any]) -> tuple[str, ...]:
    rows: list[str] = []
    for item in list(intel_context.get("key_events") or [])[:3]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if title:
            rows.append(title[:140])
    return tuple(rows)
