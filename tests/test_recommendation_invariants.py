"""Invariants for every recommendation path on the real V3 catalog (no model calls).

Whatever the model extracts, the deterministic layer must never: invent a product or price,
exceed stock or budget, offer an excluded brand, repeat a product, or carry constraints from
an unrelated earlier request. These scenarios include the failures seen in live testing.
"""
import pytest

from backend.catalog.repository import load_catalog
from backend.catalog.search import query_tokens, search_products, tokens
from backend.services.recommendation_service import recommend, recommend_bundle, split_compound_items
from backend.services.shopping_session import item_family, recommend_session, update_session

CATALOG = {p["product_id"]: p for p in load_catalog()}
BUDGET = 16_633


def item(query, brand=None, hint=None, quantity=1):
    return {"query": query, "quantity": quantity, "brand_preference": brand, "category_hint": hint}


def intent(items, attributes=(), budget=None, excluded=()):
    return {"requested_items": items, "budget_inr": budget, "preference": "best_value",
            "clarification_needed": False, "clarification_question": None,
            "update": {"hard_attributes": list(attributes), "excluded_brands": list(excluded), "brand_is_hard": False,
                       "price_kind": "maximum" if budget else "unspecified", "price_inr": budget, "cart_reference": "none"}}


def run_turn(previous, message, request, configured=BUDGET):
    """Mirror the route in backend/main.py: update state, then pick the same path."""
    request = split_compound_items(request)
    state = update_session(previous, request, message, [])
    if len(request["requested_items"]) > 1:
        result = recommend_bundle(request, state, configured, "best_value", [])
    elif state.get("family"):
        result = recommend_session(state, configured, "best_value", [])
    else:
        result = recommend(request, configured, "best_value", [], _allow_alternative=False,
                           excluded_brands=state.get("excluded_brands", []))
    return state, result


def assert_invariants(result, limit, excluded=()):
    lines = result.get("items", [])
    offered = lines + result.get("alternatives", [])
    ids = [line["product_id"] for line in offered]
    assert len(ids) == len(set(ids)), "a product is offered twice"
    for line in offered:
        product = CATALOG[line["product_id"]]                       # exists in the trusted catalog
        assert line["unit_price_inr"] == product["sale_price_inr"]  # price comes from the catalog
        assert product["stock_quantity"] >= line["quantity"] >= 1  # stock respected
        assert product["brand"].casefold() not in {b.casefold() for b in excluded}
        assert product["sale_price_inr"] * line["quantity"] <= limit
    if result.get("is_bundle"):
        assert sum(l["unit_price_inr"] * l["quantity"] for l in lines) <= limit


SCENARIOS = [
    # message, items, attributes, budget, excluded, words one returned product must contain
    ("Find a keyboard and mouse under 10,000", [item("keyboard"), item("mouse")], [], 10000, [], [{"keyboard"}, {"mouse"}]),
    ("Find a keyboard and mouse under 10,000", [item("keyboard"), item("mouse")], ["keyboard", "mouse"], 10000, [], [{"keyboard"}, {"mouse"}]),
    ("Find Christmas gifts under 10,000", [item("Christmas gifts")], [], 10000, [], [{"christmas"}]),
    ("Christmas gift and decorations", [item("Christmas gift"), item("Christmas decorations")], [], 10000, [], [{"christmas"}, {"christmas"}]),
    ("Wireless earbuds under 3000", [item("wireless earbuds")], ["wireless"], 3000, [], [{"earbuds"}]),
    ("Earbuds and a smartwatch under 5000", [item("earbuds"), item("smartwatch")], [], 5000, [], [{"earbuds"}, {"smartwatch"}]),
    ("Phone case and screen protector", [item("phone case"), item("screen protector")], [], None, [], [{"case"}, {"protector"}]),
    ("Earbuds but not boAt", [item("earbuds")], [], None, ["boAt"], [{"earbuds"}]),
    ("Power bank and USB-C charger", [item("power bank"), item("USB-C charger")], [], None, [], [{"power"}, {"charger"}]),
    ("Keyboard and mouse combo under 10,000", [item("keyboard and mouse combo")], [], 10000, [], [{"keyboard"}, {"mouse"}]),
    ("Phone and a smartwatch under 30000", [item("phone"), item("smartwatch")], [], 30000, [], [{"smartphone"}, {"smartwatch"}]),
    ("Running shoes", [item("running shoes")], [], None, [], [{"shoe"}]),
    ("Yoga mat and resistance bands", [item("yoga mat"), item("resistance bands")], [], None, [], [{"yoga"}, {"resistance"}]),
]


@pytest.mark.parametrize("message,items,attributes,budget,excluded,expect", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_scenarios_return_relevant_catalog_products_within_limits(message, items, attributes, budget, excluded, expect):
    request = intent(items, attributes, budget, excluded)
    _, result = run_turn(None, message, request)
    assert result["status"] == "ready", result.get("message")
    limit = min(BUDGET, budget or BUDGET)
    assert_invariants(result, limit, excluded)
    products = [CATALOG[l["product_id"]] for l in result["items"]]
    text = [tokens(" ".join(str(p.get(k, "")) for k in ("title", "description", "features", "keywords", "category"))) for p in products]
    for words in expect:                                   # each requested thing is actually represented
        assert any(tokens(" ".join(words)) <= t for t in text), f"nothing matching {words}"


def test_earlier_request_does_not_leak_into_unrelated_requests():
    state, _ = run_turn(None, "Wireless earbuds under 3000", intent([item("wireless earbuds")], ["wireless"], 3000))
    for message, request in [
        ("Find a keyboard under 5000", intent([item("keyboard")], budget=5000)),
        ("Find Christmas gifts under 10,000", intent([item("Christmas gifts")], budget=10000)),
    ]:
        new_state, result = run_turn(state, message, request)
        assert new_state.get("family") != "earbuds"
        assert "wireless" not in new_state.get("hard_attributes", [])
        titles = " ".join(CATALOG[l["product_id"]]["title"] for l in result["items"] + result.get("alternatives", []))
        assert "Buds" not in titles and "Airdopes" not in titles


def test_refinement_keeps_context_for_the_same_product():
    state, _ = run_turn(None, "earbuds but not boAt", intent([item("earbuds")], excluded=["boAt"]))
    state, result = run_turn(state, "cheaper ones under 1500", intent([item("earbuds")], budget=1500))
    assert "boat" in state["excluded_brands"]
    assert_invariants(result, 1500, ["boAt"])


def test_bundle_reports_missing_items_instead_of_failing():
    _, result = run_turn(None, "spaceship and earbuds", intent([item("spaceship"), item("earbuds")]))
    assert result["status"] == "ready"
    assert result["missing_items"] == ["spaceship"]
    assert len(result["items"]) == 1
    _, nothing = run_turn(None, "spaceship and time machine", intent([item("spaceship"), item("time machine")]))
    assert nothing["status"] == "clarification" and nothing["items"] == []


def test_two_requests_never_collapse_into_one_product():
    _, result = run_turn(None, "two christmas things", intent([item("Christmas gift"), item("Christmas decorations")]))
    assert len({l["product_id"] for l in result["items"]}) == 2


def test_items_above_the_limit_are_reported_as_over_limit_not_missing():
    _, result = run_turn(None, "laptop and phone under 500", intent([item("laptop"), item("phone")], budget=500))
    assert result["status"] == "clarification" and result["items"] == []
    assert result["over_limit_items"] == ["laptop", "phone"]
    assert "price limit" in result["message"]


def test_accessories_never_stand_in_for_the_product_itself():
    _, result = run_turn(None, "phone under 30000", intent([item("phone")], budget=30000))
    titles = [CATALOG[l["product_id"]]["keywords"] for l in result["items"]]
    assert titles and all("smartphone" in t for t in titles)   # no cables, chargers or holders


def test_compound_items_split_only_when_needed():
    combo = split_compound_items(intent([item("keyboard and mouse combo")]))
    assert [i["query"] for i in combo["requested_items"]] == ["keyboard", "mouse combo"]
    kept = split_compound_items(intent([item("black and white tv")]))
    assert [i["query"] for i in kept["requested_items"]] == ["black and white tv"]


def test_search_normalises_words():
    products = load_catalog()
    assert search_products(products, "christmas gifts")      # plural and filler word
    assert search_products(products, "mice")                 # irregular plural
    assert search_products(products, "earphones")            # synonym
    assert query_tokens("gift ideas for my mom") == set()      # nothing product-specific to match on


def test_head_noun_decides_product_family():
    assert item_family("laptop backpack") is None
    assert item_family("phone case") is None
    assert item_family("wireless earbuds") == "earbuds"
    assert item_family("noise cancelling headphones") == "headphones"
