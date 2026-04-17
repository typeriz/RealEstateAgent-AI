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
    "fallback": "Deterministic Fallback",
}


def configured_provider_name() -> str:
    selected = (settings.ai_provider or settings.llm_provider or "ollama").lower()
    if selected not in {"ollama", "fallback"}:
        return "ollama"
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
    return "deterministic-fallback"


def capabilities_for_provider(provider: str) -> ProviderCapabilities:
    if provider == "ollama":
        return ProviderCapabilities(True, False, False)
    return ProviderCapabilities(False, False, False)


def provider_is_configured(provider: str) -> bool:
    if provider == "ollama":
        return bool(settings.ollama_base_url)
    if provider == "fallback":
        return True
    return False


def generate_json_response(*, provider: str, model: str, system_prompt: str, user_prompt: str) -> AssistantLLMResult | None:
    if provider == "ollama":
        return _generate_ollama(model=model, system_prompt=system_prompt, user_prompt=user_prompt)
    return None


async def stream_json_response(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    should_cancel: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    if provider == "ollama":
        async for chunk in _stream_ollama(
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


def provider_status_snapshot(selected_provider: str | None = None, selected_model: str | None = None) -> dict[str, Any]:
    selected = selected_provider or configured_provider_name()
    if selected not in PROVIDER_LABELS:
        selected = configured_provider_name()
    providers: list[dict[str, Any]] = []
    for provider in ["ollama", "fallback"]:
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
