"""Maintain compact shopping context and retrieve catalog-backed suggestions."""
import re

from backend.catalog.repository import load_catalog
from backend.catalog.search import product_tokens, query_tokens, tokens

FAMILIES = {
    "earbuds": ("earbud", "earbuds", "buds", "tws", "earphone", "earphones"),
    "headphones": ("headphone", "headphones", "headset"),
    "speaker": ("speaker", "speakers"),
    "watch": ("smartwatch", "watch", "wristwatch"),
    "phone": ("phone", "smartphone", "mobile"),
    "laptop": ("laptop", "notebook"),
    "shoes": ("shoe", "shoes", "sneaker", "sneakers", "footwear", "clog", "clogs"),
    "tv": ("tv", "television"),
    "fridge": ("fridge", "refrigerator"),
}
RELATED = {"earbuds": "headphones", "headphones": "earbuds"}


def family(text):
    words = tokens(text)
    return next((name for name, synonyms in FAMILIES.items() if words.intersection(synonyms)), None)


def item_family(query):
    """Family of a product query, judged by its last product word (the head noun).

    "laptop backpack" is a backpack and "phone case" is a case, not a laptop or a phone.
    """
    words = [w for w in re.findall(r"[a-z0-9]+", str(query).lower()) if query_tokens(w)]
    return family(words[-1]) if words else None


def catalog_family(product):
    """Family of a catalog product, from its primary type and its title.

    The catalog keywords list the product's own type just before its category
    ("usb-c charging cable", "android smartphone"). Matching on descriptions instead made a
    cable that mentions "phone charging" count as a phone.
    """
    segments = [x.strip() for x in str(product.get("keywords", "")).split("|")]
    category = str(product.get("category", "")).casefold()
    primary = segments[segments.index(category) - 1] if category in segments and segments.index(category) > 0 else ""
    return item_family(primary) or item_family(product.get("title", ""))


def starts_new_topic(previous, intent):
    """True when the customer asks for a different product rather than refining the last one.

    Without this, constraints from an earlier request (a brand, "wireless", a price cap, the
    product family) silently filtered unrelated later requests, e.g. "keyboard" returned earbuds.
    """
    if not previous:
        return False
    update = intent.get("update") or {}
    items = intent.get("requested_items") or []
    if not items or update.get("cart_reference", "none") != "none":
        return False
    if len(items) > 1:
        return True
    query = items[0]["query"]
    new_family = item_family(query)
    if new_family or previous.get("family"):
        return new_family != previous.get("family")
    return query_tokens(query) != query_tokens(previous.get("query", ""))


def update_session(previous, intent, message, cart):
    """Merge explicit changes and resolve cart lines using catalog prices only."""
    state = {} if starts_new_topic(previous, intent) else dict(previous or {})
    text = message.casefold()
    products = {p["product_id"]: p for p in load_catalog()}
    update = intent.get("update") or {}
    excluded = set(state.get("excluded_brands", []))
    excluded.update(x.casefold() for x in update.get("excluded_brands", []) if x and x.casefold() in text)
    for product in products.values():
        brand_name = product.get("brand", "")
        if brand_name and re.search(r"\b(?:not|no|exclude|except|without)\s+" + re.escape(brand_name.casefold()) + r"\b", text):
            excluded.add(brand_name.casefold())
    state["excluded_brands"] = sorted(excluded)
    # Keep only real attributes: the model sometimes repeats product names ("keyboard", "mouse")
    # as hard attributes, which then required every product to contain every name.
    product_words = set().union(*(query_tokens(i["query"]) for i in intent.get("requested_items") or [])) if intent.get("requested_items") else set()
    attributes = [x.strip().casefold() for x in update.get("hard_attributes", [])
                  if x.strip() and x.casefold() in text and not query_tokens(x) <= product_words]
    if attributes:
        state["hard_attributes"] = attributes
    state["cart"] = [{"product_id": line["product_id"], "quantity": line["quantity"],
                      "unit_price_inr": products[line["product_id"]]["sale_price_inr"]}
                     for line in cart if line["product_id"] in products and
                     0 < line["quantity"] <= products[line["product_id"]]["stock_quantity"]]
    reference = update.get("cart_reference", "none")
    if "remaining budget" in text or reference == "remaining":
        state["remaining_budget"] = True
    elif re.search(r"\b(under|below|around|about)\b", text):
        state.pop("remaining_budget", None)
    if reference in {"cheaper", "replace"} or re.search(r"\b(cheaper than this|replace (?:this|the))\b", text):
        matching = [line for line in state["cart"] if not family(message) or family(products[line["product_id"]]["title"]) == family(message)]
        state["reference_ambiguous"] = len(matching) != 1
        if len(matching) == 1:
            state["reference_product_id"] = matching[0]["product_id"]
            if reference == "cheaper" or "cheaper" in text:
                state["cheaper_than"] = matching[0]["unit_price_inr"]
            state["reference_family"] = family(products[matching[0]["product_id"]]["title"])
            state["replace_reference"] = reference == "replace" or "replace" in text
    elif family(message):
        state.pop("reference_ambiguous", None)
        state.pop("cheaper_than", None)
        state.pop("replace_reference", None)
    items = intent.get("requested_items", [])
    if items:
        item = items[0]
        # The item's own query decides the family; the full message may mention other products.
        new_family = item_family(item["query"])
        if new_family:
            state["family"] = new_family
            state["query"] = item["query"]
        elif update.get("cart_reference", "none") == "none":
            state.pop("family", None)
            state["query"] = item["query"]
        if item.get("brand_preference") and (item["brand_preference"].casefold() in text or not state.get("brand")):
            state["brand"] = item["brand_preference"]
            state["brand_hard"] = bool(update.get("brand_is_hard") or re.search(r"\b(must|only|exclusively)\b", text))
        if "quantity" not in state or re.search(r"\b\d+\s+(?:items?|pieces?|pairs?|units?)\b|\b(?:one|two|three|another)\b", text):
            state["quantity"] = item.get("quantity", 1)
    if re.search(r"price (?:does not|doesn't|doesnt) matter|no (?:price|budget) limit", text):
        state.pop("target_price", None)
        state.pop("budget_max", None)
        state.pop("cheaper_than", None)
    else:
        price = re.search(r"\b(around|about|approximately|roughly|under|below|up to|at most)\s*(?:rs\.?|inr|₹)?\s*([\d,]+)", text)
        if price:
            amount = int(price.group(2).replace(",", ""))
            if price.group(1) in {"around", "about", "approximately", "roughly"}:
                state["target_price"] = amount
                state.pop("budget_max", None)
            else:
                state["budget_max"] = amount
                state.pop("target_price", None)
        elif update.get("price_kind") in {"target", "maximum"} and update.get("price_inr") and str(update["price_inr"]) in text.replace(",", ""):
            key = "target_price" if update["price_kind"] == "target" else "budget_max"
            state[key] = update["price_inr"]
            state.pop("budget_max" if key == "target_price" else "target_price", None)
        elif update.get("price_kind") == "clear" and re.search(r"\b(price|budget)\b", text):
            state.pop("target_price", None)
            state.pop("budget_max", None)
    if not state.get("family") and state.get("reference_family"):
        state["family"] = state["reference_family"]
        state["query"] = state["reference_family"]
    state["preference"] = intent.get("preference", "best_value")
    return state


def recommend_session(state, configured_budget, preference, categories, candidate_limit=5, include_relaxed=False):
    """Return ranked, in-stock products and explain each relaxed preference."""
    events = [{"event": "INTENT_UPDATED"}]
    if state.get("reference_ambiguous"):
        return {"status": "clarification", "message": "Which cart item should I use as the reference?", "items": [], "events": events + [{"event": "CLARIFICATION_REQUIRED"}]}
    query = state.get("query")
    requested_family = state.get("family")
    if not query or not requested_family:
        return {"status": "clarification", "message": "What kind of product are you looking for?", "items": [], "events": events + [{"event": "CLARIFICATION_REQUIRED"}]}
    quantity = state.get("quantity", 1)
    brand = state.get("brand")
    hard_max = min(configured_budget, state.get("budget_max", configured_budget))
    if state.get("remaining_budget"):
        hard_max = max(0, hard_max - sum(x["unit_price_inr"] * x["quantity"] for x in state.get("cart", [])))
    products = load_catalog()
    def matches(p, wanted_family):
        return catalog_family(p) == wanted_family
    def candidates(product_family, check_brand):
        return [p for p in products if p["stock_quantity"] >= quantity and p["sale_price_inr"] * quantity <= hard_max
                and (not state.get("cheaper_than") or p["sale_price_inr"] < state["cheaper_than"])
                and (not categories or p["category"] in categories)
                and p.get("brand", "").casefold() not in state.get("excluded_brands", [])
                and all(tokens(attribute) <= tokens(" ".join(str(p.get(k, "")) for k in ("title", "description", "features", "keywords"))) for attribute in state.get("hard_attributes", []))
                and matches(p, product_family) and (not check_brand or not brand or p["brand"].casefold() == brand.casefold())]

    # Words in the request beyond the product family ("noise cancelling", "case") narrow the
    # results when some product has them; otherwise the family match alone is used.
    # "smartwatch" must stay a smartwatch even though the family also covers analog watches.
    extra_words = query_tokens(query) - {requested_family}

    def refined(product_family, check_brand):
        found = candidates(product_family, check_brand)
        if extra_words:
            narrowed = [p for p in found if extra_words <= product_tokens(p)]
            return narrowed or found
        return found
    target = state.get("target_price")
    stages = [(requested_family, True), (RELATED.get(requested_family), True), (requested_family, False)]
    selected = []
    for index, (product_family, check_brand) in enumerate(stages):
        if not product_family or (not check_brand and (not brand or state.get("brand_hard"))):
            continue
        stage_matches = refined(product_family, check_brand)
        events.append({"event": "CATALOG_SEARCH", "stage": index, "candidate_count": len(stage_matches)})
        if stage_matches:
            seen = {p["product_id"] for p, _ in selected}
            selected.extend((p, index) for p in stage_matches if p["product_id"] not in seen)
            if not include_relaxed:
                break
            continue
        events.append({"event": "EXACT_MATCH_EMPTY", "stage": index})
    if not selected:
        return {"status": "clarification", "message": "I could not find an in-stock match within your limits. Try a different product or adjust your preferences.", "items": [], "events": events}
    score_field = {"best_value": "value_score", "premium_quality": "premium_score", "highest_rated": "adjusted_rating", "maximum_savings": "discount_pct"}.get(preference, "value_score")
    selected.sort(key=lambda pair: (pair[1], abs(pair[0]["sale_price_inr"] - target) if target else 0, -pair[0].get(score_field, 0), -pair[0].get("savings_inr", 0), pair[0]["product_id"]))
    lines = []
    for p, stage in selected[:candidate_limit]:
        relaxed = []
        if target and p["sale_price_inr"] != target:
            diff = p["sale_price_inr"] - target
            relaxed.append({"field": "target_price", "requested": target, "actual": p["sale_price_inr"], "explanation": f"₹{abs(diff):,} {'above' if diff > 0 else 'below'} your target"})
        if stage == 1:
            relaxed.append({"field": "product_type", "requested": requested_family, "actual": RELATED[requested_family], "explanation": "Related product type"})
        if stage == 2:
            relaxed.append({"field": "brand", "requested": brand, "actual": p["brand"], "explanation": "Different brand"})
        lines.append({"product_id": p["product_id"], "title": p["title"], "quantity": quantity, "unit_price_inr": p["sale_price_inr"], "stock_quantity": p["stock_quantity"], "match_type": "ALTERNATIVE" if stage == 2 else "NEAR_MATCH" if relaxed else "EXACT_MATCH", "relaxed_constraints": relaxed})
    review = bool(state.get("replace_reference")) or any(line["relaxed_constraints"] for line in lines)
    if review:
        events.extend({"event": "CONSTRAINT_RELAXED", "field": c["field"]} for line in lines for c in line["relaxed_constraints"])
        events.append({"event": "USER_CONFIRMATION_REQUIRED"})
    events.append({"event": "CANDIDATES_RANKED", "candidate_count": len(lines), "product_ids": [x["product_id"] for x in lines]})
    message = "Here are options to review. Your existing cart item has not been replaced." if state.get("replace_reference") else "Here are some catalog matches. Please review any differences before adding them." if review else "Here are some catalog matches for your review."
    return {"status": "ready", "message": message, "items": lines, "budget_inr": hard_max, "confirmation_required": review, "events": events}
