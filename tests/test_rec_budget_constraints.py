"""REC-019 to REC-041 (budget and constraints) from the team's test sheet.

Preconditions as in the sheet: fresh session, empty cart, all categories, budget ₹10,000,
Best value. Each case runs through plan_turn, the route's own code, twice: with a plain
model stand-in, and with a "messy" one that copies price words into the query and the
attributes, which is how the live failures (REC-024) happened.
"""
import pytest

from backend.catalog.repository import load_catalog
from backend.services.recommendation_service import plan_turn

CATALOG = {p["product_id"]: p for p in load_catalog()}
CONFIGURED = 10000


def model(query, messy=False, brand=None, clarify=False):
    """Intent as the model might return it; messy=True repeats the price inside query and attributes."""
    items = [] if clarify else [{"query": query, "quantity": 1, "brand_preference": brand, "category_hint": None}]
    update = {"hard_attributes": [], "excluded_brands": [], "brand_is_hard": False,
              "price_kind": "unspecified", "price_inr": None, "cart_reference": "none"}
    return {"requested_items": items, "budget_inr": None, "preference": "best_value",
            "clarification_needed": clarify, "clarification_question": "Which product?" if clarify else None, "update": update}


def turn(message, query, messy=False, brand=None, clarify=False, configured=CONFIGURED, cart=()):
    intent = model(query, messy, brand, clarify)
    if messy and not clarify:
        intent["requested_items"][0]["query"] = message          # the whole message as the query
        intent["update"]["hard_attributes"] = [w for w in message.split() if any(c.isdigit() for c in w)]
    return plan_turn(None, intent, message, list(cart), configured, "best_value", [])[1]


def prices(result):
    return [line["unit_price_inr"] for line in result["items"]]


def kinds(result):
    return [CATALOG[line["product_id"]]["keywords"] for line in result["items"]]


both = pytest.mark.parametrize("messy", [False, True], ids=["plain-model", "messy-model"])


@both
def test_rec019_under_is_strict_and_within_cap(messy):
    result = turn("running shoes under 5000", "running shoes", messy)
    assert result["items"] and all(p < 5000 for p in prices(result))


@both
def test_rec020_up_to_is_inclusive(messy):
    result = turn("phone up to 7999", "phone", messy)
    assert "GHI-01-011" in [line["product_id"] for line in result["items"]]


@both
def test_rec021_below_excludes_the_boundary_and_says_why(messy):
    result = turn("phone below 7999", "phone", messy)
    assert "GHI-01-011" not in [line["product_id"] for line in result["items"]]
    assert result["items"] == [] and result["status"] == "over_limit"
    assert "below ₹7,999" in result["message"] and "Galaxy A06" in result["message"] and "exactly ₹7,999" in result["message"]
    closest = result["over_limit_items"][0]
    assert closest["product_id"] == "GHI-01-011" and "Your limit: below ₹7,999" in closest["calculation"]
    # Suggestions use round amounts (₹8,000), never odd figures like ₹7,999.
    assert any(c.get("send") == "phone up to ₹8000" for c in result["choices"]), result["choices"]


@both
def test_rec022_between_bounds_capped_by_configured_budget(messy):
    result = turn("phone between 8000 and 20000", "phone", messy)
    assert all(8000 <= p <= CONFIGURED for p in prices(result))
    assert "budget setting is ₹10,000" in result["message"]


def test_rec023_around_shows_nearby_prices():
    result = turn("headphones around 3500", "headphones")
    assert result["items"] and all(abs(p - 3500) <= 875 for p in prices(result))
    assert all(p <= CONFIGURED for p in prices(result))


@both
@pytest.mark.parametrize("message", ["phone under 20k", "phone under ₹20,000", "phone below twenty thousand",
                                     "phone under 1 lakh", "phone under 1,00,000"])
def test_rec024_to_028_amount_formats_use_min_of_request_and_configured(message, messy):
    result = turn(message, "phone", messy)
    assert result["status"] == "ready", result["message"]
    assert result["items"] and all(p <= CONFIGURED for p in prices(result))
    assert all("smartphone" in k for k in kinds(result))
    assert "budget setting is ₹10,000" in result["message"]


def test_rec024_bigger_configured_budget_is_used():
    result = turn("phone under 20k", "phone", True, configured=25000)
    assert result["items"] and all(p < 20000 for p in prices(result)) and max(prices(result)) > 10000


@pytest.mark.parametrize("message,words", [
    ("phone for $100", "rupees"), ("phone under -500", "negative"), ("phone under 0", "₹7,999"),
    ("phone under 1e309", "₹7,999 to ₹149,999"), ("phone under 5000 but at least 10000", "Which limit")])
@pytest.mark.parametrize("clarify", [False, True], ids=["model-gives-item", "model-asks"])
def test_rec029_to_033_invalid_amounts_get_a_clear_question(message, words, clarify):
    result = turn(message, "phone", clarify=clarify)
    assert result["status"] == "clarification" and result["items"] == []
    assert words in result["message"]
    assert result["choices"] and "OpenAI" not in result["message"] and "invalid" not in result["message"].casefold()


def test_rec034_brand_wanted_and_refused_asks():
    result = turn("Nike shoes but no Nike", "shoes", brand="Nike")
    assert result["status"] == "clarification" and result["items"] == []
    assert "Nike" in result["message"]


@pytest.mark.parametrize("clarify", [False, True], ids=["model-gives-brand", "model-asks"])
def test_rec035_brand_and_rival_means_phones(clarify):
    result = turn("Samsung only, no Apple", "Samsung", brand="Samsung", clarify=clarify)
    assert result["items"] and {CATALOG[l["product_id"]]["brand"] for l in result["items"]} == {"Samsung"}
    assert all(p <= CONFIGURED for p in prices(result))
    assert all("smartphone" in k for k in kinds(result)) and "phones" in result["message"]
    assert result["choices"] and all(c["send"].startswith("Samsung ") for c in result["choices"])


def test_rec035_brand_alone_shows_range_and_asks_type():
    result = turn("Samsung only", "Samsung", brand="Samsung", clarify=True)
    assert result["items"] and {CATALOG[l["product_id"]]["brand"] for l in result["items"]} == {"Samsung"}
    assert "type of product" in result["message"]


@pytest.mark.parametrize("shape", ["one-item", "model-brand", "two-items"])
def test_rec036_either_brand(shape):
    intent = model("running shoes")
    if shape == "model-brand":
        intent["requested_items"][0]["brand_preference"] = "Adidas"
    if shape == "two-items":
        intent["requested_items"] = [{"query": "Nike running shoes", "quantity": 1, "brand_preference": "Nike", "category_hint": None},
                                     {"query": "Adidas running shoes", "quantity": 1, "brand_preference": "Adidas", "category_hint": None}]
    result = plan_turn(None, intent, "Nike or Adidas running shoes", [], CONFIGURED, "best_value", [])[1]
    assert {CATALOG[l["product_id"]]["brand"] for l in result["items"]} == {"Nike", "Adidas"}
    assert not result.get("is_bundle")


def test_rec037_exclusion():
    result = turn("running shoes except Nike", "running shoes")
    assert result["items"] and "Nike" not in {CATALOG[l["product_id"]]["brand"] for l in result["items"]}


def test_rec038_soft_brand_preference_keeps_price_cap():
    result = turn("prefer Samsung phones", "phone", brand="Samsung")
    assert result["items"] and all(p <= CONFIGURED for p in prices(result))
    assert CATALOG[result["items"][0]["product_id"]]["brand"] == "Samsung"


def test_rec039_macbook_beyond_cap_is_explained_without_substitution():
    result = turn("MacBook under 20000", "MacBook", configured=25000)
    assert "MacBook Air M2" in result["message"] and "₹74,999" in result["message"]
    assert result["items"] == [] and "No other laptop fits" in result["message"]
    assert result["status"] == "over_limit" and result["over_limit_items"]


def test_rec039_other_laptops_offered_when_they_fit():
    result = turn("MacBook under 30000", "MacBook", configured=50000)
    assert result["items"] and all("laptop" in k for k in kinds(result))
    assert all(l["match_type"] == "NEAR_MATCH" for l in result["items"]) and "MacBook" in result["message"]


def test_rec040_premium_laptop_under_1000_explains_and_offers_no_accessories():
    result = turn("premium laptop under 1000", "premium laptop")
    assert result["items"] == [] and "₹1,000 for a premium laptop" in result["message"] and "₹28,999" in result["message"]
    assert result["over_limit_items"][0]["title"] == "Acer Aspire Lite"
    raises = [c["budget"] for c in result["choices"] if c.get("budget")]
    assert raises == [30000, 40000, 50000] and any(c.get("edit_budget") for c in result["choices"])


def test_rec041_remaining_budget_is_respected():
    cart = [{"product_id": next(pid for pid, p in CATALOG.items() if p["sale_price_inr"] == 7999 and p["category"] == "Home appliances"), "quantity": 1}]
    intent = model("headphones")
    intent["update"]["cart_reference"] = "remaining"
    result = plan_turn(None, intent, "Add headphones with my remaining budget, under 3000", cart, CONFIGURED, "best_value", [])[1]
    assert result["items"] and all(p <= 2001 for p in prices(result))


def test_rec034_brand_conflict_offers_both_readings():
    result = turn("Nike shoes but no Nike", "shoes", brand="Nike")
    assert [c["send"] for c in result["choices"]] == ["Nike shoes", "shoes except Nike"]


def test_rec029_dollars_converted_only_as_an_offer():
    from backend.services.recommendation_service import plan_turn as plan
    result = plan(None, model("phone"), "phone for $100", [], CONFIGURED, "best_value", [], fx=lambda c: (90.0, "2026-12-10"))[1]
    assert result["items"] == [] and "₹9,000" in result["message"] and "2026-12-10" in result["message"]
    assert result["choices"][0]["send"] == "phone for ₹9000"
    followup = turn(result["choices"][0]["send"], "phone")
    assert followup["status"] == "ready" and all(p <= 9000 for p in prices(followup))


def test_rec029_other_currencies_are_asked_in_rupees():
    from backend.services.recommendation_service import plan_turn as plan
    result = plan(None, model("phone"), "phone under 80 pounds", [], CONFIGURED, "best_value", [], fx=lambda c: (90.0, "x"))[1]
    assert "rupees" in result["message"] and "₹" not in result["choices"][0]["label"][:2]


def test_over_configured_budget_is_shown_with_the_maths_not_added():
    cart = [{"product_id": "GHI-01-011", "quantity": 1}]
    result = plan_turn(None, model("MacBook", brand="Apple"), "now add apple macbook", cart, 34448, "best_value", [])[1]
    # The MacBook is shown with the maths; other laptops that fit are offered for review, never auto-added.
    assert result["confirmation_required"] and all(p <= 34448 for p in prices(result))
    assert all("laptop" in k for k in kinds(result)) and "Meanwhile" in result["message"]
    steps = result["over_limit_items"][0]["calculation"]
    assert steps == ["Apple MacBook Air M2: ₹74,999", "Already in your cart: ₹7,999", "Together: ₹82,998",
                     "Your per-order budget: ₹34,448", "Over by: ₹48,550"]
    assert next(c for c in result["choices"] if c.get("budget"))["budget"] == 90000


def test_nike_or_adidas_always_shows_both_brands():
    for budget in (10000, 100000):
        result = turn("Nike or Adidas running shoes", "running shoes", brand="Adidas", configured=budget)
        assert {CATALOG[l["product_id"]]["brand"] for l in result["items"]} == {"Nike", "Adidas"}


def test_route_answers_impossible_prices_without_calling_the_model(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import main

    class NoModel:
        def __init__(self, *args, **kwargs):
            raise AssertionError("the model must not be called for a rule-answered request")

    monkeypatch.setattr(main, "CHECKOUT_DB", tmp_path / "route.sqlite3")
    monkeypatch.setattr(main, "AsyncOpenAI", NoModel)
    client = TestClient(main.app, base_url="http://localhost")
    headers = {"x-accenova-demo": "1"}
    assert client.post("/api/demo/sign-in", headers=headers, json={
        "username": "rules_shopper", "password": "synthetic-test-password", "create_account": True}).status_code == 200
    for message in ("phone under -500", "phone under 0", "phone under 1e309", "Nike shoes but no Nike",
                    "phone under 5000 but at least 10000", "phone for $100"):
        response = client.post("/api/agent/recommend", headers=headers, json={
            "message": message, "budget_inr": 10000, "preference": "best_value", "categories": [], "cart": []})
        body = response.json()
        assert response.status_code == 200 and body["source"] == "rules" and body["items"] == [] and body["choices"], message


# The budget is a per-order limit: earlier orders are recorded but never shrink the next order.
def test_earlier_spending_does_not_lower_the_per_order_budget():
    result = plan_turn(None, model("phone"), "phone up to 7999", [], 15000, "best_value", [], spent=10349)[1]
    assert result["items"] and all(p <= 7999 for p in prices(result))
    assert "spent" not in result["message"]


def test_route_enforces_the_per_order_budget(tmp_path, monkeypatch):
    import sqlite3
    from fastapi.testclient import TestClient
    from backend import main

    path = tmp_path / "per_order.sqlite3"
    monkeypatch.setattr(main, "CHECKOUT_DB", path)
    client = TestClient(main.app, base_url="http://localhost")
    headers = {"x-accenova-demo": "1"}
    client.post("/api/demo/sign-in", headers=headers, json={"username": "order_shopper", "password": "synthetic-test-password", "create_account": True})
    session = client.post("/api/demo/session", headers=headers).json()
    assert session["budget_paise"] == 2_500_000 and session["auto_add"] is True   # new accounts: ₹25,000, auto-add on
    with sqlite3.connect(path) as db:
        db.execute("UPDATE customers SET budget_paise = 1500000, spent_paise = 1034820")
    # ₹10,348.20 spent earlier does not matter: a ₹7,999 phone fits the ₹15,000 per-order budget.
    allowed = client.put("/api/demo/cart", headers=headers, json={"version": session["cart_version"], "items": [{"product_id": "GHI-01-011", "quantity": 1}]})
    assert allowed.status_code == 200
    # One order above ₹15,000 is refused by the server, whatever the browser says.
    refused = client.put("/api/demo/cart", headers=headers, json={"version": allowed.json()["version"], "items": [{"product_id": "GHI-01-011", "quantity": 3}]})
    assert refused.status_code == 409 and refused.json()["detail"] == "EXCEEDS_BUDGET"


def test_auto_add_choice_is_remembered_per_account(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import main

    monkeypatch.setattr(main, "CHECKOUT_DB", tmp_path / "prefs.sqlite3")
    headers = {"x-accenova-demo": "1"}
    first = TestClient(main.app, base_url="http://localhost")
    login = {"username": "prefs_shopper", "password": "synthetic-test-password"}
    first.post("/api/demo/sign-in", headers=headers, json={**login, "create_account": True})
    assert first.put("/api/demo/preferences", headers=headers, json={"auto_add": False}).status_code == 200
    first.post("/api/demo/sign-out", headers=headers)
    again = TestClient(main.app, base_url="http://localhost")
    again.post("/api/demo/sign-in", headers=headers, json={**login, "create_account": False})
    assert again.post("/api/demo/session", headers=headers).json()["auto_add"] is False
    other = TestClient(main.app, base_url="http://localhost")
    other.post("/api/demo/sign-in", headers=headers, json={"username": "prefs_other", "password": "synthetic-test-password", "create_account": True})
    assert other.post("/api/demo/session", headers=headers).json()["auto_add"] is True
    assert TestClient(main.app, base_url="http://localhost").put("/api/demo/preferences", headers=headers, json={"auto_add": False}).status_code == 401
