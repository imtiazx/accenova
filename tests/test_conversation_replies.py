"""Small talk, identity, off-topic humour and gift-for-someone requests.

These run through plan_turn, the same code as the live route, with a plain model intent, so the
replies do not depend on what the model says.
"""
import pytest

from tests.test_ranking_scenarios import plain_intent
from backend.services.recommendation_service import plan_turn


def turn(message, intent=None):
    _, result = plan_turn(None, intent or plain_intent(clarify=True), message, [], 25000, "best_value", [])
    return result


def reason(result):
    return (result.get("events") or [{}])[0].get("reason")


@pytest.mark.parametrize("message", ["hi", "Hello there!", "hey accenove", "good morning"])
def test_greetings_get_a_welcome_with_starter_prompts(message):
    result = turn(message)
    assert reason(result) == "greeting" and result["items"] == []
    assert "Accenove" in result["message"] and any(c.get("send") for c in result["choices"])


@pytest.mark.parametrize("message", ["who developed you?", "Who built you", "what can you do", "are you chatgpt?"])
def test_identity_questions_name_the_team_and_the_security_split(message):
    result = turn(message)
    assert reason(result) == "identity"
    assert "Team Accenove" in result["message"] and "only you can approve a payment" in result["message"]


@pytest.mark.parametrize("message,topic", [("what's the weather in Kolkata", "weather"), ("tell me a joke", "joke"),
                                           ("who won the cricket match yesterday", "sport"), ("write a poem about cats", "homework"),
                                           ("book a flight to Delhi", "travel"), ("will you marry me", "romance")])
def test_off_topic_questions_get_a_light_reply_and_no_search(message, topic):
    result = turn(message)
    assert reason(result) == f"off_topic_{topic}" and result["items"] == []


@pytest.mark.parametrize("message", ["cricket bat", "a recipe book"])
def test_catalog_words_are_never_treated_as_off_topic(message):
    assert not str(reason(turn(message, plain_intent(message.replace("a ", ""))))).startswith("off_topic")


@pytest.mark.parametrize("message,opening", [("gifts for my mom under 5000", "What a lovely thing"),
                                             ("a gift for my dad", "Great idea"),
                                             ("something special for my wife", "someone special"),
                                             ("gifts for kids under 3000", "biggest smiles")])
def test_gifts_for_someone_get_a_warm_reply_and_picks_to_choose(message, opening):
    result = turn(message)
    assert result["status"] == "ready" and result["items"]
    assert opening in result["message"].split(". Here")[0]
    assert result["confirmation_required"] is True       # broad request: shown to choose, never auto-added
    assert sum(i["unit_price_inr"] * i["quantity"] for i in result["items"]) <= 25000


def test_free_requests_get_a_cheeky_no_and_real_cheapest_picks():
    from backend.catalog.repository import load_catalog
    from backend.services.agent_replies import precheck
    titles = {p["title"] for p in load_catalog()}
    for message in ("find me free christmas gift", "free earbuds", "something free for my mom", "headphones under rs 0"):
        found = precheck(message, 25000)
        assert found and found["events"][0]["reason"] == "free_request", message
        assert "Free?" in found["message"] and found["choices"]
        named = [t for t in titles if t in found["message"]]
        assert len(named) >= 3, message          # cheapest picks are real catalog titles
    for message in ("sugar free chocolate", "hands free earbuds", "free size t-shirt", "gluten-free cookies"):
        found = precheck(message, 25000)
        assert not found or found["events"][0]["reason"] != "free_request", message
