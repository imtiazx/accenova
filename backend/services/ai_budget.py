"""Dollar budget for the OpenAI key: a running total of what each AI call cost, and a stop once the limit is reached.

Why: a hackathon key comes with a fixed credit (for example 20 USD) and no usage dashboard for the team. The server
already receives the exact token counts for every call; this turns them into dollars with the published prices,
stores one row per call in the local database, and refuses new AI calls when the total reaches OPENAI_BUDGET_USD.
Shopping, cart, checkout and the Lab keep working without AI.

Settings (environment variables, all optional):
  OPENAI_BUDGET_USD           stop AI calls at this total, for example 15. Empty means track only, never stop.
  OPENAI_SPENT_BEFORE_USD     dollars already used before this database started (a fresh database starts at 0).
  OPENAI_PRICE_INPUT_PER_1M   dollars per million input tokens (default 0.75, GPT-5.4 mini, checked Dec 2026).
  OPENAI_PRICE_OUTPUT_PER_1M  dollars per million output tokens (default 4.50, GPT-5.4 mini).
  OPENAI_VOICE_PRICE_PER_MIN  dollars per minute of live transcription (default 0.017, gpt-live-transcribe).

The total is the server's own calculation, not OpenAI's bill: check it against the organizer's figures when possible.
Voice audio goes from the browser straight to OpenAI, so the server cannot see its length; each voice turn is
charged at its 90-second cap, which can only overstate the cost.
"""
import os
import time

VOICE_CAP_SECONDS = 90
DEFAULTS = {'OPENAI_PRICE_INPUT_PER_1M': 0.75, 'OPENAI_PRICE_OUTPUT_PER_1M': 4.50, 'OPENAI_VOICE_PRICE_PER_MIN': 0.017}


class BudgetExhausted(Exception):
    """The AI spending limit has been reached; no further OpenAI calls are made."""


def _dollars(name, default=0.0):
    raw = os.environ.get(name, '').strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f'{name} must be a number of US dollars') from None
    if value < 0 or value > 100_000:
        raise ValueError(f'{name} is out of range')
    return value


def settings():
    """Current limit and prices. A limit of None means the total is tracked but nothing is stopped."""
    limit = os.environ.get('OPENAI_BUDGET_USD', '').strip()
    return {'limit_usd': _dollars('OPENAI_BUDGET_USD') if limit else None,
            'spent_before_usd': _dollars('OPENAI_SPENT_BEFORE_USD'),
            **{k: _dollars(k, v) for k, v in DEFAULTS.items()}}


def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ai_spend (
        id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, model TEXT NOT NULL,
        input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
        voice_seconds INTEGER NOT NULL DEFAULT 0, usd REAL NOT NULL CHECK(usd >= 0))""")


def spent(db):
    """Dollars used so far: earlier spending declared in settings plus every call recorded in this database."""
    _ensure(db)
    return settings()['spent_before_usd'] + (db.execute('SELECT COALESCE(SUM(usd), 0) FROM ai_spend').fetchone()[0] or 0)


def check(db):
    """Call before every OpenAI request. Raises BudgetExhausted once the total has reached the limit."""
    limit = settings()['limit_usd']
    if limit is not None and spent(db) >= limit:
        raise BudgetExhausted()


def record(db, kind, model, input_tokens=0, output_tokens=0, voice_seconds=0):
    """Store what one call cost, computed from the counts OpenAI reported (or the voice cap), and return it."""
    prices = settings()
    usd = (input_tokens * prices['OPENAI_PRICE_INPUT_PER_1M'] + output_tokens * prices['OPENAI_PRICE_OUTPUT_PER_1M']) / 1_000_000
    usd += voice_seconds / 60 * prices['OPENAI_VOICE_PRICE_PER_MIN']
    _ensure(db)
    with db:
        db.execute('INSERT INTO ai_spend (at, kind, model, input_tokens, output_tokens, voice_seconds, usd) VALUES (?, ?, ?, ?, ?, ?, ?)',
                   (time.time(), kind, model, int(input_tokens or 0), int(output_tokens or 0), int(voice_seconds), usd))
    return usd


def summary(db):
    """For the Lab: total, limit, what is left and the number of calls by kind. No customer data."""
    config = settings()
    _ensure(db)
    used = spent(db)
    kinds = {r[0]: {'calls': r[1], 'usd': round(r[2], 4)} for r in
             db.execute('SELECT kind, COUNT(*), SUM(usd) FROM ai_spend GROUP BY kind')}
    limit = config['limit_usd']
    return {'spent_usd': round(used, 4), 'limit_usd': limit,
            'left_usd': None if limit is None else round(max(0.0, limit - used), 4),
            'stopped': limit is not None and used >= limit, 'by_kind': kinds,
            'prices': {k: config[k] for k in DEFAULTS}}
