from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone
from types import SimpleNamespace

import backend.src.routes.chat as chat_route
from backend.src.context_engine.bootstrap import default_seed_context_path
from backend.src.context_engine.review_queue import read_memory_review_queue_items
from backend.src.routes.chat import (
    _enforce_grounded_intel_reply,
    _format_all_events,
    _is_cockpit_status_query,
    _is_live_data_query,
    _is_self_observation_query,
    _naturalize_reply_text,
    _should_suppress_memory,
    chat,
)
from backend.src.schemas import ChatRequest
from backend.src.services.query_context import _memory_preview


class _FakeGuard:
    def __init__(self, ok: bool, reason: str = ""):
        self.ok = ok
        self.reason = reason
        self.usage = {}


class _FakeCostGuard:
    def __init__(self, ok: bool, reason: str = ""):
        self._ok = ok
        self._reason = reason

    def check_and_track(self, text: str):
        _ = text
        return _FakeGuard(ok=self._ok, reason=self._reason)


class _FakeSession:
    def __init__(self, session_id: str = "s1"):
        self.id = session_id


class _FakeChatStore:
    def __init__(self, duplicate_response=None):
        self.appended: list[tuple[str, str, str]] = []
        self.duplicate_response = duplicate_response
        self.duplicate_calls = 0

    def ensure_session(self, session_id, title_hint=None):
        _ = title_hint
        return _FakeSession(session_id or "s1")

    def recent_assistant_for_duplicate(self, session_id, user_text, max_age_sec):
        _ = (session_id, user_text, max_age_sec)
        self.duplicate_calls += 1
        return self.duplicate_response

    def append_message(self, session_id, role, text, source="", latency_ms=None, metrics=None):
        _ = (latency_ms, metrics)
        self.appended.append((session_id, role, text))
        return {"id": f"{role}-msg", "session_id": session_id, "text": text}

    def model_context(self, session_id, turns):
        _ = (session_id, turns)
        return []

    def messages(self, session_id, limit=80):
        _ = (session_id, limit)
        return []


class _FakeIntelStore:
    def __init__(self, events):
        self._events = list(events)

    def get_all_events(self):
        return list(self._events)


class _FakeIntel:
    def __init__(self):
        self._events = [
            SimpleNamespace(
                title="Kripto Piyasasi: BTC $70.67K | +3.66% (24s)",
                summary="BTC ve ETH guclu.",
                category="economy",
                source="coingecko",
                timestamp=datetime.now(timezone.utc),
                tags=["kripto", "btc"],
            ),
            SimpleNamespace(
                title="Hisse Senetleri: ASML +4.1% | TSLA +3.1%",
                summary="ASML onde.",
                category="economy",
                source="yahoo_finance",
                timestamp=datetime.now(timezone.utc),
                tags=["hisse", "asml"],
            ),
            SimpleNamespace(
                title="Makro Ozet: USD/TRY 44.34 | EUR/TRY 51.25",
                summary="Kur baskisi suruyor.",
                category="economy",
                source="er_api",
                timestamp=datetime.now(timezone.utc),
                tags=["makro", "usdtry"],
            ),
            SimpleNamespace(
                title="Russian attacks kill six in Ukraine, officials say",
                summary="Jeopolitik risk suruyor.",
                category="global",
                source="bbc_world",
                timestamp=datetime.now(timezone.utc),
                tags=["war"],
            ),
            SimpleNamespace(
                title="Oracle Patches Critical CVE-2026-21992",
                summary="Critical RCE yamasi yayinlandi.",
                category="security",
                source="the_hacker_news",
                timestamp=datetime.now(timezone.utc),
                tags=["cve", "rce"],
            ),
        ]
        self.store = _FakeIntelStore(self._events)

    def get_latest_events(self, limit: int = 10):
        return self._events[:limit]

    def get_daily_brief(self, user_id: str = "default"):
        _ = user_id
        return {"daily_brief": "Gunluk brief hazir.", "insights": []}

    def filter_by_user_profile(self, events, user_id: str = "default"):
        _ = user_id
        return list(events)


class _FakeMemory:
    def get_memory_context(self, text):
        _ = text
        return ""

    def summarize_and_store(self, messages, session_id, openai_client):
        _ = (messages, session_id, openai_client)
        return None


class _FakeProfile:
    def prompt_context(self):
        return "PROFILE"

    def load(self):
        return {}


class _FakeLongMemory:
    def sync_profile(self, profile_data, user_id="ayex"):
        _ = (profile_data, user_id)

    def append_conversation(self, **kwargs):
        _ = kwargs


class _FakeModel:
    def __init__(self, text="Merhaba Ahmet, guncel verilere baktim."):
        self.openai = object()
        self._text = text
        self.calls = 0
        self.last_args = ()
        self.last_kwargs = {}

    def run_action(self, *args, **kwargs):
        self.calls += 1
        self.last_args = args
        self.last_kwargs = kwargs
        return SimpleNamespace(
            text=self._text,
            latency_ms=42,
            source="openai_direct",
            used_model="claude-haiku-4.5",
            response_style="normal",
            ok=True,
        )


class _FakeServices:
    def __init__(
        self,
        guard_ok=True,
        guard_reason="",
        model_text="Merhaba Ahmet, guncel verilere baktim.",
        duplicate_response=None,
        memory_review_auto_enqueue_enabled=False,
        memory_review_queue_path=".ayex/memory_review_queue.jsonl",
    ):
        self.cost_guard = _FakeCostGuard(ok=guard_ok, reason=guard_reason)
        self.chat_store = _FakeChatStore(duplicate_response=duplicate_response)
        self.settings = SimpleNamespace(
            model_cache_ttl_sec=45,
            model_context_turns=6,
            memory_review_auto_enqueue_enabled=memory_review_auto_enqueue_enabled,
            memory_review_queue_path=str(memory_review_queue_path),
        )
        ev = SimpleNamespace(
            title="BTC 68k",
            summary="Fiyat 24 saatte dususte",
            category="economy",
            source="coingecko",
            timestamp=datetime.now(timezone.utc),
            tags=["btc"],
        )
        self.intel = _FakeIntel()
        self.intel.store = _FakeIntelStore([ev])
        self.memory = _FakeMemory()
        self.profile = _FakeProfile()
        self.model = _FakeModel(text=model_text)
        self.long_memory = _FakeLongMemory()


class _FakeLowRiskActions:
    def __init__(self):
        self.proposals = []

    def propose_document(self, *, title, content, user_id):
        row = {"id": f"proposal-{len(self.proposals) + 1}", "title": title, "content": content, "user_id": user_id}
        self.proposals.append(row)
        return row


class _FakeRequest:
    def __init__(self):
        self.state = SimpleNamespace(user_id="ayex")


def test_chat_returns_guard_reason_when_blocked():
    services = _FakeServices(guard_ok=False, guard_reason="limit")
    payload = ChatRequest(text="merhaba")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.reply == "limit"
    assert out.metrics.get("source") == "guard"


def test_chat_personal_state_discussion_uses_normal_model_path():
    services = _FakeServices(model_text="Bunu planlama açısından konuşabiliriz.")
    services.personal_state = SimpleNamespace(
        create_proposal=lambda payload: (_ for _ in ()).throw(AssertionError(f"unexpected proposal: {payload}"))
    )

    out = asyncio.run(
        chat(
            ChatRequest(text="Yeni bir görev eklemeyi düşünüyorum."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.reply == "Bunu planlama açısından konuşabiliriz."
    assert services.model.calls == 1


def test_chat_explicit_document_request_creates_proposal_without_execution():
    services = _FakeServices()
    services.low_risk_actions = _FakeLowRiskActions()

    out = asyncio.run(
        chat(
            ChatRequest(text="Belge oluştur: Haftalık plan\nİçerik: Üç ana önceliği sırala."),
            _FakeRequest(),
            services=services,
        )
    )

    assert len(services.low_risk_actions.proposals) == 1
    assert out.metrics["source"] == "action_proposal"
    assert out.metrics["action_proposal_created"] is True
    assert out.metrics["action_executed"] is False
    assert "henüz hiçbir dosya yazılmadı" in out.reply


def test_chat_unsupported_action_request_fails_closed_without_model_call():
    services = _FakeServices(model_text="Bu cevap kullanılmamalı.")
    services.low_risk_actions = _FakeLowRiskActions()

    out = asyncio.run(chat(ChatRequest(text="Bu dosyayı sil"), _FakeRequest(), services=services))

    assert services.low_risk_actions.proposals == []
    assert out.metrics["source"] == "action_guard"
    assert out.metrics["action_proposal_created"] is False
    assert out.metrics["action_executed"] is False
    assert "Bu talebi uygulamadım" in out.reply


def test_chat_success_persists_user_and_assistant_messages():
    services = _FakeServices()
    payload = ChatRequest(text="BTC ne durumda")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.reply
    assert out.metrics.get("used_model") == "claude-haiku-4.5"
    assert len(services.chat_store.appended) == 2
    assert services.chat_store.appended[0][1] == "user"
    assert services.chat_store.appended[1][1] == "assistant"
    assert services.model.calls == 1


def test_chat_project_status_query_uses_context_engine_packet():
    services = _FakeServices(model_text="AYEX-IA su an Context Engine fazinda.")
    payload = ChatRequest(text="AYEX-IA hangi aşamada?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["context_engine_enabled"] is True
    assert out.metrics["context_packet_used"] is True
    assert out.metrics["context_retrieval_intent"] == "project_status"
    assert out.metrics["context_selected_item_count"] > 0
    assert "project" in out.metrics["context_selected_domains"]
    provider_prompt = services.model.last_args[0]
    assert "AYEX CONTEXT PACKET" in provider_prompt
    assert "AYEX-IA" in provider_prompt
    assert "phase=unknown" in provider_prompt
    assert "context_engine_v0" not in provider_prompt
    assert "project knowledge ingestion" not in provider_prompt.lower()
    assert "memory candidate review pipeline" not in provider_prompt.lower()
    assert out.metrics["project_ingestion_used"] is True
    assert out.metrics["project_ingestion_ok"] is True


def test_chat_cockpit_status_query_uses_read_only_cockpit_summary():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="AYEX-IA ne durumda?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["intent"] == "cockpit_status"
    assert out.metrics["response_mode"] == "cockpit_status"
    assert out.metrics["read_only"] is True
    assert out.metrics["source"] == "cockpit_status"
    assert "Kısa hüküm:" in out.reply
    assert "Tek sonraki hamle:" in out.reply
    assert services.model.calls == 0


def test_chat_live_operator_wording_does_not_fall_through_to_model():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="AYEX-IA şu an ne durumda? Kısa ve net cevap ver.")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_cockpit_status_query(payload.text) is True
    assert out.metrics["source"] == "cockpit_status"
    assert out.metrics["read_only"] is True
    assert "Kritik risk:" in out.reply
    assert "Bekleyenler:" in out.reply
    assert "Tek sonraki hamle:" in out.reply
    assert services.model.calls == 0


def test_chat_daily_operator_question_uses_read_only_cockpit_summary():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="bugün nasıl ilerleyelim")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_cockpit_status_query(payload.text) is True
    assert out.metrics["intent"] == "cockpit_status"
    assert out.metrics["source"] == "cockpit_status"
    assert "Bugünkü ana odak:" in out.reply
    assert services.model.calls == 0


def test_chat_personal_daily_direction_does_not_use_cockpit_summary():
    services = _FakeServices(model_text="Önce dinlen, sonra tek küçük adıma dön.")
    payload = ChatRequest(text="Bugün çok yoruldum, neye odaklanmalıyım?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_cockpit_status_query(payload.text) is False
    assert out.metrics["source"] == "openai_direct"
    assert out.metrics["message_domain"] == "personal"
    assert out.metrics["message_mode"] == "personal_chat"
    assert services.model.calls == 1


def test_chat_sends_canonical_packet_to_provider_without_parallel_context_channels():
    services = _FakeServices(model_text="Canonical packet provider çağrısına ulaştı.")
    payload = ChatRequest(text="Canonical provider sırası neden önemli?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    provider_prompt = services.model.last_args[0]
    assert out.reply
    assert provider_prompt.startswith("[CONTEXT_PRECEDENCE]")
    assert provider_prompt.count(payload.text) == 1
    assert services.model.last_kwargs["history"] == []
    assert services.model.last_kwargs["profile_context"] == ""
    assert services.model.last_kwargs["memory_context"] == ""


def test_chat_ready_operator_question_does_not_fall_through_to_model():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="Şu an nerede duruyoruz?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_cockpit_status_query(payload.text) is True
    assert out.metrics["source"] == "cockpit_status"
    assert "Kısa hüküm:" in out.reply
    assert services.model.calls == 0


def test_chat_self_observation_query_uses_read_only_repo_summary():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="AYEX-IA kendi dosyalarını oku ve repo durumun ne söyle")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["intent"] == "self_observation"
    assert out.metrics["response_mode"] == "self_observation"
    assert out.metrics["read_only"] is True
    assert out.metrics["source"] == "self_observation"
    assert out.metrics["reader_summary_count"] >= 0
    assert out.metrics["apply_enabled"] is False
    assert "Kısa hüküm:" in out.reply
    assert "kod uygulama yolu" in out.reply
    assert services.model.calls == 0


def test_chat_self_observation_query_detects_natural_file_visibility_question():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="kendi sistem dosyalarını görebiliyor musun")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_self_observation_query(payload.text) is True
    assert out.metrics["intent"] == "self_observation"
    assert out.metrics["source"] == "self_observation"
    assert "Kısa hüküm:" in out.reply
    assert "salt okunur" in out.reply
    assert "kod uygulama yolu" in out.reply
    assert services.model.calls == 0


def test_chat_live_repo_observation_wording_uses_safe_repo_summary():
    services = _FakeServices(model_text="Bu model cevabi kullanilmamali.")
    payload = ChatRequest(text="Kendi repo gözlemine göre AYEX-IA'nın mevcut durumunu tek paragrafta anlat.")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert _is_self_observation_query(payload.text) is True
    assert out.metrics["source"] == "self_observation"
    assert out.metrics["read_only"] is True
    assert "Repo özeti:" in out.reply
    assert "En büyük risk:" in out.reply
    assert "Sıradaki geliştirme:" in out.reply
    assert "\n" not in out.reply
    assert services.model.calls == 0


def test_memory_preview_redacts_raw_profile_memory_trace():
    rows = _memory_preview(
        "",
        "Profil memory: {'name': 'Ahmet', 'assistant_name': 'AYEX', 'token': 'abc', 'path': '/Users/ayexdws/private'}",
    )

    blob = " ".join(rows)
    assert rows == ("Profil hafızası kullanıldı (redacted).",)
    assert "Ahmet" not in blob
    assert "abc" not in blob
    assert "/Users/" not in blob


def test_chat_product_vision_query_uses_context_engine_packet():
    services = _FakeServices(model_text="AYEX-IA'nin farki kalici baglam ve anlam.")
    payload = ChatRequest(text="Beni ChatGPT yerine AYEX-IA kullanmaya itecek temel fark ne?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["context_packet_used"] is True
    assert out.metrics["context_retrieval_intent"] == "product_vision"
    assert "project" in out.metrics["context_selected_domains"]


def test_chat_self_understanding_query_does_not_inject_candidate_patterns():
    services = _FakeServices(model_text="Bu konu gecici bir hipotez gibi ele alinmali.")
    payload = ChatRequest(text="Ben bu uzun altyapı işlerinden neden bu kadar sıkıldım?")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["context_packet_used"] is False
    assert out.metrics["context_retrieval_intent"] == "self_understanding"
    assert out.metrics["context_candidate_pattern_count"] == 0
    provider_prompt = services.model.last_args[0]
    assert "candidate_pattern_warning" not in provider_prompt
    assert "hypotheses for review" not in provider_prompt


def test_chat_quick_local_reply_skips_model_for_trivial_greeting():
    services = _FakeServices(model_text="Merhaba Ahmet.")
    payload = ChatRequest(text="merhaba")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["source"] == "local_fast"
    assert out.metrics["response_mode"] == "quick"
    assert services.model.calls == 0
    assert len(services.chat_store.appended) == 2


def test_chat_generic_query_keeps_context_engine_compact_and_safe():
    services = _FakeServices(model_text="Bugun once sistemi netlestirelim.")
    payload = ChatRequest(text="bu ürünü daha anlaşılır nasıl anlatırım")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["context_engine_enabled"] is True
    assert out.metrics["context_selected_item_count"] <= 8
    memory_context = services.model.last_kwargs.get("memory_context", "")
    assert "/Users/" not in memory_context
    assert "evidence_refs" not in memory_context
    assert "after_content_b64" not in memory_context


def test_chat_conversation_repair_suppresses_heavy_context():
    services = _FakeServices(model_text="Haklısın, cevap yapay geliyorsa önce dili düzeltmemiz gerekiyor.")
    payload = ChatRequest(text="bu ia cevapları beni tatmin etmiyor ve yapay geliyor")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics["response_mode"] == "conversation_repair"
    assert out.metrics["context_engine_enabled"] is True
    assert out.metrics["context_packet_used"] is False
    assert out.metrics["context_suppressed_reason"] == "conversation_repair"
    memory_context = services.model.last_kwargs.get("memory_context", "")
    assert "Context Engine" not in memory_context
    assert "AYEX CONTEXT PACKET" not in memory_context
    assert services.model.calls == 1


def test_naturalize_reply_text_removes_sterile_and_debug_boilerplate():
    reply, metrics = _naturalize_reply_text(
        "Elbette, Size yardımcı olmaktan memnuniyet duyarım.\n\n"
        "Kaynak durumu: openai_direct\n\n"
        "Asıl mesele bu dili Ahmet'e göre kurmak.",
        response_mode="conversation_repair",
    )

    assert "yardımcı olmaktan memnuniyet" not in reply
    assert "Kaynak durumu" not in reply
    assert "Asıl mesele" in reply
    assert metrics["reply_naturalized"] is True


def test_chat_conversation_repair_naturalizes_model_boilerplate():
    services = _FakeServices(
        model_text="Elbette, Size yardımcı olmaktan memnuniyet duyarım.\n\nAsıl mesele cevap dilini düzeltmek."
    )
    payload = ChatRequest(text="bu ia cevapları beni tatmin etmiyor ve yapay geliyor")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert "yardımcı olmaktan memnuniyet" not in out.reply
    assert "Asıl mesele" in out.reply
    assert out.metrics["reply_naturalized"] is True
    assert services.chat_store.appended[-1][2] == out.reply


def test_chat_context_engine_seed_failure_is_fail_soft(monkeypatch):
    services = _FakeServices(model_text="Context olmadan normal cevap.")

    def fail_seed():
        raise chat_route.ContextStoreError("default_seed_context_missing")

    monkeypatch.setattr(chat_route, "load_default_seed_context_bundle", fail_seed)

    out = asyncio.run(chat(ChatRequest(text="AYEX-IA hangi aşamada?"), _FakeRequest(), services=services))

    assert out.reply == "Context olmadan normal cevap."
    assert out.metrics["context_engine_enabled"] is True
    assert out.metrics["context_packet_used"] is False
    assert out.metrics["context_failure_reason"] == "context_seed_missing"
    assert services.model.calls == 1


def test_chat_context_engine_malformed_seed_is_fail_soft(monkeypatch):
    services = _FakeServices(model_text="Seed bozuk olsa da cevap verildi.")

    def fail_seed():
        raise chat_route.ContextStoreError("context_bundle_json_malformed")

    monkeypatch.setattr(chat_route, "load_default_seed_context_bundle", fail_seed)

    out = asyncio.run(chat(ChatRequest(text="AYEX-IA vizyonu ne?"), _FakeRequest(), services=services))

    assert out.reply == "Seed bozuk olsa da cevap verildi."
    assert out.metrics["context_packet_used"] is False
    assert out.metrics["context_failure_reason"] == "context_seed_invalid"
    assert services.model.calls == 1


def test_chat_project_ingestion_failure_is_fail_soft(monkeypatch):
    services = _FakeServices(model_text="Ingestion olmasa da seed context ile cevap.")

    def fail_ingestion():
        raise RuntimeError("boom")

    monkeypatch.setattr(chat_route, "ingest_ayex_project_knowledge", fail_ingestion)

    out = asyncio.run(chat(ChatRequest(text="AYEX-IA hangi aşamada?"), _FakeRequest(), services=services))

    assert out.reply == "Ingestion olmasa da seed context ile cevap."
    assert out.metrics["context_packet_used"] is True
    assert out.metrics["project_ingestion_used"] is False
    assert out.metrics["project_ingestion_ok"] is False
    assert out.metrics["project_ingestion_failure_reason"] == "project_ingestion_failed"
    assert services.model.calls == 1


def test_chat_memory_candidate_behavioral_pattern_preview_metrics():
    services = _FakeServices(model_text="Candidate preview ok.")

    out = asyncio.run(
        chat(
            ChatRequest(text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.metrics["memory_candidate_extraction_used"] is True
    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert out.metrics["memory_candidate_review_required_count"] >= 1
    assert out.metrics["memory_candidate_type_counts"]["behavioral_pattern"] >= 1
    assert out.metrics["context_packet_used"] is True
    assert out.metrics["project_ingestion_ok"] is True
    preview = out.metrics["memory_candidate_preview"]
    assert preview["candidate_count"] >= 1
    assert preview["top_candidate_summaries"][0]["candidate_type"] == "behavioral_pattern"


def test_chat_memory_candidate_project_knowledge_preview_metrics():
    services = _FakeServices(model_text="Project candidate preview ok.")

    out = asyncio.run(chat(ChatRequest(text="Toolyflow’da SEO’ya geçtik."), _FakeRequest(), services=services))

    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert out.metrics["memory_candidate_review_required_count"] >= 1
    assert out.metrics["memory_candidate_type_counts"]["project_knowledge"] >= 1
    preview = out.metrics["memory_candidate_preview"]
    top = preview["top_candidate_summaries"][0]
    assert top["candidate_type"] == "project_knowledge"
    assert top["detected_project_id"] == "toolyflow"


def test_chat_memory_candidate_stable_identity_preview_metrics():
    services = _FakeServices(model_text="Identity candidate preview ok.")

    out = asyncio.run(chat(ChatRequest(text="Bana Ayex diye hitap et."), _FakeRequest(), services=services))

    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert out.metrics["memory_candidate_review_required_count"] >= 1
    assert out.metrics["memory_candidate_type_counts"]["stable_identity"] >= 1
    assert out.metrics["memory_candidate_preview"]["top_candidate_summaries"][0]["candidate_type"] == "stable_identity"


def test_chat_memory_candidate_generic_command_has_zero_candidates():
    services = _FakeServices(model_text="Generic command ok.")

    out = asyncio.run(chat(ChatRequest(text="Git diff komutunu ver."), _FakeRequest(), services=services))

    assert out.metrics["memory_candidate_extraction_used"] is True
    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert out.metrics["memory_candidate_count"] == 0
    assert out.metrics["memory_candidate_preview"]["discarded_reason_codes"] == ["no_memory_signal"]


def test_chat_memory_candidate_preview_is_compact_and_safe():
    services = _FakeServices(model_text="Safe preview ok.")
    text = "Teknik işlerde bana adım adım anlat. /Users/ayexdws/private token=abc123 " + ("raw " * 80)

    out = asyncio.run(chat(ChatRequest(text=text), _FakeRequest(), services=services))

    blob = str(out.metrics["memory_candidate_preview"])
    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert "/Users/" not in blob
    assert "ayexdws/private" not in blob
    assert "abc123" not in blob
    assert "raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw" not in blob


def test_chat_memory_candidate_extraction_failure_is_fail_soft(monkeypatch):
    services = _FakeServices(model_text="Candidate fail-soft cevap.")

    def fail_extract(text):
        _ = text
        raise RuntimeError("boom")

    monkeypatch.setattr(chat_route, "extract_memory_candidates_from_user_text", fail_extract)

    out = asyncio.run(chat(ChatRequest(text="Bana Ayex diye hitap et."), _FakeRequest(), services=services))

    assert out.reply == "Candidate fail-soft cevap."
    assert out.metrics["memory_candidate_extraction_used"] is True
    assert out.metrics["memory_candidate_extraction_ok"] is False
    assert out.metrics["memory_candidate_failure_reason"] == "memory_candidate_extraction_failed"
    assert out.metrics["context_packet_used"] is True
    assert services.model.calls == 1


def test_chat_memory_review_auto_enqueue_disabled_by_default_does_not_write_queue(tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    services = _FakeServices(model_text="Preview only.", memory_review_queue_path=queue_path)

    out = asyncio.run(
        chat(
            ChatRequest(text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.metrics["memory_candidate_extraction_ok"] is True
    assert out.metrics["memory_review_auto_enqueue_enabled"] is False
    assert out.metrics["memory_review_enqueue_attempted"] is False
    assert out.metrics["memory_review_enqueued_count"] == 0
    assert not queue_path.exists()


def test_chat_memory_review_auto_enqueue_enabled_queues_review_required_candidate(tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    services = _FakeServices(
        model_text="Queued.",
        memory_review_auto_enqueue_enabled=True,
        memory_review_queue_path=queue_path,
    )

    out = asyncio.run(
        chat(
            ChatRequest(text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor."),
            _FakeRequest(),
            services=services,
        )
    )

    rows, malformed, exists = read_memory_review_queue_items(queue_path)
    assert out.metrics["memory_review_auto_enqueue_enabled"] is True
    assert out.metrics["memory_review_enqueue_attempted"] is True
    assert out.metrics["memory_review_enqueue_ok"] is True
    assert out.metrics["memory_review_enqueueable_count"] == 1
    assert out.metrics["memory_review_enqueued_count"] == 1
    assert exists is True
    assert malformed == 0
    assert len(rows) == 1
    assert rows[0].candidate_type == "behavioral_pattern"
    assert rows[0].review_status == "pending_review"


def test_chat_memory_review_auto_enqueue_duplicate_suppression(tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    text = "Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor."
    services = _FakeServices(
        model_text="Queued.",
        memory_review_auto_enqueue_enabled=True,
        memory_review_queue_path=queue_path,
    )

    first = asyncio.run(chat(ChatRequest(text=text), _FakeRequest(), services=services))
    second = asyncio.run(chat(ChatRequest(text=text), _FakeRequest(), services=services))

    rows, _malformed, _exists = read_memory_review_queue_items(queue_path)
    assert first.metrics["memory_review_enqueued_count"] == 1
    assert second.metrics["memory_review_enqueued_count"] == 0
    assert second.metrics["memory_review_duplicate_suppressed_count"] == 1
    assert len(rows) == 1


def test_chat_memory_review_auto_enqueue_enabled_generic_message_writes_nothing(tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    services = _FakeServices(
        model_text="Generic.",
        memory_review_auto_enqueue_enabled=True,
        memory_review_queue_path=queue_path,
    )

    out = asyncio.run(chat(ChatRequest(text="Git diff komutunu ver."), _FakeRequest(), services=services))

    assert out.metrics["memory_candidate_count"] == 0
    assert out.metrics["memory_review_enqueue_attempted"] is True
    assert out.metrics["memory_review_enqueue_ok"] is True
    assert out.metrics["memory_review_enqueueable_count"] == 0
    assert out.metrics["memory_review_enqueued_count"] == 0
    assert not queue_path.exists()


def test_chat_memory_review_auto_enqueue_failure_is_fail_soft(monkeypatch, tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    services = _FakeServices(
        model_text="Still answers.",
        memory_review_auto_enqueue_enabled=True,
        memory_review_queue_path=queue_path,
    )

    def fail_enqueue(candidates, *, queue_path, allow_duplicate=False):
        _ = (candidates, queue_path, allow_duplicate)
        raise RuntimeError("boom")

    monkeypatch.setattr(chat_route, "enqueue_memory_review_candidates", fail_enqueue)

    out = asyncio.run(
        chat(
            ChatRequest(text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.reply == "Still answers."
    assert out.metrics["memory_review_enqueue_attempted"] is True
    assert out.metrics["memory_review_enqueue_ok"] is False
    assert out.metrics["memory_review_enqueue_failure_reason"] == "memory_review_enqueue_failed"
    assert not queue_path.exists()


def test_chat_context_engine_does_not_mutate_seed_file():
    seed_path = default_seed_context_path()
    before = hashlib.sha256(seed_path.read_bytes()).hexdigest()
    services = _FakeServices(model_text="AYEX-IA baglami okundu.")

    out = asyncio.run(chat(ChatRequest(text="Teknik olarak sırada neyi yapmalıyız?"), _FakeRequest(), services=services))

    after = hashlib.sha256(seed_path.read_bytes()).hexdigest()
    assert before == after
    assert out.metrics["context_engine_enabled"] is True


def test_format_all_events_respects_prompt_budget():
    events = []
    for idx in range(25):
        events.append(
            SimpleNamespace(
                title=f"Event {idx}",
                summary="A" * 400,
                category="economy",
                source="external_ingest",
                timestamp=datetime.now(timezone.utc),
                tags=["btc", "macro"],
            )
        )

    text = _format_all_events(events, max_events=25, max_chars=1200)

    assert len(text) <= 1200
    assert "prompt butcesi" in text or "EVENT" in text.upper()


def test_enforce_grounded_intel_reply_replaces_false_no_data():
    query_ctx = SimpleNamespace(
        intel_context={
            "key_events": [
                {
                    "title": "Makro Ozet: USD/TRY 44.34 | EUR/TRY 51.25",
                    "summary": "USD/TRY 44.34 seviyesinde. EUR/TRY 51.25.",
                },
                {
                    "title": "Hisse Senetleri: ASML +4.78% | TSLA +3.77%",
                    "summary": "ASML ve TSLA guclu gorunuyor.",
                },
            ]
        }
    )

    out = _enforce_grounded_intel_reply(
        reply="Elimde gercek zamanli veri yok.",
        query_ctx=query_ctx,
        decision={"active": True, "summary": "Ahmet, su an en mantikli secenek ASML."},
    )

    assert "veri yok" not in out.lower()
    assert "ASML" in out
    assert "Makro Ozet" in out


def test_enforce_grounded_intel_reply_replaces_unanchored_generic_reply_when_match_is_strong():
    query_ctx = SimpleNamespace(
        intel_context={
            "key_events": [
                {
                    "title": "Makro Ozet: USD/TRY 44.34 | EUR/TRY 51.25",
                    "summary": "USD/TRY 44.34 seviyesinde. EUR/TRY 51.25.",
                    "query_match_score": 0.72,
                    "tags": ["makro", "usdtry", "eurtry"],
                },
                {
                    "title": "Makro Ozet: XAU/USD 4450.04",
                    "summary": "Ons altin guclu.",
                    "query_match_score": 0.51,
                    "tags": ["xauusd", "altin"],
                },
            ]
        }
    )

    out = _enforce_grounded_intel_reply(
        reply="Makro tarafta genel risk istahi dikkat cekiyor.",
        query_ctx=query_ctx,
        decision={},
    )

    assert "USD/TRY" in out
    assert "XAU/USD" in out


def test_is_live_data_query_detects_live_feed_questions():
    assert _is_live_data_query("şuan elinde ki canlı veriler nelerdir")
    assert _is_live_data_query("hangi feed'ler aktif")
    assert not _is_live_data_query("sol mu asml mi daha iyi")


def test_chat_live_data_query_uses_normal_duplicate_logic_when_intel_disabled():
    services = _FakeServices(
        model_text="Ahmet, elimde guncel veri var. BTC 68k ve ASML guclu.",
        duplicate_response={"text": "Elimde canli veri yok.", "metrics": {"ok": True}},
    )
    payload = ChatRequest(text="şuan elinde ki canlı veriler nelerdir")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert services.chat_store.duplicate_calls == 1
    assert services.model.calls == 0
    assert out.metrics.get("cache_hit") is True
    assert out.metrics.get("source") == "model_direct"
    assert out.reply == "Elimde canli veri yok."


def test_should_suppress_memory_for_current_state_queries():
    assert _should_suppress_memory("şuan elinde ki canlı veriler nelerdir")
    assert _should_suppress_memory("guncel makro tarafta ne oluyor")
    assert _should_suppress_memory("1 ay icin hangi coin daha mantikli")
    assert _should_suppress_memory("cevaplar yapay geliyor ve beni tatmin etmiyor")
    assert not _should_suppress_memory("ayex projesi hakkinda ne dusunuyorsun")


def test_chat_live_inventory_query_uses_normal_model_path_when_intel_disabled():
    services = _FakeServices(model_text="Normal sohbet cevabi.")
    services.intel = _FakeIntel()
    payload = ChatRequest(text="şuan elinde ki canlı veriler nelerdir")

    out = asyncio.run(chat(payload, _FakeRequest(), services=services))

    assert out.metrics.get("route") != "live_inventory"
    assert out.metrics.get("source") != "live_inventory"
    assert services.model.calls == 1
    assert "Kripto: aktif" not in out.reply
    assert "Hisse: aktif" not in out.reply
    assert out.metrics.get("message_id") == "assistant-msg"


class _CheckpointCostGuard:
    def __init__(self, services, ok: bool = True, reason: str = "limit"):
        self._services = services
        self._ok = ok
        self._reason = reason

    def check_and_track(self, text: str):
        self._services.order.append("guard")
        return SimpleNamespace(ok=self._ok, reason=self._reason, usage={"requests": 1, "text": text})


class _CheckpointChatStore:
    def __init__(self, services, duplicate_response=None):
        self._services = services
        self._duplicate_response = duplicate_response
        self.appended = []
        self.duplicate_calls = 0

    def ensure_session(self, session_id, title_hint=None):
        self._services.order.append("ensure_session")
        return SimpleNamespace(id=session_id or "s1", title=title_hint or "Session", turn_count=0)

    def append_message(self, session_id, role, text, source="", latency_ms=None, metrics=None):
        self._services.order.append(f"chat:{role}")
        self.appended.append(
            {
                "session_id": session_id,
                "role": role,
                "text": text,
                "source": source,
                "latency_ms": latency_ms,
                "metrics": metrics or {},
            }
        )
        return {"id": f"{role}-msg", "session_id": session_id, "text": text}

    def recent_assistant_for_duplicate(self, session_id, user_text, max_age_sec):
        self._services.order.append("dedup")
        self.duplicate_calls += 1
        return self._duplicate_response

    def model_context(self, session_id, turns):
        self._services.order.append("history")
        return [{"role": "user", "text": "onceki mesaj"}, {"role": "assistant", "text": "onceki yanit"}]

    def messages(self, session_id, limit=80):
        self._services.order.append("messages")
        return []


class _CheckpointModel:
    def __init__(self, services, replies: list[str] | None = None):
        self._services = services
        self.openai = object()
        self.anthropic_client = object()
        self.calls = []
        self._replies = list(replies or ["raw model reply"])

    def run_action(self, *args, **kwargs):
        self._services.order.append(f"model:{kwargs.get('route_name', '')}")
        self.calls.append({"args": args, "kwargs": kwargs})
        idx = min(len(self.calls) - 1, len(self._replies) - 1)
        text = self._replies[idx]
        return SimpleNamespace(
            text=text,
            latency_ms=42,
            source="openai_direct",
            used_model=str(kwargs.get("model") or "model"),
            response_style="normal",
            ok=bool(text),
        )


class _CheckpointLongMemory:
    def __init__(self, services):
        self._services = services

    def build_context(self, query, limit=4, user_id="ayex"):
        return SimpleNamespace(as_text=lambda: "", conversation_hits=[], event_hits=[])

    def append_event(self, **kwargs):
        self._services.order.append("long_event")

    def sync_profile(self, profile_data, user_id="ayex"):
        self._services.order.append("sync_profile")

    def append_conversation(self, **kwargs):
        self._services.order.append("append_conversation")


class _CheckpointMemory:
    def process_retry_queue(self, openai_client, max_items=2):
        return 0

    def summarize_and_store(self, messages, session_id, openai_client):
        return None

    def queue_retry(self, **kwargs):
        return None


class _CheckpointServices:
    def __init__(self, *, guard_ok: bool = True, duplicate_response=None, model_replies: list[str] | None = None):
        self.order = []
        self.settings = SimpleNamespace(
            model_cache_ttl_sec=45,
            model_context_turns=6,
            intel_prompt_max_events=6,
            ayex_chat_model="chat-model",
            ayex_reasoning_model="reasoning-model",
            ayex_power_model="power-model",
            ayex_fast_model="fast-model",
        )
        self.cost_guard = _CheckpointCostGuard(self, ok=guard_ok)
        self.chat_store = _CheckpointChatStore(self, duplicate_response=duplicate_response)
        self.model = _CheckpointModel(self, replies=model_replies)
        self.long_memory = _CheckpointLongMemory(self)
        self.memory = _CheckpointMemory()
        self.intel = _FakeIntel()
        self.profile = SimpleNamespace(load=lambda: {}, prompt_context=lambda: "PROFILE")
        self.core_context = None
        self.decision_engine = None


def _patch_chat_checkpoint(
    monkeypatch,
    *,
    model_route: str = "chat",
    fallback_chain: tuple[str, ...] = ("chat-model",),
    decision: dict | None = None,
    tool_text: str = "",
):
    query_ctx = SimpleNamespace(
        intent_category="chat",
        response_style="brief",
        response_mode="analysis",
        profile_data={"name": "Ahmet"},
        profile_context="PROFILE",
        merged_memory="MERGED MEMORY",
        memory_hits=1,
        intel_context={"event_count": 1, "key_events": []},
        intel_context_text="INTEL",
        response_policy="POLICY",
        memory_preview=("memory",),
        intel_preview=("intel",),
    )
    model_selection = SimpleNamespace(
        model=fallback_chain[0],
        route=model_route,
        reason="test",
        confidence=0.9,
        signals=("test",),
        fallback_chain=fallback_chain,
    )
    context_calls = []
    select_calls = []
    query_ctx.context_calls = context_calls
    query_ctx.select_calls = select_calls

    def fake_build_query_context(*args, **kwargs):
        context_calls.append({"args": args, "kwargs": kwargs})
        return query_ctx

    def fake_select_model_simple(*args, **kwargs):
        select_calls.append({"args": args, "kwargs": kwargs})
        return model_selection

    monkeypatch.setattr(chat_route, "build_query_context", fake_build_query_context)
    monkeypatch.setattr(
        chat_route,
        "collect_tool_evidence",
        lambda *args, **kwargs: SimpleNamespace(selected_tool="tool" if tool_text else "", text=tool_text, has_data=bool(tool_text)),
    )
    monkeypatch.setattr(
        chat_route,
        "build_proactive_briefing",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("proactive brief should not build")),
    )
    monkeypatch.setattr(
        chat_route,
        "build_market_decision",
        lambda **kwargs: SimpleNamespace(as_dict=lambda: dict(decision or {"active": False})),
    )
    monkeypatch.setattr(chat_route, "_select_model_simple", fake_select_model_simple)
    monkeypatch.setattr(chat_route, "_maybe_trigger_memory_summary", lambda services, session_id: services.order.append("memory_summary"))
    return query_ctx


def test_chat_guard_failure_short_circuits_before_session_and_model(monkeypatch):
    services = _CheckpointServices(guard_ok=False)
    monkeypatch.setattr(
        chat_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = asyncio.run(chat_route.chat(ChatRequest(text="blocked"), _FakeRequest(), services=services))

    assert out.reply == "limit"
    assert out.metrics["source"] == "guard"
    assert services.order == ["guard"]
    assert services.chat_store.appended == []
    assert services.model.calls == []


def test_chat_live_inventory_text_uses_duplicate_path_when_intel_disabled(monkeypatch):
    services = _CheckpointServices(duplicate_response={"text": "cached", "metrics": {"ok": True}})

    def fake_append_state_message(services_arg, **kwargs):
        assert services_arg is services
        services.order.append(f"state:{kwargs['role']}:{kwargs.get('response_mode', '')}")

    monkeypatch.setattr(chat_route, "append_state_message", fake_append_state_message)
    monkeypatch.setattr(
        chat_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = asyncio.run(chat_route.chat(ChatRequest(text="şuan elinde ki canlı veriler nelerdir"), _FakeRequest(), services=services))

    assert out.metrics["cache_hit"] is True
    assert out.metrics["source"] == "model_direct"
    assert "route" not in out.metrics
    assert services.chat_store.duplicate_calls == 1
    assert services.model.calls == []
    assert [row["role"] for row in services.chat_store.appended] == ["user", "assistant"]
    assert services.chat_store.appended[1]["source"] == "model_direct"
    assert services.order == ["guard", "ensure_session", "chat:user", "state:user:", "dedup", "chat:assistant"]


def test_chat_duplicate_response_returns_before_context_and_model(monkeypatch):
    services = _CheckpointServices(
        duplicate_response={"text": "cached reply", "metrics": {"ok": True, "event_count": 0}},
    )
    monkeypatch.setattr(
        chat_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = asyncio.run(chat_route.chat(ChatRequest(text="repeat", session_id="s-dup"), _FakeRequest(), services=services))

    assert out.reply == "cached reply"
    assert out.metrics["cache_hit"] is True
    assert out.metrics["event_count"] == 0
    assert [row["role"] for row in services.chat_store.appended] == ["user", "assistant"]
    assert services.order == ["guard", "ensure_session", "chat:user", "dedup", "chat:assistant"]
    assert services.model.calls == []


def test_chat_stale_intel_duplicate_falls_through_to_model(monkeypatch):
    services = _CheckpointServices(
        duplicate_response={
            "text": "cached Proaktif brief cevabi",
            "source": "live_inventory",
            "metrics": {"ok": True, "event_count": 3, "route_reason": "intel_available"},
        },
        model_replies=["fresh model reply"],
    )
    _patch_chat_checkpoint(monkeypatch)

    def fake_append_state_message(services_arg, **kwargs):
        assert services_arg is services
        services.order.append(f"state:{kwargs['role']}")

    monkeypatch.setattr(chat_route, "append_state_message", fake_append_state_message)
    monkeypatch.setattr(chat_route, "record_state_decision", lambda services_arg, **kwargs: services.order.append("record_decision"))

    out = asyncio.run(chat_route.chat(ChatRequest(text="repeat", session_id="s-stale"), _FakeRequest(), services=services))

    assert out.reply == "fresh model reply"
    assert out.metrics.get("cache_hit") is not True
    assert services.chat_store.duplicate_calls == 1
    assert len(services.model.calls) == 1
    assert [row["role"] for row in services.chat_store.appended] == ["user", "assistant"]
    assert services.chat_store.appended[-1]["text"] == "fresh model reply"


def test_chat_normal_model_path_enforces_before_persistence_without_intel(monkeypatch):
    services = _CheckpointServices(model_replies=["raw model reply"])
    services.core_context = SimpleNamespace(
        build=lambda **kwargs: SimpleNamespace(
            prompt_text=(
                "Proje durumu:\n"
                "- ad=AYEX-IA\n"
                "- faz=Phase 1 - Core Cognitive System\n"
                "- asama=project-state awareness\n"
                "- son_teknik_is=intel-free /chat mode\n"
                "- siradaki=project-state context layer"
            )
        )
    )
    services.intel = SimpleNamespace(
        latest_calls=0,
        brief_calls=0,
    )

    def fake_latest_events(limit=8):
        _ = limit
        services.intel.latest_calls += 1
        return []

    def fake_daily_brief(user_id="ayex"):
        _ = user_id
        services.intel.brief_calls += 1
        return {}

    services.intel.get_latest_events = fake_latest_events
    services.intel.get_daily_brief = fake_daily_brief
    query_ctx = _patch_chat_checkpoint(monkeypatch, decision={"active": True, "summary": "karar"})

    def fake_enforce_decision_reply(*, decision, reply, strict):
        services.order.append("enforce")
        assert reply == "raw model reply"
        return "decision reply"

    def fake_append_state_message(services_arg, **kwargs):
        assert services_arg is services
        services.order.append(f"state:{kwargs['role']}")

    def fake_record_state_decision(services_arg, **kwargs):
        assert services_arg is services
        services.order.append("record_decision")

    monkeypatch.setattr(chat_route, "enforce_decision_reply", fake_enforce_decision_reply)
    monkeypatch.setattr(
        chat_route,
        "_enforce_grounded_intel_reply",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("grounded intel reply should not run")),
    )
    monkeypatch.setattr(chat_route, "append_state_message", fake_append_state_message)
    monkeypatch.setattr(chat_route, "record_state_decision", fake_record_state_decision)

    out = asyncio.run(chat_route.chat(ChatRequest(text="normal chat", workspace="ws", model=""), _FakeRequest(), services=services))

    assert out.reply == "decision reply"
    assert services.intel.latest_calls == 0
    assert services.intel.brief_calls == 0
    assert query_ctx.context_calls[0]["kwargs"]["include_intel"] is False
    assert query_ctx.select_calls[0]["kwargs"]["event_count"] == 0
    assert len(services.model.calls) == 1
    model_call = services.model.calls[0]
    assert model_call["kwargs"]["model"] == "chat-model"
    assert model_call["kwargs"]["workspace"] == "ws"
    assert "Hatirlanan baglam" in model_call["kwargs"]["memory_context"]
    assert "MERGED MEMORY" in model_call["kwargs"]["memory_context"]
    assert model_call["kwargs"]["response_style"] == "brief"
    assert model_call["kwargs"]["route_name"] == "chat_chat_attempt1"
    assert "Karar notu" in model_call["args"][0]
    assert "Proaktif brief" not in model_call["kwargs"]["profile_context"]
    assert "Sorguya ilgili intel" not in model_call["kwargs"]["profile_context"]
    assert "INTEL" not in model_call["kwargs"]["profile_context"]
    assert "BRIEF" not in model_call["kwargs"]["profile_context"]
    assert "Memory relevance:" in model_call["kwargs"]["profile_context"]
    assert "Proje baglami (kisa)" in model_call["kwargs"]["memory_context"]
    assert "Proje durumu" in model_call["kwargs"]["memory_context"]
    assert "AYEX-IA" in model_call["kwargs"]["memory_context"]
    assert "Phase 1 - Core Cognitive System" in model_call["kwargs"]["memory_context"]

    assert services.order.index("model:chat_chat_attempt1") < services.order.index("enforce")
    assert services.order.index("enforce") < services.order.index("chat:assistant")
    assert services.order.index("chat:assistant") < services.order.index("state:assistant")
    assert services.order.index("state:assistant") < services.order.index("record_decision")
    assert services.order.index("record_decision") < services.order.index("sync_profile")
    assert services.order.index("sync_profile") < services.order.index("append_conversation")
    assert services.order.index("append_conversation") < services.order.index("memory_summary")
    assert services.chat_store.appended[-1]["text"] == "decision reply"


def test_chat_project_next_step_question_does_not_activate_market_decision(monkeypatch):
    services = _CheckpointServices(model_replies=["Son teknik is proje-state context katmaniydi. Siradaki adim canli /chat testi."])
    services.core_context = SimpleNamespace(
        build=lambda **kwargs: SimpleNamespace(
            prompt_text=(
                "Proje durumu:\n"
                "- ad=AYEX-IA\n"
                "- faz=Project-state awareness\n"
                "- son_teknik_is=CoreContextBuilder Proje durumu blogu eklendi\n"
                "- siradaki=canli /chat davranis testi"
            )
        )
    )
    query_ctx = _patch_chat_checkpoint(monkeypatch)
    query_ctx.merged_memory = "MERGED MEMORY\nCoinGecko BTC live notu\nProaktif brief: eski intel"
    monkeypatch.setattr(
        chat_route,
        "build_market_decision",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("market decision should not build for project work")),
    )
    monkeypatch.setattr(chat_route, "append_state_message", lambda services_arg, **kwargs: services.order.append(f"state:{kwargs['role']}"))
    monkeypatch.setattr(chat_route, "record_state_decision", lambda services_arg, **kwargs: services.order.append("record_decision"))

    out = asyncio.run(
        chat_route.chat(
            ChatRequest(text="Son yaptığımız teknik iş neydi ve sıradaki en mantıklı adım ne?"),
            _FakeRequest(),
            services=services,
        )
    )

    assert "net edge yok" not in out.reply.lower()
    assert out.metrics["decision"]["active"] is False
    assert out.metrics["message_domain"] == "project"
    assert out.metrics["message_intent"] == "next_step"
    assert out.metrics["message_mode"] == "project_work"
    assert out.metrics["answer_specificity"] == "project_v0"
    assert query_ctx.context_calls[0]["kwargs"]["include_intel"] is False
    assert len(services.model.calls) == 1
    model_call = services.model.calls[0]
    assert "Hatirlanan baglam" in model_call["kwargs"]["memory_context"]
    assert "MERGED MEMORY" in model_call["kwargs"]["memory_context"]
    assert "CoinGecko" not in model_call["kwargs"]["memory_context"]
    assert "Proaktif brief" not in model_call["kwargs"]["memory_context"]
    assert "Memory relevance:" in model_call["kwargs"]["profile_context"]
    assert "Cevap ozgullugu" in model_call["kwargs"]["profile_context"]
    assert "Proje cevabi kurali" in model_call["kwargs"]["profile_context"]
    assert "dosya/script/checkpoint" in model_call["kwargs"]["profile_context"]
    assert "Proaktif brief" not in model_call["kwargs"]["profile_context"]
    assert "Sorguya ilgili intel" not in model_call["kwargs"]["profile_context"]
    assert "Proje durumu" in model_call["kwargs"]["profile_context"]
    assert "CoreContextBuilder Proje durumu blogu eklendi" in model_call["kwargs"]["profile_context"]
    assert services.chat_store.appended[-1]["metrics"]["message_mode"] == "project_work"
    assert services.chat_store.appended[-1]["metrics"]["answer_specificity"] == "project_v0"
    assert out.metrics["memory_relevance_version"] == "v0.2"
    assert out.metrics["suppressed_memory_count"] == 2
    assert out.metrics["suppressed_reasons"]
    assert services.chat_store.appended[-1]["metrics"]["memory_relevance_version"] == "v0.2"


def test_chat_memory_relevance_checklist_prompt_is_project_work(monkeypatch):
    services = _CheckpointServices(model_replies=["Memory relevance dogrulama checklist cevabi."])
    services.core_context = SimpleNamespace(
        build=lambda **kwargs: SimpleNamespace(
            prompt_text=(
                "Proje durumu:\n"
                "- ad=AYEX-IA\n"
                "- faz=Memory Relevance\n"
                "- siradaki=dogrulama checklist"
            )
        )
    )
    _patch_chat_checkpoint(monkeypatch)
    monkeypatch.setattr(
        chat_route,
        "build_market_decision",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("market decision should not build for memory relevance project work")),
    )
    monkeypatch.setattr(chat_route, "append_state_message", lambda services_arg, **kwargs: services.order.append(f"state:{kwargs['role']}"))
    monkeypatch.setattr(chat_route, "record_state_decision", lambda services_arg, **kwargs: services.order.append("record_decision"))

    out = asyncio.run(
        chat_route.chat(
            ChatRequest(text="Memory relevance fazını doğrulamak için kontrol listesi çıkar. Madde madde ve teknik olsun."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.metrics["message_domain"] == "project"
    assert out.metrics["message_intent"] == "next_step"
    assert out.metrics["message_mode"] == "project_work"
    assert out.metrics["answer_specificity"] == "project_v0"
    assert out.metrics["decision"]["active"] is False
    assert len(services.model.calls) == 1


def test_chat_power_pre_reasoning_runs_before_final_attempt(monkeypatch):
    services = _CheckpointServices(model_replies=["pre reasoning notes", "final power reply"])
    _patch_chat_checkpoint(monkeypatch, model_route="power", fallback_chain=("power-model",))

    out = asyncio.run(chat_route.chat(ChatRequest(text="hangi coin daha mantikli", workspace="ws"), _FakeRequest(), services=services))

    assert out.reply == "final power reply"
    assert len(services.model.calls) == 2
    pre_call = services.model.calls[0]
    final_call = services.model.calls[1]
    assert pre_call["kwargs"]["model"] == "reasoning-model"
    assert pre_call["kwargs"]["response_style"] == "deep"
    assert pre_call["kwargs"]["route_name"] == "chat_power_pre_reasoning"
    assert final_call["kwargs"]["model"] == "power-model"
    assert final_call["kwargs"]["route_name"] == "chat_power_attempt1"
    assert "POWER_PRE_ANALYSIS" in final_call["args"][0]
    assert services.order.index("model:chat_power_pre_reasoning") < services.order.index("model:chat_power_attempt1")


def test_chat_project_intent_blocks_power_pre_reasoning_even_if_route_is_power(monkeypatch):
    services = _CheckpointServices(model_replies=["project strategy reply"])
    query_ctx = _patch_chat_checkpoint(monkeypatch, model_route="power", fallback_chain=("power-model",))
    text = "AYEX-IA yatırım stratejisini analiz et"
    query_ctx.intent_decision = chat_route.classify_chat_intent(text)
    monkeypatch.setattr(
        chat_route,
        "build_market_decision",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("project intent must not build market decision")),
    )

    out = asyncio.run(chat_route.chat(ChatRequest(text=text), _FakeRequest(), services=services))

    assert out.reply == "project strategy reply"
    assert len(services.model.calls) == 1
    assert services.model.calls[0]["kwargs"]["route_name"] == "chat_power_attempt1"


def test_chat_model_failover_skips_long_result_when_ok_is_false():
    results = [
        SimpleNamespace(
            ok=False,
            text="Provider hata metni yeterince uzun olsa da kullanıcı cevabı değildir.",
            used_model="primary-model",
        ),
        SimpleNamespace(ok=True, text="Fallback modelden geçerli cevap.", used_model="fallback-model"),
    ]
    calls = []

    def run_action(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        return results[len(calls) - 1]

    services = SimpleNamespace(
        model=SimpleNamespace(run_action=run_action),
        settings=SimpleNamespace(ayex_reasoning_model="reasoning-model"),
    )
    selection = SimpleNamespace(
        model="primary-model",
        route="chat",
        fallback_chain=("primary-model", "fallback-model"),
    )

    execution = chat_route._run_chat_model_execution(
        services=services,
        text="Normal sohbet isteği",
        workspace=None,
        explicit_model="",
        history=[],
        model_selection=selection,
        model_input="Normal sohbet isteği",
        combined_profile_context="",
        combined_memory_context="",
        response_style="normal",
    )

    assert [call["kwargs"]["model"] for call in calls] == ["primary-model", "fallback-model"]
    assert execution.reply == "Fallback modelden geçerli cevap."
    assert execution.used_model_for_reply == "fallback-model"
    assert execution.result.ok is True


def test_chat_reuses_one_canonical_intent_for_query_context(monkeypatch):
    services = _CheckpointServices(model_replies=["Doğal ve yeterli uzunlukta model cevabı."])
    query_ctx = _patch_chat_checkpoint(monkeypatch)
    original_classifier = chat_route.classify_chat_intent
    classifier_calls = []
    routed_decisions = []

    def counting_classifier(text):
        classifier_calls.append(text)
        return original_classifier(text)

    def build_with_pinned_intent(query_services, **kwargs):
        decision = query_services.intents.route(kwargs["text"])
        routed_decisions.append(decision)
        query_ctx.intent_decision = decision
        return query_ctx

    monkeypatch.setattr(chat_route, "classify_chat_intent", counting_classifier)
    monkeypatch.setattr(chat_route, "build_query_context", build_with_pinned_intent)
    monkeypatch.setattr(
        chat_route,
        "append_state_message",
        lambda services_arg, **kwargs: services.order.append(f"state:{kwargs['role']}"),
    )
    monkeypatch.setattr(
        chat_route,
        "record_state_decision",
        lambda services_arg, **kwargs: services.order.append("record_decision"),
    )

    out = asyncio.run(
        chat_route.chat(
            ChatRequest(text="Bu yaklaşımı değerlendir ve doğal cevap ver."),
            _FakeRequest(),
            services=services,
        )
    )

    assert out.reply == "Doğal ve yeterli uzunlukta model cevabı."
    assert len(classifier_calls) == 1
    assert len(routed_decisions) == 1
    assert routed_decisions[0].mode == "smalltalk"
