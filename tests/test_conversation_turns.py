"""The agent follows the conversation: a no, a goodbye, a chat or "add the second one" is not a new search.

The model only labels the turn; these tests stand in for it with fixed outputs and check what the
server does with each label. No real model is called here.
"""
import pytest

from backend.agent.shopping_agent import validate_intent
from backend.services.agent_replies import precheck
from tests.test_recommendation import intent, signed_in_client

SHOWN = ["GHI-02-004", "GHI-02-008"]   # Logitech K380 and Logitech G102 Lightsync


def model_turn(turn, reply=None, add_picks=()):
    return {**intent(), "requested_items": [], "turn": turn, "reply": reply, "add_picks": list(add_picks)}


def client_with_model(monkeypatch, tmp_path, outputs):
    """A signed-in client whose model returns the given intents in order."""
    queue = list(outputs)

    async def fake_model(*args, **kwargs):
        return {"intent": queue.pop(0), "usage": {"total_tokens": 1}}
    monkeypatch.setattr("backend.main.call_model", fake_model)
    return signed_in_client(monkeypatch, tmp_path)


def send(client, message, shown=(), cart=()):
    return client.post("/api/agent/recommend", json={"message": message, "budget_inr": 10000, "shown": list(shown),
                                                     "cart": [{"product_id": i, "quantity": 1} for i in cart]}).json()


@pytest.mark.parametrize("text", [
    "Oh, I see. I actually have these two Logitech keyboard and mouse. I wanted to buy something else. "
    "But anyway, never mind. I will find something else. Thank you. Have a nice day",
    "Never mind, I don't want to buy anything.", "no thanks", "I already have one of those", "maybe later",
    "forget it, I changed my mind", "I'm just browsing"])
def test_declines_are_answered_without_a_search(text):
    found = precheck(text, 10000)
    assert found and found["events"][0]["event"] == "PICKS_DECLINED" and found["items"] == []
    assert found["message"].startswith("No problem at all, nothing was added.")


@pytest.mark.parametrize("text", [
    "never mind the keyboard, show me headphones", "I already have a Logitech mouse, what about a monitor?",
    "no thanks, can you find something cheaper?", "forget the keyboard, I want a smartwatch under 5000"])
def test_a_no_with_a_new_request_still_searches(text):
    found = precheck(text, 10000)
    assert not found or found["events"][0]["event"] not in {"PICKS_DECLINED", "CONVERSATION_CLOSED"}


def test_rule_decline_clears_the_search_so_old_filters_do_not_stick(monkeypatch, tmp_path):
    client = client_with_model(monkeypatch, tmp_path, [intent("keyboard"), intent("power bank")])
    assert send(client, "a keyboard for work")["status"] in {"ready", "alternative"}
    declined = send(client, "Never mind, I don't want to buy anything.", shown=SHOWN)
    assert declined["events"][0]["event"] == "PICKS_DECLINED"
    from backend.main import sessions
    assert all(not s.get("shopping") for s in sessions.values() if s.get("recent"))
    assert send(client, "power bank")["status"] == "ready"


def test_model_decline_gets_a_natural_reply_and_releases_the_picks(monkeypatch, tmp_path):
    client = client_with_model(monkeypatch, tmp_path, [model_turn("decline", "Totally fair, you're already sorted! Shout if you need anything.")])
    result = send(client, "eh, those are not really my thing", shown=SHOWN)
    assert result["status"] == "conversation" and result["release_picks"] and result["items"] == []
    assert result["message"].startswith("Totally fair") and result["events"] == [{"event": "PICKS_DECLINED"}]


def test_model_chat_keeps_the_picks_and_falls_back_to_a_safe_line(monkeypatch, tmp_path):
    client = client_with_model(monkeypatch, tmp_path, [model_turn("chat", None)])
    result = send(client, "hmm let me think about it", shown=SHOWN)
    assert result["status"] == "conversation" and not result["release_picks"]
    assert result["message"] == "Happy to help. Tell me what you're shopping for whenever you're ready."


def test_add_shown_returns_only_picks_that_are_on_screen(monkeypatch, tmp_path):
    client = client_with_model(monkeypatch, tmp_path, [model_turn("add_shown", add_picks=[2, 9]), model_turn("add_shown", add_picks=[1])])
    result = send(client, "the second one please, into the cart", shown=SHOWN + ["NOT-A-PRODUCT"])
    assert result["status"] == "add_shown" and result["add_product_ids"] == ["GHI-02-008"]
    assert "Logitech G102 Lightsync" in result["message"]
    nothing_shown = send(client, "add it")
    assert nothing_shown["status"] == "conversation" and "add_product_ids" not in nothing_shown


def test_model_closing_offers_the_cart_only_when_it_has_items(monkeypatch, tmp_path):
    client = client_with_model(monkeypatch, tmp_path, [model_turn("closing", "Glad I could help, enjoy!")] * 2)
    with_cart = send(client, "brilliant, cheers for the help mate", cart=["GHI-02-004"])
    assert with_cart["events"] == [{"event": "CONVERSATION_CLOSED"}]
    assert [c["label"] for c in with_cart["choices"]] == ["Review my cart", "Find something else"]
    empty = send(client, "brilliant, cheers for the help mate")
    assert [c["label"] for c in empty["choices"]] == ["Find something else"]


def test_non_shopping_turns_validate_without_items_and_unknown_turns_mean_shopping():
    import json
    closing = validate_intent(json.dumps({**model_turn("closing", "Bye!"), "requested_items": [{"query": "x", "quantity": 1,
                                          "brand_preference": None, "category_hint": None}], "clarification_needed": True}))
    assert closing.turn == "closing" and closing.requested_items == [] and not closing.clarification_needed
    odd = validate_intent(json.dumps({**intent(), "turn": "pay_now", "reply": None, "add_picks": [True, 0, 3]}))
    assert odd.turn == "shopping" and odd.add_picks == [3]


def test_model_context_carries_recent_turns_and_picks_but_only_catalog_titles(monkeypatch, tmp_path):
    from backend.main import RecommendationRequest, shown_picks, remember_turn
    body = RecommendationRequest(message="the second one", budget_inr=10000, shown=["GHI-02-008", "FAKE", "GHI-02-008"])
    assert shown_picks(body) == [{"number": 1, "product_id": "GHI-02-008", "title": "Logitech G102 Lightsync", "brand": "Logitech"}]
    session = {}
    for n in range(6):
        remember_turn(session, f"customer {n}", "agent " + "x" * 500)
    assert len(session["recent"]) == 4 and session["recent"][0]["customer"] == "customer 2"
    assert len(session["recent"][-1]["agent"]) == 300
