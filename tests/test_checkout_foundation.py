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
    return TestClient(app, base_url='http://localhost')


def test_new_browser_session_preserves_local_customer_budget(client):
    headers = {'x-accenove-demo': '1'}
    first = client.post('/api/demo/session', headers=headers).json()
    assert first['balance_paise'] == 50_000_000
    assert client.post('/api/demo/session', headers=headers).json() == first
    other = TestClient(app, base_url='http://localhost')
    assert other.post('/api/demo/session', headers=headers).json() == first
    assert client.put('/api/demo/budget', headers=headers, json={'budget_paise': 200_000}).status_code == 200
    assert other.post('/api/demo/session', headers=headers).json()['budget_paise'] == 200_000


def test_missing_cookie_keeps_existing_spend_and_cart(client, monkeypatch):
    headers = {'x-accenove-demo': '1'}
    client.post('/api/demo/session', headers=headers)
    assert client.put('/api/demo/cart', headers=headers, json={'version': 0, 'items': [
        {'product_id': 'GHI-01-001', 'quantity': 1}]}).status_code == 200
    with closing(store.connect(__import__('backend.main', fromlist=['CHECKOUT_DB']).CHECKOUT_DB)) as db:
        with db:
            db.execute('UPDATE customers SET spent_paise = 123')
    client.cookies.clear()
    result = client.post('/api/demo/session', headers=headers).json()
    assert result['spent_paise'] == 123
    assert result['cart']['items'][0]['product_id'] == 'GHI-01-001'


def test_cart_prices_budget_and_stale_update(client):
    headers = {'x-accenove-demo': '1'}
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
    headers = {'x-accenove-demo': '1', 'origin': 'https://untrusted.example'}
    assert client.post('/api/demo/session', headers=headers).status_code == 403
    headers.pop('origin')
    client.post('/api/demo/session', headers=headers)
    for lines in [[{'product_id': 'invalid', 'quantity': 1}],
                  [{'product_id': 'GHI-01-001', 'quantity': 0}],
                  [{'product_id': 'GHI-01-001', 'quantity': 10000}]]:
        assert client.put('/api/demo/cart', headers=headers, json={'version': 0, 'items': lines}).status_code in (409, 422)


def test_cumulative_budget_and_prices_use_integer_paise(tmp_path):
    catalog = tmp_path / 'catalog.json'
    catalog.write_text(json.dumps({'currency': 'INR', 'products': [
        {'product_id': 'TEST', 'stock_quantity': 2, 'sale_price_inr': 1.25}]}), encoding='utf-8')
    result = store.validate_cart([{'product_id': 'TEST', 'quantity': 1}], 200, 87, catalog)
    assert result['total_paise'] == 112
    with pytest.raises(store.CartError, match='EXCEEDS_BUDGET'):
        store.validate_cart([{'product_id': 'TEST', 'quantity': 1}], 200, 89, catalog)


def test_database_reopens_without_resetting_balance_or_cart(tmp_path):
    path = tmp_path / 'isolated.sqlite3'
    with closing(store.connect(path)) as db:
        token = store.create_customer(db)
        store.replace_cart(db, token, [{'product_id': 'GHI-01-001', 'quantity': 1}], 0)
    with closing(store.connect(path)) as db:
        row = store.customer(db, token)
        assert row['balance_paise'] == store.INITIAL_BALANCE
        assert row['cart_version'] == 1
        assert json.loads(row['cart_json'])[0]['product_id'] == 'GHI-01-001'
