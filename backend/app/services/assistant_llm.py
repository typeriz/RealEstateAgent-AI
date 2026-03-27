from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator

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


PROVIDER_LABELS = {
    "openrouter": "OpenRouter",
    "ollama": "Ollama",
    "fallback": "Deterministic Fallback",
}


def configured_provider_name() -> str:
    selected = (settings.ai_provider or settings.llm_provider or "openrouter").lower()
    if selected in {"openai", "moonshot"}:
        return "openrouter"
    return selected


def fallback_provider_name() -> str:
    return (settings.ai_fallback_provider or "fallback").lower()


def select_model(task_type: str = "default") -> str:
    """
    Simple router to select between default (light) and heavy models.
    """
    if task_type == "heavy" or task_type == "complex":
        return settings.llm_heavy_model
    return settings.llm_default_model


def model_for_provider(provider: str, preference_model: str | None = None, task_type: str = "default") -> str:
    if preference_model:
        return preference_model
    if provider == "ollama":
        return select_model(task_type)
    if provider == "openrouter":
        return settings.openrouter_model
    return "deterministic-fallback"


def capabilities_for_provider(provider: str) -> ProviderCapabilities:
    if provider == "openrouter":
        return ProviderCapabilities(True, True, True)
    if provider == "ollama":
        return ProviderCapabilities(True, False, False)
    return ProviderCapabilities(False, False, False)


def provider_is_configured(provider: str) -> bool:
    if provider == "openrouter":
        return bool(settings.openrouter_api_key)
    if provider == "ollama":
        return bool(settings.ollama_base_url)
    if provider == "fallback":
        return True
    return False


def generate_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    if provider == "openrouter":
        return _generate_openai_like(
            provider="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            extra_headers=_openrouter_headers(),
        )
    if provider == "ollama":
        return _generate_ollama(model=model, system_prompt=system_prompt, user_prompt=user_prompt)
    return None


async def stream_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
    if provider == "openrouter":
        async for chunk in _stream_openai_like(
            provider="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            extra_headers=_openrouter_headers(),
        ):
            yield chunk
        return
    if provider == "ollama":
        async for chunk in _stream_ollama(model=model, system_prompt=system_prompt, user_prompt=user_prompt):
            yield chunk


def _openrouter_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    if settings.frontend_base_url:
        headers["HTTP-Referer"] = settings.frontend_base_url
    if settings.app_name:
        headers["X-Title"] = settings.app_name
    return headers


def _generate_openai_like(
    *,
    provider: str,
    base_url: str,
    api_key: str | None,
    model: str,
    system_prompt: str,
    user_prompt: str,
    extra_headers: dict[str, str] | None = None,
) -> AssistantLLMResult | None:
    if not api_key:
        return None
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                **(extra_headers or {}),
            },
            json={
                "model": model,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=settings.assistant_request_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        content = str(payload["choices"][0]["message"]["content"]).strip()
        return AssistantLLMResult(provider=provider, model=model, content=content, raw=payload)
    except Exception:
        logger.exception("assistant llm request failed for provider=%s model=%s", provider, model)
        return None


async def _stream_openai_like(
    *,
    provider: str,
    base_url: str,
    api_key: str | None,
    model: str,
    system_prompt: str,
    user_prompt: str,
    extra_headers: dict[str, str] | None = None,
) -> AsyncIterator[str]:
    if not api_key:
        return
    try:
        async with httpx.AsyncClient(timeout=settings.assistant_request_timeout_seconds) as client:
            async with client.stream(
                "POST",
                f"{base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    **(extra_headers or {}),
                },
                json={
                    "model": model,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                    "stream": True,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    payload = json.loads(data)
                    delta = ((payload.get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if delta:
                        yield str(delta)
    except Exception:
        logger.exception("assistant llm stream failed for provider=%s model=%s", provider, model)
        raise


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
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        content = str((payload.get("message") or {}).get("content", "")).strip()
        return AssistantLLMResult(provider="ollama", model=model, content=content, raw=payload)
    except Exception:
        logger.exception("assistant ollama request failed for model=%s", model)
        return None


async def _stream_ollama(*, model: str, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
    try:
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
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
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    payload = json.loads(line)
                    content = str((payload.get("message") or {}).get("content", "") or "")
                    if content:
                        yield content
    except Exception:
        logger.exception("assistant ollama stream failed for model=%s", model)
        raise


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


def provider_status_snapshot(selected_provider: str | None = None, selected_model: str | None = None) -> dict[str, Any]:
    selected = selected_provider or configured_provider_name()
    providers: list[dict[str, Any]] = []
    for provider in ["openrouter", "ollama", "fallback"]:
        if provider == "ollama" and provider_is_configured(provider):
            healthy = ollama_health_check()
        elif provider == "fallback":
            healthy = True
        else:
            healthy = provider_is_configured(provider)
        providers.append(
            {
                "id": provider,
                "label": PROVIDER_LABELS[provider],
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
