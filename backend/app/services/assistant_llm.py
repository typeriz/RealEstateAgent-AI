from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings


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
    "openai": "OpenAI",
    "moonshot": "Moonshot / Kimi",
    "ollama": "Ollama",
    "fallback": "Deterministic Fallback",
}


def configured_provider_name() -> str:
    return (settings.ai_provider or settings.llm_provider or "openai").lower()


def fallback_provider_name() -> str:
    return (settings.ai_fallback_provider or "fallback").lower()


def model_for_provider(provider: str, preference_model: str | None = None) -> str:
    if preference_model:
        return preference_model
    if provider == "openai":
        return settings.openai_model or settings.assistant_model or settings.llm_model
    if provider == "moonshot":
        return settings.moonshot_model
    if provider == "ollama":
        return settings.ollama_model
    return "deterministic-fallback"


def capabilities_for_provider(provider: str) -> ProviderCapabilities:
    if provider in {"openai", "moonshot"}:
        return ProviderCapabilities(True, True, True)
    if provider == "ollama":
        return ProviderCapabilities(True, False, False)
    return ProviderCapabilities(False, False, False)


def provider_is_configured(provider: str) -> bool:
    if provider == "openai":
        return bool(settings.openai_api_key)
    if provider == "moonshot":
        return bool(settings.moonshot_api_key)
    if provider == "ollama":
        return bool(settings.ollama_base_url)
    if provider == "fallback":
        return True
    return False


def generate_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    if provider == "openai":
        return _generate_openai_like(
            provider="openai",
            base_url="https://api.openai.com/v1",
            api_key=settings.openai_api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    if provider == "moonshot":
        return _generate_openai_like(
            provider="moonshot",
            base_url=settings.moonshot_base_url,
            api_key=settings.moonshot_api_key,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    if provider == "ollama":
        return _generate_ollama(model=model, system_prompt=system_prompt, user_prompt=user_prompt)
    return None


def _generate_openai_like(*, provider: str, base_url: str, api_key: str | None, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    if not api_key:
        return None
    try:
        response = httpx.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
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
        return None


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
        return None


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
    for provider in ["openai", "moonshot", "ollama", "fallback"]:
        healthy = None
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
