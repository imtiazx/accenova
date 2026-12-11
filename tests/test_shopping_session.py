"""Offline checks for state, trusted catalog data and relaxed matches."""
from backend.services.shopping_session import update_session, recommend_session
from backend.catalog.repository import load_catalog


def intent(query="earbuds", brand="Apple"):
    return {"requested_items": [{"query": query, "quantity": 1, "brand_preference": brand, "category_hint": None}], "preference": "best_value"}


def test_apple_target_and_followup_cart():
    catalog = {p["product_id"]: p for p in load_catalog()}
    cart = [{"product_id": "GHI-01-001", "quantity": 1}]
    state = update_session({}, intent(), "Apple earbuds around 10999", cart)
    result = recommend_session(state, 25000, "best_value", [])
    assert result["items"][0]["title"] == "Apple AirPods 4"
    assert result["items"][0]["unit_price_inr"] == 11999
    assert result["items"][0]["match_type"] == "NEAR_MATCH"
    assert result["confirmation_required"]
    assert result["items"][0]["relaxed_constraints"][0]["actual"] == 11999
    for item in result["items"]:
        assert item["unit_price_inr"] == catalog[item["product_id"]]["sale_price_inr"]
        assert item["stock_quantity"] == catalog[item["product_id"]]["stock_quantity"] > 0
    state = update_session(state, {"requested_items": [], "preference": "best_value"}, "price doesn't matter", cart)
    assert state["brand"] == "Apple" and state["family"] == "earbuds"
    assert "target_price" not in state and state["cart"][0]["unit_price_inr"] == catalog["GHI-01-001"]["sale_price_inr"]


def test_hard_and_soft_brand_and_headphones():
    hard = update_session({}, intent(), "must be Apple earbuds under 5000", [])
    result = recommend_session(hard, 25000, "best_value", [])
    assert all(x["unit_price_inr"] <= 5000 and x["match_type"] != "ALTERNATIVE" for x in result["items"])
    soft = update_session({}, intent(), "I prefer Apple earbuds under 5000", [])
    result = recommend_session(soft, 25000, "best_value", [])
    assert result["items"] and all(x["match_type"] == "ALTERNATIVE" and x["unit_price_inr"] <= 5000 for x in result["items"])
    state = update_session({}, intent("headphones", None), "find the best headphone available", [])
    assert recommend_session(state, 25000, "highest_rated", [])["items"]


def test_vague_request_needs_clarification():
    assert recommend_session({}, 10000, "best_value", [])["status"] == "clarification"


def test_required_attribute_and_exclusion_are_never_relaxed():
    request = intent("earbuds", None)
    request["update"] = {"hard_attributes": ["waterproof"], "excluded_brands": ["Apple"]}
    state = update_session({}, request, "earbuds must be waterproof, no Apple", [])
    result = recommend_session(state, 25000, "best_value", [])
    catalog = {p["product_id"]: p for p in load_catalog()}
    for line in result["items"]:
        p = catalog[line["product_id"]]
        assert "waterproof" in " ".join(str(p.get(k, "")) for k in ("title", "description", "features", "keywords")).lower()
        assert p["brand"].lower() != "apple"


def test_cheaper_reference_uses_trusted_cart_price():
    request = intent("earbuds", None)
    request["update"] = {"cart_reference": "cheaper"}
    state = update_session({}, request, "something cheaper than this", [{"product_id": "GHI-03-018", "quantity": 1}])
    result = recommend_session(state, 25000, "best_value", [])
    assert state["cheaper_than"] == 11999
    assert result["items"] and all(item["unit_price_inr"] < 11999 for item in result["items"])


def test_ambiguous_cart_reference_asks_which_item():
    request = intent("earbuds", None)
    request["update"] = {"cart_reference": "replace"}
    cart = [{"product_id": "GHI-03-018", "quantity": 1}, {"product_id": "GHI-01-001", "quantity": 1}]
    state = update_session({}, request, "replace this", cart)
    assert recommend_session(state, 25000, "best_value", [])["status"] == "clarification"


def test_agent_text_removes_symbol_sequences():
    from backend.main import clean_agent_text
    text = "Hello" + chr(0x2014) + " " + chr(0x1F44D) + chr(0x1F3FD) + " " + chr(0x1F1EE) + chr(0x1F1F3)
    assert clean_agent_text(text) == "Hello,  "


def test_concurrent_turns_see_preceding_state(monkeypatch, tmp_path):
    import asyncio
    from fastapi import Response
    from backend import main

    async def run():
        main.sessions.clear()
        session_id = "test-session"
        main.sessions[session_id] = {"requests": 0, "tokens": 0, "lock": asyncio.Lock()}
        seen = []

        async def fake_model(body, response, cookie, intent):
            seen.append(bool(main.sessions[cookie].get("shopping")))
            await asyncio.sleep(0.01)
            return {"intent": {**globals()["intent"](), "clarification_needed": False, "clarification_question": None, "budget_inr": None}, "usage": {"total_tokens": 1}}

        monkeypatch.setattr(main, "call_model", fake_model)
        # Stand in for a signed-in local reviewer; sign-in itself is covered in test_checkout_foundation.py.
        monkeypatch.setattr(main, "checkout_guard", lambda request: None)
        monkeypatch.setattr(main.foundation, "customer", lambda db, token: {"id": "test-customer"})
        monkeypatch.setattr(main, "CHECKOUT_DB", tmp_path / "turns.sqlite3")
        first = main.RecommendationRequest(message="Apple earbuds around 10999", budget_inr=25000)
        second = main.RecommendationRequest(message="price doesn't matter", budget_inr=25000)
        await asyncio.gather(main.recommend_route(first, None, Response(), session_id, "demo"), main.recommend_route(second, None, Response(), session_id, "demo"))
        assert seen == [False, True]
        assert "target_price" not in main.sessions[session_id]["shopping"]

    asyncio.run(run())
