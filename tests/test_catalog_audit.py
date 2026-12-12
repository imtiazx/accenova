"""Catalog consistency after the audit, and the "keyboard for work" grounding fix.

These checks read the real catalog file, so a later edit that brings back a contradiction
(a token ₹1 discount, a tier that ignores price, a stale formula value) fails here.
"""
import copy
import importlib.util
from pathlib import Path

import pytest

from backend.catalog import repository
from backend.services.recommendation_service import find_candidates, plan_turn

ROOT = Path(__file__).resolve().parents[1]
PRODUCTS = repository.load_catalog()
CATALOG = {p["product_id"]: p for p in PRODUCTS}
_spec = importlib.util.spec_from_file_location("audit_catalog", ROOT / "scripts" / "audit_catalog.py")
audit_catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit_catalog)


def test_audit_finds_nothing_left_to_fix():
    assert audit_catalog.audit(copy.deepcopy(PRODUCTS)) == []


def test_derived_fields_follow_the_workbook_formulas():
    for product in PRODUCTS:
        for field, value in audit_catalog.derived(product).items():
            assert product[field] == value, (product["product_id"], field)


def test_no_token_discounts_are_labelled_as_offers():
    for product in PRODUCTS:
        saving = product["mrp_inr"] - product["sale_price_inr"]
        assert saving == 0 or saving / product["mrp_inr"] >= 0.01, product["product_id"]
        assert ("sale offer" in product["search_text"]) == (saving > 0), product["product_id"]


def test_quality_tiers_follow_price_within_each_category():
    rank = {"budget": 0, "standard": 1, "premium": 2}
    for category in {p["category_id"] for p in PRODUCTS}:
        items = sorted((p for p in PRODUCTS if p["category_id"] == category), key=lambda p: p["sale_price_inr"])
        tiers = [rank[p["quality_tier"]] for p in items]
        assert tiers == sorted(tiers), category


@pytest.mark.parametrize("query", ["keyboard", "keyboard for work", "office keyboard", "work keyboard"])
def test_work_keyboards_never_return_musical_keyboards(query):
    matches, _ = find_candidates(PRODUCTS, {"query": query, "quantity": 1, "category_hint": None})
    assert matches and all(p["category_id"] == "C02" for p, _ in matches)


@pytest.mark.parametrize("query", ["musical keyboard", "music keyboard", "piano"])
def test_musical_keyboards_still_found_when_asked_for(query):
    matches, _ = find_candidates(PRODUCTS, {"query": query, "quantity": 1, "category_hint": None})
    assert [p["product_id"] for p, _ in matches] == ["GHI-09-024"]


@pytest.mark.parametrize("preference", ["best_value", "premium_quality", "highest_rated", "maximum_savings"])
def test_keyboard_and_mouse_for_work_end_to_end(preference):
    """The reported case: the cart proposal must hold a computer keyboard and a mouse only."""
    items = [{"query": q, "quantity": 1, "brand_preference": None, "category_hint": None} for q in ("keyboard", "mouse")]
    intent = {"requested_items": items, "budget_inr": None, "preference": preference, "clarification_needed": False,
              "clarification_question": None,
              "update": {"hard_attributes": [], "excluded_brands": [], "brand_is_hard": False, "price_kind": "unspecified",
                         "price_inr": None, "cart_reference": "none"}}
    result = plan_turn(None, intent, "a keyboard and mouse for work", [], 50000, preference, [])[1]
    chosen = [CATALOG[line["product_id"]] for line in result["items"]]
    assert len(chosen) == 2 and all(p["category_id"] == "C02" for p in chosen)


def test_model_catalog_map_lists_every_category_without_commercial_data():
    from backend.catalog.guide import model_catalog_map
    text = model_catalog_map()
    assert all(p["category"] in text for p in PRODUCTS)
    assert "musical keyboard" in text and "plain 'keyboard' means the everyday kind" in text
    assert "₹" not in text and not any(p["product_id"] in text or p["title"] in text for p in PRODUCTS)
