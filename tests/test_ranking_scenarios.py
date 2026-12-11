"""Ranking (R01-R20) and multi-item (M01-M10) scenarios from the team's test plan.

Each turn runs the same code as the live route (plan_turn) on the real V3 catalog. The model
is replaced by a deliberately plain intent: the product words only, "best_value", no price.
That is the worst case: ranking words, prices and brands must still be honoured, because
they are read from the customer's own message by deterministic code.
"""
import pytest

from backend.catalog.repository import load_catalog
from backend.services.recommendation_service import plan_turn

CATALOG = {p["product_id"]: p for p in load_catalog()}
RUNNING = {pid for pid, p in CATALOG.items() if "running" in (p["title"] + p["keywords"]).casefold()
           and ("shoe" in p["keywords"] or "footwear" in p["keywords"])}
CONFIGURED = 200000


def plain_intent(*queries, clarify=False):
    return {"requested_items": [{"query": q, "quantity": 1, "brand_preference": None, "category_hint": None} for q in queries],
            "budget_inr": None, "preference": "best_value", "clarification_needed": clarify,
            "clarification_question": "What would you like?" if clarify else None,
            "update": {"hard_attributes": [], "excluded_brands": [], "brand_is_hard": False,
                       "price_kind": "unspecified", "price_inr": None, "cart_reference": "none"}}


class Shopper:
    """A conversation: each say() is one turn with the session state carried forward."""

    def __init__(self, budget=CONFIGURED, preference="best_value"):
        self.state, self.budget, self.preference = None, budget, preference

    def say(self, message, *queries, cart=()):
        intent = plain_intent(*queries) if queries else plain_intent(clarify=True)
        self.state, result = plan_turn(self.state, intent, message, list(cart), self.budget, self.preference, [])
        return result


def products(result):
    return [CATALOG[line["product_id"]] for line in result["items"]]


def prices(result):
    return [p["sale_price_inr"] for p in products(result)]


def first(result):
    return products(result)[0]


def assert_sound(result, limit=CONFIGURED):
    """Catalog price, stock and limit hold for every line of every result."""
    for line in result["items"]:
        product = CATALOG[line["product_id"]]
        assert line["unit_price_inr"] == product["sale_price_inr"]
        assert product["stock_quantity"] >= line["quantity"]
        assert product["sale_price_inr"] * line["quantity"] <= limit


# R01 to R15: one-turn requests about running shoes.

def test_r01_recommend_running_shoes():
    result = Shopper().say("Recommend running shoes", "running shoes")
    assert result["status"] == "ready" and {p["product_id"] for p in products(result)} <= RUNNING
    assert_sound(result)


def test_r02_price_filter_applies_before_ranking():
    result = Shopper().say("running shoes under 5000", "running shoes")
    assert result["items"] and all(price <= 5000 for price in prices(result))
    assert {p["product_id"] for p in products(result)} <= RUNNING


def test_r03_best_is_balanced_value_within_limit():
    result = Shopper().say("best running shoes under 5000", "running shoes")
    eligible = [p for p in CATALOG.values() if p["product_id"] in RUNNING and p["sale_price_inr"] <= 5000]
    assert first(result)["product_id"] == max(eligible, key=lambda p: p["value_score"])["product_id"]


def test_r04_cheap_puts_the_lowest_price_first():
    cheap = Shopper().say("cheap running shoes", "running shoes")
    premium = Shopper().say("premium running shoes", "running shoes")
    assert first(cheap)["sale_price_inr"] == min(CATALOG[pid]["sale_price_inr"] for pid in RUNNING)
    assert first(cheap)["sale_price_inr"] < first(premium)["sale_price_inr"]   # the reported inversion


def test_r05_premium_puts_the_premium_tier_first():
    result = Shopper().say("premium running shoes", "running shoes")
    assert first(result)["product_id"] == max((CATALOG[pid] for pid in RUNNING), key=lambda p: p["premium_score"])["product_id"]
    assert first(result)["quality_tier"] == "premium"


def test_r06_highest_rated():
    result = Shopper().say("highest rated running shoes", "running shoes")
    ratings = [p["adjusted_rating"] for p in products(result)]
    assert ratings == sorted(ratings, reverse=True)
    assert ratings[0] == max(CATALOG[pid]["adjusted_rating"] for pid in RUNNING)


def test_r07_maximum_discount_sorts_by_discount_and_states_savings():
    result = Shopper().say("running shoes with maximum discount", "running shoes")
    discounts = [p["discount_pct"] for p in products(result)]
    assert discounts == sorted(discounts, reverse=True)
    top = first(result)
    assert f"₹{top['savings_inr']:,}" in result["message"] and "off" in result["message"]


def test_r08_brand_filter():
    result = Shopper().say("Nike running shoes", "running shoes")
    assert result["items"] and {p["brand"] for p in products(result)} == {"Nike"}


def test_r09_brand_exclusion():
    result = Shopper().say("running shoes except Nike", "running shoes")
    assert result["items"] and "Nike" not in {p["brand"] for p in products(result)}


def test_r10_either_brand():
    result = Shopper().say("Nike or Adidas running shoes", "running shoes")
    assert {p["brand"] for p in products(result)} == {"Nike", "Adidas"}


def test_r11_around_a_price_stays_near_it():
    result = Shopper().say("running shoes around 3500", "running shoes")
    assert result["items"] and all(abs(price - 3500) <= 875 for price in prices(result))   # ASICS at 13,999 is not offered


def test_r12_below_a_price():
    result = Shopper().say("running shoes below 3500", "running shoes")
    assert result["items"] and all(price <= 3500 for price in prices(result))


def test_r13_price_range():
    result = Shopper().say("running shoes between 2500 and 5000", "running shoes")
    assert result["items"] and all(2500 <= price <= 5000 for price in prices(result))


def test_r14_quantity_counts_against_the_total():
    result = Shopper().say("2 pairs of running shoes under 8000 total", "running shoes")
    line = result["items"][0]
    assert line["quantity"] == 2 and line["unit_price_inr"] * 2 <= 8000
    assert all(l["unit_price_inr"] * l["quantity"] <= 8000 for l in result["items"])


def test_r15_two_different_products():
    result = Shopper().say("two different running shoes under 8000", "running shoes")
    ids = [line["product_id"] for line in result["items"]]
    assert len(ids) == 2 and len(set(ids)) == 2 and set(ids) <= RUNNING
    assert sum(prices(result)) <= 8000 and result["is_bundle"]


# R16 to R20: follow-ups that change the last result. Run with and without the model naming the product.

@pytest.mark.parametrize("named", [True, False], ids=["model-names-product", "model-asks-question"])
def test_r16_alternatives_exclude_what_was_shown(named):
    shopper = Shopper()
    shown = {l["product_id"] for l in shopper.say("running shoes under 5000", "running shoes")["items"]}
    result = shopper.say("show me alternatives", *(["running shoes"] if named else []))
    new = {l["product_id"] for l in result["items"]}
    assert not new & shown
    assert result["status"] in {"ready", "clarification"}


@pytest.mark.parametrize("named", [True, False], ids=["model-names-product", "model-asks-question"])
def test_r17_something_cheaper(named):
    shopper = Shopper()
    before = first(shopper.say("premium running shoes", "running shoes"))
    result = shopper.say("something cheaper", *(["running shoes"] if named else []))
    assert result["items"] and all(price < before["sale_price_inr"] for price in prices(result))
    assert {p["product_id"] for p in products(result)} <= RUNNING


@pytest.mark.parametrize("named", [True, False], ids=["model-names-product", "model-asks-question"])
def test_r18_something_better_rated(named):
    shopper = Shopper()
    before = first(shopper.say("cheap running shoes", "running shoes"))
    result = shopper.say("something better rated", *(["running shoes"] if named else []))
    assert result["items"] and all(p["adjusted_rating"] > before["adjusted_rating"] for p in products(result))


@pytest.mark.parametrize("named", [True, False], ids=["model-names-product", "model-asks-question"])
def test_r19_something_more_premium(named):
    shopper = Shopper()
    before = first(shopper.say("cheap running shoes", "running shoes"))
    result = shopper.say("something more premium", *(["running shoes"] if named else []))
    assert result["items"] and all(p["premium_score"] > before["premium_score"] for p in products(result))


def test_r20_same_but_another_brand_keeps_other_constraints():
    shopper = Shopper()
    shopper.say("Nike running shoes under 5000", "running shoes")
    result = shopper.say("same but Adidas", "running shoes")
    assert result["items"] and {p["brand"] for p in products(result)} == {"Adidas"}
    assert all(price <= 5000 for price in prices(result))


def test_a_new_request_for_the_same_product_drops_old_filters():
    shopper = Shopper()
    shopper.say("Nike running shoes under 5000", "running shoes")
    result = shopper.say("running shoes around 3500", "running shoes")
    assert all(not line["relaxed_constraints"] or line["relaxed_constraints"][0]["field"] == "target_price" for line in result["items"])
    assert {p["brand"] for p in products(result)} > {"Nike"} or len(result["items"]) > 1


def test_ranking_explanation_lists_rule_and_top_three():
    result = Shopper().say("running shoes with maximum discount", "running shoes")
    ranking = result["ranking"]
    assert ranking["preference"] == "maximum_savings" and "discount" in ranking["rule"].casefold()
    assert [row["product_id"] for row in ranking["top"]] == [l["product_id"] for l in result["items"][:3]]


# M01 to M10: requests that prepare a cart of several products.

def bundle_ok(result, limit=CONFIGURED):
    assert result["status"] == "ready", result["message"]
    ids = [line["product_id"] for line in result["items"]]
    assert len(ids) == len(set(ids))
    assert sum(l["unit_price_inr"] * l["quantity"] for l in result["items"]) <= limit
    assert_sound(result, limit)
    return [CATALOG[i] for i in ids]


def types(chosen):
    return " | ".join(p["keywords"].casefold() for p in chosen)


def test_m01_one_product_per_requested_type():
    chosen = bundle_ok(Shopper().say("I need a laptop, mouse and headphones", "laptop, mouse and headphones"))
    assert len(chosen) == 3
    assert "laptop" in types(chosen) and "mouse" in types(chosen) and "headphones" in types(chosen)


def test_m02_combined_total_within_limit():
    chosen = bundle_ok(Shopper().say("Laptop and wireless mouse under 40000 total", "laptop", "wireless mouse"), 40000)
    assert len(chosen) == 2


def test_m03_work_from_home_desk():
    chosen = bundle_ok(Shopper().say("Set up a work from home desk under 50000", "work from home desk"), 50000)
    assert len(chosen) >= 3 and "laptop" in types(chosen)


def test_m04_gaming_setup():
    chosen = bundle_ok(Shopper().say("Gaming setup under 100000", "gaming setup"), 100000)
    assert len(chosen) >= 2 and "gaming" in types(chosen)


def test_m05_home_gym():
    chosen = bundle_ok(Shopper().say("Home gym under 10000", "home gym"), 10000)
    assert len(chosen) >= 3 and {p["category"] for p in chosen} == {"Sports & fitness"}


def test_m06_skincare_routine():
    chosen = bundle_ok(Shopper().say("Skincare routine under 2000", "skincare routine"), 2000)
    assert len(chosen) >= 3 and {p["category"] for p in chosen} == {"Beauty & personal care"}


def test_m07_kitchen_starter_kit():
    chosen = bundle_ok(Shopper().say("Kitchen starter kit under 5000", "kitchen starter kit"), 5000)
    assert len(chosen) >= 3 and {p["category"] for p in chosen} <= {"Home & kitchen", "Home appliances"}


def test_m08_badminton_setup_says_what_the_catalog_lacks():
    result = Shopper().say("Badminton setup under 5000", "badminton setup")
    chosen = bundle_ok(result, 5000)
    assert "badminton racket" in types(chosen)
    assert result["missing_items"] == ["shuttlecock"]


def test_m09_phone_and_earbuds_share_the_budget():
    chosen = bundle_ok(Shopper().say("Phone and earbuds under 20000", "phone", "earbuds"), 20000)
    assert len(chosen) == 2 and "smartphone" in types(chosen) and "earbuds" in types(chosen) + "earphones"


def test_m10_one_premium_item_and_the_rest_cheap():
    result = Shopper().say("a premium laptop, a cheap mouse and cheap headphones under 100000",
                           "premium laptop", "cheap mouse", "cheap headphones")
    chosen = bundle_ok(result, 100000)
    laptop, mouse, headphones = chosen
    assert laptop["premium_score"] >= max(p["premium_score"] for p in CATALOG.values()
                                          if p["category"] == "Computers & gaming" and "laptop" in p["keywords"]
                                          and p["sale_price_inr"] <= 100000 - 349 - 349)
    assert mouse["sale_price_inr"] == min(p["sale_price_inr"] for p in CATALOG.values() if "mouse" in p["keywords"])


def test_m10_without_named_items_asks_which_items():
    result = Shopper().say("One premium item and keep the rest cheap")
    assert result["status"] == "clarification" and not result["items"]


def test_request_above_configured_budget_is_capped_and_says_so():
    result = Shopper(budget=10000).say("Laptop and wireless mouse under 40000 total", "laptop", "wireless mouse")
    assert result["items"] == [] or sum(l["unit_price_inr"] for l in result["items"]) <= 10000
    assert "budget setting is ₹10,000" in result["message"]
