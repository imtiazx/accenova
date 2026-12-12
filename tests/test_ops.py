"""Operations view endpoints: KPI counters, latency measurements and the read-only event feed."""
import pytest
from fastapi.testclient import TestClient

import backend.main as main

HEADERS = {'x-accenove-demo': '1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'ops.sqlite3')
    client = TestClient(main.app, base_url='http://localhost')
    assert client.post('/api/demo/sign-in', headers=HEADERS, json={
        'username': 'ops_tester', 'password': 'synthetic-test-password', 'create_account': True}).status_code == 200
    return client


def test_kpis_start_unmeasured_and_count_latency(client):
    kpis = client.get('/api/ops/kpis', headers=HEADERS).json()
    assert kpis['payments_total'] == 0
    assert kpis['latency']['samples'] == 0 and kpis['latency']['p50_ms'] is None
    for ms in (1200, 3400, 61000):
        assert client.post('/api/metrics/agent-latency', headers=HEADERS,
                           json={'elapsed_ms': ms, 'status': 'ready', 'backend_ms': None}).status_code == 200
    latency = client.get('/api/ops/kpis', headers=HEADERS).json()['latency']
    assert latency == {'samples': 3, 'p50_ms': 3400, 'p95_ms': 61000, 'max_ms': 61000, 'under_60s': 2, 'target_ms': 60000}


def test_latency_requires_sign_in_and_valid_values(client):
    stranger = TestClient(main.app, base_url='http://localhost')
    assert stranger.post('/api/metrics/agent-latency', headers=HEADERS, json={'elapsed_ms': 5, 'status': 'ready'}).status_code == 401
    assert client.post('/api/metrics/agent-latency', headers=HEADERS, json={'elapsed_ms': -1, 'status': 'ready'}).status_code == 422


def test_ops_feed_and_page_are_local_and_read_only(client):
    assert client.get('/api/ops/events').status_code == 403          # missing local-demo header
    client.put('/api/demo/cart', headers=HEADERS, json={'version': 0, 'items': [{'product_id': 'GHI-01-005', 'quantity': 1}]})
    client.post('/api/checkout/request', headers=HEADERS)
    events = client.get('/api/ops/events', headers=HEADERS).json()['events']
    assert events[0]['reason_code'] == 'APPROVAL_REQUIRED'
    assert 'customer_id' not in events[0] and len(events[0]['customer']) <= 6
    # The operations page was replaced by the Accenove Lab; the old address forwards there.
    moved = client.get('/ops', follow_redirects=False)
    assert moved.status_code == 307 and moved.headers['location'] == '/lab'
    assert not any(route.path.startswith('/api/ops') and 'POST' in route.methods for route in main.app.routes)


def test_evidence_reads_need_sign_in(client):
    stranger = TestClient(main.app, base_url='http://localhost')
    for path in ('/api/ops/events', '/api/ops/kpis', '/api/ops/attack-suite', '/api/observability/events', '/api/lab/feed'):
        assert stranger.get(path, headers=HEADERS).status_code == 401, path
        assert client.get(path, headers=HEADERS).status_code == 200, path
