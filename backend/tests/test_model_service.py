from __future__ import annotations

from dataclasses import dataclass

from backend.src.services.anthropic_client import ClaudeChatResult
from backend.src.services.chat_streaming import ProviderCancellation
from backend.src.services.model_service import ModelService
from backend.src.services.openai_client import OpenAIChatResult

from conftest import make_settings


@dataclass
class _Recorder:
    last_kwargs: dict | None = None

    def call_responses(self, **kwargs):
        self.last_kwargs = dict(kwargs)
        return OpenAIChatResult(
            text="ok",
            used_model=str(kwargs.get("model") or ""),
            latency_ms=11,
            raw={"usage": {"input_tokens": 12, "output_tokens": 7}},
        )


@dataclass
class _AnthropicRecorder:
    last_kwargs: dict | None = None

    def chat(self, **kwargs):
        self.last_kwargs = dict(kwargs)
        return ClaudeChatResult(
            text="ok",
            model=str(kwargs.get("model") or ""),
            input_tokens=9,
            output_tokens=3,
            latency_ms=7,
        )


@dataclass
class _OpenAIStreamRecorder:
    last_kwargs: dict | None = None

    def stream_responses(self, **kwargs):
        self.last_kwargs = dict(kwargs)
        yield "ilk "
        yield "ikinci"
        return OpenAIChatResult(
            text="ilk ikinci",
            used_model=str(kwargs.get("model") or ""),
            latency_ms=13,
            raw={"usage": {"input_tokens": 5, "output_tokens": 2}},
        )


@dataclass
class _AnthropicStreamRecorder:
    last_kwargs: dict | None = None

    def stream_chat(self, **kwargs):
        self.last_kwargs = dict(kwargs)
        yield "claude "
        yield "delta"
        return ClaudeChatResult(
            text="claude delta",
            model=str(kwargs.get("model") or ""),
            input_tokens=6,
            output_tokens=2,
            latency_ms=9,
        )


def _consume_stream(stream):
    chunks = []
    while True:
        try:
            chunks.append(next(stream))
        except StopIteration as stopped:
            return chunks, stopped.value


def test_model_service_omits_temperature_for_gpt5(tmp_path):
    settings = make_settings(tmp_path)
    service = ModelService(settings)
    recorder = _Recorder()
    service.openai = recorder  # type: ignore[assignment]

    result = service.run_action(text="uzun vade strateji", model="gpt-5", route_name="test")

    assert result.ok is True
    assert recorder.last_kwargs is not None
    assert "temperature" in recorder.last_kwargs
    assert recorder.last_kwargs["temperature"] is None


def test_model_service_sets_temperature_for_non_gpt5(tmp_path):
    settings = make_settings(tmp_path)
    service = ModelService(settings)
    recorder = _Recorder()
    service.openai = recorder  # type: ignore[assignment]

    result = service.run_action(text="merhaba", model="gpt-4o", route_name="test")

    assert result.ok is True
    assert recorder.last_kwargs is not None
    assert recorder.last_kwargs["temperature"] == 0.2


def test_anthropic_receives_canonical_user_prompt_exactly_once(tmp_path):
    settings = make_settings(tmp_path)
    recorder = _AnthropicRecorder()
    service = ModelService(settings, anthropic_client=recorder)  # type: ignore[arg-type]
    history = [
        {"role": "user", "content": "onceki soru"},
        {"role": "assistant", "content": "onceki yanit"},
        {"role": "user", "content": "  canonical   prompt  "},
    ]

    result = service.run_action(
        text="canonical prompt",
        model="claude-sonnet-4-6",
        history=history,
        route_name="test",
    )

    assert result.ok is True
    assert result.context_messages == 2
    assert recorder.last_kwargs is not None
    messages = recorder.last_kwargs["messages"]
    assert messages == [
        {"role": "user", "content": "onceki soru"},
        {"role": "assistant", "content": "onceki yanit"},
        {"role": "user", "content": "canonical prompt"},
    ]
    assert sum(item["content"] == "canonical prompt" for item in messages) == 1


def test_model_service_yields_openai_native_deltas_and_final_result(tmp_path):
    settings = make_settings(tmp_path)
    service = ModelService(settings)
    recorder = _OpenAIStreamRecorder()
    service.openai = recorder  # type: ignore[assignment]

    chunks, result = _consume_stream(
        service.stream_action(
            text="native stream kontrolu",
            model="gpt-4o",
            route_name="test_stream",
            cancellation=ProviderCancellation(),
        )
    )

    assert chunks == ["ilk ", "ikinci"]
    assert result.text == "ilk ikinci"
    assert result.latency_ms == 13
    assert result.raw["_mode"] == "native_stream"
    assert recorder.last_kwargs is not None
    assert recorder.last_kwargs["route_name"] == "test_stream"


def test_model_service_yields_anthropic_native_deltas(tmp_path):
    settings = make_settings(tmp_path)
    recorder = _AnthropicStreamRecorder()
    service = ModelService(settings, anthropic_client=recorder)  # type: ignore[arg-type]

    chunks, result = _consume_stream(
        service.stream_action(
            text="claude native stream",
            model="claude-sonnet-4-6",
            route_name="test_stream",
            cancellation=ProviderCancellation(),
        )
    )

    assert chunks == ["claude ", "delta"]
    assert result.text == "claude delta"
    assert result.source == "anthropic_direct"
    assert recorder.last_kwargs is not None
    assert recorder.last_kwargs["messages"][-1] == {"role": "user", "content": "claude native stream"}
