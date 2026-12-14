"""Running on an approved public host (for example Render): host checks, HTTPS-only cookies and usage caps."""
from fastapi.testclient import TestClient

from backend import main

HEADERS = {'x-accenova-demo': '1'}
ACCOUNT = {'username': 'judge_one', 'password': 'synthetic-pass', 'create_account': True}


def client_for(monkeypatch, tmp_path, base_url, public=''):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'public.sqlite3')
    monkeypatch.setenv('ACCENOVA_PUBLIC_HOST', public)
    monkeypatch.delenv('RENDER_EXTERNAL_HOSTNAME', raising=False)
    return TestClient(main.app, base_url=base_url)


def test_approved_public_host_can_sign_in_with_https_only_cookie(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'https://accenova.onrender.com', 'accenova.onrender.com')
    response = client.post('/api/demo/sign-in', headers=HEADERS, json=ACCOUNT)
    assert response.status_code == 200
    cookie = response.headers['set-cookie'].lower()
    assert 'secure' in cookie and 'httponly' in cookie and 'samesite=strict' in cookie


def test_other_host_names_are_refused(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'https://evil.example.com', 'accenova.onrender.com')
    assert client.post('/api/demo/sign-in', headers=HEADERS, json=ACCOUNT).status_code == 403


def test_render_hostname_is_picked_up_automatically(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'https://accenova.onrender.com')
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'accenova.onrender.com')
    assert client.post('/api/demo/sign-in', headers=HEADERS, json=ACCOUNT).status_code == 200


def test_cross_site_origin_is_still_refused_on_the_public_host(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'https://accenova.onrender.com', 'accenova.onrender.com')
    response = client.post('/api/demo/sign-in', headers={**HEADERS, 'origin': 'https://evil.example.com'}, json=ACCOUNT)
    assert response.status_code == 403


def test_local_cookies_stay_usable_over_plain_http(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'http://localhost')
    response = client.post('/api/demo/sign-in', headers=HEADERS, json=ACCOUNT)
    assert response.status_code == 200 and 'secure' not in response.headers['set-cookie'].lower()


def test_agent_requests_are_capped_per_account_per_hour(monkeypatch, tmp_path):
    client = client_for(monkeypatch, tmp_path, 'http://localhost')
    client.post('/api/demo/sign-in', headers=HEADERS, json=ACCOUNT)
    monkeypatch.setenv('AGENT_REQUESTS_PER_HOUR', '2')
    monkeypatch.setattr(main, 'agent_usage', {'day': '', 'today': 0, 'accounts': {}})

    async def fake_model(*args, **kwargs):
        raise AssertionError('not reached for these rule-answered messages')
    monkeypatch.setattr(main, 'call_model', fake_model)
    body = {'message': 'thanks, bye', 'budget_inr': 10000}
    codes = [client.post('/api/agent/recommend', headers=HEADERS, json=body).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
