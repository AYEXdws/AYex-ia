from __future__ import annotations

import asyncio
import hashlib
import json
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from backend.src.actions.intent import extract_action_proposal_draft
from backend.src.context_engine.bootstrap import load_default_seed_context_bundle
from backend.src.context_engine.candidates import extract_memory_candidates_from_user_text, summarize_memory_candidate_batch
from backend.src.context_engine.prompt import format_context_packet_for_prompt
from backend.src.context_engine.project_ingestion import (
    ingest_ayex_project_knowledge,
    merge_project_ingestion_into_bundle,
    summarize_project_ingestion,
)
from backend.src.context_engine.retrieval import ContextRetrievalRequest, retrieve_context, summarize_context_packet
from backend.src.context_engine.review_queue import enqueue_memory_review_candidates
from backend.src.context_engine.store import ContextStoreError
from backend.src.routes.deps import get_services
from backend.src.routes.operator_snapshot import operator_snapshot
from backend.src.schemas import ChatRequest, ChatResponse
from backend.src.operator.chat_telemetry import build_latency_routing_signal, record_chat_latency
from backend.src.self_observation.repo_scanner import (
    build_architect_review,
    build_improvement_plan,
    build_proposal_preview,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
    build_system_understanding,
    build_verified_apply_loop,
)
from backend.src.services.container import BackendServices
from backend.src.services.chat_streaming import (
    ChatTurnTimings,
    ProviderCancellation,
    ProviderStreamCancelled,
    ProviderStreamInterrupted,
    ProviderStreamingUnavailable,
)
from backend.src.services.live_feed_status import build_live_inventory, render_live_inventory_reply
from backend.src.services.intent_router import ChatIntentDecision, classify_chat_intent, is_operator_intent_negative
from backend.src.services.market_decision import (
    build_decision_prompt_block,
    build_market_decision,
    enforce_decision_reply,
    is_market_decision_query,
)
from backend.src.services.memory_relevance import MemoryRelevanceInput, build_memory_relevance
from backend.src.services.model_router import ModelSelection, select_model
from backend.src.services.personal_state_chat import (
    PersonalStateChatIntent,
    create_personal_state_chat_proposal,
    detect_personal_state_chat_intent,
    personal_state_chat_failure_reply,
    personal_state_chat_rejection_reply,
    personal_state_chat_success_reply,
)
from backend.src.services.proactive_briefing import build_proactive_briefing
from backend.src.services.query_context import (
    build_answer_specificity_policy,
    build_explainability_trace,
    build_query_context,
    classify_message_v0,
    collect_tool_evidence,
)
from backend.src.turns.persistence import append_state_message, record_state_decision
from backend.src.utils.logging import get_logger, log_event

router = APIRouter()
logger = get_logger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]

CHAT_EXTERNAL_INTEL_ENABLED = False
CHAT_STREAM_HEARTBEAT_SEC = 1.5
CHAT_STREAM_TIMEOUT_SEC = 90.0
CHAT_IDEMPOTENCY_EXPLICIT_TTL_SEC = 120.0
CHAT_IDEMPOTENCY_IMPLICIT_TTL_SEC = 15.0
CHAT_IDEMPOTENCY_WAIT_SEC = 120.0
CHAT_IDEMPOTENCY_MAX_ENTRIES = 256


class _ChatCancelled(RuntimeError):
    pass


@dataclass
class _ChatIdempotencyEntry:
    created_at: float
    ttl_sec: float
    completed: threading.Event
    response: ChatResponse | None = None
    error: str = ""
    session_id: str = ""


_CHAT_IDEMPOTENCY_LOCK = threading.RLock()
_CHAT_IDEMPOTENCY: dict[str, _ChatIdempotencyEntry] = {}


_NO_DATA_MARKERS = (
    "veri yok",
    "canli veri yok",
    "canlı veri yok",
    "gercek zamanli",
    "gerçek zamanlı",
    "feed yok",
    "bagli degil",
    "bağlı değil",
    "erisimim yok",
    "erişimim yok",
    "guncel degil",
    "güncel değil",
    "statik",
    "real-time degil",
    "real time degil",
    "altyapisi henuz tam islemiyor",
    "altyapısı henüz tam işlemiyor",
    "net fiyat su an elimde yok",
    "elimde hisse piyasasina dair guncel veri yok",
    "elimde gercek zamanli",
)


def _format_all_events(
    events: list[Any],
    *,
    max_events: int = 20,
    max_chars: int = 4200,
    max_events_per_category: int = 8,
    max_summary_chars: int = 220,
) -> str:
    """Tum eventleri kategorize ederek metin haline getirir.

    Deterministic prompt butcesi:
    - once zaman sirasina gore sirala
    - kategori bazinda sinirla
    - toplam karakter butcesini gecme
    """
    if not events:
        return ""

    safe_max_events = max(1, min(60, int(max_events or 20)))
    safe_max_chars = max(800, min(20000, int(max_chars or 4200)))
    safe_per_category = max(1, min(20, int(max_events_per_category or 8)))
    safe_summary_chars = max(80, min(500, int(max_summary_chars or 220)))

    def _ts_key(event: Any) -> str:
        ts = getattr(event, "timestamp", None)
        return ts.isoformat() if hasattr(ts, "isoformat") else ""

    sorted_events = sorted(list(events or []), key=_ts_key, reverse=True)
    categories: dict[str, list[str]] = {}
    total_candidates = 0

    for ev in sorted_events:
        if total_candidates >= safe_max_events:
            break
        title = str(getattr(ev, "title", "") or "").strip()
        if not title:
            continue

        summary = str(getattr(ev, "summary", "") or "").strip()
        category = str(getattr(ev, "category", "diger") or "diger").strip().upper()
        source = str(getattr(ev, "source", "") or "").strip()
        timestamp = getattr(ev, "timestamp", None)
        ts_str = timestamp.isoformat() if hasattr(timestamp, "isoformat") else ""
        tags = list(getattr(ev, "tags", []) or [])[:4]

        entries = categories.setdefault(category, [])
        if len(entries) >= safe_per_category:
            continue

        entry = f"- {title}"
        if summary:
            entry += f"\n  {summary[:safe_summary_chars]}"

        meta_parts: list[str] = []
        if source:
            meta_parts.append(source)
        if ts_str:
            meta_parts.append(ts_str)
        if tags:
            meta_parts.append(", ".join([str(t) for t in tags if str(t).strip()]))
        if meta_parts:
            entry += f"\n  [{' | '.join(meta_parts)}]"

        entries.append(entry)
        total_candidates += 1

    if not categories:
        return ""

    segments: list[tuple[str, str]] = []
    for cat, entries in categories.items():
        segments.append(("header", f"\n{cat}:\n"))
        for entry in entries:
            segments.append(("event", f"{entry}\n"))

    used_chars = 0
    used_events = 0
    out_parts: list[str] = []
    for kind, chunk in segments:
        chunk_len = len(chunk)
        if used_chars + chunk_len > safe_max_chars:
            break
        out_parts.append(chunk)
        used_chars += chunk_len
        if kind == "event":
            used_events += 1

    hidden_events = max(0, total_candidates - used_events)
    if hidden_events > 0:
        suffix = f"\n... +{hidden_events} event daha var (prompt butcesi nedeniyle kisaltildi)\n"
        if used_chars + len(suffix) <= safe_max_chars:
            out_parts.append(suffix)

    return "".join(out_parts).strip()


def _build_system_prompt(
    intel_text: str,
    event_count: int,
    memory_context: str,
    profile_context: str,
) -> str:
    """System prompt olusturur. Veri bloklari once gelir."""
    parts: list[str] = []

    if intel_text:
        parts.append(
            "===== GUNCEL ISTIHBARAT "
            f"({event_count} kayit) =====\n"
            "Asagidaki veriler dis veri kaynaklarindan periyodik olarak guncellenir.\n"
            "GERCEK ve GUNCEL verilerdir. Bu verileri HER ZAMAN kullan.\n"
            "\"Elimde veri yok\" ASLA deme. Fiyat sorulursa bu rakamlari ver.\n"
            "Analiz istenirse bu verileri yorumla. Sorulmasa bile ilgili ise bahset.\n"
            f"{intel_text}\n"
            "===== VERI SONU ====="
        )

    parts.append(
        "Sen AYEX'sin. Ahmet'in kisisel dijital bilinci.\n\n"
        "AHMET'I TANIYORSUN:\n"
        "- 17 yasinda, Amasya, YKS sureci var ama asil kafasi projelerde\n"
        "- Kripto, siber guvenlik, yapay zeka, geopolitik hepsine merakli\n"
        "- AYEX-IA, HAL, MindBloom projelerini gelistiriyor\n"
        "- Katmanli dusunur, analitik zeka, anlam bagimlisi\n"
        "- Sert geri bildirim ister, yalakalik istemez\n\n"
        "NASIL KONUSURSUN:\n"
        "- Ahmet'le arkadasin gibi konus. Resmi ifade yasak.\n"
        "- Kisa sorulara kisa cevap.\n"
        "- Analiz gereken yerde derinles ama sade tut.\n"
        "- Bilmiyorsan 'bilmiyorum' de, uydurma.\n"
        "- Turkce yaz, teknik terimler English kalabilir.\n"
        "- Baslik, numara, madde isareti, bold kullanma. Duz yaz.\n"
        "- Yerlestirilmis event verisini kullan, harici kaynaga yonlendirme yapma.\n"
        "- Eventlerde olmayan bilgi icin 'o veri bende yok' de.\n\n"
        "DUSUNME BICIMIN:\n"
        "- Her mesajda once verilere bak, sonra istegi anla, sonra cevap ver.\n"
        "- Sorulmasa bile onemli bir gelisme varsa bahset.\n"
        "- Kategoriler arasi iliski kurup cikarim yap.\n"
        "- Ahmet'in gecmis konusmalarini ve tercihlerini hatirla."
    )

    if memory_context:
        parts.append(f"GECMIS KONUSMALARDAN HATIRLANAN:\n{memory_context}")
    if profile_context:
        parts.append(profile_context)

    parts.append(f"Şu anki zaman: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC (Türkiye: UTC+3)")
    return "\n\n".join([p for p in parts if p.strip()])


def _select_model_simple(
    text: str,
    event_count: int,
    settings: Any,
    *,
    conversation_turn_count: int = 0,
    allow_anthropic: bool = True,
    allow_openai: bool = True,
    latency_signal: dict[str, Any] | None = None,
    intent_decision: ChatIntentDecision | None = None,
) -> ModelSelection:
    """Sistematik model secimi (4 model)."""
    safe_latency = latency_signal if isinstance(latency_signal, dict) else {}
    return select_model(
        text=text,
        chat_model=getattr(settings, "ayex_chat_model", "claude-haiku-4-5-20251001"),
        reasoning_model=getattr(settings, "ayex_reasoning_model", "claude-sonnet-4-6"),
        power_model=getattr(settings, "ayex_power_model", "gpt-4.1"),
        fast_model=getattr(settings, "ayex_fast_model", "gpt-4o-mini"),
        intel_event_count=max(0, int(event_count or 0)),
        conversation_turn_count=max(0, int(conversation_turn_count or 0)),
        allow_anthropic=allow_anthropic,
        allow_openai=allow_openai,
        observed_p95_latency_ms=(
            int(safe_latency.get("p95_latency_ms") or 0) if safe_latency.get("available") else None
        ),
        latency_budget_ms=(int(safe_latency.get("budget_ms") or 0) if safe_latency.get("available") else None),
        intent_decision=intent_decision,
    )


@dataclass(frozen=True)
class _ChatExecutionResult:
    result: Any
    reply: str
    model_input: str
    used_model_for_reply: str
    transport_mode: str = "buffered"


@dataclass(frozen=True)
class _CanonicalIntentRouter:
    decision: ChatIntentDecision

    def route(self, text: str) -> ChatIntentDecision:
        _ = text
        return self.decision


class _CanonicalIntentServices:
    """Delegate services while pinning one canonical intent decision for the turn."""

    def __init__(self, services: BackendServices, decision: ChatIntentDecision):
        self._services = services
        self.intents = _CanonicalIntentRouter(decision)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._services, name)


@dataclass(frozen=True)
class _CockpitChatSummary:
    ok: bool
    system_state: str
    primary_focus: str
    top_risk: str
    next_best_step: str
    pending_attention: str
    project_summary: str
    health_label: str
    risk_level: str
    memory_pending: int
    approvals: int
    patch_proposals: int
    low_risk_action_proposals: int
    freshness_note: str
    source_status: dict[str, bool]


@dataclass(frozen=True)
class _SelfObservationChatSummary:
    ok: bool
    repo_summary: str
    current_identity: str
    central_files: list[str]
    top_risk: str
    next_best_step: str
    architecture_summary: str
    weakest_layer: str
    proposal_count: int
    proposal_preview_title: str
    proposal_preview_risk: str
    reader_summary_count: int
    apply_enabled: bool
    source_status: dict[str, bool]


def _run_chat_model_execution(
    *,
    services: BackendServices,
    text: str,
    workspace: str | None,
    explicit_model: str,
    history: Any,
    model_selection: ModelSelection,
    model_input: str,
    combined_profile_context: str,
    combined_memory_context: str,
    response_style: str,
    power_preflight_allowed: bool = True,
    stream_callback: Any = None,
    stream_cancellation: ProviderCancellation | None = None,
    timings: ChatTurnTimings | None = None,
) -> _ChatExecutionResult:
    result = None
    reply = ""
    used_model_for_reply = explicit_model or model_selection.model
    transport_mode = "buffered"
    # Power sorularda iki model birlikte calisir:
    # Sonnet analiz cikarir, Power model son karari verir.
    if model_selection.route == "power" and not explicit_model and power_preflight_allowed:
        reasoning_model = str(getattr(services.settings, "ayex_reasoning_model", "") or "").strip()
        if reasoning_model and reasoning_model != model_selection.model:
            try:
                pre_result = services.model.run_action(
                    text=f"{text}\n\nGorev: Yatirim/strateji sorusu icin riskleri, alternatifleri ve varsayimlari kisa analiz et.",
                    workspace=workspace,
                    model=reasoning_model,
                    history=history,
                    profile_context=combined_profile_context,
                    memory_context=combined_memory_context,
                    response_style="deep",
                    route_name="chat_power_pre_reasoning",
                )
                pre_text = str(getattr(pre_result, "text", "") or "").strip()
                if bool(getattr(pre_result, "ok", False)) and pre_text:
                    model_input = f"{model_input}\n\n[POWER_PRE_ANALYSIS]\n{pre_text[:1800]}"
                    logger.info(
                        "CHAT_MODEL_COLLAB pre_model=%s pre_tokens=%s",
                        reasoning_model,
                        len(pre_text.split()),
                    )
            except Exception as exc:
                logger.info("CHAT_MODEL_COLLAB_SKIP error=%s", exc)

    fallback_chain = [explicit_model] if explicit_model else list(getattr(model_selection, "fallback_chain", ()) or (model_selection.model,))
    max_attempts = 3
    if not fallback_chain:
        fallback_chain = [model_selection.model]
    attempt_models = fallback_chain[:max_attempts]
    for idx, candidate_model in enumerate(attempt_models):
        attempt_streamed = False
        try:
            stream_action = getattr(services.model, "stream_action", None)
            if callable(stream_callback) and callable(stream_action):
                try:
                    stream = stream_action(
                        model_input,
                        workspace=workspace,
                        model=candidate_model,
                        history=history,
                        profile_context=combined_profile_context,
                        memory_context=combined_memory_context,
                        response_style=response_style,
                        route_name=f"chat_{model_selection.route}_attempt{idx + 1}",
                        cancellation=stream_cancellation,
                    )
                    while True:
                        try:
                            delta = next(stream)
                        except StopIteration as stopped:
                            result = stopped.value
                            break
                        text_delta = str(delta or "")
                        if not text_delta:
                            continue
                        if not attempt_streamed and timings is not None:
                            timings.mark_first_token()
                        attempt_streamed = True
                        stream_callback(text_delta)
                    transport_mode = "native" if attempt_streamed else "buffered_fallback"
                except ProviderStreamingUnavailable:
                    result = services.model.run_action(
                        model_input,
                        workspace=workspace,
                        model=candidate_model,
                        history=history,
                        profile_context=combined_profile_context,
                        memory_context=combined_memory_context,
                        response_style=response_style,
                        route_name=f"chat_{model_selection.route}_attempt{idx + 1}_buffered",
                    )
                    transport_mode = "buffered_fallback"
                except (ProviderStreamCancelled, ProviderStreamInterrupted):
                    raise
                except Exception as exc:
                    if attempt_streamed:
                        raise ProviderStreamInterrupted("provider stream interrupted") from exc
                    raise
            else:
                result = services.model.run_action(
                    model_input,
                    workspace=workspace,
                    model=candidate_model,
                    history=history,
                    profile_context=combined_profile_context,
                    memory_context=combined_memory_context,
                    response_style=response_style,
                    route_name=f"chat_{model_selection.route}_attempt{idx + 1}",
                )
                if callable(stream_callback):
                    transport_mode = "buffered_fallback"
            raw_candidate_reply = str(getattr(result, "text", "") or "")
            candidate_reply = raw_candidate_reply if attempt_streamed else raw_candidate_reply.strip()
            result_ok = bool(getattr(result, "ok", False))
            candidate_used_model = str(getattr(result, "used_model", "") or candidate_model)
            if result_ok and len(candidate_reply.strip()) >= 10:
                reply = candidate_reply
                used_model_for_reply = candidate_used_model
                if idx > 0:
                    logger.info(
                        "CHAT_MODEL_FAILOVER_SUCCESS attempt=%d model=%s",
                        idx + 1,
                        used_model_for_reply,
                    )
                break
            if attempt_streamed:
                raise ProviderStreamInterrupted("provider stream completed without a valid reply")
            reply = ""
            logger.warning(
                "CHAT_MODEL_FAILOVER_NEXT attempt=%d model=%s ok=%s text_len=%d",
                idx + 1,
                candidate_model,
                result_ok,
                len(candidate_reply),
            )
        except (ProviderStreamCancelled, ProviderStreamInterrupted):
            raise
        except Exception as exc:
            reply = ""
            logger.warning(
                "CHAT_MODEL_FAILOVER_NEXT attempt=%d model=%s error=%s",
                idx + 1,
                candidate_model,
                str(exc),
            )
    return _ChatExecutionResult(
        result=result,
        reply=reply,
        model_input=model_input,
        used_model_for_reply=used_model_for_reply,
        transport_mode=transport_mode,
    )


def _normalize_cockpit_intent_text(text: str) -> str:
    lowered = str(text or "").lower().translate(
        str.maketrans(
            {
                "ı": "i",
                "ğ": "g",
                "ü": "u",
                "ş": "s",
                "ö": "o",
                "ç": "c",
            }
        )
    )
    normalized = unicodedata.normalize("NFKD", lowered)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", ascii_text).strip()


def _is_cockpit_status_query(text: str, *, intent_decision: ChatIntentDecision | None = None) -> bool:
    normalized = _normalize_cockpit_intent_text(text)
    if not normalized:
        return False
    if is_operator_intent_negative(text):
        return False
    canonical_intent = (
        intent_decision
        if isinstance(intent_decision, ChatIntentDecision)
        else classify_chat_intent(text)
    )
    if canonical_intent.mode == "operator_status":
        return True
    markers = (
        "ayex ia ne durumda",
        "ayex ia su an ne durumda",
        "ayex ne durumda",
        "ayex su an ne durumda",
        "su an sistem ne durumda",
        "su an neredeyiz",
        "su an nerede duruyoruz",
        "nerede duruyoruz",
        "simdi neredeyiz",
        "sistemin durumu ne",
        "sistem durumu ne",
        "ne yapmaliyiz",
        "siradaki adim ne",
        "sonraki adim ne",
        "projede durum ne",
        "proje durumu ne",
        "cockpit ne diyor",
        "operator cockpit ne diyor",
        "bekleyen ne var",
        "bekleyenler ne",
        "hangi isler bekliyor",
        "bugun nasil ilerleyelim",
        "bugun ne yapmaliyiz",
        "bugunku odagim ne",
        "bugunku ana odagim ne",
        "once hangi risk",
        "en dogru hamle ne",
        "sıradaki en doğru hamle ne",
        "siradaki en dogru hamle ne",
        "nasil ilerlemeliyiz",
        "nasil ilerleyelim",
        "neye odaklanmaliyim",
        "neye odaklanalim",
        "operator ne oneriyor",
        "ayex ia nasil ilerlemeli",
    )
    if any(marker in normalized for marker in markers):
        return True
    tokens = set(normalized.split())
    has_status_word = any(
        word in tokens
        for word in ("durum", "durumu", "durumda", "durumdayiz", "durumunu", "neredeyiz", "bekleyen", "bekleyenler")
    )
    has_system_scope = any(scope in normalized for scope in ("ayex", "sistem", "proje", "project", "cockpit", "operator"))
    has_operator_question = bool(tokens & {"bugun", "bugunku", "once", "siradaki", "sonraki", "hamle", "odak", "risk"})
    has_direction_word = bool(tokens & {"ilerleyelim", "ilerlemeliyiz", "yapmaliyiz", "yapalim", "netlestirelim", "oneriyor"})
    return (has_status_word and has_system_scope) or (has_operator_question and has_direction_word)


def _is_self_observation_query(text: str) -> bool:
    normalized = _normalize_cockpit_intent_text(text)
    if not normalized:
        return False
    markers = (
        "kendini nasil goruyor",
        "kendini nasil goruyorsun",
        "kendi dosyalarini oku",
        "kendi dosyalarini gorebiliyor",
        "kendi dosyalarini gorebiliyor musun",
        "kendi sistem dosyalarini",
        "kendi sistem dosyalarini gorebiliyor",
        "kendi sistem dosyalarini gorebiliyor musun",
        "sistem dosyalarini gorebiliyor",
        "sistem dosyalarini gorebiliyor musun",
        "proje dosyalarini gorebiliyor",
        "proje dosyalarini gorebiliyor musun",
        "dosyalarini oku",
        "dosyalarini gorebiliyor musun",
        "dosyalarini gorebiliyor",
        "repo durumun ne",
        "repo durumu ne",
        "repo gozlemine gore",
        "repo gozlemine dayanarak",
        "kendi repo gozlemine",
        "repo ozetine gore",
        "repo yapini anlat",
        "dosya haritan ne",
        "hangi dosyalar merkezi",
        "merkezi dosyalar",
        "self observation ne diyor",
        "self observation",
        "kendini gelistirmek icin",
        "kendi mevcut durumunu",
        "proje dosyalarini okuyabilsin",
        "tam olcekli gorebilsin",
        "agentic olarak kendisini",
        "5 faz",
        "bes faz",
        "bes asama",
        "next five phases",
    )
    if any(marker in normalized for marker in markers):
        return True
    tokens = set(normalized.split())
    has_self_scope = bool(tokens & {"kendini", "kendi", "repo", "dosya", "dosyalar", "dosyalarini", "sistem", "proje", "self"})
    observation_prefixes = ("oku", "gor", "gozlem", "tara", "incele", "harita", "merkez", "gelistir")
    has_observation = any(token.startswith(observation_prefixes) for token in tokens)
    has_ayex = "ayex" in tokens or "ayexia" in normalized or "ayex ia" in normalized
    if has_ayex and has_self_scope and has_observation:
        return True
    asks_about_system_files = "sistem" in tokens and bool(tokens & {"dosya", "dosyalar", "dosyalarini"}) and has_observation
    return bool(asks_about_system_files and bool(tokens & {"kendi", "sen", "senin"}))


def _safe_text(value: Any, fallback: str = "") -> str:
    text = str(value or "").strip()
    return text if text else fallback


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _safe_mapping(value: Any) -> dict[str, Any]:
    try:
        if isinstance(value, dict):
            return dict(value)
        if hasattr(value, "model_dump"):
            dumped = value.model_dump()
            return dict(dumped) if isinstance(dumped, dict) else {}
        if hasattr(value, "__dict__"):
            return dict(vars(value))
    except Exception:
        return {}
    return {}


def _safe_snapshot_text(value: Any, fallback: str = "", *, limit: int = 320) -> str:
    """Bound and redact the small text fields allowed into cockpit replies."""
    try:
        text = " ".join(str(value or "").split())
    except Exception:
        text = ""
    if not text:
        text = fallback
    text = re.sub(r"(?i)authorization\s*:\s*bearer\s+\S+", "[hassas değer gizlendi]", text)
    text = re.sub(
        r"(?i)(api[_-]?key|token|password|passwd|pass|secret|credential|jwt[_-]?secret)\s*[:=]\s*\S+",
        "[hassas değer gizlendi]",
        text,
    )
    text = re.sub(r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----", "[hassas değer gizlendi]", text)
    text = re.sub(r"(?<!\w)(?:/Users|/home|/var|/private|/tmp)/[^\s,;]+", "[özel yol gizlendi]", text)
    text = re.sub(r"(?i)(?<!\w)\.(?:env|ayex)(?:/[^\s,;]+|\.[^\s,;]+)?", "[özel kaynak gizlendi]", text)
    text = re.sub(r"\b[A-Za-z0-9_-]{32,}\b", "[hassas değer gizlendi]", text)
    return text[: max(40, min(500, int(limit or 320)))].strip()


def _snapshot_source_labels(values: Any) -> list[str]:
    labels = {
        "operator": "operator durumu",
        "today": "günlük odak",
        "projects": "proje durumu",
        "project_state": "proje durumu",
        "memory": "hafıza incelemesi",
        "actions": "aksiyon incelemesi",
        "performance": "yanıt performansı",
    }
    if not isinstance(values, (list, tuple, set)):
        return []
    return list(dict.fromkeys(labels[item] for item in values if isinstance(item, str) and item in labels))


def _quick_local_reply(text: str) -> str:
    normalized = _normalize_cockpit_intent_text(text)
    if not normalized:
        return ""
    tokens = normalized.split()
    if len(tokens) > 6:
        return ""
    token_set = set(tokens)
    if token_set & {"merhaba", "selam", "naber"}:
        return "Buradayım Ahmet. Ne netleşsin?"
    if token_set & {"nasilsin", "nasilsinn", "nasilsinm"}:
        return "Hazırım. Bugün odağı, riski veya sıradaki hamleyi netleştirebiliriz."
    if token_set & {"tesekkur", "sagol", "eyvallah"}:
        return "Tamam. Gerektiğinde kısa ve net devam ederiz."
    if normalized in {"ok", "tamam", "peki", "devam", "anladim", "olur"}:
        return "Tamam. Bir sonraki adımı söyle, toparlayayım."
    return ""


def _build_quick_local_chat_response(
    *,
    services: BackendServices,
    session_id: str,
    reply: str,
    project_metrics: dict[str, Any],
    memory_candidate_metrics: dict[str, Any],
    memory_review_enqueue_metrics: dict[str, Any],
    understanding_metrics: dict[str, Any],
    answer_specificity_metrics: dict[str, Any],
    idempotency_key: str = "",
) -> ChatResponse:
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source="local_fast",
        latency_ms=0,
        metrics={
            "ok": True,
            "source": "local_fast",
            "intent": "quick_local",
            "response_mode": "quick",
            **project_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **understanding_metrics,
            **answer_specificity_metrics,
        },
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="quick",
            metadata={"source": "local_fast", "message_id": assistant_message.get("id", ""), **project_metrics},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "source": "local_fast",
            "ok": True,
            "latency_ms": 0,
            "response_mode": "quick",
            "response_style": "quick",
            "route": "local_fast",
            **project_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **understanding_metrics,
            **answer_specificity_metrics,
        },
    )


def _build_personal_state_chat_response(
    *,
    services: BackendServices,
    session_id: str,
    intent: PersonalStateChatIntent,
    project_metrics: dict[str, Any],
    memory_candidate_metrics: dict[str, Any],
    memory_review_enqueue_metrics: dict[str, Any],
    understanding_metrics: dict[str, Any],
    answer_specificity_metrics: dict[str, Any],
    idempotency_key: str = "",
) -> ChatResponse:
    proposal_metrics: dict[str, Any] = {}
    if not intent.accepted:
        reply = personal_state_chat_rejection_reply()
        source = "personal_state_guard"
        ok = False
    else:
        result = create_personal_state_chat_proposal(getattr(services, "personal_state", None), intent)
        if result.created:
            reply = personal_state_chat_success_reply(intent)
            source = "personal_state_proposal"
            ok = True
            proposal_metrics = {
                "personal_state_proposal_id": result.proposal_id,
                "personal_state_proposal_type": result.item_type,
                "personal_state_proposal_status": result.status,
            }
        else:
            reply = personal_state_chat_failure_reply(intent)
            source = "personal_state_proposal"
            ok = False

    response_metrics = {
        "ok": ok,
        "source": source,
        "intent": "personal_state_create",
        "response_mode": "personal_state_proposal",
        **proposal_metrics,
        **project_metrics,
        **memory_candidate_metrics,
        **memory_review_enqueue_metrics,
        **understanding_metrics,
        **answer_specificity_metrics,
    }
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source=source,
        latency_ms=0,
        metrics=response_metrics,
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="personal_state_proposal",
            metadata={"source": source, "message_id": assistant_message.get("id", ""), **project_metrics},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "latency_ms": 0,
            "response_style": "personal_state_guarded",
            "route": "local_personal_state_proposal",
            **response_metrics,
        },
    )


def _build_action_request_chat_response(
    *,
    services: BackendServices,
    session_id: str,
    text: str,
    user_id: str,
    project_metrics: dict[str, Any],
    memory_candidate_metrics: dict[str, Any],
    memory_review_enqueue_metrics: dict[str, Any],
    understanding_metrics: dict[str, Any],
    answer_specificity_metrics: dict[str, Any],
    idempotency_key: str = "",
) -> ChatResponse:
    decision = extract_action_proposal_draft(text)
    proposal = None
    if decision.draft is not None:
        service = getattr(services, "low_risk_actions", None)
        if service is not None:
            try:
                proposal = service.propose_document(
                    title=decision.draft.title,
                    content=decision.draft.content,
                    user_id=user_id,
                )
            except Exception:
                proposal = None

    if proposal:
        reply = (
            "Belge teklifi hazırlandı; henüz hiçbir dosya yazılmadı. "
            "Action Review alanında riski ve hedefi kontrol edip önce onaylayabilir, sonra ayrı bir kararla çalıştırabilirsin."
        )
        source = "action_proposal"
        ok = True
        proposal_id = str(proposal.get("id") or "")
        reason = str(decision.reason or "explicit_low_risk_document_create")
    else:
        reply = (
            "Bu talebi uygulamadım. Güvenli aksiyon pilotu şu an yalnızca başlığı ve içeriği açıkça verilen yeni belge "
            "tekliflerini kabul ediyor; silme, düzenleme, patch, shell ve dış sistem işlemleri kapalı."
        )
        source = "action_guard"
        ok = False
        proposal_id = ""
        reason = str(decision.reason or "action_request_not_supported")

    response_metrics = {
        "ok": ok,
        "source": source,
        "intent": "action_request",
        "response_mode": "action_request",
        "action_proposal_id": proposal_id,
        "action_proposal_created": bool(proposal_id),
        "action_requires_approval": True,
        "action_executed": False,
        "action_reason": reason,
        **project_metrics,
        **memory_candidate_metrics,
        **memory_review_enqueue_metrics,
        **understanding_metrics,
        **answer_specificity_metrics,
    }
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source=source,
        latency_ms=0,
        metrics=response_metrics,
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="action_request",
            metadata={"source": source, "message_id": assistant_message.get("id", ""), **project_metrics},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "latency_ms": 0,
            "response_style": "action_guarded",
            "route": "local_action_proposal",
            **response_metrics,
        },
    )


def _build_cockpit_chat_summary(services: BackendServices | None = None) -> _CockpitChatSummary:
    source_status = {
        "insights": False,
        "operator": False,
        "projects": False,
        "memory": False,
        "actions": False,
        "operator_snapshot": False,
    }
    try:
        snapshot = operator_snapshot(services)
    except Exception:
        return _CockpitChatSummary(
            ok=False,
            system_state="Sistem durumu doğrulanamadı.",
            primary_focus="Tek güvenilir operatör özetini yeniden doğrulamak.",
            top_risk="Güncel operatör verisi olmadan kesin durum hükmü verilemez.",
            next_best_step="Operatör durum kaynağını doğrula ve durum sorusunu yeniden dene.",
            pending_attention="Bekleyen kayıt sayıları şu an doğrulanamadı.",
            project_summary="Aktif proje özeti şu an doğrulanamadı.",
            health_label="Bilinmiyor",
            risk_level="warning",
            memory_pending=0,
            approvals=0,
            patch_proposals=0,
            low_risk_action_proposals=0,
            freshness_note="Ana operatör özeti şu an kullanılamıyor.",
            source_status=source_status,
        )

    snapshot_data = _safe_mapping(snapshot)
    read_only = snapshot_data.get("read_only") is True
    if not read_only:
        return _CockpitChatSummary(
            ok=False,
            system_state="Sistem durumu güvenli biçimde doğrulanamadı.",
            primary_focus="Salt okunur operatör kaynağını yeniden doğrulamak.",
            top_risk="Kaynağın salt okunur sınırı doğrulanamadı.",
            next_best_step="Operatör durum özetinin güvenlik sözleşmesini doğrula.",
            pending_attention="Bekleyen kayıt sayıları gösterilmiyor.",
            project_summary="Aktif proje özeti gösterilmiyor.",
            health_label="Bilinmiyor",
            risk_level="warning",
            memory_pending=0,
            approvals=0,
            patch_proposals=0,
            low_risk_action_proposals=0,
            freshness_note="Güvenli durum özeti sözleşmesi doğrulanamadı.",
            source_status=source_status,
        )

    source_status["operator_snapshot"] = True
    health = _safe_mapping(snapshot_data.get("health"))
    focus = _safe_mapping(snapshot_data.get("focus"))
    pending_data = _safe_mapping(snapshot_data.get("pending"))
    freshness = _safe_mapping(snapshot_data.get("freshness"))

    memory_pending = _safe_int(pending_data.get("memory"))
    approvals = _safe_int(pending_data.get("approvals"))
    patch_proposals = _safe_int(pending_data.get("patch_proposals"))
    low_risk_action_proposals = _safe_int(pending_data.get("low_risk_action_proposals"))
    health_label = _safe_snapshot_text(health.get("label"), "Bilinmiyor", limit=80)
    health_reason = _safe_snapshot_text(
        health.get("reason"),
        "Sistem sağlık gerekçesi henüz üretilmedi.",
        limit=240,
    )
    active_project = _safe_snapshot_text(focus.get("active_project_name"), "", limit=100)
    today_focus = _safe_snapshot_text(focus.get("today_focus"), "", limit=240)
    project_summary = _safe_snapshot_text(
        focus.get("project_summary"),
        "Aktif proje özeti henüz üretilmedi.",
        limit=280,
    )
    if active_project and active_project.casefold() not in project_summary.casefold():
        project_summary = f"Aktif proje {active_project}. {project_summary}"[:320].strip()
    primary_focus = today_focus or (
        f"{active_project} projesinin mevcut durumunu netleştirmek." if active_project else "Bugünkü odağı netleştirmek."
    )

    freshness_parts: list[str] = []
    stale_labels = _snapshot_source_labels(freshness.get("stale_sources"))
    degraded_labels = _snapshot_source_labels(freshness.get("degraded_sources"))
    project_age_days = freshness.get("project_age_days")
    if "proje durumu" in stale_labels:
        if isinstance(project_age_days, int) and project_age_days >= 0:
            freshness_parts.append(f"Proje durumu {project_age_days} gündür güncellenmemiş olabilir.")
        else:
            freshness_parts.append("Proje durumu güncelliğini yitirmiş olabilir.")
    elif stale_labels:
        freshness_parts.append(f"Güncelliğini yitirmiş kaynaklar: {', '.join(stale_labels)}.")
    if degraded_labels:
        freshness_parts.append(f"Kısmi çalışan kaynaklar: {', '.join(degraded_labels)}.")
    freshness_note = " ".join(freshness_parts)

    risk_level_raw = str(health.get("risk_level") or "unknown").strip().lower()
    risk_level = risk_level_raw if risk_level_raw in {"low", "warning", "high", "critical", "unknown"} else "unknown"
    system_state = f"{health_label}. {health_reason}".strip()

    return _CockpitChatSummary(
        ok=bool(snapshot_data.get("ok", True)),
        system_state=system_state,
        primary_focus=primary_focus,
        top_risk=_safe_snapshot_text(focus.get("top_risk"), health_reason, limit=240),
        next_best_step=_safe_snapshot_text(
            focus.get("next_step"),
            "Önce güncel operatör durumunu doğrula.",
            limit=240,
        ),
        pending_attention=(
            f"{memory_pending} hafıza adayı, {approvals} onay, {patch_proposals} yama teklifi ve "
            f"{low_risk_action_proposals} düşük riskli aksiyon teklifi bekliyor."
            if memory_pending or approvals or patch_proposals or low_risk_action_proposals
            else "Bekleyen operatör kaydı görünmüyor."
        ),
        project_summary=project_summary,
        health_label=health_label,
        risk_level=risk_level,
        memory_pending=memory_pending,
        approvals=approvals,
        patch_proposals=patch_proposals,
        low_risk_action_proposals=low_risk_action_proposals,
        freshness_note=freshness_note,
        source_status=source_status,
    )


def _build_self_observation_chat_summary(services: BackendServices | None = None) -> _SelfObservationChatSummary:
    persisted = _persisted_self_observation_chat_summary(services)
    if persisted is not None:
        return persisted

    source_status = {
        "repo_map": False,
        "system_understanding": False,
        "reader_summaries": False,
        "architect_review": False,
        "improvement_plan": False,
        "self_edit_proposals": False,
        "proposal_preview": False,
        "verified_apply_loop": False,
    }
    repo: dict[str, Any] = {}
    understanding: dict[str, Any] = {}
    readers: dict[str, Any] = {}
    architect: dict[str, Any] = {}
    plan: dict[str, Any] = {}
    proposals: dict[str, Any] = {}
    proposal_preview: dict[str, Any] = {}
    apply_loop: dict[str, Any] = {}

    try:
        repo = build_repo_map(PROJECT_ROOT)
        source_status["repo_map"] = bool(repo.get("read_only"))
    except Exception:
        repo = {}
    try:
        understanding = build_system_understanding(PROJECT_ROOT)
        source_status["system_understanding"] = bool(understanding.get("read_only"))
    except Exception:
        understanding = {}
    try:
        readers = build_reader_summaries(PROJECT_ROOT)
        source_status["reader_summaries"] = bool(readers.get("read_only"))
    except Exception:
        readers = {}
    try:
        architect = build_architect_review(PROJECT_ROOT)
        source_status["architect_review"] = bool(architect.get("read_only"))
    except Exception:
        architect = {}
    try:
        plan = build_improvement_plan(PROJECT_ROOT)
        source_status["improvement_plan"] = bool(plan.get("read_only"))
    except Exception:
        plan = {}
    try:
        proposals = build_self_edit_proposals(PROJECT_ROOT)
        source_status["self_edit_proposals"] = bool(proposals.get("read_only"))
    except Exception:
        proposals = {}
    try:
        proposal_preview = build_proposal_preview(PROJECT_ROOT)
        source_status["proposal_preview"] = bool(proposal_preview.get("read_only"))
    except Exception:
        proposal_preview = {}
    try:
        apply_loop = build_verified_apply_loop(PROJECT_ROOT)
        source_status["verified_apply_loop"] = bool(apply_loop.get("read_only"))
    except Exception:
        apply_loop = {}

    central_files = [
        str(item.get("path") or "").strip()
        for item in list(repo.get("central_files") or [])[:6]
        if str(item.get("path") or "").strip()
    ]
    priorities = list(plan.get("priorities") or [])
    fallback_next = ""
    if priorities:
        fallback_next = str(priorities[0].get("title") or "").strip()
    return _SelfObservationChatSummary(
        ok=any(source_status.values()),
        repo_summary=_safe_text(repo.get("summary"), "Repo self-observation şu an okunamadı."),
        current_identity=_safe_text(
            understanding.get("current_identity"),
            "AYEX-IA kendini private personal cognitive OS ve operator cockpit prototipi olarak konumlandırıyor.",
        ),
        central_files=central_files,
        top_risk=_safe_text(
            architect.get("biggest_risk"),
            _safe_text(understanding.get("biggest_risk"), "Self-observation riski okunamadı."),
        ),
        next_best_step=_safe_text(
            architect.get("next_architecture_move"),
            _safe_text(understanding.get("next_best_step"), fallback_next or "Önce self-observation kaynaklarını doğrula."),
        ),
        architecture_summary=_safe_text(architect.get("architecture_summary"), "Architect review şu an okunamadı."),
        weakest_layer=_safe_text(architect.get("weakest_layer"), "Zayıf katman okunamadı."),
        proposal_count=len(list(proposals.get("proposals") or [])),
        proposal_preview_title=_safe_text(proposal_preview.get("title"), "Proposal preview okunamadı."),
        proposal_preview_risk=_safe_text(proposal_preview.get("risk_level"), "unknown"),
        reader_summary_count=_safe_int(readers.get("summary_count")),
        apply_enabled=bool(apply_loop.get("apply_enabled", False)),
        source_status=source_status,
    )


def _persisted_self_observation_chat_summary(
    services: BackendServices | None,
) -> _SelfObservationChatSummary | None:
    provider = getattr(services, "repo_observation", None) if services is not None else None
    if provider is None or not hasattr(provider, "latest"):
        return None
    try:
        row = _safe_mapping(provider.latest())
    except Exception:
        return None
    if not row:
        return None

    result = _safe_mapping(row.get("result"))
    freshness = str(result.get("freshness_status") or "unknown").strip().lower()
    freshness_labels = {
        "fresh": "güncel",
        "partial": "kısmi",
        "stale": "güncel değil",
        "unknown": "doğrulanamadı",
    }
    total_files = _safe_int(result.get("total_files_indexed"))
    areas = _safe_mapping(result.get("area_counts"))
    central_count = _safe_int(result.get("central_files_count"))
    repo_summary = (
        f"Son güvenli repo gözlemi {total_files} dosyayı {len(areas)} alanda indeksledi; "
        f"{central_count} merkezi dosya belirlendi ve gözlem {freshness_labels.get(freshness, 'doğrulanamadı')}."
    )

    reader_items = [
        _safe_mapping(item)
        for item in list(result.get("reader_items") or [])[:6]
    ]
    central_files = [
        _safe_snapshot_text(item.get("path"), "", limit=180)
        for item in reader_items
        if _safe_snapshot_text(item.get("path"), "", limit=180)
    ]
    weakest_layer = _safe_snapshot_text(
        result.get("weakest_layer"),
        "Güncel proje durumu ve onaya bağlı geliştirme zinciri.",
        limit=240,
    )
    if freshness == "stale":
        top_risk = "Repo gözlemi kod tabanındaki son değişiklikleri temsil etmiyor."
        next_best_step = "Sistem alanından güvenli repo gözlemini yenile; sonra geliştirme kararını güncel özet üzerinden ver."
    elif freshness == "unknown":
        top_risk = "Repo gözleminin kapsamı veya güncelliği tam doğrulanamadı."
        next_best_step = "Repo gözlemini güvenli sınırlar içinde yenile ve eksik kaynakları doğrula."
    else:
        top_risk = weakest_layer
        next_best_step = _safe_snapshot_text(
            result.get("next_architecture_move"),
            "Kayıtlı proje durumunu güncelle ve repo gözlemini operatör özetine bağla.",
            limit=320,
        )

    source_status = {
        "repo_map": True,
        "system_understanding": True,
        "reader_summaries": bool(result.get("reader_summary_count")),
        "architect_review": bool(result.get("architecture_label")),
        "improvement_plan": bool(result.get("next_architecture_move")),
        "self_edit_proposals": False,
        "proposal_preview": False,
        "verified_apply_loop": True,
    }
    return _SelfObservationChatSummary(
        ok=freshness in {"fresh", "partial"},
        repo_summary=repo_summary,
        current_identity="AYEX-IA, özel ve yerel öncelikli bir kişisel işletim sistemi ile operatör merkezidir.",
        central_files=central_files,
        top_risk=top_risk,
        next_best_step=next_best_step,
        architecture_summary=_safe_snapshot_text(
            result.get("strongest_layer"),
            "Operatör özeti, güvenlik kapıları ve sınırlı repo gözlemi çalışıyor.",
            limit=320,
        ),
        weakest_layer=weakest_layer,
        proposal_count=0,
        proposal_preview_title="Değişiklik teklifi bu yanıtta üretilmedi.",
        proposal_preview_risk=str(result.get("risk_level") or "unknown")[:24],
        reader_summary_count=_safe_int(result.get("reader_summary_count")),
        apply_enabled=False,
        source_status=source_status,
    )


def _render_self_observation_chat_reply(summary: _SelfObservationChatSummary, *, compact: bool = False) -> str:
    if summary.ok:
        prefix = ""
    elif "gözlem güncel değil" in summary.repo_summary:
        prefix = "Repo gözlemi güncel değil; kayıtlı güvenli özet üzerinden sınırlı yanıt: "
    else:
        prefix = "Repo gözlem kaynakları kısmen okunamadı; mevcut güvenli bağlama göre: "
    source_total = len(summary.source_status)
    source_ok = sum(1 for value in summary.source_status.values() if value)
    central = ", ".join(summary.central_files[:5]) if summary.central_files else "Merkezi dosya listesi şu an okunamadı."
    execution_note = "kapalı" if not summary.apply_enabled else "açık"
    lines = [
        (
            f"{prefix}Kısa hüküm: AYEX-IA kendi kod tabanının güvenli haritasını salt okunur olarak okuyabiliyor; "
            "kendi başına kod değiştirmiyor."
        ),
        f"Repo özeti: {summary.repo_summary}",
        f"Sistem kimliği: {summary.current_identity}",
        f"Merkezi dosyalar: {central}",
        f"Mimari durum: {summary.architecture_summary}",
        f"En zayıf katman: {summary.weakest_layer}",
        f"En büyük risk: {summary.top_risk}",
        f"Sıradaki geliştirme: {summary.next_best_step}",
        f"Güvenlik sınırı: Bu yanıt değişiklik üretmez; kod uygulama yolu {execution_note}.",
        f"Kaynak durumu: {source_ok}/{source_total} güvenli repo gözlem kaynağı okundu.",
    ]
    if compact:
        return " ".join(lines[index] for index in (0, 1, 6, 7, 8))
    return "\n\n".join(lines)


def _prefers_compact_status_reply(text: str) -> bool:
    normalized = _normalize_cockpit_intent_text(text)
    return any(marker in normalized for marker in ("kisa", "tek paragraf", "ozet", "net cevap"))


def _build_self_observation_chat_response(
    *,
    services: BackendServices,
    session_id: str,
    project_metrics: dict[str, Any],
    memory_candidate_metrics: dict[str, Any],
    memory_review_enqueue_metrics: dict[str, Any],
    understanding_metrics: dict[str, Any],
    answer_specificity_metrics: dict[str, Any],
    request_text: str = "",
    idempotency_key: str = "",
) -> ChatResponse:
    summary = _build_self_observation_chat_summary(services)
    reply = _render_self_observation_chat_reply(
        summary,
        compact=_prefers_compact_status_reply(request_text),
    )
    repo_files_match = re.search(r"(?:with|:)\s*([0-9]+)\s*(?:files|dosya)", summary.repo_summary)
    repo_files_indexed = _safe_int(repo_files_match.group(1)) if repo_files_match else 0
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source="self_observation",
        latency_ms=0,
        metrics={
            "ok": summary.ok,
            "source": "self_observation",
            "intent": "self_observation",
            "response_mode": "self_observation",
            "read_only": True,
            **project_metrics,
        },
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="self_observation",
            metadata={"source": "self_observation", "message_id": assistant_message.get("id", ""), **project_metrics},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "source": "self_observation",
            "ok": summary.ok,
            "read_only": True,
            "intent": "self_observation",
            "response_mode": "self_observation",
            "self_observation_source_status": summary.source_status,
            "repo_files_indexed": repo_files_indexed,
            "reader_summary_count": summary.reader_summary_count,
            "improvement_priority_count": summary.proposal_count,
            "proposal_preview_title": summary.proposal_preview_title,
            "proposal_preview_risk": summary.proposal_preview_risk,
            "central_file_count": len(summary.central_files),
            "apply_enabled": summary.apply_enabled,
            **project_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **answer_specificity_metrics,
            **understanding_metrics,
        },
    )


def _render_cockpit_chat_reply(summary: _CockpitChatSummary, *, compact: bool = False) -> str:
    snapshot_available = bool(summary.source_status.get("operator_snapshot"))
    prefix = "" if snapshot_available else "Ana operatör özeti şu an okunamadı. Güvenli sınırlı yanıt: "
    lines = [
        f"{prefix}Kısa hüküm: {summary.system_state}",
        f"Bugünkü ana odak: {summary.primary_focus}",
        f"Kritik risk: {summary.top_risk}",
        f"Bekleyenler: {summary.pending_attention}",
        f"Tek sonraki hamle: {summary.next_best_step}",
    ]
    if summary.project_summary:
        lines.insert(2, f"Proje zemini: {summary.project_summary}")
    if summary.freshness_note:
        lines.insert(-1, f"Veri güncelliği: {summary.freshness_note}")
    separator = " " if compact else "\n\n"
    return separator.join(line for line in lines if line.strip())


def _build_cockpit_chat_response(
    *,
    services: BackendServices,
    session_id: str,
    project_metrics: dict[str, Any],
    memory_candidate_metrics: dict[str, Any],
    memory_review_enqueue_metrics: dict[str, Any],
    understanding_metrics: dict[str, Any],
    answer_specificity_metrics: dict[str, Any],
    request_text: str = "",
    idempotency_key: str = "",
) -> ChatResponse:
    summary = _build_cockpit_chat_summary(services)
    reply = _render_cockpit_chat_reply(
        summary,
        compact=_prefers_compact_status_reply(request_text),
    )
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source="cockpit_status",
        latency_ms=0,
        metrics={
            "ok": summary.ok,
            "source": "cockpit_status",
            "intent": "cockpit_status",
            "response_mode": "cockpit_status",
            "read_only": True,
            "memory_pending": summary.memory_pending,
            "approvals": summary.approvals,
            "patch_proposals": summary.patch_proposals,
            "low_risk_action_proposals": summary.low_risk_action_proposals,
            **project_metrics,
        },
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="cockpit_status",
            metadata={"source": "cockpit_status", "message_id": assistant_message.get("id", ""), **project_metrics},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "source": "cockpit_status",
            "ok": summary.ok,
            "read_only": True,
            "intent": "cockpit_status",
            "response_mode": "cockpit_status",
            "cockpit_source_status": summary.source_status,
            "system_state": summary.system_state,
            "primary_focus": summary.primary_focus,
            "risk_level": summary.risk_level,
            "memory_pending": summary.memory_pending,
            "approvals": summary.approvals,
            "patch_proposals": summary.patch_proposals,
            "low_risk_action_proposals": summary.low_risk_action_proposals,
            **project_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **answer_specificity_metrics,
            **understanding_metrics,
        },
    )


def _normalize_reply(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def _naturalize_reply_text(reply: str, *, response_mode: str = "") -> tuple[str, dict[str, Any]]:
    """Remove narrow assistant/debug boilerplate before persistence."""
    original = str(reply or "").strip()
    if not original:
        return original, {"reply_naturalized": False, "reply_naturalized_rules": []}

    text = original
    rules: list[str] = []

    prefix_replacements = (
        ("Elbette, ", ""),
        ("Tabii ki, ", ""),
        ("Tabii, ", ""),
        ("Bir yapay zeka olarak, ", ""),
        ("Bir AI olarak, ", ""),
    )
    for old, new in prefix_replacements:
        if text.startswith(old):
            text = new + text[len(old) :]
            rules.append(f"prefix:{old.strip()}")

    sterile_sentences = (
        "Size yardımcı olmaktan memnuniyet duyarım.",
        "Size yardimci olmaktan memnuniyet duyarim.",
        "Yardımcı olmaktan memnuniyet duyarım.",
        "Yardimci olmaktan memnuniyet duyarim.",
        "Başka bir konuda yardımcı olabilir miyim?",
        "Baska bir konuda yardimci olabilir miyim?",
    )
    for phrase in sterile_sentences:
        if phrase in text:
            text = text.replace(phrase, "")
            rules.append(f"phrase:{phrase[:24]}")

    debug_line_markers = (
        "Kaynak durumu:",
        "Güvenlik sınırı:",
        "Guvenlik siniri:",
        "Endpoint ok",
        "read-only doğrulaması",
        "read-only dogrulamasi",
        "Cevap izleri",
        "CEVAP İZLERİ",
        "CEVAP IZLERI",
    )
    kept_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if any(stripped.startswith(marker) or marker in stripped for marker in debug_line_markers):
            rules.append("debug_line")
            continue
        kept_lines.append(line)
    text = "\n".join(kept_lines)

    if response_mode == "conversation_repair":
        repair_noise = (
            "Anlıyorum, ",
            "Anliyorum, ",
        )
        for old in repair_noise:
            if text.startswith(old) and len(text.split()) > 8:
                text = text[len(old) :]
                rules.append(f"repair_prefix:{old.strip()}")

    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        text = original
        rules = []

    return text, {"reply_naturalized": text != original, "reply_naturalized_rules": rules[:8]}


def _is_stale_intel_duplicate(dedup: dict[str, Any] | None) -> bool:
    if not dedup:
        return False
    metrics = dict(dedup.get("metrics") or {})
    source = str(dedup.get("source") or metrics.get("source") or "").strip().lower()
    if source == "live_inventory":
        return True
    try:
        if int(metrics.get("event_count") or 0) > 0:
            return True
    except Exception:
        pass
    route_reason = str(dedup.get("route_reason") or metrics.get("route_reason") or "").strip().lower()
    if "intel" in route_reason or "live" in route_reason:
        return True
    text = str(dedup.get("text") or "").lower()
    return "proaktif brief" in text or "sorguya ilgili intel" in text


def _message_understanding_metrics(message_understanding: Any) -> dict[str, Any]:
    return {
        "message_domain": str(getattr(message_understanding, "domain", "") or ""),
        "message_intent": str(getattr(message_understanding, "intent", "") or ""),
        "message_mode": str(getattr(message_understanding, "mode", "") or ""),
        "message_understanding_reasons": list(getattr(message_understanding, "reasons", ()) or ()),
    }


def _context_engine_failure_reason(exc: Exception) -> str:
    reason = str(exc)
    if reason == "default_seed_context_missing":
        return "context_seed_missing"
    if reason in {
        "context_bundle_json_malformed",
        "context_bundle_schema_invalid",
        "context_bundle_root_must_be_object",
        "context_bundle_read_failed",
    }:
        return "context_seed_invalid"
    return "context_retrieval_failed"


def _build_context_engine_context(text: str) -> tuple[str, dict[str, Any]]:
    metrics: dict[str, Any] = {
        "context_engine_enabled": True,
        "context_packet_used": False,
        "context_retrieval_intent": "",
        "context_selected_item_count": 0,
        "context_candidate_pattern_count": 0,
        "context_selected_domains": [],
    }
    try:
        bundle = load_default_seed_context_bundle()
        metrics.update(
            {
                "project_ingestion_used": False,
                "project_ingestion_ok": False,
                "project_ingestion_warning_count": 0,
            }
        )
        try:
            ingestion = ingest_ayex_project_knowledge()
            bundle = merge_project_ingestion_into_bundle(bundle, ingestion)
            ingestion_summary = summarize_project_ingestion(ingestion)
            metrics.update(
                {
                    "project_ingestion_used": bool(ingestion.ok and ingestion.project_record is not None),
                    "project_ingestion_ok": bool(ingestion.ok),
                    "project_ingestion_warning_count": len(ingestion_summary.get("warnings") or []),
                }
            )
        except Exception:
            metrics["project_ingestion_failure_reason"] = "project_ingestion_failed"
        packet = retrieve_context(bundle, ContextRetrievalRequest(query=text, max_items=8))
        summary = summarize_context_packet(packet)
        metrics.update(
            {
                "context_retrieval_intent": summary.get("intent", ""),
                "context_selected_item_count": int(summary.get("item_count", 0) or 0),
                "context_candidate_pattern_count": int(summary.get("candidate_pattern_count", 0) or 0),
                "context_selected_domains": list(summary.get("selected_domains") or []),
            }
        )
        prompt_text = format_context_packet_for_prompt(packet)
        if prompt_text:
            metrics["context_packet_used"] = True
        return prompt_text, metrics
    except ContextStoreError as exc:
        metrics["context_failure_reason"] = _context_engine_failure_reason(exc)
        return "", metrics
    except Exception:
        metrics["context_failure_reason"] = "context_retrieval_failed"
        return "", metrics


def _suppressed_context_engine_metrics(reason: str) -> dict[str, Any]:
    return {
        "context_engine_enabled": True,
        "context_packet_used": False,
        "context_retrieval_intent": "",
        "context_selected_item_count": 0,
        "context_candidate_pattern_count": 0,
        "context_selected_domains": [],
        "project_ingestion_used": False,
        "project_ingestion_ok": False,
        "project_ingestion_warning_count": 0,
        "context_suppressed_reason": reason,
    }


def _extract_memory_candidate_preview(text: str) -> tuple[Any | None, dict[str, Any]]:
    metrics: dict[str, Any] = {
        "memory_candidate_extraction_used": True,
        "memory_candidate_extraction_ok": False,
        "memory_candidate_count": 0,
        "memory_candidate_review_required_count": 0,
        "memory_candidate_session_only_count": 0,
        "memory_candidate_disposition_counts": {},
        "memory_candidate_type_counts": {},
    }
    try:
        batch = extract_memory_candidates_from_user_text(text)
        summary = summarize_memory_candidate_batch(batch)
        compact_summary = {
            "candidate_count": int(summary.get("candidate_count", 0) or 0),
            "disposition_counts": dict(summary.get("disposition_counts") or {}),
            "type_counts": dict(summary.get("type_counts") or {}),
            "review_required_count": int(summary.get("review_required_count", 0) or 0),
            "session_only_count": int(summary.get("session_only_count", 0) or 0),
            "top_candidate_summaries": list(summary.get("top_candidate_summaries") or [])[:3],
            "warnings": list(summary.get("warnings") or []),
            "discarded_reason_codes": list(summary.get("discarded_reason_codes") or []),
        }
        metrics.update(
            {
                "memory_candidate_extraction_ok": True,
                "memory_candidate_count": compact_summary["candidate_count"],
                "memory_candidate_review_required_count": compact_summary["review_required_count"],
                "memory_candidate_session_only_count": compact_summary["session_only_count"],
                "memory_candidate_disposition_counts": compact_summary["disposition_counts"],
                "memory_candidate_type_counts": compact_summary["type_counts"],
                "memory_candidate_preview": compact_summary,
            }
        )
        return batch, metrics
    except Exception:
        metrics["memory_candidate_failure_reason"] = "memory_candidate_extraction_failed"
        return None, metrics


def _personal_state_memory_suppression_metrics() -> dict[str, Any]:
    return {
        "memory_candidate_extraction_used": False,
        "memory_candidate_extraction_ok": False,
        "memory_candidate_count": 0,
        "memory_candidate_review_required_count": 0,
        "memory_candidate_session_only_count": 0,
        "memory_candidate_disposition_counts": {},
        "memory_candidate_type_counts": {},
        "memory_candidate_suppressed_reason": "personal_state_command",
    }


def _build_memory_candidate_preview(text: str) -> dict[str, Any]:
    _batch, metrics = _extract_memory_candidate_preview(text)
    return metrics


def _memory_review_enqueue_base_metrics(settings: Any) -> dict[str, Any]:
    enabled = bool(getattr(settings, "memory_review_auto_enqueue_enabled", False))
    return {
        "memory_review_auto_enqueue_enabled": enabled,
        "memory_review_enqueue_attempted": False,
        "memory_review_enqueue_ok": False,
        "memory_review_enqueueable_count": 0,
        "memory_review_enqueued_count": 0,
        "memory_review_duplicate_suppressed_count": 0,
    }


def _build_memory_review_enqueue_metrics(candidate_batch: Any | None, settings: Any) -> dict[str, Any]:
    metrics = _memory_review_enqueue_base_metrics(settings)
    if not metrics["memory_review_auto_enqueue_enabled"]:
        return metrics
    if candidate_batch is None:
        metrics["memory_review_enqueue_failure_reason"] = "memory_candidate_extraction_failed"
        return metrics

    metrics["memory_review_enqueue_attempted"] = True
    try:
        queue_path = getattr(settings, "memory_review_queue_path", ".ayex/memory_review_queue.jsonl")
        result = enqueue_memory_review_candidates(list(getattr(candidate_batch, "candidates", []) or []), queue_path=queue_path)
        metrics.update(
            {
                "memory_review_enqueue_ok": True,
                "memory_review_enqueueable_count": int(result.get("enqueueable_count", 0) or 0),
                "memory_review_enqueued_count": int(result.get("enqueued_count", 0) or 0),
                "memory_review_duplicate_suppressed_count": int(result.get("duplicate_suppressed_count", 0) or 0),
            }
        )
        malformed = int(result.get("malformed_queue_count", 0) or 0)
        if malformed:
            metrics["memory_review_malformed_queue_count"] = malformed
        return metrics
    except Exception:
        metrics["memory_review_enqueue_failure_reason"] = "memory_review_enqueue_failed"
        return metrics


def _should_force_grounded_reply(reply: str) -> bool:
    low = _normalize_reply(reply)
    return any(marker in low for marker in _NO_DATA_MARKERS)


def _is_live_data_query(text: str) -> bool:
    low = _normalize_reply(text)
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
    return any(marker in low for marker in markers)


def _should_suppress_memory(text: str) -> bool:
    if _is_live_data_query(text):
        return True
    if is_market_decision_query(text):
        return True
    low = _normalize_reply(text)
    if any(
        marker in low
        for marker in (
            "tatmin etmiyor",
            "tatmin edici degil",
            "tatmin edici değil",
            "yapay geliyor",
            "robot gibi",
            "bos sohbet",
            "boş sohbet",
            "cevaplari iyi degil",
            "cevaplar iyi degil",
            "cevapları iyi değil",
            "kafam karisiyor",
            "kafam karışıyor",
            "anlamiyorum",
            "anlamıyorum",
        )
    ):
        return True
    current_domain_markers = (
        "guncel makro",
        "güncel makro",
        "makro tarafta",
        "siber tarafta",
        "cyber tarafta",
        "dunya tarafinda",
        "world tarafinda",
        "son durum ne",
        "su an ne oluyor",
        "şu an ne oluyor",
    )
    return any(marker in low for marker in current_domain_markers)


def _event_reference_tokens(key_events: list[dict[str, Any]]) -> set[str]:
    stop = {
        "ahmet",
        "guncel",
        "güncel",
        "makro",
        "ozet",
        "özet",
        "bugun",
        "bugünkü",
        "today",
        "market",
        "piyasa",
        "intel",
        "feed",
        "news",
        "risk",
        "global",
        "world",
    }
    out: set[str] = set()
    for item in key_events[:3]:
        title = str(item.get("title") or "")
        tags = " ".join([str(t) for t in (item.get("tags") or [])[:4]])
        for token in re.findall(r"[a-zA-Z0-9+/.-]{3,}", f"{title} {tags}".lower()):
            if token in stop:
                continue
            if token.isdigit():
                continue
            out.add(token)
    return out


def _reply_mentions_key_events(reply: str, key_events: list[dict[str, Any]], decision: dict[str, Any] | None = None) -> bool:
    low = _normalize_reply(reply)
    asset = str((decision or {}).get("asset") or "").strip().lower()
    if asset and asset in low:
        return True
    for token in _event_reference_tokens(key_events):
        if token in low:
            return True
    return False


def _build_grounded_reply(*, query_ctx: Any, decision: dict[str, Any] | None = None) -> str:
    row = dict(decision or {})
    key_events = list(query_ctx.intel_context.get("key_events") or [])[:3]
    if not key_events:
        return ""
    lines: list[str] = []
    if row.get("active") and row.get("summary"):
        lines.append(str(row.get("summary")).strip())
    else:
        lines.append("Elimde guncel veri var.")

    first = key_events[0]
    first_title = str(first.get("title") or "").strip()
    first_summary = str(first.get("summary") or "").strip()
    if first_title:
        line = first_title
        if first_summary:
            line += f" {first_summary[:220]}"
        lines.append(line)

    if len(key_events) > 1:
        tails = []
        for item in key_events[1:3]:
            title = str(item.get("title") or "").strip()
            if title:
                tails.append(title)
        if tails:
            lines.append("Bunu destekleyen diger sinyaller: " + " | ".join(tails))
    return "\n\n".join([line for line in lines if line]).strip()


def _build_live_data_response(
    *,
    services: BackendServices,
    session_id: str,
    idempotency_key: str = "",
) -> ChatResponse:
    inventory_events: list[Any] = []
    store = getattr(getattr(services, "intel", None), "store", None)
    if store and hasattr(store, "get_all_events"):
        try:
            inventory_events = list(getattr(store, "get_all_events")() or [])
        except Exception:
            inventory_events = []
    if not inventory_events:
        inventory_events = list(services.intel.get_latest_events(limit=80) or [])

    live_inventory = build_live_inventory(inventory_events)
    reply = render_live_inventory_reply(inventory_events)
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session_id,
        role="assistant",
        text=reply,
        source="live_inventory",
        idempotency_key=idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session_id,
            role="assistant",
            content=reply,
            response_mode="inventory",
            metadata={"source": "live_inventory", "message_id": assistant_message.get("id", "")},
        )
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        metrics={
            "source": "live_inventory",
            "ok": True,
            "route": "live_inventory",
            "event_count": len(inventory_events),
            "live_inventory": live_inventory,
            "message_id": assistant_message.get("id", ""),
        },
    )


def _enforce_grounded_intel_reply(*, reply: str, query_ctx: Any, decision: dict[str, Any] | None = None) -> str:
    text = str(reply or "").strip()
    key_events = [dict(item) for item in list(query_ctx.intel_context.get("key_events") or [])]
    if not key_events:
        return text
    top_match = 0.0
    try:
        top_match = float(key_events[0].get("query_match_score") or 0.0)
    except Exception:
        top_match = 0.0
    has_event_reference = _reply_mentions_key_events(text, key_events, decision)
    if not _should_force_grounded_reply(text) and (top_match < 0.30 or has_event_reference):
        return text
    fallback = _build_grounded_reply(query_ctx=query_ctx, decision=decision)
    return fallback or text


def _maybe_trigger_memory_summary(services: BackendServices, session_id: str) -> None:
    """Arka planda memory summary tetikler."""
    try:
        recent_messages = services.chat_store.messages(session_id, limit=80)
        if recent_messages and len(recent_messages) % 6 == 0:
            loop = asyncio.get_running_loop()
            loop.create_task(_async_memory_summary(services, session_id))
    except RuntimeError:
        threading.Thread(
            target=lambda: asyncio.run(_async_memory_summary(services, session_id)),
            daemon=True,
        ).start()
    except Exception:
        pass


async def _async_memory_summary(services: BackendServices, session_id: str) -> None:
    """Async memory summary."""
    messages: list[dict[str, Any]] = []
    try:
        retried = services.memory.process_retry_queue(openai_client=services.model.openai, max_items=2)
        if retried:
            logger.info("MEMORY_SUMMARY_RETRY_PROCESSED count=%s", retried)

        messages = services.chat_store.messages(session_id, limit=80)
        if messages:
            services.memory.summarize_and_store(
                messages=messages,
                session_id=session_id,
                openai_client=services.model.openai,
            )
    except Exception as exc:
        try:
            services.memory.queue_retry(session_id=session_id, messages=messages, reason=str(exc))
        except Exception:
            pass
        logger.warning("MEMORY_SUMMARY_FAILED error=%s", str(exc))


def _request_turn_timings(request: Request) -> ChatTurnTimings:
    state = getattr(request, "state", None)
    existing = getattr(state, "_ayex_chat_timings", None) if state is not None else None
    if isinstance(existing, ChatTurnTimings):
        return existing
    timings = ChatTurnTimings()
    if state is not None:
        setattr(state, "_ayex_chat_timings", timings)
    return timings


def _request_provider_cancellation(request: Request) -> ProviderCancellation:
    state = getattr(request, "state", None)
    existing = getattr(state, "_ayex_provider_cancellation", None) if state is not None else None
    if isinstance(existing, ProviderCancellation):
        return existing
    cancellation = ProviderCancellation()
    if state is not None:
        setattr(state, "_ayex_provider_cancellation", cancellation)
    return cancellation


def _request_cancel_event(request: Request) -> threading.Event:
    state = getattr(request, "state", None)
    existing = getattr(state, "_ayex_chat_cancel", None) if state is not None else None
    if isinstance(existing, threading.Event):
        return existing
    event = threading.Event()
    if state is not None:
        setattr(state, "_ayex_chat_cancel", event)
    return event


def _raise_if_chat_cancelled(request: Request) -> None:
    if _request_cancel_event(request).is_set():
        raise _ChatCancelled("chat request cancelled")


def _cancel_chat_request(request: Request) -> None:
    _request_cancel_event(request).set()
    _request_provider_cancellation(request).cancel()


def _request_idempotency_binding(request: Request) -> str:
    return str(getattr(getattr(request, "state", None), "_ayex_chat_idempotency_binding", "") or "")


def _message_idempotency_key(request: Request, role: str) -> str:
    binding = _request_idempotency_binding(request)
    clean_role = str(role or "").strip().lower()
    if not binding or clean_role not in {"user", "assistant"}:
        return ""
    return hashlib.sha256(f"{binding}|{clean_role}".encode("utf-8")).hexdigest()


def _ensure_idempotent_session(
    services: BackendServices,
    payload: ChatRequest,
    request: Request,
    *,
    title_hint: str,
) -> Any:
    idempotency_entry = getattr(getattr(request, "state", None), "_ayex_chat_idempotency_entry", None)
    bound_session_id = str(getattr(idempotency_entry, "session_id", "") or "")
    session = services.chat_store.ensure_session(payload.session_id or bound_session_id, title_hint=title_hint)
    if isinstance(idempotency_entry, _ChatIdempotencyEntry):
        idempotency_entry.session_id = session.id
    return session


def _find_idempotent_message(chat_store: Any, session_id: str, idempotency_key: str) -> dict[str, Any] | None:
    if not idempotency_key:
        return None
    reader = getattr(chat_store, "messages", None)
    if not callable(reader):
        return None
    try:
        messages = reader(session_id, limit=500)
    except (TypeError, ValueError, OSError):
        return None
    for message in reversed(list(messages or [])):
        if str(message.get("idempotency_key") or "") == idempotency_key:
            return dict(message)
    return None


def _append_idempotent_message(
    chat_store: Any,
    session_id: str,
    *,
    role: str,
    text: str,
    source: str,
    latency_ms: int | None = None,
    metrics: dict[str, Any] | None = None,
    idempotency_key: str = "",
) -> tuple[dict[str, Any], bool]:
    existing = _find_idempotent_message(chat_store, session_id, idempotency_key)
    if existing is not None:
        return existing, False

    kwargs: dict[str, Any] = {
        "role": role,
        "text": text,
        "source": source,
        "latency_ms": latency_ms,
        "metrics": metrics,
    }
    if idempotency_key:
        kwargs["idempotency_key"] = idempotency_key
        kwargs["message_id"] = hashlib.sha256(f"message|{idempotency_key}".encode("utf-8")).hexdigest()[:16]
    try:
        message = chat_store.append_message(session_id, **kwargs)
    except TypeError as exc:
        if not idempotency_key or "unexpected keyword" not in str(exc):
            raise
        kwargs.pop("idempotency_key", None)
        kwargs.pop("message_id", None)
        message = chat_store.append_message(session_id, **kwargs)
    return dict(message or {}), True


def _chat_idempotency_identity(payload: ChatRequest, request: Request) -> tuple[str, float] | None:
    state = getattr(request, "state", None)
    user_id = str(getattr(state, "user_id", "ayex") or "ayex")[:80]
    headers = getattr(request, "headers", None)
    explicit = ""
    if headers is not None:
        try:
            explicit = str(headers.get("x-idempotency-key") or headers.get("x-request-id") or "").strip()
        except Exception:
            explicit = ""
    if explicit and re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", explicit):
        digest = hashlib.sha256(f"{user_id}|{explicit}".encode("utf-8")).hexdigest()
        return f"explicit:{digest}", CHAT_IDEMPOTENCY_EXPLICIT_TTL_SEC

    try:
        path = str(getattr(getattr(request, "url", None), "path", "") or "")
    except Exception:
        path = ""
    if path not in {"/chat", "/chat/stream"}:
        return None

    material = "|".join(
        (
            user_id,
            str(payload.session_id or "").strip(),
            str(payload.project_id or "").strip(),
            str(payload.workspace or "").strip(),
            str(payload.model or "").strip(),
            str(payload.text or "").strip(),
        )
    )
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"implicit:{digest}", CHAT_IDEMPOTENCY_IMPLICIT_TTL_SEC


def _claim_chat_idempotency(identity: tuple[str, float]) -> tuple[_ChatIdempotencyEntry, bool]:
    key, ttl_sec = identity
    now = time.monotonic()
    with _CHAT_IDEMPOTENCY_LOCK:
        expired = [
            item_key
            for item_key, item in _CHAT_IDEMPOTENCY.items()
            if item.completed.is_set() and (now - item.created_at) > item.ttl_sec
        ]
        for item_key in expired:
            _CHAT_IDEMPOTENCY.pop(item_key, None)
        existing = _CHAT_IDEMPOTENCY.get(key)
        if existing is not None:
            if existing.completed.is_set() and existing.response is None:
                retry_entry = _ChatIdempotencyEntry(
                    created_at=now,
                    ttl_sec=max(1.0, float(ttl_sec)),
                    completed=threading.Event(),
                    session_id=existing.session_id,
                )
                _CHAT_IDEMPOTENCY[key] = retry_entry
                return retry_entry, True
            return existing, False
        if len(_CHAT_IDEMPOTENCY) >= CHAT_IDEMPOTENCY_MAX_ENTRIES:
            completed = sorted(
                (
                    (item.created_at, item_key)
                    for item_key, item in _CHAT_IDEMPOTENCY.items()
                    if item.completed.is_set()
                )
            )
            for _, item_key in completed[: max(1, len(_CHAT_IDEMPOTENCY) - CHAT_IDEMPOTENCY_MAX_ENTRIES + 1)]:
                _CHAT_IDEMPOTENCY.pop(item_key, None)
        if len(_CHAT_IDEMPOTENCY) >= CHAT_IDEMPOTENCY_MAX_ENTRIES:
            return (
                _ChatIdempotencyEntry(
                    created_at=now,
                    ttl_sec=max(1.0, float(ttl_sec)),
                    completed=threading.Event(),
                ),
                True,
            )
        entry = _ChatIdempotencyEntry(
            created_at=now,
            ttl_sec=max(1.0, float(ttl_sec)),
            completed=threading.Event(),
        )
        _CHAT_IDEMPOTENCY[key] = entry
        return entry, True


def _copy_chat_response(response: ChatResponse, *, idempotent_replay: bool) -> ChatResponse:
    metrics = dict(response.metrics or {})
    metrics["idempotent_replay"] = bool(idempotent_replay or metrics.get("idempotent_replay"))
    return ChatResponse(reply=response.reply, session_id=response.session_id, metrics=metrics)


def _attach_turn_latency(
    response: ChatResponse,
    *,
    services: BackendServices,
    request: Request,
    started_at: float,
) -> ChatResponse:
    turn_latency_ms = max(0, int((time.perf_counter() - started_at) * 1000))
    metrics = dict(response.metrics or {})
    timing_metrics = _request_turn_timings(request).snapshot(turn_ms=turn_latency_ms)
    if (
        (metrics.get("model") or metrics.get("used_model"))
        and _safe_int(timing_metrics.get("provider_ms")) == 0
        and _safe_int(metrics.get("latency_ms")) > 0
    ):
        timing_metrics["provider_ms"] = _safe_int(metrics.get("latency_ms"))
    metrics.update(timing_metrics)
    if metrics.get("model") or metrics.get("used_model"):
        metrics["model_latency_ms"] = _safe_int(metrics.get("provider_ms"))
    metrics["turn_latency_ms"] = turn_latency_ms

    message_id = str(metrics.get("message_id") or "").strip()
    updater = getattr(getattr(services, "chat_store", None), "update_message_metrics", None)
    if message_id and response.session_id and callable(updater):
        try:
            updater(
                response.session_id,
                message_id,
                {
                    **timing_metrics,
                    "model_latency_ms": metrics.get("model_latency_ms", 0),
                    "turn_latency_ms": turn_latency_ms,
                },
            )
        except Exception:
            pass
    if metrics.get("model") or metrics.get("used_model"):
        try:
            record_chat_latency(metrics.get("provider_ms"), str(metrics.get("source") or "chat_turn"))
        except Exception:
            pass
    return ChatResponse(reply=response.reply, session_id=response.session_id, metrics=metrics)


async def _execute_chat_request(
    payload: ChatRequest,
    request: Request,
    services: BackendServices,
) -> ChatResponse:
    _request_turn_timings(request)
    identity = _chat_idempotency_identity(payload, request)
    if identity is None:
        started_at = time.perf_counter()
        response = await asyncio.to_thread(_chat_sync, payload, request, services)
        return await asyncio.to_thread(
            _attach_turn_latency,
            response,
            services=services,
            request=request,
            started_at=started_at,
        )

    entry, owner = _claim_chat_idempotency(identity)
    if not owner:
        completed = await asyncio.to_thread(entry.completed.wait, CHAT_IDEMPOTENCY_WAIT_SEC)
        if not completed:
            raise TimeoutError("chat request is still processing")
        if entry.response is not None:
            return _copy_chat_response(entry.response, idempotent_replay=True)
        raise RuntimeError("chat request did not complete")

    state = getattr(request, "state", None)
    if state is not None:
        setattr(state, "_ayex_chat_idempotency_entry", entry)
        if identity[0].startswith("explicit:"):
            setattr(state, "_ayex_chat_idempotency_binding", identity[0])
    started_at = time.perf_counter()
    try:
        response = await asyncio.to_thread(_chat_sync, payload, request, services)
        response = await asyncio.to_thread(
            _attach_turn_latency,
            response,
            services=services,
            request=request,
            started_at=started_at,
        )
        entry.response = _copy_chat_response(response, idempotent_replay=False)
        return _copy_chat_response(entry.response, idempotent_replay=False)
    except BaseException:
        entry.error = "chat_failed"
        raise
    finally:
        entry.completed.set()


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request, services: BackendServices = Depends(get_services)) -> ChatResponse:
    """Canonical compatibility endpoint with bounded request idempotency."""

    return await _execute_chat_request(payload, request, services)


def _chat_sync(payload: ChatRequest, request: Request, services: BackendServices) -> ChatResponse:
    """Canonical synchronous chat implementation shared by request transports."""
    timings = _request_turn_timings(request)
    intent_started = time.perf_counter()
    text = (payload.text or "").strip()
    if not text:
        timings.add_elapsed("intent", intent_started)
        return ChatResponse(reply="Bos mesaj gonderilemez.", session_id=payload.session_id or "", metrics={"ok": False})

    user_id = str(getattr(request.state, "user_id", "ayex"))
    request_id = str(getattr(request.state, "request_id", ""))
    project_id = str(payload.project_id or "").strip()
    initial_intent_decision = classify_chat_intent(text)
    personal_state_intent = detect_personal_state_chat_intent(text)
    project_metrics = {
        "project_id": project_id,
        "project_context_attached": bool(project_id)
        and initial_intent_decision.mode in {"project_work", "operator_status", "action_request"},
    }
    ai_source = "model_direct"
    message_understanding = classify_message_v0(text, decision=initial_intent_decision)
    understanding_metrics = _message_understanding_metrics(message_understanding)
    answer_specificity_policy = build_answer_specificity_policy(message_understanding)
    answer_specificity_metrics = {"answer_specificity": "project_v0"} if answer_specificity_policy else {}
    if personal_state_intent.matched:
        memory_candidate_batch = None
        memory_candidate_metrics = _personal_state_memory_suppression_metrics()
    else:
        memory_candidate_batch, memory_candidate_metrics = _extract_memory_candidate_preview(text)
    memory_review_enqueue_metrics = _memory_review_enqueue_base_metrics(services.settings)
    if personal_state_intent.matched:
        memory_review_enqueue_metrics["memory_review_enqueue_suppressed_reason"] = "personal_state_command"
    self_observation_query = _is_self_observation_query(text)
    cockpit_status_query = _is_cockpit_status_query(text, intent_decision=initial_intent_decision)
    chat_mode = initial_intent_decision.mode
    project_work_turn = message_understanding.mode == "project_work"
    log_event(logger, "chat_start", request_id=request_id, user_id=user_id, text_len=len(text))

    guard = services.cost_guard.check_and_track(text)
    timings.add_elapsed("intent", intent_started)
    if not guard.ok:
        return ChatResponse(
            reply=guard.reason,
            session_id=payload.session_id or "",
            metrics={
                "source": "guard",
                "ok": False,
                "usage": guard.usage or {},
                **project_metrics,
                **memory_candidate_metrics,
                **memory_review_enqueue_metrics,
                **understanding_metrics,
            },
        )

    if not personal_state_intent.matched and not cockpit_status_query and not self_observation_query:
        memory_review_enqueue_metrics = _build_memory_review_enqueue_metrics(memory_candidate_batch, services.settings)

    _raise_if_chat_cancelled(request)
    user_idempotency_key = _message_idempotency_key(request, "user")
    assistant_idempotency_key = _message_idempotency_key(request, "assistant")
    with timings.measure("persistence"):
        session = _ensure_idempotent_session(services, payload, request, title_hint=text)
        _, user_created = _append_idempotent_message(
            services.chat_store,
            session.id,
            role="user",
            text=text,
            source="user",
            idempotency_key=user_idempotency_key,
        )
        if user_created:
            append_state_message(
                services,
                session_id=session.id,
                role="user",
                content=text,
                metadata={"source": "chat", "idempotency_bound": bool(user_idempotency_key), **project_metrics},
            )

    completed_idempotent = _find_idempotent_message(
        services.chat_store,
        session.id,
        assistant_idempotency_key,
    )
    if completed_idempotent is not None:
        completed_metrics = dict(completed_idempotent.get("metrics") or {})
        return ChatResponse(
            reply=str(completed_idempotent.get("text") or ""),
            session_id=session.id,
            metrics={
                **completed_metrics,
                "message_id": str(completed_idempotent.get("id") or ""),
                "source": str(completed_idempotent.get("source") or completed_metrics.get("source") or ai_source),
                "latency_ms": _safe_int(completed_idempotent.get("latency_ms")),
                "idempotent_replay": True,
            },
        )
    if personal_state_intent.matched:
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_personal_state_chat_response(
                services=services,
                session_id=session.id,
                intent=personal_state_intent,
                project_metrics=project_metrics,
                memory_candidate_metrics=memory_candidate_metrics,
                memory_review_enqueue_metrics=memory_review_enqueue_metrics,
                understanding_metrics=understanding_metrics,
                answer_specificity_metrics=answer_specificity_metrics,
                idempotency_key=assistant_idempotency_key,
            )
    if chat_mode == "action_request":
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_action_request_chat_response(
                services=services,
                session_id=session.id,
                text=text,
                user_id=user_id,
                project_metrics=project_metrics,
                memory_candidate_metrics=memory_candidate_metrics,
                memory_review_enqueue_metrics=memory_review_enqueue_metrics,
                understanding_metrics=understanding_metrics,
                answer_specificity_metrics=answer_specificity_metrics,
                idempotency_key=assistant_idempotency_key,
            )
    quick_reply = "" if cockpit_status_query or self_observation_query else _quick_local_reply(text)
    if quick_reply:
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_quick_local_chat_response(
                services=services,
                session_id=session.id,
                reply=quick_reply,
                project_metrics=project_metrics,
                memory_candidate_metrics=memory_candidate_metrics,
                memory_review_enqueue_metrics=memory_review_enqueue_metrics,
                understanding_metrics=understanding_metrics,
                answer_specificity_metrics=answer_specificity_metrics,
                idempotency_key=assistant_idempotency_key,
            )
    if CHAT_EXTERNAL_INTEL_ENABLED and _is_live_data_query(text):
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_live_data_response(
                services=services,
                session_id=session.id,
                idempotency_key=assistant_idempotency_key,
            )
    if self_observation_query:
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_self_observation_chat_response(
                services=services,
                session_id=session.id,
                project_metrics=project_metrics,
                memory_candidate_metrics=memory_candidate_metrics,
                memory_review_enqueue_metrics=memory_review_enqueue_metrics,
                understanding_metrics=understanding_metrics,
                answer_specificity_metrics=answer_specificity_metrics,
                request_text=text,
                idempotency_key=assistant_idempotency_key,
            )
    if cockpit_status_query:
        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            return _build_cockpit_chat_response(
                services=services,
                session_id=session.id,
                project_metrics=project_metrics,
                memory_candidate_metrics=memory_candidate_metrics,
                memory_review_enqueue_metrics=memory_review_enqueue_metrics,
                understanding_metrics=understanding_metrics,
                answer_specificity_metrics=answer_specificity_metrics,
                request_text=text,
                idempotency_key=assistant_idempotency_key,
            )

    dedup = None
    if not (CHAT_EXTERNAL_INTEL_ENABLED and _is_live_data_query(text)):
        dedup = services.chat_store.recent_assistant_for_duplicate(
            session.id,
            user_text=text,
            max_age_sec=services.settings.model_cache_ttl_sec,
        )
    if not CHAT_EXTERNAL_INTEL_ENABLED and _is_stale_intel_duplicate(dedup):
        dedup = None
    if dedup is not None:
        reply = str(dedup.get("text") or "").strip() or "Model yaniti alinamadi. Lutfen tekrar dene."
        prev_metrics = dedup.get("metrics") or {}
        prev_ok = bool(prev_metrics.get("ok", True))

        _raise_if_chat_cancelled(request)
        with timings.measure("persistence"):
            assistant_message, _ = _append_idempotent_message(
                services.chat_store,
                session.id,
                role="assistant",
                text=reply,
                source=ai_source,
                latency_ms=0,
                metrics={"cache_hit": True, "duplicate": True, "ok": prev_ok},
                idempotency_key=assistant_idempotency_key,
            )
        return ChatResponse(
            reply=reply,
            session_id=session.id,
            metrics={
                "source": ai_source,
                "ok": prev_ok,
                "latency_ms": 0,
                "cache_hit": True,
                "event_count": int(prev_metrics.get("event_count", 0) or 0),
                "message_id": assistant_message.get("id", ""),
                **project_metrics,
                **memory_candidate_metrics,
                **memory_review_enqueue_metrics,
                **understanding_metrics,
            },
        )
    context_started = time.perf_counter()
    history = services.chat_store.model_context(session.id, turns=services.settings.model_context_turns)
    query_ctx = build_query_context(
        _CanonicalIntentServices(services, initial_intent_decision),
        text=text,
        session_id=session.id,
        user_id=user_id,
        use_profile=True,
        max_intel_events=max(4, int(getattr(services.settings, "intel_prompt_max_events", 6) or 6)),
        include_intel=CHAT_EXTERNAL_INTEL_ENABLED,
        active_project_id=project_id,
    )
    query_intent_decision = getattr(query_ctx, "intent_decision", None)
    typed_intent_decision = initial_intent_decision
    cognition_metrics = _cognition_metrics(query_ctx)
    conversation_repair_turn = query_ctx.response_mode == "conversation_repair"
    tool_evidence = collect_tool_evidence(
        services,
        intent_category=query_ctx.intent_category,
        text=text,
    )
    latest_events = []
    if CHAT_EXTERNAL_INTEL_ENABLED:
        try:
            latest_events = list(getattr(services.intel, "get_latest_events")(limit=8) or [])
        except Exception:
            latest_events = []
    proactive_brief = build_proactive_briefing(services.intel, user_id=user_id, limit=6) if CHAT_EXTERNAL_INTEL_ENABLED else {}
    market_decision_eligible = not project_work_turn
    if isinstance(query_intent_decision, ChatIntentDecision):
        market_decision_eligible = (
            typed_intent_decision.domain == "external"
            and typed_intent_decision.intent == "decision"
        ) or query_ctx.intent_category == "market"
    if not market_decision_eligible:
        market_decision = {"active": False}
    else:
        market_decision = build_market_decision(
            text=text,
            intel_context=query_ctx.intel_context,
            latest_events=latest_events,
            profile_data=query_ctx.profile_data,
        ).as_dict()
    core_bundle = None
    core_context_builder = getattr(services, "core_context", None)
    if core_context_builder:
        try:
            core_bundle = core_context_builder.build(query=text, session_id=session.id)
        except Exception:
            core_bundle = None
    decision_engine = getattr(services, "decision_engine", None)
    decision = market_decision
    if decision_engine and core_bundle is not None and not project_work_turn:
        try:
            decision = decision_engine.build(
                text=text,
                response_mode=query_ctx.response_mode,
                core_context=core_bundle,
                market_decision=market_decision,
                intent_category=query_ctx.intent_category,
            )
        except Exception:
            decision = market_decision
    event_count = (
        int(query_ctx.intel_context.get("event_count") or len(query_ctx.intel_context.get("key_events") or []))
        if CHAT_EXTERNAL_INTEL_ENABLED
        else 0
    )
    if query_ctx.memory_hits > 0:
        logger.info("CHAT_MEMORY_USED hits=%s intent=%s", query_ctx.memory_hits, query_ctx.intent_category)
    if tool_evidence.has_data:
        logger.info("CHAT_TOOL_USED tool=%s", tool_evidence.selected_tool or "unknown")

    try:
        latency_signal = build_latency_routing_signal()
    except Exception:
        latency_signal = {}
    model_selection = _select_model_simple(
        text=text,
        event_count=event_count,
        settings=services.settings,
        conversation_turn_count=(len(history) // 2) + int(getattr(session, "turn_count", 0) or 0),
        allow_anthropic=bool(getattr(services.model, "anthropic_client", None)),
        allow_openai=True,
        latency_signal=latency_signal,
        intent_decision=typed_intent_decision if isinstance(typed_intent_decision, ChatIntentDecision) else None,
    )
    logger.info(
        "CHAT_FLOW user=%s text_len=%d events=%d model=%s route=%s confidence=%.2f reason=%s signals=%s chain=%s",
        user_id,
        len(text),
        event_count,
        model_selection.model,
        model_selection.route,
        float(getattr(model_selection, "confidence", 0.0) or 0.0),
        model_selection.reason,
        ",".join(getattr(model_selection, "signals", ()) or ()) or "none",
        " -> ".join(getattr(model_selection, "fallback_chain", ()) or (model_selection.model,)),
    )

    result = None
    reply = ""
    model_input = text
    decision_block = build_decision_prompt_block(decision)
    if decision.get("active"):
        model_input = f"Kullanici istegi: {text}\n\nKarar notu:\n{decision_block}"
    if tool_evidence.text:
        model_input = f"{model_input}\n\nCanli arac kaniti:\n{tool_evidence.text}"

    raw_memory_context = (
        query_ctx.merged_memory
        if project_work_turn and not conversation_repair_turn
        else ("" if conversation_repair_turn or _should_suppress_memory(text) else query_ctx.merged_memory)
    )
    context_packet = getattr(query_ctx, "context_packet", None)
    active_project = getattr(context_packet, "active_project", None)
    canonical_project_context = str(getattr(query_ctx, "active_project_context", "") or "")
    memory_relevance = build_memory_relevance(
        MemoryRelevanceInput(
            text=text,
            message_mode=message_understanding.mode,
            message_domain=message_understanding.domain,
            message_intent=message_understanding.intent,
            profile_context=query_ctx.profile_context,
            core_project_context=(
                canonical_project_context
                or (core_bundle.prompt_text if core_bundle and getattr(core_bundle, "prompt_text", "") else "")
            ),
            merged_memory=raw_memory_context,
            active_project_id=str(getattr(active_project, "project_id", "") or project_id),
        )
    )
    memory_relevance_metrics = {
        "memory_relevance_version": str(getattr(memory_relevance, "memory_relevance_version", "") or ""),
        "selected_memory_count": int(getattr(memory_relevance, "selected_memory_count", 0) or 0),
        "suppressed_memory_count": int(getattr(memory_relevance, "suppressed_memory_count", 0) or 0),
        "suppressed_reasons": list(getattr(memory_relevance, "suppressed_reasons", ()) or ()),
    }
    combined_profile_context = "\n\n".join(
        [
            part
            for part in (
                f"Yanit politikasi:\n{query_ctx.response_policy}",
                f"Cevap ozgullugu:\n{answer_specificity_policy}" if answer_specificity_policy else "",
                f"Calisma modu: {query_ctx.response_mode}",
                memory_relevance.profile_context,
                f"Proaktif brief:\n{proactive_brief.get('summary')}"
                if CHAT_EXTERNAL_INTEL_ENABLED and proactive_brief.get("summary")
                else "",
                f"Karar notu:\n{decision_block}" if decision.get("active") else "",
                f"Sorguya ilgili intel:\n{query_ctx.intel_context_text}"
                if CHAT_EXTERNAL_INTEL_ENABLED and query_ctx.intel_context_text
                else "",
            )
            if str(part or "").strip()
        ]
    )
    if conversation_repair_turn:
        context_engine_prompt, context_engine_metrics = "", _suppressed_context_engine_metrics("conversation_repair")
    else:
        context_engine_prompt, context_engine_metrics = _build_context_engine_context(text)
    combined_memory_context = "\n\n".join(
        [
            part
            for part in (
                memory_relevance.memory_context,
                f"Context Engine:\n{context_engine_prompt}" if context_engine_prompt else "",
            )
            if str(part or "").strip()
        ]
    )
    provider_history = history
    provider_profile_context = combined_profile_context
    provider_memory_context = combined_memory_context
    provider_prompt_renderer = getattr(context_packet, "render_provider_prompt", None)
    if callable(provider_prompt_renderer):
        canonical_turn_guidance = "\n\n".join(
            part
            for part in (
                f"Yanit politikasi:\n{query_ctx.response_policy}",
                f"Cevap ozgullugu:\n{answer_specificity_policy}" if answer_specificity_policy else "",
                f"Calisma modu: {query_ctx.response_mode}",
            )
            if str(part or "").strip()
        )
        recalled_context = str(getattr(memory_relevance, "recalled_memory_context", "") or "").strip()
        canonical_supporting_context = "\n\n".join(
            part
            for part in (
                f"Ilgili hatirlanan baglam:\n{recalled_context}" if recalled_context else "",
                f"Context Engine:\n{context_engine_prompt}" if context_engine_prompt else "",
            )
            if str(part or "").strip()
        )
        model_input = provider_prompt_renderer(
            turn_guidance=canonical_turn_guidance,
            supporting_context=canonical_supporting_context,
            decision_context=decision_block if decision.get("active") else "",
            tool_evidence=tool_evidence.text,
        )
        provider_history = []
        provider_profile_context = ""
        provider_memory_context = ""

    explicit_model = str(payload.model or "").strip()
    power_preflight_allowed = not (
        isinstance(typed_intent_decision, ChatIntentDecision)
        and typed_intent_decision.mode in {"project_work", "operator_status", "action_request"}
    )
    timings.add_elapsed("context", context_started)
    stream_callback = getattr(getattr(request, "state", None), "_ayex_stream_delta_callback", None)
    with timings.measure("provider"):
        execution = _run_chat_model_execution(
            services=services,
            text=text,
            workspace=payload.workspace,
            explicit_model=explicit_model,
            history=provider_history,
            model_selection=model_selection,
            model_input=model_input,
            combined_profile_context=provider_profile_context,
            combined_memory_context=provider_memory_context,
            response_style=query_ctx.response_style,
            power_preflight_allowed=power_preflight_allowed,
            stream_callback=stream_callback,
            stream_cancellation=_request_provider_cancellation(request),
            timings=timings,
        )
    result = execution.result
    reply = execution.reply
    model_input = execution.model_input
    used_model_for_reply = execution.used_model_for_reply

    postprocess_started = time.perf_counter()
    native_streamed = execution.transport_mode == "native"
    if not reply.strip() or (not native_streamed and len(reply) < 10):
        reply = "Bir sorun olustu, tekrar dene."
    if native_streamed:
        reply_naturalize_metrics = {"reply_naturalized": False, "reply_naturalized_rules": []}
    else:
        reply = enforce_decision_reply(
            decision=decision,
            reply=reply,
            strict=False if project_work_turn else is_market_decision_query(text),
        )
        if CHAT_EXTERNAL_INTEL_ENABLED:
            reply = _enforce_grounded_intel_reply(reply=reply, query_ctx=query_ctx, decision=decision)
        reply, reply_naturalize_metrics = _naturalize_reply_text(reply, response_mode=query_ctx.response_mode)

    latency_ms = int(getattr(result, "latency_ms", 0) or 0)
    source = str(getattr(result, "source", "") or "openai_direct")
    used_model = str(getattr(result, "used_model", "") or used_model_for_reply or model_selection.model)
    response_style = str(getattr(result, "response_style", "") or "normal")
    try:
        explainability = build_explainability_trace(
            query_ctx=query_ctx,
            proactive_brief=proactive_brief,
            decision=decision,
            route=model_selection.route,
            model=used_model,
            tool=tool_evidence.selected_tool,
        )
    except Exception:
        explainability = {
            "route": model_selection.route,
            "model": used_model,
            "intent": str(getattr(query_ctx, "intent_category", "") or "")[:80],
            "response_mode": str(getattr(query_ctx, "response_mode", "") or "")[:80],
        }
    timings.add_elapsed("postprocess", postprocess_started)
    stage_metrics = timings.snapshot()

    _raise_if_chat_cancelled(request)
    persistence_started = time.perf_counter()
    assistant_message, assistant_created = _append_idempotent_message(
        services.chat_store,
        session.id,
        role="assistant",
        text=reply,
        source=source,
        latency_ms=latency_ms,
        metrics={
            "ok": bool(getattr(result, "ok", True)),
            "model": used_model,
            "used_model": used_model,
            "route": model_selection.route,
            "route_reason": model_selection.reason,
            "route_confidence": float(getattr(model_selection, "confidence", 0.0) or 0.0),
            "route_signals": list(getattr(model_selection, "signals", ()) or ()),
            "event_count": event_count,
            "intent": query_ctx.intent_category,
            "response_mode": query_ctx.response_mode,
            "tool": tool_evidence.selected_tool,
            "memory_hits": query_ctx.memory_hits,
            "decision": decision,
            "proactive_brief": proactive_brief,
            "explainability": explainability,
            "source": source,
            "mode": response_style,
            "response_style": response_style,
            "transport_mode": execution.transport_mode,
            **stage_metrics,
            **project_metrics,
            **memory_relevance_metrics,
            **context_engine_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **answer_specificity_metrics,
            **understanding_metrics,
            **reply_naturalize_metrics,
            **cognition_metrics,
        },
        idempotency_key=assistant_idempotency_key,
    )
    if assistant_created:
        append_state_message(
            services,
            session_id=session.id,
            role="assistant",
            content=reply,
            response_mode=query_ctx.response_mode,
            metadata={
                "source": source,
                "message_id": assistant_message.get("id", ""),
                "intent": query_ctx.intent_category,
                "idempotency_bound": bool(assistant_idempotency_key),
                **project_metrics,
            },
        )
        record_state_decision(
            services,
            session_id=session.id,
            session_title=getattr(session, "title", "Oturum"),
            message_id=str(assistant_message.get("id", "") or ""),
            decision=decision,
            source="chat",
        )

    if assistant_created:
        try:
            if tool_evidence.has_data:
                services.long_memory.append_event(
                    event_type=f"tool:{tool_evidence.selected_tool or query_ctx.intent_category}",
                    payload={"query": text, "evidence": tool_evidence.text[:3000]},
                    source="tool_router",
                    user_id=user_id,
                )
            services.long_memory.sync_profile(query_ctx.profile_data, user_id=user_id)
            services.long_memory.append_conversation(
                session_id=session.id,
                user_text=text,
                assistant_text=reply,
                intent=query_ctx.intent_category,
                style=query_ctx.response_style,
                user_id=user_id,
            )
        except Exception as exc:
            logger.info("CHAT_LONG_MEMORY_FAIL error=%s", exc)

        _maybe_trigger_memory_summary(services, session.id)
    timings.add_elapsed("persistence", persistence_started)
    completed_stage_metrics = timings.snapshot()
    log_event(
        logger,
        "chat_result",
        request_id=request_id,
        user_id=user_id,
        session_id=session.id,
        model=used_model,
        source=source,
        provider_ms=completed_stage_metrics.get("provider_ms", latency_ms),
        event_count=event_count,
        intent=query_ctx.intent_category,
    )

    return ChatResponse(
        reply=reply,
        session_id=session.id,
        metrics={
            "message_id": assistant_message.get("id", ""),
            "model": used_model,
            "used_model": used_model,
            "latency_ms": latency_ms,
            "source": source,
            "mode": response_style,
            "response_style": response_style,
            "transport_mode": execution.transport_mode,
            "route": model_selection.route,
            "route_reason": model_selection.reason,
            "route_confidence": float(getattr(model_selection, "confidence", 0.0) or 0.0),
            "event_count": event_count,
            "intent": query_ctx.intent_category,
            "response_mode": query_ctx.response_mode,
            "tool": tool_evidence.selected_tool,
            "memory_hits": query_ctx.memory_hits,
            "decision": decision,
            "proactive_brief": proactive_brief,
            "explainability": explainability,
            **completed_stage_metrics,
            **project_metrics,
            **memory_relevance_metrics,
            **context_engine_metrics,
            **memory_candidate_metrics,
            **memory_review_enqueue_metrics,
            **answer_specificity_metrics,
            **understanding_metrics,
            **reply_naturalize_metrics,
            **cognition_metrics,
        },
    )


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> StreamingResponse:
    """Emit provider-native deltas with buffered compatibility fallback."""

    async def events():
        transport_request_id = _transport_request_id(payload, request)
        model_service = getattr(services, "model", None)
        native_capable = callable(getattr(model_service, "stream_action", None))
        announced_mode = "native" if native_capable else "buffered"
        delta_queue: asyncio.Queue[str] = asyncio.Queue()
        event_loop = asyncio.get_running_loop()
        state = getattr(request, "state", None)

        def emit_provider_delta(delta: str) -> None:
            if not delta or _request_cancel_event(request).is_set():
                return
            event_loop.call_soon_threadsafe(delta_queue.put_nowait, delta)

        if state is not None:
            setattr(state, "_ayex_stream_transport", True)
            setattr(state, "_ayex_stream_delta_callback", emit_provider_delta)
        yield _stream_event(
            {
                "type": "status",
                "status": "processing",
                "session_id": str(payload.session_id or ""),
                "mode": announced_mode,
                "request_id": transport_request_id,
            }
        )
        if await _request_is_disconnected(request):
            _cancel_chat_request(request)
            return

        task = asyncio.create_task(chat(payload, request, services))
        started = time.monotonic()
        streamed_provider_content = False
        try:
            while not task.done():
                elapsed = time.monotonic() - started
                remaining = max(0.0, CHAT_STREAM_TIMEOUT_SEC - elapsed)
                if remaining <= 0:
                    _cancel_chat_request(request)
                    task.cancel()
                    yield _stream_event(
                        {
                            "type": "error",
                            "status": "timeout",
                            "session_id": str(payload.session_id or ""),
                            "error": "AYEX yaniti zaman sinirinda tamamlanamadi.",
                        }
                    )
                    return
                delta_task = asyncio.create_task(delta_queue.get())
                done, _ = await asyncio.wait(
                    {task, delta_task},
                    timeout=min(max(0.01, CHAT_STREAM_HEARTBEAT_SEC), remaining),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if delta_task in done:
                    delta = delta_task.result()
                    streamed_provider_content = True
                    yield _stream_event(
                        {
                            "type": "delta",
                            "delta": delta,
                            "session_id": str(payload.session_id or ""),
                        }
                    )
                    if await _request_is_disconnected(request):
                        _cancel_chat_request(request)
                        task.cancel()
                        return
                else:
                    delta_task.cancel()
                if task not in done and delta_task not in done:
                    if await _request_is_disconnected(request):
                        _cancel_chat_request(request)
                        task.cancel()
                        return
                    yield _stream_event(
                        {
                            "type": "status",
                            "status": "processing",
                            "phase": "waiting_for_model",
                            "heartbeat": True,
                            "mode": announced_mode,
                            "session_id": str(payload.session_id or ""),
                            "request_id": transport_request_id,
                        }
                    )

            response = await task
            await asyncio.sleep(0)
            while not delta_queue.empty():
                delta = delta_queue.get_nowait()
                streamed_provider_content = True
                yield _stream_event(
                    {
                        "type": "delta",
                        "delta": delta,
                        "session_id": response.session_id,
                    }
                )
            if await _request_is_disconnected(request):
                return
            if response.reply and not streamed_provider_content:
                yield _stream_event(
                    {
                        "type": "delta",
                        "delta": response.reply,
                        "session_id": response.session_id,
                    }
                )
            metrics = _safe_stream_metrics(response.metrics)
            transport_mode = str(response.metrics.get("transport_mode") or "")
            if not transport_mode:
                transport_mode = "native" if streamed_provider_content else "buffered"
            metrics.update(
                {
                    "transport_mode": transport_mode,
                    "request_id": transport_request_id,
                }
            )
            yield _stream_event(
                {
                    "type": "done",
                    "status": "complete",
                    "session_id": response.session_id,
                    "metrics": metrics,
                }
            )
        except asyncio.CancelledError:
            _cancel_chat_request(request)
            raise
        except Exception:
            logger.exception("CHAT_STREAM_FAILED")
            yield _stream_event(
                {
                    "type": "error",
                    "status": "failed",
                    "session_id": str(payload.session_id or ""),
                    "error": "AYEX yaniti su an tamamlanamadi.",
                }
            )
        finally:
            if state is not None:
                setattr(state, "_ayex_stream_delta_callback", None)
            if not task.done():
                _cancel_chat_request(request)
                task.cancel()
                task.add_done_callback(_consume_background_chat_result)

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _request_is_disconnected(request: Request) -> bool:
    checker = getattr(request, "is_disconnected", None)
    if not callable(checker):
        return False
    try:
        return bool(await checker())
    except Exception:
        return False


def _consume_background_chat_result(task: asyncio.Task) -> None:
    try:
        task.exception()
    except BaseException:
        pass


def _transport_request_id(payload: ChatRequest, request: Request) -> str:
    identity = _chat_idempotency_identity(payload, request)
    if identity is not None:
        return identity[0].split(":", 1)[-1][:16]
    request_id = str(getattr(getattr(request, "state", None), "request_id", "") or "")
    material = request_id or f"{payload.session_id or ''}|{payload.text or ''}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _chunk_chat_reply(reply: str, *, chunk_size: int = 96) -> list[str]:
    text = str(reply or "")
    size = max(16, min(256, int(chunk_size or 96)))
    return [text[index : index + size] for index in range(0, len(text), size)] or [""]


def _safe_stream_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    allowed = (
        "message_id",
        "model",
        "used_model",
        "latency_ms",
        "model_latency_ms",
        "turn_latency_ms",
        "intent_ms",
        "context_ms",
        "provider_ms",
        "first_token_ms",
        "postprocess_ms",
        "persistence_ms",
        "total_ms",
        "turn_ms",
        "source",
        "response_mode",
        "intent",
        "project_id",
        "route",
        "idempotent_replay",
        "transport_mode",
        "personal_state_proposal_id",
        "personal_state_proposal_type",
        "personal_state_proposal_status",
    )
    return {key: metrics[key] for key in allowed if key in metrics}


def _cognition_metrics(query_ctx: Any) -> dict[str, Any]:
    packet = getattr(query_ctx, "context_packet", None)
    return {
        "chat_mode": str(getattr(query_ctx, "chat_mode", getattr(query_ctx, "response_mode", "unknown"))),
        "chat_context_packet_version": str(getattr(packet, "version", "v0")),
        "chat_context_precedence": list(getattr(packet, "precedence", ()) or ()),
        "chat_context_degraded_sources": list(getattr(packet, "degraded_sources", ()) or ()),
        "canonical_project_context_attached": bool(getattr(packet, "active_project", None)),
        "approved_memory_count": len(getattr(packet, "approved_memory", ()) or ()),
    }


def _stream_event(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
