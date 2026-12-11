"""Offline tests for recommendation and spending decisions."""
from backend.services.recommendation_service import recommend, cart_total


def intent(query="power bank", budget=None, quantity=1):
    return {"requested_items": [{"query": query, "quantity": quantity, "brand_preference": None, "category_hint": None}], "budget_inr": budget, "preference": "best_value", "clarification_needed": False, "clarification_question": None}


def test_ready_products_have_trusted_prices_and_budget():
    from backend.catalog.repository import load_catalog
    products = {p["product_id"]: p for p in load_catalog()}
    result = recommend(intent(), 10000)
    assert result["status"] == "ready"
    for line in result["items"]:
        product = products[line["product_id"]]
        assert line["unit_price_inr"] == product["sale_price_inr"]
        assert product["stock_quantity"] >= line["quantity"]
    assert result["total_inr"] <= 10000
    assert result["total_inr"] == cart_total(result["items"])


def test_budget_and_missing_product_paths():
    assert recommend(intent(budget=15000), 10000)["status"] == "increase_budget"
    assert recommend(intent(budget=200001), 10000)["status"] == "over_maximum"
    assert recommend(intent(query="unobtainium spacecraft"), 10000)["status"] == "clarification"
    assert recommend(intent(budget=1), 10000)["status"] in {"alternative", "alternative_needs_budget", "insufficient_budget"}


def test_quantities_change_total():
    one = recommend(intent(quantity=1), 25000)
    two = recommend(intent(quantity=2), 25000)
    assert one["status"] == two["status"] == "ready"
    assert two["total_inr"] > one["total_inr"]


def test_earbuds_and_power_bank_fit_explicit_budget():
    request = intent(query="wireless earbuds", budget=5000)
    request["requested_items"].append({"query": "power bank", "quantity": 1, "brand_preference": None, "category_hint": None})
    result = recommend(request, 25000)
    assert result["status"] == "ready"
    assert len(result["items"]) == 2
    assert result["total_inr"] <= 5000


def test_budget_search_falls_back_to_lower_ranked_options(monkeypatch):
    products = [
        {"product_id": "expensive", "title": "earbuds", "stock_quantity": 1, "sale_price_inr": 9000, "value_score": 100},
        {"product_id": "affordable", "title": "earbuds", "stock_quantity": 1, "sale_price_inr": 1000, "value_score": 10},
    ]
    monkeypatch.setattr('backend.services.recommendation_service.load_catalog', lambda: products)
    result = recommend(intent(query="earbuds", budget=2000), 10000)
    assert result["status"] == "ready"
    assert result["items"][0]["product_id"] == "affordable"


def test_over_budget_alternatives_are_not_silent(monkeypatch):
    products = [{"product_id": "a", "title": "earbuds", "stock_quantity": 1, "sale_price_inr": 3000, "value_score": 10}]
    monkeypatch.setattr('backend.services.recommendation_service.load_catalog', lambda: products)
    result = recommend(intent(query="earbuds", budget=1000), 5000)
    assert result["status"] == "alternative"
    assert result["total_inr"] == 2700
    assert result["requested_budget_inr"] == 1000
    result = recommend(intent(query="earbuds", budget=1000), 2000)
    assert result["status"] == "alternative_needs_budget"
    assert result["required_budget"] == 2700


def signed_in_client(monkeypatch, tmp_path):
    """The agent route now requires a signed-in local reviewer."""
    from fastapi.testclient import TestClient
    from backend.main import app
    monkeypatch.setattr("backend.main.CHECKOUT_DB", tmp_path / "agent.sqlite3")
    client = TestClient(app, base_url="http://localhost")
    assert client.post("/api/demo/sign-in", headers={"x-accenove-demo": "1"}, json={
        "username": "agent_tester", "password": "synthetic-test-password", "create_account": True}).status_code == 200
    client.headers["x-accenove-demo"] = "1"
    return client


def test_recommendation_route_uses_extracted_intent(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import app
    async def fake_model(*args, **kwargs):
        return {"intent": intent(), "usage": {"total_tokens": 1}}
    monkeypatch.setattr("backend.main.call_model", fake_model)
    response = signed_in_client(monkeypatch, tmp_path).post('/api/agent/recommend', json={"message": "power bank", "budget_inr": 10000, "preference": "best_value"})
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["total_inr"] <= 10000


def test_activity_log_accepts_only_predefined_codes(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import app
    monkeypatch.setattr("backend.main.ROOT", tmp_path)
    client = TestClient(app)
    assert client.post('/api/activity', json={"event": "request_submitted"}).status_code == 200
    assert client.post('/api/activity', json={"event": "private text"}).status_code == 422
    text = (tmp_path / 'activity.log').read_text(encoding='utf-8')
    assert 'request_submitted' in text
    assert 'private text' not in text


def test_bundle_is_complete_catalog_priced_and_review_only():
    from backend.catalog.repository import load_catalog
    from backend.services.recommendation_service import recommend_bundle
    request = intent("earbuds")
    request["requested_items"].append({"query": "smartwatch", "quantity": 1, "brand_preference": None, "category_hint": None})
    result = recommend_bundle(request, {}, 5000, "best_value", [])
    catalog = {p["product_id"]: p for p in load_catalog()}
    assert result["status"] == "ready" and result["is_bundle"] and result["confirmation_required"]
    assert len(result["items"]) == 2
    assert result["total_inr"] <= 5000
    for line in result["items"]:
        p = catalog[line["product_id"]]
        assert line["unit_price_inr"] == p["sale_price_inr"]
        assert line["quantity"] <= p["stock_quantity"]


def test_bundle_never_exceeds_hard_budget_or_combined_stock(monkeypatch):
    from backend.services.recommendation_service import recommend_bundle
    import backend.services.shopping_session as shopping
    import backend.services.recommendation_service as service
    products = [{"product_id": "x", "title": "wireless earbuds", "keywords": "earbuds", "brand": "Test", "stock_quantity": 1, "sale_price_inr": 1000, "value_score": 10}]
    monkeypatch.setattr(shopping, "load_catalog", lambda: products)
    monkeypatch.setattr(service, "load_catalog", lambda: products)
    products_by_id = {p["product_id"]: p for p in products}
    request = intent("earbuds")
    request["requested_items"].append(request["requested_items"][0].copy())
    assert recommend_bundle(request, {}, 5000, "best_value", [])["status"] == "insufficient_budget"
    products[0]["stock_quantity"] = 2
    assert recommend_bundle(request, {"budget_max": 1999}, 5000, "best_value", [])["status"] == "insufficient_budget"
    result = recommend_bundle(request, {"budget_max": 2000}, 5000, "best_value", [])
    assert result["items"][0]["quantity"] == 2 and result["total_inr"] == 2000


def test_bundle_approximate_target_explained():
    from backend.services.recommendation_service import recommend_bundle
    request = intent("earbuds")
    request["requested_items"].append({"query": "smartwatch", "quantity": 1, "brand_preference": None, "category_hint": None})
    result = recommend_bundle(request, {"target_price": 4999}, 5000, "best_value", [])
    assert result["status"] == "ready"
    assert result["confirmation_required"]
    if result["total_inr"] != 4999:
        assert all(any(x["field"] == "target_price" for x in line["relaxed_constraints"]) for line in result["items"])


def test_bundle_route_returns_all_items_for_review(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import app
    request = intent("earbuds")
    request["requested_items"].append({"query": "smartwatch", "quantity": 1, "brand_preference": None, "category_hint": None})
    async def fake_model(*args, **kwargs):
        return {"intent": request, "usage": {"total_tokens": 1}}
    monkeypatch.setattr("backend.main.call_model", fake_model)
    response = signed_in_client(monkeypatch, tmp_path).post('/api/agent/recommend', json={"message": "earbuds and a smartwatch under 5000", "budget_inr": 5000})
    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "ready" and result["is_bundle"] and result["confirmation_required"]
    assert len(result["items"]) == 2


def test_bundle_relaxes_soft_brand_only_if_exact_combination_does_not_fit(monkeypatch):
    from backend.services.recommendation_service import recommend_bundle
    import backend.services.shopping_session as shopping
    import backend.services.recommendation_service as service
    products = [
        {"product_id": "preferred", "title": "earbuds", "brand": "Apple", "stock_quantity": 2, "sale_price_inr": 4500, "value_score": 90},
        {"product_id": "alternative", "title": "earbuds", "brand": "Other", "stock_quantity": 2, "sale_price_inr": 1000, "value_score": 70},
        {"product_id": "watch", "title": "smartwatch", "brand": "Other", "stock_quantity": 2, "sale_price_inr": 2000, "value_score": 70},
    ]
    monkeypatch.setattr(shopping, "load_catalog", lambda: products)
    monkeypatch.setattr(service, "load_catalog", lambda: products)
    products_by_id = {p["product_id"]: p for p in products}
    request = intent("earbuds")
    request["requested_items"][0]["brand_preference"] = "Apple"
    request["requested_items"].append({"query": "smartwatch", "quantity": 1, "brand_preference": None, "category_hint": None})
    exact = recommend_bundle(request, {}, 7000, "best_value", [])
    assert exact["items"][0]["product_id"] == "preferred"
    relaxed = recommend_bundle(request, {}, 5000, "best_value", [])
    assert relaxed["items"][0]["product_id"] == "alternative"
    assert relaxed["items"][0]["match_type"] == "ALTERNATIVE"
    assert relaxed["items"][0]["relaxed_constraints"][0]["field"] == "brand"
    assert relaxed["confirmation_required"] and relaxed["total_inr"] <= 5000
    hard = recommend_bundle(request, {"brand_hard": True}, 5000, "best_value", [])
    assert hard["status"] == "insufficient_budget"
    # An excluded brand is never offered; the item it blocks is reported as missing instead of failing the bundle.
    excluded = recommend_bundle(request, {"excluded_brands": ["other"]}, 5000, "best_value", [])
    assert all(products_by_id[line["product_id"]]["brand"] != "Other" for line in excluded["items"])
    assert excluded["missing_items"] == ["smartwatch"]
