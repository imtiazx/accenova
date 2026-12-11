"""Reference exchange rates for turning a dollar or euro budget into rupees, with the customer's OK.

Rates come from the Frankfurter service (European Central Bank reference rates, no API key).
Only the currency pair is sent; no customer data. A rate is cached for an hour, the request is
bounded by a short timeout, and any failure returns None so the agent simply asks for a rupee
budget. Set ACCENOVE_FX_LIVE=0 to turn the lookup off (for example, offline demos).

A converted amount is only ever offered as a suggestion: the customer must press the button
(or type the rupee amount) before it is used as a limit.
"""
import json
import os
import time
import urllib.request

SOURCE = "https://api.frankfurter.dev/v1/latest?base={currency}&symbols=INR"
CACHE_SECONDS = 3600
TIMEOUT_SECONDS = 3
_cache = {}


def inr_rate(currency):
    """Return (rupees per unit, rate date) for USD or EUR, or None when unavailable."""
    if currency not in {"USD", "EUR"} or os.getenv("ACCENOVE_FX_LIVE", "1") == "0":
        return None
    cached = _cache.get(currency)
    if cached and time.monotonic() - cached[2] < CACHE_SECONDS:
        return cached[0], cached[1]
    try:
        with urllib.request.urlopen(SOURCE.format(currency=currency), timeout=TIMEOUT_SECONDS) as reply:
            data = json.loads(reply.read(4096))
        rate, date = float(data["rates"]["INR"]), str(data["date"])[:10]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not 1 <= rate <= 1000:   # a sanity bound: never act on a garbled rate
        return None
    _cache[currency] = (rate, date, time.monotonic())
    return rate, date
