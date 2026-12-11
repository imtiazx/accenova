"""Maintain compact shopping context and retrieve catalog-backed suggestions."""
import re

from backend.catalog.repository import load_catalog
from backend.catalog.search import product_tokens, query_tokens, tokens
from backend.services.request_parser import parse_message

FAMILIES = {
    "earbuds": ("earbud", "earbuds", "buds", "tws", "earphone", "earphones", "airpods"),
    "headphones": ("headphone", "headphones", "headset"),
    "speaker": ("speaker", "speakers"),
    "watch": ("smartwatch", "watch", "wristwatch"),
    "phone": ("phone", "smartphone", "mobile", "iphone"),
    "laptop": ("laptop", "notebook", "macbook"),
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


TRANSIENT = ("cheaper_than", "rating_above", "premium_above", "exclude_ids", "comparative",
             "reference_ambiguous", "replace_reference", "reference_product_id")


def names_its_own_product(message, intent):
    """True when the message itself names the product, e.g. "best running shoes under 5000"."""
    words = query_tokens(message)
    return any(words & query_tokens(item["query"]) for item in intent.get("requested_items") or [])


def update_session(previous, intent, message, cart):
    """Merge explicit changes and resolve cart lines using catalog prices only.

    A message that names a product and is not phrased as a change ("same but", "cheaper",
    "other options") starts a fresh search, so filters from earlier turns never leak in.
    """
    products = {p["product_id"]: p for p in load_catalog()}
    parsed = parse_message(message, {p.get("brand", "") for p in products.values()})
    update = intent.get("update") or {}
    fresh = starts_new_topic(previous, intent) or (
        bool(previous) and names_its_own_product(message, intent) and not parsed["refinement"]
        and update.get("cart_reference", "none") == "none")
    state = {} if fresh else dict(previous or {})
    last_top = state.get("last_top")   # the product currently being compared against
    for key in TRANSIENT:
        state.pop(key, None)
    text = message.casefold()
    excluded = set(state.get("excluded_brands", []))
    excluded.update(x.casefold() for x in update.get("excluded_brands", []) if x and x.casefold() in text)
    excluded.update(parsed["excluded_brands"])
    state["excluded_brands"] = sorted(excluded)
    # Keep only real attributes: the model sometimes repeats product names ("keyboard", "mouse")
    # as hard attributes, which then required every product to contain every name.
    product_words = set().union(*(query_tokens(i["query"]) for i in intent.get("requested_items") or [])) if intent.get("requested_items") else set()
    attributes = [x.strip().casefold() for x in update.get("hard_attributes", [])
                  if x.strip() and x.casefold() in text and not query_tokens(x) <= product_words
                  and not re.search(r"\d|₹|\b(?:rs|inr|rupees?|under|below|above|budget|price|lakh|cheap|premium)\b", x.casefold())]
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
    comparative = parsed["comparative"]
    if comparative and last_top in products and not re.search(r"\b(?:this|in my cart)\b", text):
        # "something cheaper / better rated / more premium / alternatives" compare with the
        # product shown first last time, not with whatever happens to be in the cart.
        top = products[last_top]
        state["comparative"] = comparative
        if comparative == "cheaper":
            state["cheaper_than"] = top["sale_price_inr"]
        elif comparative == "better_rated":
            state["rating_above"] = top["adjusted_rating"]
        elif comparative == "more_premium":
            state["premium_above"] = top["premium_score"]
        elif comparative == "alternatives":
            state["exclude_ids"] = list(state.get("last_shown", []))
    elif reference in {"cheaper", "replace"} or re.search(r"\b(cheaper than this|replace (?:this|the))\b", text):
        matching = [line for line in state["cart"] if not family(message) or family(products[line["product_id"]]["title"]) == family(message)]
        state["reference_ambiguous"] = len(matching) != 1
        if len(matching) == 1:
            state["reference_product_id"] = matching[0]["product_id"]
            if reference == "cheaper" or "cheaper" in text:
                state["cheaper_than"] = matching[0]["unit_price_inr"]
            state["reference_family"] = family(products[matching[0]["product_id"]]["title"])
            state["replace_reference"] = reference == "replace" or "replace" in text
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
        state["category_hint"] = item.get("category_hint")
        if item.get("brand_preference") and (item["brand_preference"].casefold() in text or not state.get("brand")):
            state["brand"] = item["brand_preference"]
            state["brand_hard"] = bool(update.get("brand_is_hard") or re.search(r"\b(must|only|exclusively)\b", text))
        if "quantity" not in state or re.search(r"\b\d+\s+(?:items?|pieces?|pairs?|units?)\b|\b(?:one|two|three|another)\b", text):
            # A count is taken from the customer's own words (parsed below), never from the model
            # alone: "Pixel 9 Pro" once became 9 phones at 9 × the price.
            state["quantity"] = 1
    # Brands named in the message decide the brand filter; "Nike or Adidas" accepts either.
    if parsed["brands"]:
        state["brands"] = parsed["brands"]
        state["brand"] = parsed["brands"][0] if len(parsed["brands"]) == 1 else None
        state["brand_hard"] = len(parsed["brands"]) > 1 or bool(re.search(r"\b(must|only|exclusively)\b", text)) or bool(parsed["brand_replacement"])
    elif state.get("brand") and state["brand"].casefold() not in text and fresh:
        state.pop("brand", None)
    state["brands"] = [b for b in state.get("brands", []) if b.casefold() not in excluded]
    if parsed["quantity"]:
        state["quantity"] = parsed["quantity"]
    state["distinct"] = bool(parsed["distinct"] and state.get("quantity", 1) > 1)
    if re.search(r"price (?:does not|doesn't|doesnt) matter|no (?:price|budget) limit", text):
        for key in ("target_price", "budget_max", "budget_min", "cheaper_than"):
            state.pop(key, None)
    elif parsed["price_min"] or parsed["price_max"] or parsed["price_target"]:
        for key in ("target_price", "budget_max", "budget_min", "budget_strict"):
            state.pop(key, None)
        if parsed["price_target"]:
            state["target_price"] = parsed["price_target"]
        if parsed["price_max"]:
            state["budget_max"] = parsed["price_max"]
            state["budget_strict"] = parsed["price_strict"]   # "below 7999" is stored as 7998; say it as written
        if parsed["price_min"]:
            state["budget_min"] = parsed["price_min"]
        state["price_is_total"] = parsed["total"]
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
    state["turn_refines"] = bool(comparative or parsed["price_min"] or parsed["price_max"] or parsed["price_target"]
                                 or parsed["brands"] or parsed["excluded_brands"] or parsed["preference"])
    # Ranking: words in this message win; otherwise keep the earlier choice for a refinement.
    model_preference = intent.get("preference")
    if parsed["preference"]:
        state["preference"] = parsed["preference"]
    elif model_preference and model_preference != "best_value":
        state["preference"] = model_preference
    elif fresh or not previous:
        state.pop("preference", None)
    return state


SCORE_FIELDS = {"best_value": "value_score", "premium_quality": "premium_score",
                "highest_rated": "adjusted_rating", "maximum_savings": "discount_pct"}
RANKING_RULES = {
    "best_value": "Highest catalog value score first (0 to 100, higher is better), then larger rupee savings.",
    "premium_quality": "Highest catalog premium score first (0 to 100), then higher adjusted rating.",
    "highest_rated": "Highest adjusted rating first (rating weighted by verified review count), then more reviews.",
    "maximum_savings": "Largest discount percentage first, then larger rupee savings.",
    "lowest_price": "Lowest sale price first, then higher value score.",
}
PREFERENCE_LABELS = {"best_value": "best value", "premium_quality": "premium quality", "highest_rated": "highest rated",
                     "maximum_savings": "maximum discount", "lowest_price": "lowest price"}


def rank_key(product, preference, target=None):
    """Sort key for one product: lower sorts first. Shared by search, bundles and explanations."""
    closeness = abs(product["sale_price_inr"] - target) if target else 0
    if preference == "lowest_price":
        return (closeness, product["sale_price_inr"], -product.get("value_score", 0), product["product_id"])
    if preference == "maximum_savings":
        return (closeness, -product.get("discount_pct", 0), -product.get("savings_inr", 0), product["product_id"])
    if preference == "highest_rated":
        return (closeness, -product.get("adjusted_rating", 0), -product.get("verified_rating_count", 0), product["product_id"])
    if preference == "premium_quality":
        return (closeness, -product.get("premium_score", 0), -product.get("adjusted_rating", 0), product["product_id"])
    return (closeness, -product.get("value_score", 0), -product.get("savings_inr", 0), product["product_id"])


def product_reason(product, preference, with_saving=False):
    """One customer-facing line on why this product ranks where it does."""
    saving = product.get("savings_inr", 0)
    save_text = f", you save ₹{saving:,}" if with_saving and saving >= 1 else ""
    if preference == "maximum_savings":
        return f"{product.get('discount_pct', 0):.0f}% off, you save ₹{saving:,}"
    if preference == "lowest_price":
        return f"₹{product['sale_price_inr']:,}{save_text}" if with_saving else ""
    if preference == "highest_rated":
        return f"rated {product.get('rating')} from {product.get('verified_rating_count', 0):,} verified reviews{save_text}"
    if preference == "premium_quality":
        return f"premium score {product.get('premium_score', 0):.1f} of 100, {product.get('quality_tier', 'standard')} tier{save_text}"
    return f"value score {product.get('value_score', 0):.1f} of 100{save_text}"


def ranking_explanation(preference, ranked, target=None):
    """What the ? icon shows: the rule used and the top three candidates' numbers."""
    rule = RANKING_RULES[preference]
    if target:
        rule = f"Closest to your ₹{target:,} target first. Then: {rule[0].lower() + rule[1:]}"
    return {"preference": preference, "label": PREFERENCE_LABELS[preference], "rule": rule,
            "top": [{"product_id": p["product_id"], "title": p["title"], "price_inr": p["sale_price_inr"],
                     "value_score": round(p.get("value_score", 0), 1), "premium_score": round(p.get("premium_score", 0), 1),
                     "adjusted_rating": round(p.get("adjusted_rating", 0), 2), "discount_pct": round(p.get("discount_pct", 0)),
                     "savings_inr": p.get("savings_inr")} for p in ranked[:3]]}


def plural_noun(noun):
    return noun if noun.endswith("s") else noun + "s"


def target_window(target):
    """Prices counted as "around" a target: within 25% or ₹500, whichever is wider."""
    return max(500, round(target * 0.25))


def own_text(product):
    from backend.services.catalog_grounding import own_text as text_without_brand   # avoids a circular import
    return text_without_brand(product)


def recommend_session(state, configured_budget, preference, categories, candidate_limit=5, include_relaxed=False):
    """Return ranked, in-stock products and explain each relaxed preference."""
    from backend.services.recommendation_service import find_candidates  # avoids a circular import

    events = [{"event": "INTENT_UPDATED"}]
    if state.get("reference_ambiguous"):
        return {"status": "clarification", "message": "Which cart item should I use as the reference?", "items": [], "events": events + [{"event": "CLARIFICATION_REQUIRED"}]}
    query = state.get("query")
    requested_family = state.get("family")
    if not query:
        return {"status": "clarification", "message": "What kind of product are you looking for?", "items": [], "events": events + [{"event": "CLARIFICATION_REQUIRED"}]}
    preference = state.get("preference") or preference or "best_value"
    if preference not in RANKING_RULES:
        preference = "best_value"
    quantity = state.get("quantity", 1)
    brand = state.get("brand")
    brands = [b.casefold() for b in state.get("brands") or ([brand] if brand else [])]
    hard_max = min(configured_budget, state.get("budget_max", configured_budget))
    if state.get("remaining_budget"):
        # What is left of the configured budget after the cart; a stated price can only lower it.
        left = max(0, configured_budget - sum(x["unit_price_inr"] * x["quantity"] for x in state.get("cart", [])))
        hard_max = min(left, state.get("budget_max", left))
    # A stated total for several units ("2 pairs under 8000 total") limits the line, not each unit.
    unit_count = quantity if not state.get("distinct") else 1
    products = load_catalog()
    if requested_family:
        how = "EXACT_MATCH"
        pool = [p for p in products if catalog_family(p) == requested_family]
        related_pool = [p for p in products if RELATED.get(requested_family) and catalog_family(p) == RELATED[requested_family]]
    else:
        scored, how = find_candidates(products, {"query": query, "quantity": quantity, "category_hint": state.get("category_hint")},
                                      categories, state.get("excluded_brands", []))
        # Products containing every requested word outrank partial and category matches.
        pool = [p for p, r in scored if r >= 2] or [p for p, _ in scored]
        related_pool = []
    target = state.get("target_price")

    def eligible(p, check_brand):
        text = " ".join(str(p.get(k, "")) for k in ("title", "description", "features", "keywords"))
        return (p["stock_quantity"] >= quantity and p["sale_price_inr"] * unit_count <= hard_max
                and p["sale_price_inr"] >= state.get("budget_min", 0)
                and (not target or abs(p["sale_price_inr"] - target) <= target_window(target))
                and (not state.get("cheaper_than") or p["sale_price_inr"] < state["cheaper_than"])
                and (not state.get("rating_above") or p.get("adjusted_rating", 0) > state["rating_above"])
                and (not state.get("premium_above") or p.get("premium_score", 0) > state["premium_above"])
                and p["product_id"] not in state.get("exclude_ids", [])
                and (not categories or p["category"] in categories)
                and p.get("brand", "").casefold() not in state.get("excluded_brands", [])
                and all(tokens(attribute) <= tokens(own_text(p)) for attribute in state.get("hard_attributes", []))
                and (not check_brand or not brands or p["brand"].casefold() in brands))

    # Words in the request beyond the product family ("running", "noise cancelling") narrow
    # the results when some product has them; otherwise the family match alone is used.
    extra_words = query_tokens(query) - {requested_family} if requested_family else set()

    def refined(source, check_brand):
        found = [p for p in source if eligible(p, check_brand)]
        if extra_words:
            narrowed = [p for p in found if extra_words <= product_tokens(p)]
            # When the catalog sells this exact kind ("running" shoes), never fall back to other
            # kinds just because the price or a follow-up filtered them all out.
            if narrowed or any(extra_words <= product_tokens(p) for p in source):
                return narrowed
            return found
        return found
    stages = [(pool, True), (related_pool, True), (pool, False)]
    selected = []
    for index, (source, check_brand) in enumerate(stages):
        if not source or (not check_brand and (not brands or state.get("brand_hard"))):
            continue
        stage_matches = refined(source, check_brand)
        events.append({"event": "CATALOG_SEARCH", "stage": index, "candidate_count": len(stage_matches)})
        if stage_matches:
            seen = {p["product_id"] for p, _ in selected}
            selected.extend((p, index) for p in stage_matches if p["product_id"] not in seen)
            if not include_relaxed:
                break
            continue
        events.append({"event": "EXACT_MATCH_EMPTY", "stage": index})
    if not selected:
        message = (f"I searched every shelf, but nothing in stock matches \"{query}\" with these filters. "
                   "Could you loosen one of them, or describe the product another way?")
        # Say what the catalog does have, so the customer knows which limit to change.
        kind = [p for p in pool if p["stock_quantity"] >= quantity and p.get("brand", "").casefold() not in state.get("excluded_brands", [])
                and (not brands or p["brand"].casefold() in brands)]
        if extra_words and any(extra_words <= product_tokens(p) for p in kind):
            kind = [p for p in kind if extra_words <= product_tokens(p)]
        priced_out = kind and all(p["sale_price_inr"] * unit_count > hard_max for p in kind)
        if priced_out and not state.get("comparative") and not target:
            from backend.services.agent_replies import priced_out as priced_out_reply   # avoids a circular import
            noun = requested_family or query
            reply = priced_out_reply(state, query, kind, hard_max, configured_budget, unit_count, noun)
            if extra_words and requested_family and not state.get("_widened"):
                # "MacBook under 30000": offer other products of the same type that do fit.
                wider = recommend_session({**state, "query": requested_family, "_widened": True}, configured_budget, preference,
                                          categories, candidate_limit, include_relaxed)
                if wider.get("items"):
                    for line in wider["items"]:
                        line["relaxed_constraints"].append({"field": "product_match", "requested": query, "actual": line["title"],
                                                            "explanation": f"Not {query}, but within your limit"})
                        line["match_type"] = "NEAR_MATCH"
                    wider["message"] = (reply["message"].split(" Would you like")[0]
                                        + f" Meanwhile, here are other {plural_noun(requested_family)} within your limit, if you'd like to compare.")
                    wider["confirmation_required"] = True   # never auto-added: they are not what was asked for
                    for key in ("over_limit_items", "choices", "limit_source"):
                        wider[key] = reply[key]
                    wider["events"] = wider["events"] + reply["events"]
                    return wider
                reply["message"] += f" No other {requested_family} fits that limit either."
            reply["events"] = events + reply["events"]
            return reply
        if target:
            message = f"Nothing here lands close to ₹{target:,}. Want to try a range instead, like \"{query} between ₹{max(0, target - 2000):,} and ₹{target + 2000:,}\"?"
        elif state.get("comparative") == "alternatives":
            message = "That's everything we stock for this, I'm afraid. Want me to try a related product or a different brand?"
        elif state.get("comparative"):
            message = "The last suggestion is already the champion on that front. Nothing here beats it, so it may be your best pick!"
        return {"status": "clarification", "message": message, "items": [], "events": events}
    selected.sort(key=lambda pair: (pair[1],) + rank_key(pair[0], preference, target))
    if state.get("distinct") and quantity > 1:
        picked = []
        total = 0
        for p, stage in selected:   # cheapest-fit walk keeps the best-ranked distinct products that fit
            if len(picked) < quantity and total + p["sale_price_inr"] <= hard_max:
                picked.append((p, stage))
                total += p["sale_price_inr"]
        if len(picked) < quantity:
            return {"status": "insufficient_budget", "message": f"I could not find {quantity} different matching products within ₹{hard_max:,}.", "items": [], "events": events}
        selected, quantity = picked, 1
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
        if how != "EXACT_MATCH":
            relaxed.append({"field": "product_match", "requested": query, "actual": p["category"] if how == "CATEGORY_MATCH" else p["title"],
                            "explanation": "Closest catalog category" if how == "CATEGORY_MATCH" else "Matches most of your words"})
        lines.append({"product_id": p["product_id"], "title": p["title"], "quantity": quantity, "unit_price_inr": p["sale_price_inr"],
                      "stock_quantity": p["stock_quantity"], "reason": product_reason(p, preference),
                      "match_type": "ALTERNATIVE" if stage == 2 else "NEAR_MATCH" if relaxed else "EXACT_MATCH", "relaxed_constraints": relaxed})
    review = bool(state.get("replace_reference")) or any(line["relaxed_constraints"] for line in lines)
    if review:
        events.extend({"event": "CONSTRAINT_RELAXED", "field": c["field"]} for line in lines for c in line["relaxed_constraints"])
        events.append({"event": "USER_CONFIRMATION_REQUIRED"})
    events.append({"event": "CANDIDATES_RANKED", "candidate_count": len(lines), "product_ids": [x["product_id"] for x in lines], "preference": preference})
    top = selected[0][0]
    lead = f"Top pick for {PREFERENCE_LABELS[preference]}: {top['title']} ({product_reason(top, preference, with_saving=True)})."
    message = ("Here are options to review. Your existing cart item has not been replaced. " + lead) if state.get("replace_reference") else \
        (lead + " Please review any differences before adding.") if review else lead
    if state.get("distinct"):
        message = f"Here are {len(lines)} different options that fit ₹{hard_max:,} together. " + lead
    return {"status": "ready", "message": message, "items": lines, "budget_inr": hard_max, "confirmation_required": review,
            "is_bundle": bool(state.get("distinct")),
            "total_inr": sum(l["unit_price_inr"] * l["quantity"] for l in (lines if state.get("distinct") else lines[:1])),
            "ranking": ranking_explanation(preference, [p for p, _ in selected], target), "events": events}
