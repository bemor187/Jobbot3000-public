"""The page and health route name the local model, not one product (issue 79)."""

from __future__ import annotations

from jobbot.paths import WEB
from test_engine import client  # noqa: F401  (pytest fixture)


def test_health_reports_the_model_protocol(client, monkeypatch):
    monkeypatch.delenv("JOBBOT_MODEL_API", raising=False)
    assert client.get("/api/v1/health").json()["model_api"] == "ollama"
    monkeypatch.setenv("JOBBOT_MODEL_API", "openai")
    body = client.get("/api/v1/health").json()
    assert body["model_api"] == "openai"
    assert body["contract_version"] == "1.0.0"
    monkeypatch.setenv("JOBBOT_MODEL_API", "gpt")
    body = client.get("/api/v1/health").json()
    assert body["model_api"] is None
    assert body["ollama"] is False


def test_page_says_local_model():
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert "The local model is up." in script
    assert "The local model is not running." in script
    assert "Ollama is up" not in script
    assert "Ollama is not running" not in script
