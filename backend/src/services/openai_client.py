from __future__ import annotations

import time
import warnings
from dataclasses import dataclass
from typing import Any, Generator

from openai import OpenAI

from backend.src.config.env import BackendSettings, normalize_model_for_openai, openai_api_key
from backend.src.services.chat_streaming import ProviderCancellation, ProviderStreamCancelled
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class OpenAIChatResult:
    text: str
    used_model: str
    latency_ms: int
    raw: dict[str, Any]


class OpenAIDirectClient:
    """Strict OpenAI caller for backend chat/action.

    This client intentionally does not emit canned responses. Callers must handle
    exceptions and map them to explicit user-facing errors.
    """

    def __init__(self, settings: BackendSettings):
        self.settings = settings
        self.base_url = settings.api_base_url.rstrip("/")
        self._client: OpenAI | None = None

    def _client_instance(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(
                api_key=openai_api_key(),
                base_url=self.base_url,
                timeout=self.settings.openai_timeout_sec,
            )
        return self._client

    def call_responses(
        self,
        *,
        prompt: str,
        model: str,
        instructions: str,
        max_output_tokens: int,
        route_name: str,
        temperature: float | None = 0.2,
    ) -> OpenAIChatResult:
        started = time.perf_counter()
        original_model = (model or "").strip()
        normalized_model = normalize_model_for_openai(original_model)

        logger.info(
            "OPENAI_CALL_START route=%s original_model=%s normalized_model=%s",
            route_name,
            original_model,
            normalized_model,
        )

        try:
            client = self._client_instance()
            call_params: dict[str, Any] = {
                "model": normalized_model,
                "input": prompt,
                "instructions": instructions,
                "max_output_tokens": max_output_tokens,
                "store": False,
            }
            if temperature is not None and "gpt-5" not in normalized_model.lower():
                call_params["temperature"] = temperature
            response = client.responses.create(
                **call_params,
            )
            raw = self._model_dump(response)
            text = self._extract_text(raw).strip()
            if not text:
                raise RuntimeError("Empty model text")
            latency_ms = int((time.perf_counter() - started) * 1000)
            used_model = self._extract_model(raw, normalized_model)
            logger.info(
                "OPENAI_CALL_SUCCESS route=%s model=%s latency_ms=%s",
                route_name,
                used_model,
                latency_ms,
            )
            return OpenAIChatResult(
                text=text,
                used_model=used_model,
                latency_ms=latency_ms,
                raw=raw,
            )
        except Exception as exc:
            logger.error(
                "OPENAI_CALL_ERROR route=%s original_model=%s normalized_model=%s error=%s",
                route_name,
                original_model,
                normalized_model,
                exc,
            )
            raise

    def stream_responses(
        self,
        *,
        prompt: str,
        model: str,
        instructions: str,
        max_output_tokens: int,
        route_name: str,
        temperature: float | None = 0.2,
        cancellation: ProviderCancellation | None = None,
    ) -> Generator[str, None, OpenAIChatResult]:
        """Yield native Responses API text deltas and return final metadata."""

        started = time.perf_counter()
        original_model = (model or "").strip()
        normalized_model = normalize_model_for_openai(original_model)
        call_params: dict[str, Any] = {
            "model": normalized_model,
            "input": prompt,
            "instructions": instructions,
            "max_output_tokens": max_output_tokens,
            "store": False,
        }
        if temperature is not None and "gpt-5" not in normalized_model.lower():
            call_params["temperature"] = temperature

        logger.info(
            "OPENAI_STREAM_START route=%s original_model=%s normalized_model=%s",
            route_name,
            original_model,
            normalized_model,
        )
        try:
            client = self._client_instance()
            stream_factory = getattr(client.responses, "stream", None)
            if not callable(stream_factory):
                raise AttributeError("OpenAI Responses streaming is unavailable")

            chunks: list[str] = []
            with stream_factory(**call_params) as stream:
                if cancellation is not None:
                    cancellation.register(getattr(stream, "close", None))
                try:
                    for event in stream:
                        if cancellation is not None and cancellation.is_set():
                            raise ProviderStreamCancelled("OpenAI stream cancelled")
                        delta = self._extract_stream_delta(event)
                        if delta:
                            chunks.append(delta)
                            yield delta
                    if cancellation is not None and cancellation.is_set():
                        raise ProviderStreamCancelled("OpenAI stream cancelled")
                    with warnings.catch_warnings():
                        warnings.filterwarnings(
                            "ignore",
                            message=r"Pydantic serializer warnings:.*",
                            category=UserWarning,
                        )
                        final_response = stream.get_final_response()
                finally:
                    if cancellation is not None:
                        cancellation.clear()

            raw = self._model_dump(final_response)
            text = "".join(chunks)
            if not text.strip():
                text = self._extract_text(raw)
            if not text.strip():
                raise RuntimeError("Empty model text")
            latency_ms = int((time.perf_counter() - started) * 1000)
            used_model = self._extract_model(raw, normalized_model)
            logger.info(
                "OPENAI_STREAM_SUCCESS route=%s model=%s latency_ms=%s",
                route_name,
                used_model,
                latency_ms,
            )
            return OpenAIChatResult(
                text=text,
                used_model=used_model,
                latency_ms=latency_ms,
                raw=raw,
            )
        except Exception as exc:
            logger.error(
                "OPENAI_STREAM_ERROR route=%s original_model=%s normalized_model=%s error=%s",
                route_name,
                original_model,
                normalized_model,
                exc,
            )
            raise

    def _extract_model(self, raw: dict[str, Any], fallback: str) -> str:
        model = raw.get("model")
        if isinstance(model, str) and model.strip():
            return model.strip()
        return fallback

    def _model_dump(self, value: Any) -> dict[str, Any]:
        if not hasattr(value, "model_dump"):
            return {}
        try:
            raw = value.model_dump(warnings=False)
        except TypeError:
            raw = value.model_dump()
        return raw if isinstance(raw, dict) else {}

    def _extract_stream_delta(self, event: Any) -> str:
        event_type = str(getattr(event, "type", "") or "")
        if event_type == "response.output_text.delta":
            delta = getattr(event, "delta", "")
            return delta if isinstance(delta, str) else ""
        if hasattr(event, "model_dump"):
            raw = self._model_dump(event)
            if isinstance(raw, dict) and str(raw.get("type") or "") == "response.output_text.delta":
                delta = raw.get("delta")
                return delta if isinstance(delta, str) else ""
        return ""

    def _extract_text(self, raw: dict[str, Any]) -> str:
        output_text = raw.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text.strip()

        output = raw.get("output")
        if isinstance(output, list):
            chunks: list[str] = []
            for item in output:
                if not isinstance(item, dict):
                    continue
                content_list = item.get("content")
                if not isinstance(content_list, list):
                    continue
                for content in content_list:
                    if not isinstance(content, dict):
                        continue
                    if content.get("type") in {"output_text", "text"}:
                        txt = content.get("text")
                        if isinstance(txt, str):
                            chunks.append(txt)
            if chunks:
                return "".join(chunks).strip()

        choices = raw.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                msg = first.get("message")
                if isinstance(msg, dict):
                    content = msg.get("content")
                    if isinstance(content, str):
                        return content.strip()
        return ""
