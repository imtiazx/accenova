"""Keep the agent's answers grounded in what the catalog file actually records.

Three checks, all driven by the catalog data rather than per-product rules:

* named_out_of_stock(): the customer named a specific product (its title, or a keyword that no
  in-stock product shares, such as "PS5") and that product has stock 0. The reply says it is out
  of stock, shows it for reference only, and lists similar in-stock products separately.
* ground_attributes(): the customer asked for a detail such as RAM, water resistance, size,
  colour, energy rating, longevity or room size. When no candidate product's own text mentions
  it, the agent says so instead of implying a match, and the detail is not used as a filter.
  Brand names never count as evidence ("Red Tape" is not a red shoe).
* claim_caveat(): requests for medical or guaranteed outcomes ("cures acne", "guarantees 10kg
  weight loss") get a plain caveat; the catalog has no evidence for such claims.
"""
import re

from backend.catalog.repository import load_catalog

GENERIC = {"phone", "mobile", "smartphone", "android", "laptop", "watch", "smart", "shoes", "shoe", "gaming", "console",
           "headphones", "earbuds", "hair", "dryer", "premium", "flagship", "wireless", "the", "and", "for", "with", "pro", "plus",
           "max", "mini", "slim", "lite", "new", "edition"}


def words(text):
    return re.findall(r"[a-z0-9]+", str(text).casefold().replace("-", " "))


def phrase_in(phrase, text):
    return bool(phrase) and re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text) is not None


def primary_type(product):
    """The product's own type from its keywords ("gaming console", "premium hair dryer")."""
    segments = [x.strip() for x in str(product.get("keywords", "")).split("|")]
    category = str(product.get("category", "")).casefold()
    if category in segments and segments.index(category) > 0:
        return segments[segments.index(category) - 1]
    return ""


def own_text(product):
    """Title, description and features with the brand name removed: what the product itself claims."""
    text = " ".join(str(product.get(k, "")) for k in ("title", "description", "features")).casefold().replace("-", " ")
    brand = str(product.get("brand", "")).casefold().replace("-", " ")
    return re.sub(r"(?<![a-z0-9])" + re.escape(brand) + r"(?![a-z0-9])", " ", text) if brand else text


def named_phrases(product, in_stock_text):
    """Phrases that name this product and no in-stock product: full title, title without brand, rare keywords."""
    title = " ".join(words(product["title"]))
    brand = " ".join(words(product.get("brand", "")))
    candidates = {title, title.replace(brand, "", 1).strip() if brand else title}
    for segment in str(product.get("keywords", "")).split("|"):
        segment = " ".join(words(segment))
        if segment and segment != brand and segment != primary_type(product) and not set(segment.split()) <= GENERIC:
            candidates.add(segment)
    return [c for c in candidates if c and len(c) >= 3 and not set(c.split()) <= GENERIC
            and not any(phrase_in(c, text) for text in in_stock_text)]


def named_out_of_stock(message, products=None):
    """The out-of-stock product the message names, or None."""
    products = products or load_catalog()
    text = " ".join(words(message))
    in_stock_text = [" ".join(words(" ".join(str(p.get(k, "")) for k in ("title", "keywords")))) for p in products if p["stock_quantity"] > 0]
    best = None
    for product in products:
        if product["stock_quantity"] > 0:
            continue
        if phrase_in(product["product_id"].casefold(), message.casefold()):
            return product   # named by its catalog ID
        for phrase in named_phrases(product, in_stock_text):
            if phrase_in(phrase, text) and (best is None or len(phrase) > best[1]):
                best = (product, len(phrase))
    return best[0] if best else None


def out_of_stock_reply(product, available_budget, products=None):
    """Say plainly that the named product is out of stock; similar in-stock products are listed separately."""
    from backend.services.agent_replies import plural
    from backend.services.shopping_session import catalog_family
    products = products or load_catalog()
    kind = catalog_family(product)
    same = [p for p in products if p["stock_quantity"] > 0 and p["product_id"] != product["product_id"]
            and ((kind and catalog_family(p) == kind) or (not kind and primary_type(p) == primary_type(product)))]
    if not same:
        # No shared product family: use in-stock products in the same category whose type or title
        # shares a word with this one's type ("premium hair dryer" -> other dryers), if any.
        type_words = set(words(primary_type(product))) - GENERIC - {"premium", "smart"}
        same = [p for p in products if p["stock_quantity"] > 0 and p["category"] == product["category"]
                and type_words & set(words(primary_type(p) + " " + p["title"]))]
    alternatives = sorted(same, key=lambda p: (p["sale_price_inr"] > available_budget, abs(p["sale_price_inr"] - product["sale_price_inr"])))[:3]
    label = kind or primary_type(product) or "product"
    message = f"Sorry, the {product['title']} is out of stock right now, so I can't add it to your cart."
    choices = []
    if alternatives:
        message += f" Here are similar {plural(label)} that are in stock, shown separately so you can decide."
        # Round range ends (₹1,000 steps) so the follow-up reads like a person typed it.
        low = min(p["sale_price_inr"] for p in alternatives) // 1000 * 1000
        high = -(-max(p["sale_price_inr"] for p in alternatives) // 1000) * 1000
        choices.append({"label": f"Show in-stock {plural(label)} like these", "send": f"{label} between ₹{low} and ₹{high}"})
    else:
        message += f" I don't have anything similar in stock at the moment."
        choices.append({"label": f"Browse {product['category']}", "send": f"best {product['category']}"})
    choices.append({"label": "Something else", "focus": True})
    reference = [{"product_id": product["product_id"], "title": product["title"], "quantity": 1, "unit_price_inr": product["sale_price_inr"],
                  "calculation": ["Stock: 0, out of stock", f"Catalog price when available: ₹{product['sale_price_inr']:,}"]}]
    return {"status": "out_of_stock", "message": message, "items": [], "over_limit_items": reference,
            "reference_title": "out of stock, not added",
            "alternatives_reference": [{"product_id": p["product_id"], "title": p["title"], "unit_price_inr": p["sale_price_inr"],
                                        "within_budget": p["sale_price_inr"] <= available_budget} for p in alternatives],
            "choices": choices, "limit_source": "stock",
            "events": [{"event": "OUT_OF_STOCK", "product_id": product["product_id"]}]}


COLOURS = ("red|blue|green|black|white|grey|gray|pink|purple|yellow|orange|brown|beige|navy|maroon|silver|gold|golden|"
           "rose gold|teal|violet|cream|khaki|olive")
ATTRIBUTES = [
    ("RAM", r"\b\d+\s?gb\s*(?:of\s+)?ram\b|\bram\b"),
    ("water resistance", r"\bwater[- ]?proof\b|\bwater[- ]?resistant\b|\bwater resistance\b|\bip\s?x?\d{1,2}\b|\bsweat[- ]?proof\b"),
    ("size", r"\b(?:shoe\s+)?size\s*(?:uk|us|eu)?\s*\d+(?:\.\d)?\b|\b(?:uk|us|eu)\s?\d{1,2}(?:\.\d)?\b"),
    ("colour", r"\b(?:%s)\b" % COLOURS),
    ("energy rating", r"\b\d\s?[- ]?star(?:\s+energy|\s+rated|\s+rating|\s+bee)\b|\benergy[- ](?:rating|efficient|efficiency|star)\b|\bbee\b"),
    ("longevity", r"\blasts?\s+(?:for\s+)?\d+\s*(?:hours?|hrs?|days?|years?)\b|\blong[- ]lasting\b|\b\d+\s*(?:hours?|hrs?)\s+(?:of\s+)?(?:battery|backup|wear)\b"),
    ("room size", r"\b\d+\s*(?:sq\.?\s?ft\.?|sqft|square\s+feet|sq\.?\s?m)\b|\broom size\b"),
]
CLAIMS = re.compile(r"\b(?:cures?|curing|treats?|treating|heals?|healing|guarantee[sd]?|clinically proven|weight loss|lose\s+\d+\s?kg|"
                    r"lose weight|burn(?:s)? fat|fat loss|medical|medicinal|therapy)\b")


def ground_attributes(message, pool):
    """Return (supported, unsupported): attribute phrases some candidate's own text has, and those none has.

    Each entry is (attribute name, phrase as written). Only unsupported phrases are disclosed and
    removed from filtering; supported ones may filter, because the catalog actually records them.
    """
    text = " ".join(words(message))
    texts = [" ".join(words(own_text(p))) for p in pool]
    supported, unsupported = [], []
    for name, pattern in ATTRIBUTES:
        match = re.search(pattern, text)
        if not match:
            continue
        phrase = match.group(0)
        needed = [w for w in phrase.split() if w not in {"of", "for", "size", "shoe"}]
        evidence = [t for t in texts if all(phrase_in(w, t) for w in needed)]
        (supported if evidence else unsupported).append((name, phrase))
    return supported, unsupported


def disclosure(unsupported):
    if not unsupported:
        return ""
    names = ", ".join(sorted({name for name, _ in unsupported}))
    asked = ", ".join(f"\"{phrase}\"" for _, phrase in unsupported)
    return (f" Heads up: this catalog doesn't record {names} for these products, so I can't confirm {asked}. "
            "I've matched everything else you asked; please check the product details before you buy.")


SKIN = re.compile(r"\b(?:acne|pimples?|skin|eczema|rash|dandruff|hair ?fall|hair loss)\b")
WEIGHT = re.compile(r"\b(?:weight|fat|kg|slim|obesity)\b")


def claim_reply(message):
    """When a medical or guaranteed-outcome request finds nothing: an honest answer and a safe next step."""
    lowered = message.casefold()
    if SKIN.search(lowered):
        return ("Honest answer: no product here can promise a cure, and none of our product descriptions claim to treat that. "
                "For a skin or hair concern, a dermatologist is the best first stop. I can show you everyday care products if that helps.",
                [{"label": "Show everyday skincare", "send": "skincare routine"}])
    if WEIGHT.search(lowered):
        return ("Honest answer: no product can guarantee weight loss, and our catalog doesn't record results like that. "
                "Exercise equipment can help as part of a routine; a doctor or trainer can advise what suits you.",
                [{"label": "Show home fitness equipment", "send": "home gym"}])
    return ("Honest answer: I can't promise medical results or guaranteed outcomes, and the catalog has no evidence for them. "
            "Tell me the kind of product you're after and I'll show options.", [])


def claim_caveat(message):
    if not CLAIMS.search(message.casefold()):
        return ""
    return (" One honest note: I can't promise medical results, cures or guaranteed outcomes such as weight loss. "
            "The catalog lists product descriptions only, not proven effects, so please treat these as general options.")


def strip_phrases(text, phrases):
    for phrase in phrases:
        text = re.sub(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()
