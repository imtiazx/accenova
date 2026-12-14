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
    assert client.get("/").status_code == 200 and "access-form" in client.get("/").text
    assert client.get("/shop").status_code == 200 and "reviewer-dialog" in client.get("/shop").text
    for asset in ("/frontend/css/home.css", "/frontend/js/home.js", "/frontend/js/theme.js"):
        assert client.get(asset).status_code == 200
    assert client.get("/frontend/css/styles.css").status_code == 200
    assert client.get("/frontend/js/app.js").status_code == 200
    assert client.get("/frontend/js/config.py").status_code == 404
    assert client.get("/data/Accenova_products_v3.json").status_code == 200


def test_health_does_not_expose_server_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert "test-only-placeholder" not in response.text


def test_chat_usage_and_session_isolation(monkeypatch):
    sessions.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")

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
    assert first.post("/api/chat", json={"message": "Again"}).status_code == 200
    assert second.post("/api/chat", json={"message": "Hello"}).status_code == 200


def test_default_session_allows_multiple_intent_reservations(monkeypatch):
    sessions.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.delenv("SESSION_MAX_TOKENS", raising=False)
    monkeypatch.delenv("SESSION_MAX_REQUESTS", raising=False)
    class FakeClient:
        def __init__(self, **kwargs): self.responses = self
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def create(self, **kwargs):
            return SimpleNamespace(output_text='{"requested_items":[],"budget_inr":null,"preference":"best_value","clarification_needed":true,"clarification_question":"What product?"}', usage=SimpleNamespace(input_tokens=1000, output_tokens=20, total_tokens=1020))
    monkeypatch.setattr("backend.main.AsyncOpenAI", FakeClient)
    client = TestClient(app)
    for _ in range(4):
        assert client.post("/api/agent/intent", json={"message": "hello"}).status_code == 200


VOICE_HEADERS = {"X-Accenova-Demo": "1"}


def voice_client(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.main.CHECKOUT_DB", tmp_path / "voice.sqlite3")
    client = TestClient(app, base_url="http://localhost")
    assert client.post("/api/demo/sign-in", headers=VOICE_HEADERS, json={
        "username": "voice_tester", "password": "synthetic-pass", "create_account": True}).status_code == 200
    return client


def test_voice_needs_sign_in(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.main.CHECKOUT_DB", tmp_path / "voice.sqlite3")
    stranger = TestClient(app, base_url="http://localhost")
    assert stranger.post("/api/voice/session", headers=VOICE_HEADERS, json={"sdp": "demo"}).status_code == 401
    assert stranger.post("/api/voice/session", json={"sdp": "demo"}).status_code == 403


def test_voice_missing_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = voice_client(tmp_path, monkeypatch).post("/api/voice/session", headers=VOICE_HEADERS, json={"sdp": "demo"})
    assert result.status_code == 503
    assert "credentials" in result.json()["detail"]


def test_voice_session_uses_server_key_and_is_bounded(tmp_path, monkeypatch):
    sessions.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder")
    monkeypatch.setattr("backend.main.VOICE_SESSIONS_PER_BROWSER", 6)
    class FakeHTTP:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def post(self, url, **kwargs):
            assert url == "https://api.openai.com/v1/realtime/calls"
            assert kwargs["headers"]["Authorization"] == "Bearer test-only-placeholder"
            assert "gpt-live-transcribe" in kwargs["files"]["session"][1]
            return SimpleNamespace(status_code=200, text="answer")
    monkeypatch.setattr("backend.main.httpx.AsyncClient", FakeHTTP)
    client = voice_client(tmp_path, monkeypatch)
    for _ in range(6):
        result = client.post("/api/voice/session", headers=VOICE_HEADERS, json={"sdp": "offer"})
        assert result.json() == {"sdp": "answer"}
        assert "test-only-placeholder" not in result.text
    assert client.post("/api/voice/session", headers=VOICE_HEADERS, json={"sdp": "offer"}).status_code == 429
    events = client.get("/api/ops/events", headers=VOICE_HEADERS).json()
    assert any(e["reason_code"] == "VOICE_TRANSCRIPTION_STARTED" for e in events.get("events", events))
