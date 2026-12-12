"""Accenove Lab: every live scenario runs through the real API, is blocked (or settles, for V1) as
expected, leaves evidence rows, and never touches the signed-in reviewer's wallet."""
import pytest
from fastapi.testclient import TestClient

import backend.main as main
from backend.services import attack_lab

HEADERS = {'x-accenove-demo': '1'}
LIVE = [s[0] for s in attack_lab.SCENARIOS if s[0] != 'A10']


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'lab.sqlite3')
    attack_lab._accounts.clear()
    return TestClient(main.app, base_url='http://localhost')


@pytest.mark.parametrize('scenario', LIVE)
def test_live_scenario_behaves_as_expected(client, scenario):
    result = client.post(f'/api/lab/run/{scenario}', headers=HEADERS).json()
    assert result['passed'], result
    assert result['actual'] == result['expected']
    assert result['steps'] and result['source'] == 'live API'
    if scenario not in ('V1', 'A3', 'A9', 'A14'):
        assert result['wallet_before_paise'] == result['wallet_after_paise']


def test_feed_reports_lab_runs_gate_counts_and_tagged_events(client):
    for scenario in ('V1', 'A5', 'A13'):
        client.post(f'/api/lab/run/{scenario}', headers=HEADERS)
    feed = client.get('/api/lab/feed', headers=HEADERS).json()
    assert feed['lab']['attack_runs'] == 2 and feed['lab']['attacks_blocked'] == 2 and feed['lab']['valid_runs'] == 1
    assert feed['lab']['money_moved_by_blocked_attacks_paise'] == 0
    assert feed['kpis']['payments_total'] == 1 and feed['kpis']['payments_without_valid_approval'] == 0
    assert {e['source'] for e in feed['events']} == {'lab'}
    assert any(e['reason_code'] == 'INVALID_SIGNATURE' and e['decision'] == 'blocked' for e in feed['events'])
    assert any(g['stage'] == 'settlement' and g['decision'] == 'allowed' for g in feed['gates'])
    newest = feed['events'][-1]['id']
    assert client.get(f'/api/lab/feed?after={newest}', headers=HEADERS).json()['events'] == []
    # Evidence rows carry no secrets: no raw tokens or signatures.
    text = str(feed['events'])
    assert 'ptk_' not in text and "'signature'" not in text


def test_lab_needs_the_local_demo_header_and_known_ids(client):
    assert client.post('/api/lab/run/A1').status_code == 403
    assert client.post('/api/lab/run/A99', headers=HEADERS).status_code == 404


def test_people_cannot_use_lab_account_names(client):
    response = client.post('/api/demo/sign-in', headers=HEADERS,
                           json={'username': 'lab_mine', 'password': 'synthetic-pass', 'create_account': True})
    assert response.status_code == 401


def test_cart_above_budget_leaves_evidence(client):
    client.post('/api/demo/sign-in', headers=HEADERS,
                json={'username': 'budget_shopper', 'password': 'synthetic-pass', 'create_account': True})
    version = client.post('/api/demo/session', headers=HEADERS).json()['cart_version']
    refused = client.put('/api/demo/cart', headers=HEADERS,
                         json={'version': version, 'items': [{'product_id': 'GHI-02-004', 'quantity': 20}]})
    assert refused.status_code == 409
    events = client.get('/api/lab/feed', headers=HEADERS).json()['events']
    assert any(e['stage'] == 'cart_update' and e['reason_code'] == 'EXCEEDS_BUDGET' and e['source'] == 'customer' for e in events)
