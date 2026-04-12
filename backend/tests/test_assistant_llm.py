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
