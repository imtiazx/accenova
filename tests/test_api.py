"""Offline tests: no requests leave the machine."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import app, sessions


def test_health_and_missing_credentials(monkeypatch):
    sessions.clear()
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    client = TestClient(app)
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 503
    assert client.get("/AGENTS.md").status_code == 404
    assert client.get("/").status_code == 200
    assert client.get("/frontend/css/styles.css").status_code == 200
    assert client.get("/frontend/js/app.js").status_code == 200
    assert client.get("/frontend/js/config.py").status_code == 404
    assert client.get("/data/Accenove_products_v3.json").status_code == 200


def test_chat_usage_and_session_isolation(monkeypatch):
    sessions.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("SESSION_MAX_REQUESTS", "1")

    class FakeClient:
        def __init__(self, **kwargs):
            self.responses = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def create(self, **kwargs):
            return SimpleNamespace(output_text="Hello", usage=SimpleNamespace(input_tokens=4, output_tokens=2, total_tokens=6))

    monkeypatch.setattr("backend.main.AsyncOpenAI", FakeClient)
    first = TestClient(app)
    second = TestClient(app)
    result = first.post("/api/chat", json={"message": "Hello"})
    assert result.json()["usage"]["total_tokens"] == 6
    assert first.post("/api/chat", json={"message": "Again"}).status_code == 429
    assert second.post("/api/chat", json={"message": "Hello"}).status_code == 200
