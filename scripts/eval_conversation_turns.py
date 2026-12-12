"""Check how the real OpenAI model reads conversational follow-ups (needs OPENAI_API_KEY and OPENAI_MODEL).

Each case first asks for a keyboard and mouse, so picks are on screen, then sends one follow-up and
prints what the agent did with it. Results are printed as they come back; nothing is invented and
nothing is saved. Fixed-rule answers (a plain "no thanks") show "rules"; the rest show the model's turn.
Uses a throwaway database, so the demo data is untouched. Each case costs two small model calls.

    .venv\\Scripts\\python.exe scripts\\eval_conversation_turns.py
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["ACCENOVE_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "turns.sqlite3")

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

# (what a good answer looks like, the customer's follow-up)
CASES = [
    ("decline", "Oh, I see. I actually have these two Logitech ones already. I wanted something else. Anyway, never mind. Thank you, have a nice day"),
    ("decline", "eh, those aren't really my thing"),
    ("decline", "I think I'll hold off for now"),
    ("closing", "perfect, that's everything I needed, cheers"),
    ("chat", "hmm let me think about it"),
    ("chat", "are these good for gaming?"),
    ("add_shown", "the second one looks good, put that in"),
    ("add_shown", "yeah go ahead with both"),
    ("shopping", "actually show me something cheaper"),
    ("shopping", "never mind those, I need a monitor instead"),
    ("shopping", "my partner would prefer a wireless one"),
]


def main():
    if not os.environ.get("OPENAI_API_KEY") or not os.environ.get("OPENAI_MODEL"):
        sys.exit("Set OPENAI_API_KEY and OPENAI_MODEL in this terminal first.")
    matches = 0
    for expected, follow_up in CASES:
        client = TestClient(app, base_url="http://localhost")
        client.post("/api/demo/sign-in", headers={"x-accenove-demo": "1"},
                    json={"username": "turn_eval", "password": "synthetic-test-password", "create_account": True})
        client.headers["x-accenove-demo"] = "1"
        first = client.post("/api/agent/recommend", json={"message": "a keyboard and mouse for work", "budget_inr": 10000}).json()
        shown = [i["product_id"] for i in first.get("items", []) + first.get("alternatives", [])]
        reply = client.post("/api/agent/recommend", json={"message": follow_up, "budget_inr": 10000, "shown": shown}).json()
        if reply.get("source") == "rules":
            got = "rules:" + reply["events"][0]["event"]
        else:
            got = (reply.get("intent") or {}).get("turn", "?")
        ok = got == expected or (got.startswith("rules:") and expected in {"decline", "closing"})
        matches += ok
        print(f"{'ok  ' if ok else 'MISS'} expected {expected:9} got {got:28} status {reply.get('status')}")
        print(f"     you: {follow_up}\n     agent: {reply.get('message', reply.get('detail'))}\n")
    print(f"{matches} of {len(CASES)} matched")


if __name__ == "__main__":
    main()
