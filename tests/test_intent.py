"""Validate structured output and API behavior without a paid request."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.agent.shopping_agent import validate_intent
from backend.main import app, sessions


def sample():
    return {"requested_items": [{"query": "earbuds", "quantity": 1, "brand_preference": None, "category_hint": None}],
            "budget_inr": 5000, "preference": "best_value", "clarification_needed": False, "clarification_question": None}


def test_invalid_intent_is_rejected():
    for change in ({"budget_inr": -1}, {"requested_items": []}, {"preference": "execute_payment"}, {"extra": "forbidden"}):
        data = sample()
        data.update(change)
        with pytest.raises(ValidationError):
            validate_intent(json.dumps(data))
    data = sample()
    data["requested_items"][0]["quantity"] = 1000
    with pytest.raises(ValidationError):
        validate_intent(json.dumps(data))


def test_intent_endpoint_validates_and_reports_real_usage(monkeypatch):
    sessions.clear()
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    class FakeClient:
        def __init__(self, **kwargs):
            self.responses = self
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def create(self, **kwargs):
            assert kwargs["text"]["format"]["strict"] is True
            return SimpleNamespace(output_text=json.dumps(sample()), usage=SimpleNamespace(input_tokens=50, output_tokens=20, total_tokens=70))
    monkeypatch.setattr("backend.main.AsyncOpenAI", FakeClient)
    result = TestClient(app).post("/api/agent/intent", json={"message": "earbuds under 5000"})
    assert result.status_code == 200
    assert result.json()["intent"]["budget_inr"] == 5000
    assert result.json()["usage"]["total_tokens"] == 70
    assert "test-placeholder" not in result.text
