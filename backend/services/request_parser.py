"""Read ranking words, prices, brands and quantities directly from the customer's message.

The model extracts intent, but small wording ("cheap", "between 2500 and 5000", "Nike or
Adidas") decides which products are eligible and in what order. Reading these words
deterministically keeps eligibility and ranking the same however the model phrases its
output, and keeps price limits from ever being invented: a number must appear in the text.
"""
import re

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "a pair of": 2, "a couple of": 2}
_AMOUNT = r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh)?\s*(?:rs\.?|inr|rupees)?"

# Order matters: the more specific phrase wins ("best rated" before "best").
PREFERENCE_PATTERNS = [
    ("maximum_savings", r"\b(?:max(?:imum)?|biggest|highest|best|most|top|great(?:est)?|deepest)\s+(?:discount|savings?|deals?|offers?)\b|\bmost discounted\b|\bon sale\b|\bdiscounted\b"),
    ("highest_rated", r"\b(?:highest|best|top|better|higher|well)[- ]?rated\b|\bbest reviewed\b|\bhighest rating\b|\bbest reviews\b"),
    ("premium_quality", r"\b(?:premium|luxury|luxurious|high[- ]end|top[- ]end|flagship|top of the line|high quality)\b"),
    ("lowest_price", r"\b(?:cheap|cheapest|cheaper|budget|affordable|inexpensive|low[- ]cost|lowest price|economical|pocket[- ]friendly)\b"),
    ("best_value", r"\b(?:best|good value|value for money|worth it)\b"),
]

COMPARATIVES = [
    ("alternatives", r"\b(?:alternatives?|other options?|something else|show me (?:more|others)|different ones?|any others?)\b"),
    ("cheaper", r"\b(?:something cheaper|cheaper (?:one|ones|option|options)|cheaper than (?:this|that|it)|less expensive|lower price)\b|^\s*cheaper\b"),
    ("better_rated", r"\b(?:better|higher)[- ]rated\b"),
    ("more_premium", r"\bmore premium\b|\bsomething (?:more )?premium\b|\bupgrade\b|\bnicer\b"),
]

REFINEMENT_WORDS = r"\b(?:same|but|instead|cheaper|more|less|better|higher|another|alternatives?|other|else|similar|those|them|these|it|this|that|also|again|now)\b"


def _amount(number, unit):
    value = float(number.replace(",", ""))
    if unit in {"k", "thousand"}:
        value *= 1000
    elif unit == "lakh":
        value *= 100000
    return int(round(value))


def parse_prices(text):
    """Return (minimum, maximum, target) in rupees; None where the message gives no number."""
    text = text.casefold()
    between = re.search(r"\b(?:between|from)\s+" + _AMOUNT + r"\s+(?:and|to|-)\s+" + _AMOUNT, text)
    if between:
        low, high = _amount(between.group(1), between.group(2)), _amount(between.group(3), between.group(4))
        return min(low, high), max(low, high), None
    span = re.search(_AMOUNT + r"\s*(?:-|to)\s*" + _AMOUNT, text)
    if span and (span.group(2) or span.group(4) or "₹" in text or "rs" in text or "inr" in text):
        low, high = _amount(span.group(1), span.group(2)), _amount(span.group(3), span.group(4))
        if low < high:
            return low, high, None
    maximum = re.search(r"\b(?:under|below|less than|upto|up to|within|at most|max(?:imum)?|no more than|not more than|budget(?: of| is)?)\s*" + _AMOUNT, text)
    minimum = re.search(r"\b(?:above|over|more than|at least|minimum|starting from)\s*" + _AMOUNT, text)
    target = re.search(r"\b(?:around|about|approximately|approx\.?|roughly|near|close to|nearly|for about)\s*" + _AMOUNT, text)
    return (_amount(minimum.group(1), minimum.group(2)) if minimum else None,
            _amount(maximum.group(1), maximum.group(2)) if maximum else None,
            _amount(target.group(1), target.group(2)) if target and not maximum else None)


def parse_brands(text, brands):
    """Return (wanted, excluded, replacement) from catalog brands only; excluded names are casefolded."""
    lowered = text.casefold()
    wanted, excluded = [], []
    for brand in sorted({b for b in brands if b}, key=len, reverse=True):
        name = brand.casefold()
        if not re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", lowered):
            continue
        if re.search(r"\b(?:not|no|except|excluding|without|other than|avoid|apart from|but not)\s+(?:any\s+)?" + re.escape(name) + r"(?![a-z0-9])", lowered):
            excluded.append(name)
        else:
            wanted.append(brand)
    replacement = None
    swap = re.search(r"\bsame\b.*\b(?:but|in)\b", lowered)
    if swap and len(wanted) == 1:
        replacement = wanted[0]
    wanted.sort(key=str.casefold)
    return wanted, excluded, replacement


UNIT_WORDS = {"k", "mah", "gb", "tb", "w", "ml", "l", "kg", "g", "cm", "inch", "mm", "ft", "piece", "pieces", "year", "years",
              "people", "persons", "kids", "days", "star", "stars", "percent", "seater", "door", "litre", "liter", "lakh", "thousand", "rupees", "inr", "rs"}


def parse_quantity(text):
    """Return (quantity, distinct) when the message states how many products it wants."""
    lowered = text.casefold()
    distinct = bool(re.search(r"\b(?:different|distinct|separate|varied)\b", lowered))
    match = re.search(r"(?<![\d,.])\b(\d{1,2}|one|two|three|four|five|a pair of|a couple of)\s+(?:different\s+|distinct\s+)?([a-z]+)", lowered)
    if not match or match.group(2) in UNIT_WORDS:
        return None, distinct
    word = match.group(1)
    quantity = int(word) if word.isdigit() else NUMBER_WORDS[word]
    return (quantity if 1 <= quantity <= 10 else None), distinct


def parse_preference(text):
    lowered = text.casefold()
    for name, pattern in PREFERENCE_PATTERNS:
        if re.search(pattern, lowered):
            return name
    return None


def parse_comparative(text):
    lowered = text.casefold()
    for name, pattern in COMPARATIVES:
        if re.search(pattern, lowered):
            return name
    return None


def is_refinement(text):
    """True when the message adjusts the last results rather than starting a new search."""
    return bool(re.search(REFINEMENT_WORDS, text.casefold()))


def parse_message(text, brands):
    minimum, maximum, target = parse_prices(text)
    wanted, excluded, replacement = parse_brands(text, brands)
    quantity, distinct = parse_quantity(text)
    return {"preference": parse_preference(text), "price_min": minimum, "price_max": maximum, "price_target": target,
            "brands": wanted, "excluded_brands": excluded, "brand_replacement": replacement,
            "quantity": quantity, "distinct": distinct, "comparative": parse_comparative(text),
            "total": bool(re.search(r"\b(?:total|altogether|in all|combined|overall)\b", text.casefold())),
            "refinement": is_refinement(text)}
