from __future__ import annotations

from types import SimpleNamespace

import pytest

import backend.src.services.chat_streaming as chat_streaming
from backend.src.services.anthropic_client import AnthropicClient
from backend.src.services.chat_streaming import ChatTurnTimings, ProviderCancellation, ProviderStreamCancelled
from backend.src.services.openai_client import OpenAIDirectClient


class _FinalResponse:
    def __init__(self, raw: dict):
        self.raw = raw

    def model_dump(self):
        return dict(self.raw)


class _OpenAIStream:
    def __init__(self):
        self.closed = False
        self.events = iter(
            (
                SimpleNamespace(type="response.output_text.delta", delta="bir "),
                SimpleNamespace(type="response.output_text.delta", delta="iki"),
            )
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.events)

    def close(self):
        self.closed = True

    def get_final_response(self):
        return _FinalResponse(
            {
                "model": "gpt-4o",
                "output_text": "bir iki",
                "usage": {"input_tokens": 4, "output_tokens": 2},
            }
        )


class _AnthropicStream:
    def __init__(self):
        self.closed = False
        self.text_stream = iter(("alpha ", "beta"))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def close(self):
        self.closed = True

    def get_final_message(self):
        return SimpleNamespace(
            model="claude-sonnet-4-6",
            content=[SimpleNamespace(text="alpha beta")],
            usage=SimpleNamespace(input_tokens=5, output_tokens=2),
        )


def _consume(stream):
    chunks = []
    while True:
        try:
            chunks.append(next(stream))
        except StopIteration as stopped:
            return chunks, stopped.value


def test_openai_client_yields_responses_api_deltas_without_network():
    provider_stream = _OpenAIStream()
    client = object.__new__(OpenAIDirectClient)
    client.settings = SimpleNamespace()
    client.base_url = "https://example.invalid"
    client._client = SimpleNamespace(
        responses=SimpleNamespace(stream=lambda **kwargs: provider_stream),
    )

    chunks, result = _consume(
        client.stream_responses(
            prompt="private prompt",
            model="gpt-4o",
            instructions="private instructions",
            max_output_tokens=100,
            route_name="test",
        )
    )

    assert chunks == ["bir ", "iki"]
    assert result.text == "bir iki"
    assert result.used_model == "gpt-4o"


def test_anthropic_client_yields_text_stream_deltas_without_network():
    provider_stream = _AnthropicStream()
    client = object.__new__(AnthropicClient)
    client.client = SimpleNamespace(
        messages=SimpleNamespace(stream=lambda **kwargs: provider_stream),
    )

    chunks, result = _consume(
        client.stream_chat(
            model="claude-sonnet-4-6",
            messages=[{"role": "user", "content": "private prompt"}],
        )
    )

    assert chunks == ["alpha ", "beta"]
    assert result.text == "alpha beta"
    assert result.input_tokens == 5


def test_provider_cancellation_closes_active_openai_stream():
    provider_stream = _OpenAIStream()
    client = object.__new__(OpenAIDirectClient)
    client.settings = SimpleNamespace()
    client.base_url = "https://example.invalid"
    client._client = SimpleNamespace(
        responses=SimpleNamespace(stream=lambda **kwargs: provider_stream),
    )
    cancellation = ProviderCancellation()
    stream = client.stream_responses(
        prompt="private prompt",
        model="gpt-4o",
        instructions="private instructions",
        max_output_tokens=100,
        route_name="test",
        cancellation=cancellation,
    )

    assert next(stream) == "bir "
    cancellation.cancel()

    with pytest.raises(ProviderStreamCancelled):
        next(stream)
    assert provider_stream.closed is True


def test_first_token_timing_is_measured_from_provider_start(monkeypatch):
    clock = iter((0.0, 0.010, 0.015, 0.030, 0.040))
    monkeypatch.setattr(chat_streaming.time, "perf_counter", lambda: next(clock))
    timings = ChatTurnTimings()

    with timings.measure("provider"):
        timings.mark_first_token()
    metrics = timings.snapshot()

    assert metrics["provider_ms"] == 19
    assert metrics["first_token_ms"] == 4
    assert metrics["total_ms"] == 40
