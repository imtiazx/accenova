"""Read ranking words, prices, brands and quantities directly from the customer's message.

The model extracts intent, but small wording ("cheap", "between 2500 and 5000", "Nike or
Adidas") decides which products are eligible and in what order. Reading these words
deterministically keeps eligibility and ranking the same however the model phrases its
output, and keeps price limits from ever being invented: a number must appear in the text.
"""
import re

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "a pair of": 2, "a couple of": 2}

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


MAX_PRICE = 10_000_000   # ₹1 crore: anything larger is treated as a typing mistake, not a budget
SMALL = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
         "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "crore": 10000000}
_NUMBER_WORD = r"(?:%s)" % "|".join(sorted(list(SMALL) + list(SCALES) + ["and"], key=len, reverse=True))
# Strict words exclude the amount itself ("below 7999" excludes a ₹7,999 product); "up to" includes it.
STRICT_MAX = r"under|below|less than|cheaper than|lower than"
INCLUSIVE_MAX = r"up ?to|within|at most|max(?:imum)?|no more than|not more than|not over|budget(?: of| is)?|for (?:rs\.?|inr|₹)"
OTHER_CURRENCY = r"\$|\busd\b|\bdollars?\b|€|\beur\b|\beuros?\b|£|\bgbp\b|\bpounds?\b|\byen\b|¥|\bdirhams?\b|\baed\b"


def words_to_numbers(text):
    """Write spelled-out amounts as digits: "twenty thousand" -> "20000", "one lakh" -> "100000"."""
    def convert(match):
        words = [w for w in re.split(r"[\s-]+", match.group(0)) if w and w != "and"]
        total, current = 0, 0
        for word in words:
            if word in SMALL:
                current += SMALL[word]
            elif word == "hundred":
                current = max(current, 1) * 100
            else:
                total += max(current, 1) * SCALES[word]
                current = 0
        return str(total + current)
    pattern = r"\b(?:%s)(?:[\s-]+(?:%s))*\b" % (_NUMBER_WORD, _NUMBER_WORD)
    # Only spans that contain a real number word are converted; a lone "and" stays.
    # Only spans with a counting word are converted: "1 lakh" keeps its digit, a lone "and" stays.
    return re.sub(pattern, lambda m: convert(m) if set(re.split(r"[\s-]+", m.group(0))) & set(SMALL) else m.group(0), text)


def _amount(number, unit):
    value = float(number.replace(",", ""))
    value *= SCALES.get(unit or "", 1)
    return int(round(value))


_AMOUNT = r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|lac|crore)?\b\s*(?:rs\.?|inr|rupees)?"


def parse_prices(text):
    """Return (minimum, maximum, target, error) in whole rupees; maxima are inclusive.

    error is None, or a code for a request the agent must not guess at:
    other_currency, scientific, negative, zero, too_large, conflicting_bounds.
    """
    raw = text.casefold()
    if re.search(OTHER_CURRENCY, raw) and re.search(r"\d", raw):
        return None, None, None, "other_currency"
    if re.search(r"\d(?:\.\d+)?e[+-]?\d+", raw):
        return None, None, None, "scientific"
    if re.search(r"(?:%s|%s|above|over|more than|at least|around|about|between)\s*(?:rs\.?|inr|₹)?\s*(?:-|minus\s)\s*\d" % (STRICT_MAX, INCLUSIVE_MAX), raw):
        return None, None, None, "negative"
    text = words_to_numbers(raw)
    between = re.search(r"\b(?:between|from)\s+" + _AMOUNT + r"\s*(?:and|to|-)\s*" + _AMOUNT, text)
    minimum = maximum = target = None
    if between:
        low, high = _amount(between.group(1), between.group(2)), _amount(between.group(3), between.group(4))
        minimum, maximum = min(low, high), max(low, high)
    else:
        strict = re.search(r"\b(?:%s)\s*" % STRICT_MAX + _AMOUNT, text)
        inclusive = re.search(r"\b(?:%s)\s*" % INCLUSIVE_MAX + _AMOUNT, text)
        at_least = re.search(r"\b(?:above|over|more than|at least|minimum|starting from|starting at)\s*" + _AMOUNT, text)
        near = re.search(r"\b(?:around|about|approximately|approx\.?|roughly|near|close to|nearly|for about)\s*" + _AMOUNT, text)
        if strict:
            maximum = _amount(strict.group(1), strict.group(2)) - 1
        elif inclusive and not near:
            maximum = _amount(inclusive.group(1), inclusive.group(2))
        if at_least:
            value = _amount(at_least.group(1), at_least.group(2))
            minimum = value + 1 if re.match(r"(?:above|over|more than)", at_least.group(0)) else value
        if near and maximum is None:
            target = _amount(near.group(1), near.group(2))
    amounts = [v for v in (minimum, maximum, target) if v is not None]
    if any(v > MAX_PRICE for v in amounts):
        return None, None, None, "too_large"
    if maximum is not None and maximum < 1:
        return None, None, None, "zero"
    if minimum is not None and maximum is not None and minimum > maximum:
        return minimum, maximum, None, "conflicting_bounds"
    return minimum, maximum, target, None


def parse_brands(text, brands):
    """Return (wanted, excluded, replacement, conflicts) from catalog brands; excluded names are casefolded."""
    lowered = text.casefold()
    wanted, excluded, conflicts = [], [], []
    for brand in sorted({b for b in brands if b}, key=len, reverse=True):
        name = brand.casefold()
        if not re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", lowered):
            continue
        mentions = [m.start() for m in re.finditer(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", lowered)]
        negated = [i for i in mentions if re.search(r"\b(?:not|no|except|excluding|without|other than|avoid|apart from|but not|never)\s+(?:any\s+|a\s+)?$", lowered[:i])]
        if negated:
            excluded.append(name)
            if len(negated) < len(mentions):
                conflicts.append(brand)   # "Nike shoes but no Nike": wanted and refused at once
        else:
            wanted.append(brand)
    replacement = None
    swap = re.search(r"\bsame\b.*\b(?:but|in)\b", lowered)
    if swap and len(wanted) == 1:
        replacement = wanted[0]
    wanted.sort(key=str.casefold)
    return wanted, excluded, replacement, conflicts


UNIT_WORDS = {"k", "mah", "gb", "tb", "w", "ml", "l", "kg", "g", "cm", "inch", "mm", "ft", "piece", "pieces", "year", "years",
              "people", "persons", "kids", "days", "star", "stars", "percent", "seater", "door", "litre", "liter", "lakh", "thousand", "rupees", "inr", "rs"}


# A digit counts as a quantity only at the start of the request or after one of these words.
# "Pixel 9 Pro", "iPhone 15", "Galaxy S24" and "PlayStation 5" are model names, not "9 Pros".
QUANTITY_LEAD = {"buy", "get", "need", "want", "add", "find", "show", "me", "recommend", "order", "of", "with", "and", "for",
                 "please", "i", "us", "give", "suggest", "pick", "choose", "only", "just", "total", "also", "another", "like", "send"}


def parse_quantity(text):
    """Return (quantity, distinct) when the message states how many products it wants."""
    lowered = text.casefold()
    distinct = bool(re.search(r"\b(?:different|distinct|separate|varied)\b", lowered))
    pattern = r"(?<![\d,.])\b(\d{1,2}|one|two|three|four|five|a pair of|a couple of)\s+(?:different\s+|distinct\s+)?([a-z]+)"
    for match in re.finditer(pattern, lowered):
        word = match.group(1)
        if match.group(2) in UNIT_WORDS:
            continue
        before = re.findall(r"[a-z0-9]+", lowered[:match.start()])
        if word.isdigit() and before and before[-1] not in QUANTITY_LEAD:
            continue
        quantity = int(word) if word.isdigit() else NUMBER_WORDS[word]
        return (quantity if 1 <= quantity <= 10 else None), distinct
    return None, distinct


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
    minimum, maximum, target, price_error = parse_prices(text)
    wanted, excluded, replacement, conflicts = parse_brands(text, brands)
    quantity, distinct = parse_quantity(words_to_numbers(text.casefold()))
    return {"preference": parse_preference(text), "price_min": minimum, "price_max": maximum, "price_target": target,
            "price_error": price_error, "brand_conflicts": conflicts,
            "price_strict": bool(maximum is not None and not re.search(r"\b(?:between|from)\b", text.casefold())
                                 and re.search(r"\b(?:%s)\b" % STRICT_MAX, text.casefold())),
            "brands": wanted, "excluded_brands": excluded, "brand_replacement": replacement,
            "quantity": quantity, "distinct": distinct, "comparative": parse_comparative(text),
            "total": bool(re.search(r"\b(?:total|altogether|in all|combined|overall)\b", text.casefold())),
            "refinement": is_refinement(text)}


FOREIGN = {"usd": "USD", "$": "USD", "dollar": "USD", "dollars": "USD", "eur": "EUR", "€": "EUR", "euro": "EUR", "euros": "EUR"}


def parse_foreign_amount(text):
    """Return (currency, amount, matched_text) for "$100", "100 USD", "€50" or "50 euros"; else None.

    Only US dollars and euros are offered a conversion; other currencies are asked for in rupees.
    """
    lowered = text.casefold()
    before = re.search(r"(\$|€|\busd\b|\beur\b)\s*(\d[\d,]*(?:\.\d+)?)", lowered)
    after = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(usd|eur|dollars?|euros?)\b", lowered)
    if before:
        currency, number, span = FOREIGN[before.group(1)], before.group(2), before.span()
    elif after:
        currency, number, span = FOREIGN[after.group(2)], after.group(1), after.span()
    else:
        return None
    amount = float(number.replace(",", ""))
    if amount <= 0:
        return None
    return currency, amount, text[span[0]:span[1]]


PRICE_WORDS = (r"\b(?:under|below|less than|cheaper than|lower than|up ?to|within|at most|max(?:imum)?|no more than|not more than|"
               r"budget(?: of| is)?|for|above|over|more than|at least|minimum|starting from|around|about|between|and|to|but|only|"
               r"no|not|except|without|price|priced|rs\.?|inr|rupees?|usd|eur|dollars?|euros?|lakhs?|crores?|k|thousand|minus)\b")


def product_words(text, brands=()):
    """The product part of a message with prices, limits and brand names removed: "phone under -500" -> "phone"."""
    lowered = words_to_numbers(text.casefold())
    for brand in brands:
        lowered = re.sub(r"(?<![a-z0-9])" + re.escape(brand.casefold()) + r"(?![a-z0-9])", " ", lowered)
    lowered = re.sub(r"[$€£¥₹]|-?\d[\d,.]*(?:e[+-]?\d+)?", " ", lowered)
    lowered = re.sub(PRICE_WORDS, " ", lowered)
    return " ".join(re.findall(r"[a-z][a-z'-]*", lowered))
