"""Find in-stock products using catalog text, not generated price text.

Matching rules (why they look like this):
- Words are normalised (lower case, simple plural folding, a few synonyms) so "gifts",
  "mice" and "earphones" find "gift", "mouse" and "earbuds".
- Filler words that customers and the model add ("ideas", "combo", "something") are ignored,
  because requiring them made correct products disappear.
- A product must contain every remaining word. If nothing does, products containing most of
  the words are returned with a lower relevance, so the caller can still show options and
  label them as near matches.
"""
import math
import re

STOP_WORDS = {"a", "an", "and", "for", "in", "the", "with", "under", "price", "rs", "inr", "rupees", "available", "stock",
              "of", "to", "my", "me", "i", "on", "or", "at", "from", "by", "is", "it", "that", "this", "below", "above",
              "around", "about", "upto", "up"}
# Words that describe the shopping intent rather than the product; matching on them hides real products.
FILLER_WORDS = {"gift", "idea", "combo", "set", "pair", "item", "something", "good", "best", "nice", "cheap", "budget",
                "new", "buy", "find", "want", "need", "some", "product", "stuff", "thing", "one", "latest", "option",
                "recommend", "suggest", "show", "get", "please", "great", "quality", "affordable", "top", "popular",
                "someone", "person", "family", "friend", "kid", "child", "children", "boy", "girl", "men", "women",
                "him", "her", "mom", "mother", "dad", "father", "wife", "husband", "brother", "sister", "home", "use",
                "daily", "everyday", "piece", "unit", "worth", "within", "rupee", "lakh", "k",
                # Ranking words: they decide the order of results, not which products match.
                "cheapest", "cheaper", "inexpensive", "economical", "premium", "luxury", "luxurious", "highest",
                "higher", "rated", "rating", "discount", "discounted", "maximum", "max", "value", "money", "deal",
                "sale", "saving", "lowest", "low", "cost", "better", "more", "different", "distinct", "total",
                "recommendation", "alternative", "similar", "same", "else", "another", "other", "kit", "starter",
                "setup", "routine", "pack", "high", "end", "flagship"}
SYNONYMS = {
    "mice": "mouse", "earphone": "earbuds", "earbud": "earbuds", "bud": "buds", "tws": "earbuds", "headset": "headphones",
    "headphone": "headphones", "smartwatches": "smartwatch", "television": "tv", "mobile": "phone", "smartphone": "phone",
    "refrigerator": "fridge", "sneaker": "shoe", "sneakers": "shoe", "shoes": "shoe", "notebook": "laptop",
    "xmas": "christmas", "chocolates": "chocolate", "powerbank": "power", "charging": "charger",
}


def normalise(word):
    """Fold a word to a comparable form: synonyms first, then simple English plurals."""
    word = SYNONYMS.get(word, word)
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith(("ches", "shes", "xes", "sses")):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "buds")):
        word = word[:-1]
    return SYNONYMS.get(word, word)


def tokens(text):
    """Meaningful, normalised words. Pure numbers are dropped so prices never act as search terms."""
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    # Amounts such as "20k" or "1lakh" are prices, not product words.
    return {normalise(w) for w in words if w not in STOP_WORDS and not w.isdigit()
            and not re.fullmatch(r"\d+(?:k|l|lakh|lakhs|lac|rs|inr)", w)} - STOP_WORDS


def query_tokens(text):
    """Product-describing words of a query (filler words removed)."""
    return tokens(text) - FILLER_WORDS


# Words for where or why a product is used. "keyboard for work" should still find keyboards
# when no keyboard mentions work, so they are dropped if keeping them finds nothing.
CONTEXT_WORDS = {"work", "office", "school", "college", "study", "travel", "desk"}
# Some product words have a specialised sense: a "keyboard" can be a computer keyboard or a
# musical one. The catalog marks the specialised sense in the product's own type ("Portable
# musical keyboard"), and such products are offered only when the customer asks for that sense
# or nothing else matches.
SPECIALISED_SENSES = {"musical": {"music", "musical", "piano", "instrument", "synthesizer", "synth"}}

SEARCH_FIELDS = ("title", "description", "features", "brand", "keywords", "category")


def product_tokens(product):
    return set().union(*(tokens(product.get(field, "")) for field in SEARCH_FIELDS))


def search_products(products, query, category=None):
    """Return (product, relevance) pairs for in-stock products.

    Relevance: 2 + title overlap for products containing every query word; 1 for near matches
    containing at least 60% of the words (only used when no product contains all of them).
    """
    words = query_tokens(query)
    if not words:
        return []
    exact, near = _match(products, words, category)
    if not exact and words & CONTEXT_WORDS and words - CONTEXT_WORDS:
        exact, near = _match(products, words - CONTEXT_WORDS, category)
    return _prefer_requested_sense(exact, words) or near


def _prefer_requested_sense(matches, words):
    """Drop specialised-sense products (musical keyboards) unless the query asks for that sense."""
    for marker, sense_words in SPECIALISED_SENSES.items():
        if words & sense_words:
            continue
        general = [(p, r) for p, r in matches if marker not in tokens(p.get("features", ""))]
        if general:
            matches = general
    return matches


def _match(products, words, category):
    exact, near = [], []
    need = max(1, math.ceil(len(words) * 0.6))
    for product in products:
        if product.get("stock_quantity", 0) <= 0 or (category and product.get("category") != category):
            continue
        searchable = product_tokens(product)
        hits = words & searchable
        if hits == words:
            exact.append((product, 2 + len(words & tokens(product.get("title", "")))))
        elif len(words) >= 2 and len(hits) >= need:
            near.append((product, 1))
    return exact, near


def infer_category(text, categories):
    """Map a query or the model's category hint to one catalog category, or None."""
    words = tokens(text)
    if not words:
        return None
    best, best_score = None, 0
    for category in categories:
        score = len(words & tokens(category))
        if score > best_score:
            best, best_score = category, score
    return best
