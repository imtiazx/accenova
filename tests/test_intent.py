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
    """Values that would change what the agent may do are refused, never repaired."""
    for change in ({"preference": "execute_payment"}, {"extra": "forbidden"}, {"requested_items": "earbuds"}):
        data = sample()
        data.update(change)
        with pytest.raises((ValidationError, ValueError)):
            validate_intent(json.dumps(data))
    with pytest.raises(ValueError):
        validate_intent("not json")


def test_harmless_out_of_range_values_are_repaired():
    """A budget of 0 ("free"), a silly quantity or a missing question no longer fail the request."""
    data = sample()
    data["budget_inr"] = 0
    data["requested_items"][0]["quantity"] = 1000
    intent = validate_intent(json.dumps(data))
    assert intent.budget_inr is None and intent.requested_items[0].quantity == 20
    data = sample()
    data["budget_inr"] = -1
    data["requested_items"] = [{"query": "  ", "quantity": 0, "brand_preference": None, "category_hint": None}]
    intent = validate_intent(json.dumps(data))
    assert intent.requested_items == [] and intent.clarification_needed and intent.clarification_question


def test_unreadable_model_output_asks_about_the_message(monkeypatch):
    """Garbled model output becomes a question about the customer's own words, not a fixed example."""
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
            return SimpleNamespace(output_text="{broken", usage=SimpleNamespace(input_tokens=5, output_tokens=2, total_tokens=7))
    monkeypatch.setattr("backend.main.AsyncOpenAI", FakeClient)
    result = TestClient(app).post("/api/agent/intent", json={"message": "a nice smartwatch"})
    assert result.status_code == 200
    intent = result.json()["intent"]
    assert intent["clarification_needed"] and "smartwatch" in intent["clarification_question"]
    assert "running shoes" not in result.text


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
