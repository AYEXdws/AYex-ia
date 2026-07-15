from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from backend.src.config.env import BackendSettings, load_settings
from backend.src.core.context import CoreContextBuilder
from backend.src.intel.intel_archive import IntelArchive
from backend.src.intel.intel_service import IntelService
from backend.src.intel.intel_store import IntelStore
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.personal_state.service import PersonalStateService
from backend.src.projects.service import ProjectService
from backend.src.actions.policy import ActionPolicyService
from backend.src.actions.low_risk import LowRiskActionService
from backend.src.self_model.service import SelfModelService
from backend.src.self_observation.service import RepoObservationService
from backend.src.decision.engine import DecisionEngine
from backend.src.services.agent_mode import AgentModeService
from backend.src.services.agent_registry import AgentRegistry
from backend.src.services.anthropic_client import AnthropicClient
from backend.src.services.auth_service import AuthService
from backend.src.services.chat_store import ChatStore
from backend.src.services.cost_guard import CostGuardService
from backend.src.services.intent_router import IntentRouter
from backend.src.services.long_memory import LongMemoryService
from backend.src.services.memory_summarizer import MemorySummarizer
from backend.src.services.model_service import ModelService
from backend.src.services.profile_service import ProfileService
from backend.src.services.response_style import ResponseStyleService
from backend.src.services.response_orchestrator import ResponseOrchestrator
from backend.src.services.session_repository import SessionRepository
from backend.src.services.stt_service import SpeechToTextService
from backend.src.services.tool_router import ToolRouter
from backend.src.services.tts_service import TextToSpeechService
from backend.src.services.voice_response import VoiceResponseService
from backend.src.tools.registry import ToolRegistry
from backend.src.utils.logging import get_logger, log_event

logger = get_logger(__name__)


@dataclass
class BackendServices:
    settings: BackendSettings
    agents: AgentRegistry
    stt: SpeechToTextService
    tts: TextToSpeechService
    intents: IntentRouter
    memory: MemorySummarizer
    tools: ToolRouter
    voice: VoiceResponseService
    orchestrator: ResponseOrchestrator
    model: ModelService
    chat_store: SessionRepository
    sessions: SessionRepository
    profile: ProfileService
    auth: AuthService
    style: ResponseStyleService
    long_memory: LongMemoryService
    agent_mode: AgentModeService
    intel: IntelService
    cost_guard: CostGuardService
    state: SQLiteStateStore
    core_context: CoreContextBuilder
    decision_engine: DecisionEngine
    projects: ProjectService
    personal_state: PersonalStateService
    action_policy: ActionPolicyService
    low_risk_actions: LowRiskActionService
    self_model: SelfModelService
    repo_observation: RepoObservationService


def build_services() -> BackendServices:
    settings = load_settings()
    openai_primary = (os.environ.get("OPENAI_API_KEY") or "").strip()
    openai_legacy = (os.environ.get("AYEX_API_KEY") or "").strip()
    log_event(logger, "bootstrap_start", mode="direct_provider_path", web_mvp_only=settings.web_mvp_only)
    if openai_primary:
        log_event(logger, "openai_key_source", source="OPENAI_API_KEY")
    elif openai_legacy:
        logger.warning("OPENAI_KEY_SOURCE AYEX_API_KEY (legacy fallback)")
    else:
        logger.error("OPENAI_KEY_MISSING OPENAI_API_KEY is empty (AYEX_API_KEY fallback also empty)")
    agents = AgentRegistry()
    stt = SpeechToTextService(settings)
    tts = TextToSpeechService(settings)
    intents = IntentRouter()
    memory = MemorySummarizer(settings)
    tool_registry = ToolRegistry()
    tools = ToolRouter(registry=tool_registry)
    voice = VoiceResponseService()
    anthropic_client = None
    if settings.anthropic_api_key:
        try:
            anthropic_client = AnthropicClient(api_key=settings.anthropic_api_key)
            log_event(logger, "anthropic_client", status="initialized")
        except Exception as e:
            logger.warning("ANTHROPIC_CLIENT_FAILED error=%s", str(e))
    model_service = ModelService(settings, anthropic_client=anthropic_client)
    state = SQLiteStateStore(settings.state_db_path)
    legacy_chat_store = ChatStore(settings)
    sessions = SessionRepository(state_store=state, compatibility_source=legacy_chat_store)
    profile = ProfileService(settings, state_store=state)
    auth = AuthService()
    style = ResponseStyleService()
    long_memory = LongMemoryService(settings)
    long_memory.sync_profile(profile.load())
    core_context = CoreContextBuilder(state_store=state)
    decision_engine = DecisionEngine()
    projects = ProjectService(state)
    personal_state = PersonalStateService(state)
    action_policy = ActionPolicyService(
        state_store=state,
        tools=tools,
        execution_enabled=not settings.web_mvp_only,
    )
    low_risk_actions = LowRiskActionService(
        state_store=state,
        project_root=Path(__file__).resolve().parents[3],
        approval_path=Path(settings.data_dir) / "action_approvals.jsonl",
    )
    self_model = SelfModelService(settings=settings, state_store=state)
    repo_observation = RepoObservationService(
        state_store=state,
        project_root=Path(__file__).resolve().parents[3],
        model_runner=lambda prompt: _run_repo_observation_model(model_service, settings, prompt),
    )
    agent_mode = AgentModeService(model_service=model_service, tools=tools)
    intel_archive = IntelArchive(data_dir=Path(settings.data_dir))
    intel_store = IntelStore(persist_path=Path(settings.data_dir) / "intel_events.json", archive=intel_archive)
    intel = IntelService(
        intel_store,
        openai_client=model_service.openai,
        profile_loader=profile.load,
        fast_model=settings.ayex_fast_model,
    )
    cost_guard = CostGuardService(settings)
    orchestrator = ResponseOrchestrator(
        stt_service=stt,
        tts_service=tts,
        intent_router=intents,
        tool_router=tools,
        voice_response_service=voice,
        model_service=model_service,
    )
    log_event(
        logger,
        "bootstrap_ready",
        chat_model=settings.ayex_chat_model,
        reasoning_model=settings.ayex_reasoning_model,
        power_model=settings.ayex_power_model,
        fast_model=settings.ayex_fast_model,
        intel_prompt_max_events=settings.intel_prompt_max_events,
        intel_prompt_max_chars=settings.intel_prompt_max_chars,
    )
    return BackendServices(
        settings=settings,
        agents=agents,
        stt=stt,
        tts=tts,
        intents=intents,
        memory=memory,
        tools=tools,
        voice=voice,
        orchestrator=orchestrator,
        model=model_service,
        chat_store=sessions,
        sessions=sessions,
        profile=profile,
        auth=auth,
        style=style,
        long_memory=long_memory,
        agent_mode=agent_mode,
        intel=intel,
        cost_guard=cost_guard,
        state=state,
        core_context=core_context,
        decision_engine=decision_engine,
        projects=projects,
        personal_state=personal_state,
        action_policy=action_policy,
        low_risk_actions=low_risk_actions,
        self_model=self_model,
        repo_observation=repo_observation,
    )


def _run_repo_observation_model(model_service: ModelService, settings: BackendSettings, prompt: str) -> str:
    result = model_service.run_action(
        prompt,
        model=settings.ayex_fast_model,
        history=[],
        profile_context="",
        memory_context="",
        response_style="brief",
        route_name="self_observation",
    )
    if not result.ok:
        raise RuntimeError("self_observation_model_unavailable")
    return str(result.text or "")
