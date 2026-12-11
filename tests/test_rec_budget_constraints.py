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
    assert result["items"] == [] and "₹7,998 or less" in result["message"] and "Galaxy A06" in result["message"]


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
    ("phone for $100", "rupees"), ("phone under -500", "negative"), ("phone under 0", "above ₹0"),
    ("phone under 1e309", "real price"), ("phone under 5000 but at least 10000", "Which limit")])
@pytest.mark.parametrize("clarify", [False, True], ids=["model-gives-item", "model-asks"])
def test_rec029_to_033_invalid_amounts_get_a_clear_question(message, words, clarify):
    result = turn(message, "phone", clarify=clarify)
    assert result["status"] == "clarification" and result["items"] == []
    assert words in result["message"]


def test_rec034_brand_wanted_and_refused_asks():
    result = turn("Nike shoes but no Nike", "shoes", brand="Nike")
    assert result["status"] == "clarification" and result["items"] == []
    assert "Nike" in result["message"]


@pytest.mark.parametrize("clarify", [False, True], ids=["model-gives-brand", "model-asks"])
def test_rec035_brand_only_shows_that_brand_and_asks_type(clarify):
    result = turn("Samsung only, no Apple", "Samsung", brand="Samsung", clarify=clarify)
    assert result["items"] and {CATALOG[l["product_id"]]["brand"] for l in result["items"]} == {"Samsung"}
    assert all(p <= CONFIGURED for p in prices(result))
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


def test_rec039_other_laptops_offered_when_they_fit():
    result = turn("MacBook under 30000", "MacBook", configured=50000)
    assert result["items"] and all("laptop" in k for k in kinds(result))
    assert all(l["match_type"] == "NEAR_MATCH" for l in result["items"]) and "MacBook" in result["message"]


def test_rec040_premium_laptop_under_1000_explains_and_offers_no_accessories():
    result = turn("premium laptop under 1000", "premium laptop")
    assert result["items"] == [] and "₹999" in result["message"] and "₹28,999" in result["message"]


def test_rec041_remaining_budget_is_respected():
    cart = [{"product_id": next(pid for pid, p in CATALOG.items() if p["sale_price_inr"] == 7999 and p["category"] == "Home appliances"), "quantity": 1}]
    intent = model("headphones")
    intent["update"]["cart_reference"] = "remaining"
    result = plan_turn(None, intent, "Add headphones with my remaining budget, under 3000", cart, CONFIGURED, "best_value", [])[1]
    assert result["items"] and all(p <= 2001 for p in prices(result))
