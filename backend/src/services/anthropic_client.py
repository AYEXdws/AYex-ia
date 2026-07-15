"""Anthropic Claude API client for AYEX-IA."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Generator

import anthropic

from backend.src.services.chat_streaming import ProviderCancellation, ProviderStreamCancelled

logger = logging.getLogger(__name__)


@dataclass
class ClaudeChatResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class AnthropicClient:
    """Thin wrapper around the Anthropic Python SDK."""

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required")
        self.client = anthropic.Anthropic(api_key=api_key)

    def chat(
        self,
        *,
        model: str,
        system: str = "",
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> ClaudeChatResult:
        """Send a chat request to Claude."""
        t0 = time.perf_counter()

        api_messages, system = self._prepare_messages(messages, system=system)

        try:
            response = self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system if system else "",
                messages=api_messages,
            )

            latency = int((time.perf_counter() - t0) * 1000)
            text = ""
            for block in response.content:
                if hasattr(block, "text"):
                    text += block.text

            logger.info(
                "CLAUDE_CALL_SUCCESS model=%s latency_ms=%d input_tokens=%d output_tokens=%d",
                response.model,
                latency,
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            return ClaudeChatResult(
                text=text,
                model=response.model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                latency_ms=latency,
            )
        except anthropic.APIError as e:
            latency = int((time.perf_counter() - t0) * 1000)
            logger.error("CLAUDE_CALL_FAILED error=%s latency_ms=%d", str(e), latency)
            raise

    def stream_chat(
        self,
        *,
        model: str,
        system: str = "",
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 0.7,
        cancellation: ProviderCancellation | None = None,
    ) -> Generator[str, None, ClaudeChatResult]:
        """Yield native Anthropic text deltas and return final metadata."""

        started = time.perf_counter()
        api_messages, system = self._prepare_messages(messages, system=system)
        chunks: list[str] = []
        try:
            stream_factory = getattr(self.client.messages, "stream", None)
            if not callable(stream_factory):
                raise AttributeError("Anthropic message streaming is unavailable")
            with stream_factory(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system if system else "",
                messages=api_messages,
            ) as stream:
                if cancellation is not None:
                    cancellation.register(getattr(stream, "close", None))
                try:
                    for delta in stream.text_stream:
                        if cancellation is not None and cancellation.is_set():
                            raise ProviderStreamCancelled("Anthropic stream cancelled")
                        if isinstance(delta, str) and delta:
                            chunks.append(delta)
                            yield delta
                    if cancellation is not None and cancellation.is_set():
                        raise ProviderStreamCancelled("Anthropic stream cancelled")
                    response = stream.get_final_message()
                finally:
                    if cancellation is not None:
                        cancellation.clear()

            latency_ms = int((time.perf_counter() - started) * 1000)
            text = "".join(chunks)
            if not text.strip():
                text = "".join(
                    str(getattr(block, "text", "") or "")
                    for block in getattr(response, "content", ())
                    if getattr(block, "text", None)
                )
            if not text.strip():
                raise RuntimeError("Empty model text")
            logger.info(
                "CLAUDE_STREAM_SUCCESS model=%s latency_ms=%d input_tokens=%d output_tokens=%d",
                response.model,
                latency_ms,
                response.usage.input_tokens,
                response.usage.output_tokens,
            )
            return ClaudeChatResult(
                text=text,
                model=response.model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                latency_ms=latency_ms,
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            logger.error("CLAUDE_STREAM_FAILED error=%s latency_ms=%d", str(exc), latency_ms)
            raise

    def _prepare_messages(
        self,
        messages: list[dict],
        *,
        system: str = "",
    ) -> tuple[list[dict[str, str]], str]:
        api_messages: list[dict[str, str]] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                if not system:
                    system = content
                continue
            if role not in ("user", "assistant"):
                role = "user"
            api_messages.append({"role": role, "content": content})

        if api_messages and api_messages[0]["role"] == "assistant":
            api_messages.insert(0, {"role": "user", "content": "."})

        merged = []
        for msg in api_messages:
            if merged and merged[-1]["role"] == msg["role"]:
                merged[-1]["content"] += "\n" + msg["content"]
            else:
                merged.append(msg)
        api_messages = merged

        if api_messages and api_messages[-1]["role"] != "user":
            api_messages.append({"role": "user", "content": "."})

        if not api_messages:
            api_messages = [{"role": "user", "content": "."}]
        return api_messages, system
