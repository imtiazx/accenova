"""Per-account delivery details and the synthetic PDF invoice for a settled order."""
import pytest

import backend.main as main
from tests.test_attacks import HEADERS, approved, pay, put_cart, sign_in


@pytest.fixture
def paid_order(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'invoice.sqlite3')
    client = sign_in('invoice_shopper')
    saved = client.put('/api/demo/delivery', headers=HEADERS,
                       json={'name': 'Invoice Shopper', 'address': '9 Synthetic Road, Kolkata 700001'})
    assert saved.status_code == 200
    put_cart(client, [{'product_id': 'GHI-01-005', 'quantity': 1}, {'product_id': 'GHI-02-004', 'quantity': 2}])
    _, grant = approved(client)
    receipt = pay(client, grant)
    assert receipt.status_code == 200, receipt.text
    return client, receipt.json()['payment_id']


def test_delivery_details_are_saved_per_account_and_cleaned(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'CHECKOUT_DB', tmp_path / 'delivery.sqlite3')
    client = sign_in('delivery_shopper')
    assert client.post('/api/demo/session', headers=HEADERS).json()['delivery'] == {'name': '', 'address': ''}
    saved = client.put('/api/demo/delivery', headers=HEADERS,
                       json={'name': ' Delivery  Shopper ', 'address': '12 Test Lane,\nKolkata 700001'})
    assert saved.json() == {'name': 'Delivery Shopper', 'address': '12 Test Lane, Kolkata 700001'}
    assert client.post('/api/demo/session', headers=HEADERS).json()['delivery']['address'] == '12 Test Lane, Kolkata 700001'
    assert client.put('/api/demo/delivery', headers=HEADERS, json={'name': 'x', 'address': '1'}).status_code == 422
    assert client.put('/api/demo/delivery', json={'name': 'x', 'address': '12345'}).status_code == 403   # header required


def test_invoice_is_a_synthetic_pdf_matching_the_paid_amount(paid_order):
    client, payment_id = paid_order
    response = client.get(f'/api/demo/orders/{payment_id}/invoice.pdf')
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.headers['content-disposition'].startswith('inline;')
    body = response.content
    assert body.startswith(b'%PDF-1.4') and body.rstrip().endswith(b'%%EOF')
    for text in (b'SYNTHETIC DATA. NOT A VALID TAX INVOICE.', b'TAX INVOICE', b'Invoice Shopper',
                 b'9 Synthetic Road, Kolkata 700001', b'Simulated GHI wallet', b'You saved'):
        assert text in body
    order = client.get('/api/demo/orders', headers=HEADERS).json()['orders'][0]
    whole, part = divmod(order['amount_paise'], 100)
    assert f'{part:02d}'.encode() in body and f'{whole % 1000:03d}'.encode()[-3:] in body


def test_invoice_is_only_for_the_owner(paid_order, monkeypatch):
    _, payment_id = paid_order
    stranger = sign_in('invoice_stranger')
    assert stranger.get(f'/api/demo/orders/{payment_id}/invoice.pdf').status_code == 404
    from fastapi.testclient import TestClient
    anonymous = TestClient(main.app, base_url='http://localhost')
    assert anonymous.get(f'/api/demo/orders/{payment_id}/invoice.pdf').status_code == 401
    assert anonymous.get('/api/demo/orders/..%2Fsecret/invoice.pdf').status_code == 404
