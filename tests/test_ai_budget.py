"""OpenAI dollar budget: costs are computed from reported token counts, totals survive in the database,
and once the limit is reached no further AI call is made while the store keeps working."""
import types
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import backend.main as main
from backend.security import checkout_security as security
from backend.services import ai_budget

HEADERS = {'x-accenova-demo': '1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'budget.sqlite3')
    monkeypatch.setattr(main, 'agent_usage', {'day': '', 'today': 0, 'accounts': {}})
    for name in ('OPENAI_BUDGET_USD', 'OPENAI_SPENT_BEFORE_USD', *ai_budget.DEFAULTS):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key-not-real')
    monkeypatch.setenv('OPENAI_MODEL', 'gpt-5.4-mini')
    client = TestClient(main.app, base_url='http://localhost')
    assert client.post('/api/demo/sign-in', headers=HEADERS, json={
        'username': 'budget_tester', 'password': 'synthetic-pass', 'create_account': True}).status_code == 200
    return client


def fake_openai(calls, input_tokens=1_000, output_tokens=200):
    """Stands in for AsyncOpenAI: counts calls and reports fixed usage, as the real API does."""
    class Responses:
        async def create(self, **kwargs):
            calls.append(kwargs['model'])
            text = ('{"requested_items":[{"query":"wireless earbuds","quantity":1,"brand_preference":null,"category_hint":null}],'
                    '"budget_inr":null,"preference":"best_value","clarification_needed":false,"clarification_question":null}')
            usage = types.SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=input_tokens + output_tokens)
            return types.SimpleNamespace(output_text=text, usage=usage)

    class Client:
        def __init__(self, **kwargs): self.responses = Responses()
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
    return Client


def spent(path):
    with closing(security.connect(path)) as db:
        return ai_budget.spent(db)


def test_cost_comes_from_reported_tokens_and_published_prices(client, monkeypatch):
    calls = []
    monkeypatch.setattr(main, 'AsyncOpenAI', fake_openai(calls))
    response = client.post('/api/agent/recommend', headers=HEADERS, json={'message': 'wireless earbuds', 'budget_inr': 10000})
    assert response.status_code == 200, response.text
    assert calls == ['gpt-5.4-mini']
    # 1,000 input tokens at $0.75 per million plus 200 output tokens at $4.50 per million.
    assert spent(main.CHECKOUT_DB) == pytest.approx(0.00075 + 0.0009)


def test_no_openai_call_once_the_limit_is_reached(client, monkeypatch):
    calls = []
    monkeypatch.setattr(main, 'AsyncOpenAI', fake_openai(calls))
    monkeypatch.setenv('OPENAI_BUDGET_USD', '15')
    monkeypatch.setenv('OPENAI_SPENT_BEFORE_USD', '15')
    response = client.post('/api/agent/recommend', headers=HEADERS, json={'message': 'wireless earbuds', 'budget_inr': 10000})
    assert response.status_code == 429 and 'budget' in response.json()['detail']
    assert calls == []
    # The store and secure checkout do not depend on the AI budget.
    assert client.post('/api/demo/session', headers=HEADERS).status_code == 200


def test_photo_search_is_also_stopped_at_the_limit(client, monkeypatch):
    calls = []
    monkeypatch.setattr(main, 'AsyncOpenAI', fake_openai(calls))
    monkeypatch.setenv('OPENAI_BUDGET_USD', '0.5')
    monkeypatch.setenv('OPENAI_SPENT_BEFORE_USD', '0.5')
    photo = 'data:image/png;base64,' + 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    response = client.post('/api/agent/recommend', headers=HEADERS, json={'message': '', 'image': photo, 'budget_inr': 10000})
    assert response.status_code == 429 and calls == []


def test_lab_shows_spend_and_limit(client, monkeypatch):
    monkeypatch.setenv('OPENAI_BUDGET_USD', '15')
    with closing(security.connect(main.CHECKOUT_DB)) as db:
        ai_budget.record(db, 'voice', 'gpt-live-transcribe', voice_seconds=ai_budget.VOICE_CAP_SECONDS)
    budget = client.get('/api/lab/feed', headers=HEADERS).json()['ai_budget']
    assert budget['spent_usd'] == pytest.approx(1.5 * 0.017, abs=1e-4)
    assert budget['limit_usd'] == 15 and not budget['stopped'] and budget['by_kind']['voice']['calls'] == 1


def test_bad_settings_fail_closed(client, monkeypatch):
    monkeypatch.setenv('OPENAI_BUDGET_USD', 'fifteen')
    response = client.post('/api/agent/recommend', headers=HEADERS, json={'message': 'wireless earbuds', 'budget_inr': 10000})
    assert response.status_code == 503
