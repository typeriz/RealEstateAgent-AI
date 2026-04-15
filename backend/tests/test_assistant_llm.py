import asyncio
import json

from app.services import assistant_llm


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
