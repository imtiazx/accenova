"""Manual (store cart) and agent checkouts share every security check; only the order label differs."""
import backend.main as main
from tests.test_attacks import HEADERS, approve, pay, put_cart, sign_in


def paid(client, channel=None):
    assert put_cart(client, [{'product_id': 'GHI-01-005', 'quantity': 1}]).status_code == 200
    response = client.post('/api/checkout/request', headers=HEADERS, json={'channel': channel} if channel else None)
    assert response.status_code == 200, response.text
    checkout = response.json()
    grant = approve(client, checkout)
    assert grant.status_code == 200, grant.text
    receipt = pay(client, grant.json())
    assert receipt.status_code == 200, receipt.text
    return checkout, receipt.json()


def test_manual_order_is_labelled_on_orders_and_invoice(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'manual.sqlite3')
    client = sign_in('manual_tester')
    checkout, receipt = paid(client, 'manual')
    assert checkout['channel'] == 'manual'
    assert client.get('/api/demo/orders', headers=HEADERS).json()['orders'][0]['channel'] == 'manual'
    pdf = client.get(f"/api/demo/orders/{receipt['payment_id']}/invoice.pdf")
    assert pdf.status_code == 200 and b'Manual order' in pdf.content


def test_checkout_without_a_label_is_an_agent_order(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'agent.sqlite3')
    client = sign_in('agent_tester')
    checkout, _ = paid(client)
    assert checkout['channel'] == 'agent'
    assert client.get('/api/demo/orders', headers=HEADERS).json()['orders'][0]['channel'] == 'agent'


def test_unknown_label_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'odd.sqlite3')
    client = sign_in('odd_tester')
    response = client.post('/api/checkout/request', headers=HEADERS, json={'channel': 'support_override'})
    assert response.status_code == 422
