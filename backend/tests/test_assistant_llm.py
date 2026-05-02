import asyncio
import json

from app.services import assistant_llm


NVIDIA_MODEL = "stepfun-ai/step-3.5-flash"
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


def test_ollama_request_timeout_honors_configured_budget(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "ollama_timeout_seconds", 45)

    timeout = assistant_llm._ollama_request_timeout()

    assert timeout.connect == 5.0
    assert timeout.read == 45.0
    assert timeout.write == 10.0
    assert timeout.pool == 5.0


def test_ollama_request_timeout_keeps_minimum_floor(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "ollama_timeout_seconds", 3)

    timeout = assistant_llm._ollama_request_timeout()

    assert timeout.read == 5.0


def test_stream_ollama_honors_cancel_checker(monkeypatch):
    delivered_lines = 0

    class FakeResponse:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            nonlocal delivered_lines
            for line in (
                json.dumps({"message": {"content": "hello"}}),
                json.dumps({"message": {"content": " world"}}),
            ):
                delivered_lines += 1
                yield line

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def stream(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(assistant_llm.httpx, "AsyncClient", FakeAsyncClient)

    async def collect_chunks():
        chunks: list[str] = []
        async for chunk in assistant_llm._stream_ollama(
            model="gemma4-26b-unsloth:latest",
            system_prompt="system",
            user_prompt="user",
            should_cancel=lambda: delivered_lines >= 1,
        ):
            chunks.append(chunk)
        return chunks

    assert asyncio.run(collect_chunks()) == ["hello"]


def test_nvidia_provider_configuration_and_status(monkeypatch):
    monkeypatch.setattr(assistant_llm.settings, "ai_provider", "nvidia")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_api_key", "test-key")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_base_url", NVIDIA_BASE_URL)
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_model", NVIDIA_MODEL)
    monkeypatch.setattr(assistant_llm, "ollama_health_check", lambda: True)

    assert assistant_llm.configured_provider_name() == "nvidia"
    assert assistant_llm.model_for_provider("nvidia") == NVIDIA_MODEL
    assert assistant_llm.provider_is_configured("nvidia") is True

    snapshot = assistant_llm.provider_status_snapshot(selected_provider="nvidia", selected_model=NVIDIA_MODEL)

    nvidia = next(provider for provider in snapshot["providers"] if provider["id"] == "nvidia")
    assert snapshot["selected_provider"] == "nvidia"
    assert snapshot["selected_model"] == NVIDIA_MODEL
    assert nvidia["label"] == "NVIDIA NIM"
    assert nvidia["configured"] is True
    assert nvidia["selected"] is True
    assert nvidia["capabilities"]["supports_streaming"] is True
    assert assistant_llm.list_models_for_provider("nvidia") == [NVIDIA_MODEL]


def test_generate_nvidia_response_uses_openai_compatible_chat_completions(monkeypatch):
    captured: dict[str, object] = {}
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_api_key", "test-key")
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_base_url", NVIDIA_BASE_URL)
    monkeypatch.setitem(assistant_llm.settings.__dict__, "nvidia_model", NVIDIA_MODEL)

    def fake_post(url, *, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": '{"reply":"ok"}'}}]}

        return FakeResponse()

    monkeypatch.setattr(assistant_llm.httpx, "post", fake_post)

    result = assistant_llm.generate_json_response(
        provider="nvidia",
        model=NVIDIA_MODEL,
        system_prompt="system",
        user_prompt="user",
    )

    assert result is not None
    assert result.provider == "nvidia"
    assert result.model == NVIDIA_MODEL
    assert result.content == '{"reply":"ok"}'
    assert captured["url"] == f"{NVIDIA_BASE_URL}/chat/completions"
    assert captured["headers"] == {
        "Authorization": "Bearer test-key",
        "Content-Type": "application/json",
    }
    assert captured["json"] == {
        "model": NVIDIA_MODEL,
        "messages": [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "user"},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
