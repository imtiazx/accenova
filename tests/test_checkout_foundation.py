"""Isolated tests for the local simulated cart and wallet foundation."""
import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import checkout_foundation as store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr('backend.main.CHECKOUT_DB', tmp_path / 'isolated.sqlite3')
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/demo/sign-in', headers={'x-accenova-demo': '1'}, json={
        'username': 'reviewer_one', 'password': 'synthetic-test-password', 'create_account': True}).status_code == 200
    return client


def test_new_browser_session_requires_sign_in_and_isolates_customer(client):
    headers = {'x-accenova-demo': '1'}
    first = client.post('/api/demo/session', headers=headers).json()
    assert first['balance_paise'] == 50_000_000
    assert client.post('/api/demo/session', headers=headers).json() == first
    other = TestClient(app, base_url='http://localhost')
    assert other.post('/api/demo/session', headers=headers).status_code == 401
    assert other.post('/api/demo/sign-in', headers=headers, json={'username': 'reviewer_two',
        'password': 'another-test-password', 'create_account': True}).status_code == 200
    assert client.put('/api/demo/budget', headers=headers, json={'budget_paise': 200_000}).status_code == 200
    assert other.post('/api/demo/session', headers=headers).json()['budget_paise'] == store.DEFAULT_BUDGET


def test_wrong_password_and_expired_session_are_rejected(client):
    headers = {'x-accenova-demo': '1'}
    other = TestClient(app, base_url='http://localhost')
    assert other.post('/api/demo/sign-in', headers=headers, json={'username': 'reviewer_one',
        'password': 'incorrect-test-password'}).status_code == 401
    with closing(store.connect(__import__('backend.main', fromlist=['CHECKOUT_DB']).CHECKOUT_DB)) as db:
        with db:
            db.execute('UPDATE reviewer_sessions SET expires_at = 0')
    assert client.post('/api/demo/session', headers=headers).status_code == 401


def test_signin_attempt_limit_is_shared_and_expires(tmp_path):
    with closing(store.connect(tmp_path / 'isolated.sqlite3')) as db:
        assert all(store.reserve_reviewer_attempt(db, now=1000) for _ in range(10))
    with closing(store.connect(tmp_path / 'isolated.sqlite3')) as db:
        assert not store.reserve_reviewer_attempt(db, now=1001)
        assert store.reserve_reviewer_attempt(db, now=1060)


def test_signout_revokes_session(client):
    headers = {'x-accenova-demo': '1'}
    token = client.cookies.get('accenova_demo')
    assert client.post('/api/demo/sign-out', headers=headers).status_code == 200
    client.cookies.set('accenova_demo', token)
    assert client.post('/api/demo/session', headers=headers).status_code == 401


def test_sign_in_restores_existing_spend_and_cart(client, monkeypatch):
    headers = {'x-accenova-demo': '1'}
    client.post('/api/demo/session', headers=headers)
    assert client.put('/api/demo/cart', headers=headers, json={'version': 0, 'items': [
        {'product_id': 'GHI-01-001', 'quantity': 1}]}).status_code == 200
    with closing(store.connect(__import__('backend.main', fromlist=['CHECKOUT_DB']).CHECKOUT_DB)) as db:
        with db:
            db.execute('UPDATE customers SET spent_paise = 123')
    client.cookies.clear()
    assert client.post('/api/demo/session', headers=headers).status_code == 401
    assert client.post('/api/demo/sign-in', headers=headers, json={'username': 'reviewer_one',
        'password': 'synthetic-test-password'}).status_code == 200
    result = client.post('/api/demo/session', headers=headers).json()
    assert result['spent_paise'] == 123
    assert result['cart']['items'][0]['product_id'] == 'GHI-01-001'


def test_cart_prices_budget_and_stale_update(client):
    headers = {'x-accenova-demo': '1'}
    client.post('/api/demo/session', headers=headers)
    body = {'version': 0, 'items': [{'product_id': 'GHI-01-001', 'quantity': 2}]}
    result = client.put('/api/demo/cart', headers=headers, json=body)
    assert result.status_code == 200
    assert result.json()['subtotal_paise'] == 200
    assert result.json()['discount_paise'] == 20
    assert result.json()['total_paise'] == 180
    assert client.put('/api/demo/cart', headers=headers, json=body).status_code == 409
    body['version'] = 1
    body['items'][0]['unit_paise'] = 1
    assert client.put('/api/demo/cart', headers=headers, json=body).status_code == 422
    assert client.put('/api/demo/budget', headers=headers, json={'budget_paise': 100}).status_code == 409


def test_request_protection_and_invalid_products(client):
    assert client.post('/api/demo/session').status_code == 403
    headers = {'x-accenova-demo': '1', 'origin': 'https://untrusted.example'}
    assert client.post('/api/demo/session', headers=headers).status_code == 403
    headers.pop('origin')
    client.post('/api/demo/session', headers=headers)
    for lines in [[{'product_id': 'invalid', 'quantity': 1}],
                  [{'product_id': 'GHI-01-001', 'quantity': 0}],
                  [{'product_id': 'GHI-01-001', 'quantity': 10000}]]:
        assert client.put('/api/demo/cart', headers=headers, json={'version': 0, 'items': lines}).status_code in (409, 422)


def test_concurrent_browser_cart_edits_reject_stale_version(client):
    headers = {'x-accenova-demo': '1'}
    first = client.post('/api/demo/session', headers=headers).json()
    second_client = TestClient(app, base_url='http://localhost')
    assert second_client.post('/api/demo/sign-in', headers=headers, json={'username': 'reviewer_one',
        'password': 'synthetic-test-password'}).status_code == 200
    second = second_client.post('/api/demo/session', headers=headers).json()
    assert first['cart_version'] == second['cart_version']
    first_cart = {'version': first['cart_version'], 'items': [{'product_id': 'GHI-01-001', 'quantity': 1}]}
    assert client.put('/api/demo/cart', headers=headers, json=first_cart).status_code == 200
    second_cart = {'version': second['cart_version'], 'items': [{'product_id': 'GHI-01-001', 'quantity': 2}]}
    assert second_client.put('/api/demo/cart', headers=headers, json=second_cart).status_code == 409
    saved = second_client.post('/api/demo/session', headers=headers).json()
    assert saved['cart']['items'][0]['quantity'] == 1


def test_per_order_budget_and_prices_use_integer_paise(tmp_path):
    catalog = tmp_path / 'catalog.json'
    catalog.write_text(json.dumps({'currency': 'INR', 'products': [
        {'product_id': 'TEST', 'stock_quantity': 2, 'sale_price_inr': 1.25}]}), encoding='utf-8')
    # Earlier spending (the third argument) no longer reduces what one order may cost.
    result = store.validate_cart([{'product_id': 'TEST', 'quantity': 1}], 112, 10_000, catalog)
    assert result['total_paise'] == 112
    with pytest.raises(store.CartError, match='EXCEEDS_BUDGET'):
        store.validate_cart([{'product_id': 'TEST', 'quantity': 1}], 111, 0, catalog)


def test_database_reopens_without_resetting_balance_or_cart(tmp_path):
    path = tmp_path / 'isolated.sqlite3'
    with closing(store.connect(path)) as db:
        token = store.reviewer_login(db, 'reviewer_one', 'synthetic-test-password', register=True)
        store.replace_cart(db, token, [{'product_id': 'GHI-01-001', 'quantity': 1}], 0)
    with closing(store.connect(path)) as db:
        row = store.customer(db, token)
        assert row['balance_paise'] == store.INITIAL_BALANCE
        assert row['cart_version'] == 1
        assert json.loads(row['cart_json'])[0]['product_id'] == 'GHI-01-001'


def test_password_needs_five_characters(tmp_path, monkeypatch):
    """Demo accounts accept a password of 5 or more characters and refuse anything shorter."""
    import backend.main as main
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'password.sqlite3')
    client = TestClient(main.app, base_url='http://localhost')
    headers = {'X-Accenova-Demo': '1'}
    short = client.post('/api/demo/sign-in', headers=headers,
                        json={'username': 'short_pw', 'password': 'abcd', 'create_account': True})
    assert short.status_code == 422
    ok = client.post('/api/demo/sign-in', headers=headers,
                     json={'username': 'five_pw', 'password': 'abcde', 'create_account': True})
    assert ok.status_code == 200
