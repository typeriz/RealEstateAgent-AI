from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable

import httpx

from app.core.config import settings


logger = logging.getLogger(__name__)

@dataclass
class ProviderCapabilities:
    supports_streaming: bool
    supports_json_mode: bool
    supports_native_tool_calling: bool


@dataclass
class AssistantLLMResult:
    provider: str
    model: str
    content: str
    raw: dict[str, Any] | None = None


class AssistantStreamCancelled(Exception):
    """Raised when an in-flight provider stream is cancelled by the user."""


PROVIDER_LABELS = {
    "ollama": "Local AI",
    "openai_compatible": "OpenAI-compatible",
    "anthropic": "Anthropic",
    "nvidia": "NVIDIA NIM",
    "fallback": "Deterministic Fallback",
}
SUPPORTED_PROVIDER_IDS = set(PROVIDER_LABELS)
OPENAI_COMPATIBLE_PROVIDER_IDS = {"openai_compatible", "nvidia"}
PROVIDER_ORDER = ["ollama", "openai_compatible", "anthropic", "nvidia", "fallback"]


def provider_label(provider: str) -> str:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "openai_compatible":
        return settings.openai_compatible_label.strip() or PROVIDER_LABELS[normalized_provider]
    return PROVIDER_LABELS.get(normalized_provider, normalized_provider)


def configured_provider_name() -> str:
    selected = (settings.ai_provider or settings.llm_provider or "ollama").lower().strip()
    if selected not in SUPPORTED_PROVIDER_IDS:
        return "ollama"
    return selected


def fallback_provider_name() -> str:
    selected = (settings.ai_fallback_provider or "fallback").lower().strip()
    if selected not in SUPPORTED_PROVIDER_IDS:
        return "fallback"
    return selected


def select_model(task_type: str = "default") -> str:
    """
    Simple router to select between default (light) and heavy models.
    """
    if task_type == "heavy" or task_type == "complex":
        return settings.llm_heavy_model
    return settings.llm_default_model


def model_for_provider(provider: str, preference_model: str | None = None, task_type: str = "default") -> str:
    normalized_provider = provider.lower().strip()
    normalized_preference = preference_model.strip() if isinstance(preference_model, str) else None
    if normalized_preference:
        return normalized_preference
    if normalized_provider == "ollama":
        return select_model(task_type)
    if normalized_provider == "openai_compatible":
        return settings.openai_compatible_model
    if normalized_provider == "anthropic":
        return settings.anthropic_model
    if normalized_provider == "nvidia":
        return settings.nvidia_model
    return "deterministic-fallback"


def capabilities_for_provider(provider: str) -> ProviderCapabilities:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "ollama":
        return ProviderCapabilities(True, False, False)
    if normalized_provider == "anthropic":
        return ProviderCapabilities(True, False, False)
    if normalized_provider in OPENAI_COMPATIBLE_PROVIDER_IDS:
        return ProviderCapabilities(True, True, False)
    return ProviderCapabilities(False, False, False)


def provider_is_configured(provider: str) -> bool:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "ollama":
        return bool(settings.ollama_base_url)
    if normalized_provider == "openai_compatible":
        return bool(settings.openai_compatible_base_url and settings.openai_compatible_model)
    if normalized_provider == "anthropic":
        return bool(settings.anthropic_api_key and settings.anthropic_model)
    if normalized_provider == "nvidia":
        return bool(settings.nvidia_api_key and settings.nvidia_base_url)
    if normalized_provider == "fallback":
        return True
    return False


def generate_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "ollama":
        return _generate_ollama(model=model, system_prompt=system_prompt, user_prompt=user_prompt)
    if normalized_provider in OPENAI_COMPATIBLE_PROVIDER_IDS:
        return _generate_openai_compatible(
            provider=normalized_provider,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    if normalized_provider == "anthropic":
        return _generate_anthropic(model=model, system_prompt=system_prompt, user_prompt=user_prompt)
    return None


async def stream_json_response(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    should_cancel: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "ollama":
        async for chunk in _stream_ollama(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            should_cancel=should_cancel,
        ):
            yield chunk
    elif normalized_provider in OPENAI_COMPATIBLE_PROVIDER_IDS:
        async for chunk in _stream_openai_compatible(
            provider=normalized_provider,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            should_cancel=should_cancel,
        ):
            yield chunk
    elif normalized_provider == "anthropic":
        async for chunk in _stream_anthropic(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            should_cancel=should_cancel,
        ):
            yield chunk


def _ollama_request_timeout() -> httpx.Timeout:
    total = max(5.0, float(settings.ollama_timeout_seconds))
    return httpx.Timeout(total, connect=5.0, read=total, write=10.0, pool=5.0)


def _generate_ollama(*, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    try:
        response = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=_ollama_request_timeout(),
        )
        response.raise_for_status()
        payload = response.json()
        content = str((payload.get("message") or {}).get("content", "")).strip()
        return AssistantLLMResult(provider="ollama", model=model, content=content, raw=payload)
    except Exception:
        logger.exception("assistant ollama request failed for model=%s", model)
        return None


def _openai_compatible_request_timeout() -> httpx.Timeout:
    total = max(5.0, float(settings.assistant_request_timeout_seconds))
    return httpx.Timeout(total, connect=10.0, read=total, write=10.0, pool=5.0)


def _openai_compatible_base_url(provider: str) -> str:
    if provider == "openai_compatible":
        return settings.openai_compatible_base_url.rstrip("/")
    if provider == "nvidia":
        return settings.nvidia_base_url.rstrip("/")
    raise ValueError(f"Unsupported OpenAI-compatible provider: {provider}")


def _openai_compatible_api_key(provider: str) -> str | None:
    if provider == "openai_compatible":
        return settings.openai_compatible_api_key
    if provider == "nvidia":
        return settings.nvidia_api_key
    raise ValueError(f"Unsupported OpenAI-compatible provider: {provider}")


def _openai_compatible_headers(provider: str) -> dict[str, str]:
    api_key = _openai_compatible_api_key(provider)
    if not api_key and provider == "nvidia":
        raise RuntimeError(f"{provider} API key is not configured")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _openai_compatible_payload(*, model: str, system_prompt: str, user_prompt: str, stream: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    if stream:
        payload["stream"] = True
    return payload


def _generate_openai_compatible(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    try:
        response = httpx.post(
            f"{_openai_compatible_base_url(provider)}/chat/completions",
            json=_openai_compatible_payload(model=model, system_prompt=system_prompt, user_prompt=user_prompt),
            headers=_openai_compatible_headers(provider),
            timeout=_openai_compatible_request_timeout(),
        )
        response.raise_for_status()
        payload = response.json()
        content = str(((payload.get("choices") or [{}])[0].get("message") or {}).get("content", "")).strip()
        return AssistantLLMResult(provider=provider, model=model, content=content, raw=payload)
    except Exception:
        logger.exception("assistant openai-compatible request failed for provider=%s model=%s", provider, model)
        return None


def _anthropic_request_timeout() -> httpx.Timeout:
    total = max(5.0, float(settings.assistant_request_timeout_seconds))
    return httpx.Timeout(total, connect=10.0, read=total, write=10.0, pool=5.0)


def _anthropic_headers() -> dict[str, str]:
    if not settings.anthropic_api_key:
        raise RuntimeError("anthropic API key is not configured")
    return {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }


def _anthropic_payload(*, model: str, system_prompt: str, user_prompt: str, stream: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
        "temperature": 0.2,
        "max_tokens": 4096,
    }
    if stream:
        payload["stream"] = True
    return payload


def _parse_anthropic_content(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in payload.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            chunks.append(str(item.get("text") or ""))
    return "".join(chunks).strip()


def _generate_anthropic(*, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    try:
        response = httpx.post(
            f"{settings.anthropic_base_url.rstrip('/')}/messages",
            json=_anthropic_payload(model=model, system_prompt=system_prompt, user_prompt=user_prompt),
            headers=_anthropic_headers(),
            timeout=_anthropic_request_timeout(),
        )
        response.raise_for_status()
        payload = response.json()
        content = _parse_anthropic_content(payload)
        return AssistantLLMResult(provider="anthropic", model=model, content=content, raw=payload)
    except Exception:
        logger.exception("assistant anthropic request failed for model=%s", model)
        return None


async def _stream_ollama(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    should_cancel: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    try:
        async with httpx.AsyncClient(timeout=_ollama_request_timeout()) as client:
            async with client.stream(
                "POST",
                f"{settings.ollama_base_url.rstrip('/')}/api/chat",
                json={
                    "model": model,
                    "stream": True,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            ) as response:
                response.raise_for_status()
                line_iterator = response.aiter_lines()
                while True:
                    if should_cancel and should_cancel():
                        raise AssistantStreamCancelled()
                    try:
                        line_task = asyncio.create_task(line_iterator.__anext__())
                        while True:
                            done, _ = await asyncio.wait({line_task}, timeout=0.1)
                            if line_task in done:
                                line = line_task.result()
                                break
                            if should_cancel and should_cancel():
                                line_task.cancel()
                                with contextlib.suppress(asyncio.CancelledError):
                                    await line_task
                                raise AssistantStreamCancelled()
                    except StopAsyncIteration:
                        break
                    if not line:
                        continue
                    payload = json.loads(line)
                    content = str((payload.get("message") or {}).get("content", "") or "")
                    if content:
                        yield content
    except AssistantStreamCancelled:
        logger.info("assistant ollama stream cancelled for model=%s", model)
        return
    except Exception:
        logger.exception("assistant ollama stream failed for model=%s", model)
        raise


async def _stream_openai_compatible(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    should_cancel: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    try:
        async with httpx.AsyncClient(timeout=_openai_compatible_request_timeout()) as client:
            async with client.stream(
                "POST",
                f"{_openai_compatible_base_url(provider)}/chat/completions",
                json=_openai_compatible_payload(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    stream=True,
                ),
                headers=_openai_compatible_headers(provider),
            ) as response:
                response.raise_for_status()
                line_iterator = response.aiter_lines()
                while True:
                    if should_cancel and should_cancel():
                        raise AssistantStreamCancelled()
                    try:
                        line_task = asyncio.create_task(line_iterator.__anext__())
                        while True:
                            done, _ = await asyncio.wait({line_task}, timeout=0.1)
                            if line_task in done:
                                line = line_task.result()
                                break
                            if should_cancel and should_cancel():
                                line_task.cancel()
                                with contextlib.suppress(asyncio.CancelledError):
                                    await line_task
                                raise AssistantStreamCancelled()
                    except StopAsyncIteration:
                        break
                    content = _parse_openai_compatible_stream_line(line)
                    if content:
                        yield content
    except AssistantStreamCancelled:
        logger.info("assistant openai-compatible stream cancelled for provider=%s model=%s", provider, model)
        return
    except Exception:
        logger.exception("assistant openai-compatible stream failed for provider=%s model=%s", provider, model)
        raise


async def _stream_anthropic(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    should_cancel: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    try:
        async with httpx.AsyncClient(timeout=_anthropic_request_timeout()) as client:
            async with client.stream(
                "POST",
                f"{settings.anthropic_base_url.rstrip('/')}/messages",
                json=_anthropic_payload(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    stream=True,
                ),
                headers=_anthropic_headers(),
            ) as response:
                response.raise_for_status()
                line_iterator = response.aiter_lines()
                while True:
                    if should_cancel and should_cancel():
                        raise AssistantStreamCancelled()
                    try:
                        line_task = asyncio.create_task(line_iterator.__anext__())
                        while True:
                            done, _ = await asyncio.wait({line_task}, timeout=0.1)
                            if line_task in done:
                                line = line_task.result()
                                break
                            if should_cancel and should_cancel():
                                line_task.cancel()
                                with contextlib.suppress(asyncio.CancelledError):
                                    await line_task
                                raise AssistantStreamCancelled()
                    except StopAsyncIteration:
                        break
                    content = _parse_anthropic_stream_line(line)
                    if content:
                        yield content
    except AssistantStreamCancelled:
        logger.info("assistant anthropic stream cancelled for model=%s", model)
        return
    except Exception:
        logger.exception("assistant anthropic stream failed for model=%s", model)
        raise


def _parse_anthropic_stream_line(line: str) -> str:
    raw = line.strip()
    if not raw or raw.startswith(":") or not raw.startswith("data:"):
        return ""
    raw = raw.removeprefix("data:").strip()
    if raw == "[DONE]":
        return ""
    try:
        payload = json.loads(raw)
    except Exception:
        return ""
    if payload.get("type") == "content_block_delta":
        delta = payload.get("delta") or {}
        if delta.get("type") == "text_delta":
            return str(delta.get("text") or "")
    return ""


def _parse_openai_compatible_stream_line(line: str) -> str:
    raw = line.strip()
    if not raw or raw.startswith(":"):
        return ""
    if raw.startswith("data:"):
        raw = raw.removeprefix("data:").strip()
    if raw == "[DONE]":
        return ""
    try:
        payload = json.loads(raw)
    except Exception:
        return ""
    choices = payload.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or {}
    return str(delta.get("content") or "")


def parse_json_payload(raw_content: str) -> dict[str, Any] | None:
    try:
        return json.loads(raw_content)
    except Exception:
        start = raw_content.find("{")
        end = raw_content.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(raw_content[start : end + 1])
            except Exception:
                return None
    return None


def ollama_health_check() -> bool:
    try:
        response = httpx.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=8.0)
        response.raise_for_status()
        return True
    except Exception:
        return False


def list_ollama_models() -> list[str]:
    response = httpx.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=8.0)
    response.raise_for_status()
    payload = response.json()
    models: list[str] = []
    for item in payload.get("models") or []:
        name = str(item.get("name") or "").strip()
        if name and name not in models:
            models.append(name)
    return models


def list_models_for_provider(provider: str) -> list[str]:
    normalized_provider = provider.lower().strip()
    if normalized_provider == "ollama":
        return list_ollama_models()
    if normalized_provider == "openai_compatible":
        model = settings.openai_compatible_model.strip()
        return [model] if model else []
    if normalized_provider == "anthropic":
        model = settings.anthropic_model.strip()
        return [model] if model else []
    if normalized_provider == "nvidia":
        model = settings.nvidia_model.strip()
        return [model] if model else []
    if normalized_provider == "fallback":
        return ["deterministic-fallback"]
    raise ValueError(f"Unsupported assistant provider: {provider}")


def provider_status_snapshot(selected_provider: str | None = None, selected_model: str | None = None) -> dict[str, Any]:
    selected = (selected_provider or configured_provider_name()).lower().strip()
    if selected not in PROVIDER_LABELS:
        selected = configured_provider_name()
    providers: list[dict[str, Any]] = []
    for provider in PROVIDER_ORDER:
        if provider == "ollama" and provider_is_configured(provider):
            healthy = ollama_health_check()
        elif provider in OPENAI_COMPATIBLE_PROVIDER_IDS:
            healthy = provider_is_configured(provider)
        elif provider == "fallback":
            healthy = True
        else:
            healthy = provider_is_configured(provider)
        providers.append(
            {
                "id": provider,
                "label": provider_label(provider),
                "configured": provider_is_configured(provider),
                "healthy": healthy,
                "selected": provider == selected,
                "model": selected_model if provider == selected and selected_model else model_for_provider(provider),
                "capabilities": capabilities_for_provider(provider).__dict__,
            }
        )
    return {
        "selected_provider": selected,
        "selected_model": selected_model or model_for_provider(selected),
        "fallback_provider": fallback_provider_name(),
        "providers": providers,
    }
