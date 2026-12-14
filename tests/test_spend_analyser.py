"""Orders page spend analyser: the script is served, loaded by the Orders page, and every order reaches it."""
from fastapi.testclient import TestClient

import backend.main as main


def test_orders_page_loads_the_spend_analyser():
    client = TestClient(main.app, base_url='http://localhost')
    page = client.get('/orders').text
    assert '/frontend/js/spend.js' in page and page.index('spend.js') < page.index('pages.js')
    script = client.get('/frontend/js/spend.js')
    assert script.status_code == 200 and 'window.SpendAnalyser' in script.text


def test_orders_list_is_not_cut_at_fifty(tmp_path, monkeypatch):
    """The analyser charts every settled order, so the list must hold more than the old 50."""
    import inspect
    from backend.security import checkout_security
    assert inspect.signature(checkout_security.recent_orders).parameters['limit'].default >= 500
