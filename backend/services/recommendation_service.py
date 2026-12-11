"""Build catalog-priced suggestions without granting checkout authority."""
import re

from backend.catalog.repository import load_catalog
from backend.catalog.search import infer_category, query_tokens, search_products
from backend.catalog.ranking import rank_products
from backend.services.request_parser import parse_message, parse_preference
from backend.services.agent_replies import plural, precheck
from backend.services.catalog_grounding import (claim_caveat, claim_reply, disclosure, ground_attributes, named_out_of_stock, out_of_stock_reply,
                                                phrase_in, strip_phrases, words)
from backend.services.shopping_session import catalog_family, item_family, recommend_session, update_session

MAX_AGENT_BUDGET = 200000   # ₹2,00,000 demo ceiling, matching the wallet budget maximum
ALTERNATIVES_SHOWN = 4


def find_candidates(products, item, categories=None, excluded_brands=()):
    """In-stock catalog candidates for one requested item, best first, and how they matched.

    Order of attempts: text search on the item; then, for broad requests such as
    "Christmas gifts", the catalog category named by the model's hint or the query.
    Customer filters (category selection, brand, excluded brands, quantity) always apply.
    """
    excluded = {b.casefold() for b in excluded_brands}

    def allowed(p):
        return (p["stock_quantity"] >= item["quantity"]
                and (not categories or p["category"] in categories)
                and p.get("brand", "").casefold() not in excluded
                and (not item.get("brand_preference") or item["brand_preference"].casefold() in p.get("brand", "").casefold()))

    matches = [(p, r) for p, r in search_products(products, item["query"]) if allowed(p)]
    how = "EXACT_MATCH" if any(r >= 2 for _, r in matches) else "NEAR_MATCH"
    if not matches:
        all_categories = sorted({p["category"] for p in products})
        category = infer_category(item.get("category_hint") or "", all_categories) or infer_category(item["query"], all_categories)
        if category:
            matches = [(p, 0) for p in products if p["category"] == category and allowed(p)]
            how = "CATEGORY_MATCH"
    return matches, how


# Broad requests the catalog can answer with several complementary products. Items after
# "optional_from" are dropped, last first, when the full set does not fit the customer's limit.
THEMES = [
    (r"\b(?:work[- ]from[- ]home|wfh|home office|work desk|desk setup|office setup)\b",
     ["laptop", "wireless mouse", "keyboard", "monitor", "study desk"], 2),
    (r"\bgaming (?:setup|station|kit|room|rig)\b",
     ["gaming laptop", "gaming mouse", "mechanical keyboard", "headphones", "gaming monitor"], 2),
    (r"\bhome gym\b|\bworkout (?:setup|kit)\b|\bfitness (?:setup|kit)\b",
     ["dumbbell", "yoga mat", "resistance band", "skipping rope"], 2),
    (r"\bskin ?care (?:routine|kit|set|essentials|regime)\b",
     ["face wash", "moisturizer", "sunscreen", "face serum"], 2),
    (r"\bkitchen (?:starter|basics|essentials|kit|setup)\b",
     ["pressure cooker", "frying pan", "tawa", "mixing bowl", "electric kettle"], 2),
    (r"\bbadminton (?:setup|kit|set|gear)\b",
     ["badminton racket", "shuttlecock"], 1),
]
# Gifts for a person ("something for my mom"): a warm opening line and, when the model named no
# products, a small set of catalog gifts that usually suit them. Always picks to choose from.
GIFT_WORDS = r"\b(?:gifts?|present|presents|surprise|something (?:nice |special )?for)\b"
RECIPIENTS = [
    (r"\b(?:mom|mommy|mum|mummy|mother|maa|amma|grandma|grandmother|nani|dadi)\b",
     "What a lovely thing to do! Here are a few gifts mums tend to love.", ["shea gift set", "scented candle", "chocolate hamper"]),
    (r"\b(?:dad|daddy|father|papa|grandpa|grandfather|nana|dadu)\b",
     "Great idea! A few gifts dads usually appreciate.", ["analog watch", "trimmer", "perfume"]),
    (r"\b(?:partner|wife|husband|girlfriend|boyfriend|spouse|fiance|fiancee|valentine|anniversary)\b",
     "Aww, shopping for someone special! Here are a few thoughtful picks.", ["lindt chocolate", "scented candle", "wireless earbuds"]),
    (r"\b(?:kid|kids|son|daughter|nephew|niece|child|children|baby)\b",
     "Fun! Here are gifts that tend to get the biggest smiles.", ["lego", "jigsaw puzzle", "plush toy"]),
    (r"\b(?:friend|friends|bestie|colleague|colleagues|boss|team|secret santa|sister|brother|sibling)\b",
     "Nice! A few crowd-pleasers that are easy to love.", ["ferrero rocher", "scented candle", "jenga"]),
]


def gift_recipient(message):
    lowered = message.casefold()
    if not re.search(GIFT_WORDS, lowered):
        return None
    return next(((lead, queries) for pattern, lead, queries in RECIPIENTS if re.search(pattern, lowered)), None)


MODIFIER_WORDS = r"\b(?:cheap|cheapest|cheaper|budget|affordable|inexpensive|premium|luxury|high[- ]end|best|top|highest[- ]rated|top[- ]rated)\b"


def expand_theme(intent, message):
    """Turn "home gym under 10000" into the catalog products such a set usually contains."""
    if len(intent.get("requested_items") or []) > 1:
        return intent, None
    for pattern, queries, optional_from in THEMES:
        if re.search(pattern, message.casefold()):
            items = [{"query": q, "quantity": 1, "brand_preference": None, "category_hint": None} for q in queries]
            return {**intent, "requested_items": items, "clarification_needed": False, "clarification_question": None}, optional_from
    return intent, None


def recommend_bundle(intent, state, configured_budget, preference, categories, optional_from=None):
    """Choose one catalog candidate per requested item within the shared limit.

    Each item is ranked on its own: "a premium laptop and a cheap mouse" ranks the laptop by
    premium score and the mouse by price. The combined total must fit the limit.
    """
    groups, group_queries, group_names, missing, over_limit = [], [], [], [], []
    events = [{"event": "INTENT_UPDATED"}]
    rankings = {}
    for item in intent["requested_items"]:
        item_preference = parse_preference(item["query"]) or state.get("preference") or preference
        query = re.sub(MODIFIER_WORDS, " ", item["query"], flags=re.IGNORECASE).strip() or item["query"]
        item_state = {"query": query, "family": item_family(query), "brand": item.get("brand_preference"),
                      "quantity": item["quantity"], "preference": item_preference, "category_hint": item.get("category_hint"),
                      "excluded_brands": state.get("excluded_brands", []), "cart": state.get("cart", []),
                      "brand_hard": state.get("brand_hard", False)}
        if state.get("budget_max"):
            item_state["budget_max"] = state["budget_max"]   # no single item can exceed the whole limit
        if not item_state["family"]:
            item_state.pop("family")
        result = recommend_session(item_state, configured_budget, preference, categories, candidate_limit=750, include_relaxed=True)
        options = result.get("items", [])
        events.extend(result.get("events", []))
        if not options:
            # Say why: "not sold here" and "nothing within your price" need different next steps.
            if _exists_without_price_limit(item_state, preference, categories):
                over_limit.append(item["query"])
            else:
                missing.append(item["query"])
            continue
        rankings[item["query"]] = result.get("ranking")
        groups.append(options)
        group_queries.append(query_tokens(query))
        group_names.append(item["query"])
    if not groups:
        message = "I could not find any of those items in the catalog. Could you describe them differently?"
        if over_limit:
            message = f"Nothing within your price limit for: {', '.join(over_limit)}. Try a higher limit or fewer items."
        return {"status": "clarification", "message": message, "items": [], "events": events,
                "missing_items": missing, "over_limit_items": over_limit}
    limit = min(configured_budget, state.get("budget_max", configured_budget))
    if state.get("remaining_budget"):
        left = max(0, configured_budget - sum(x["unit_price_inr"] * x["quantity"] for x in state.get("cart", [])))
        limit = min(left, state.get("budget_max", left))
    attempts = 0
    owners = {}   # product_id -> query words of the requests it currently fills

    def choose(index, subtotal, selected, used):
        nonlocal attempts
        if index == len(groups):
            return selected.copy()
        for line in groups[index]:
            attempts += 1
            if attempts > 50000:
                return None
            product_id = line["product_id"]
            quantity = line["quantity"]
            new_total = subtotal + line["unit_price_inr"] * quantity
            # Different requests get different products ("christmas gift" and "christmas
            # decorations" must not both become the tree); repeating the same request adds quantity.
            if new_total > limit or any(query != group_queries[index] for query in owners.get(product_id, [])):
                continue
            if used.get(product_id, 0) + quantity > line["stock_quantity"]:
                continue
            used[product_id] = used.get(product_id, 0) + quantity
            owners.setdefault(product_id, []).append(group_queries[index])
            selected.append(line)
            found = choose(index + 1, new_total, selected, used)
            if found is not None:
                return found
            selected.pop()
            owners[product_id].pop()
            used[product_id] -= quantity
        return None

    def solve():
        nonlocal groups, attempts
        attempts = 0
        all_groups = groups
        groups = [[line for line in group if line["match_type"] == "EXACT_MATCH"] for group in all_groups]
        found = choose(0, 0, [], {})
        groups = all_groups
        if not found and attempts <= 50000:
            attempts = 0
            found = choose(0, 0, [], {})
        return found

    selected = solve()
    dropped = []
    # A themed set ("home gym") drops its optional extras before giving up on the limit.
    while not selected and optional_from is not None and len(groups) > max(1, optional_from):
        groups.pop()
        group_queries.pop()
        dropped.append(group_names.pop())
        selected = solve()
    if not selected:
        return {"status": "insufficient_budget", "message": f"I could not find a complete set within ₹{limit:,}. Try a higher limit or fewer items.", "items": [], "events": events}
    combined = {}
    for line in selected:
        if line["product_id"] in combined:
            combined[line["product_id"]]["quantity"] += line["quantity"]
        else:
            combined[line["product_id"]] = dict(line)
    lines = list(combined.values())
    total = sum(x["unit_price_inr"] * x["quantity"] for x in lines)
    target = state.get("target_price")
    if target and total != target:
        diff = total - target
        mismatch = {"field": "target_price", "requested": target, "actual": total,
                    "explanation": f"Bundle subtotal is ₹{abs(diff):,} {'above' if diff > 0 else 'below'} your target"}
        for line in lines:
            line["relaxed_constraints"].append(mismatch)
            if line["match_type"] == "EXACT_MATCH":
                line["match_type"] = "NEAR_MATCH"
    events.extend([{"event": "CANDIDATES_RANKED", "candidate_count": len(lines), "product_ids": [x["product_id"] for x in lines]}, {"event": "USER_CONFIRMATION_REQUIRED"}])
    savings = sum(_catalog_savings(x["product_id"]) * x["quantity"] for x in lines)
    message = f"Here is a set of {len(lines)} items for ₹{total:,}" if len(lines) > 1 else f"Here is 1 item for ₹{total:,}"
    message += f", saving ₹{savings:,} on MRP." if savings else "."
    reasons = []
    if missing:
        reasons.append(f"Not in this catalog: {', '.join(missing)}.")
    if over_limit:
        reasons.append(f"Nothing within your price limit for: {', '.join(over_limit)}.")
    if dropped:
        reasons.append(f"Left out to stay within ₹{limit:,}: {', '.join(reversed(dropped))}.")
    if reasons:
        events.append({"event": "ITEMS_NOT_FOUND", "queries": missing + over_limit + dropped})
        message += " " + " ".join(reasons)
    message += " Please review it before adding it to your cart."
    return {"status": "ready", "message": message, "items": lines, "missing_items": missing, "over_limit_items": over_limit,
            "dropped_items": list(reversed(dropped)), "rankings": rankings,
            "is_bundle": True, "confirmation_required": True, "total_inr": total, "budget_inr": limit, "events": events}


def _catalog_savings(product_id):
    product = next((p for p in load_catalog() if p["product_id"] == product_id), None)
    return product.get("savings_inr", 0) if product else 0


def split_compound_items(intent):
    """Split one requested item such as "keyboard and mouse combo" into separate items.

    The model sometimes returns a pair of products as a single query; no catalog product
    contains both words, so the search found nothing. Each part keeps the quantity and
    brand of the original item.
    """
    items = intent.get("requested_items") or []
    if len(items) != 1:
        return intent
    item = items[0]
    parts = [part.strip() for part in re.split(r"\s+(?:and|&|\+)\s+|\s*,\s*", item["query"]) if part.strip()]
    if len(parts) < 2 or any(not query_tokens(part) for part in parts):
        return intent
    # Only split when the whole phrase finds nothing but every part does ("black and white" stays).
    products = load_catalog()
    if search_products(products, item["query"]) or not all(search_products(products, part) for part in parts):
        return intent
    split = [{**item, "query": part} for part in parts]
    return {**intent, "requested_items": split}


def _exists_without_price_limit(item_state, preference, categories):
    """True when the catalog has the item but every match is above the customer's limit."""
    unlimited = {k: v for k, v in item_state.items() if k not in {"budget_max", "remaining_budget", "cheaper_than", "target_price", "budget_min"}}
    return bool(recommend_session(unlimited, float("inf"), preference, categories, candidate_limit=1, include_relaxed=True).get("items"))


def cart_total(lines):
    subtotal = sum(line["unit_price_inr"] * line["quantity"] for line in lines)
    discount = min(1000, round(subtotal * 0.1, 2))
    return round(subtotal - discount, 2)


def recommend(intent, configured_budget, preference=None, categories=None, _allow_alternative=True, excluded_brands=()):
    """Return either a validated suggestion or a clear next step."""
    if not 1 <= configured_budget <= MAX_AGENT_BUDGET:
        raise ValueError(f"Budget must be between 1 and {MAX_AGENT_BUDGET} rupees")
    if intent["clarification_needed"]:
        return {"status": "clarification", "message": intent["clarification_question"], "items": []}
    requested_budget = intent["budget_inr"]
    if requested_budget and requested_budget > MAX_AGENT_BUDGET:
        return {"status": "over_maximum", "message": f"The agent budget cannot exceed ₹{MAX_AGENT_BUDGET:,}. Please choose a lower budget.", "items": []}
    if requested_budget and requested_budget > configured_budget:
        return {"status": "increase_budget", "message": f"Your request mentions ₹{requested_budget:,}. Increase your configured budget to at least that amount to continue.", "required_budget": requested_budget, "items": []}
    limit = min(configured_budget, requested_budget or configured_budget)
    products = load_catalog()
    candidate_groups = []
    for item in intent["requested_items"]:
        matches, _ = find_candidates(products, item, categories, excluded_brands)
        if not matches:
            return {"status": "clarification", "message": f"I couldn't find enough in-stock matches for {item['query']}. Could you describe it differently or relax your brand/category preference?", "items": []}
        ranked = rank_products(matches, preference or intent["preference"])
        candidate_groups.append((item["quantity"], [product for product, _ in ranked]))

    # Visit options in relevance/preference order, but only keep combinations
    # that fit. A lower bound prunes branches without excluding cheaper choices.
    minimum_remaining = [0] * (len(candidate_groups) + 1)
    for index in range(len(candidate_groups) - 1, -1, -1):
        quantity, options = candidate_groups[index]
        minimum_remaining[index] = minimum_remaining[index + 1] + quantity * min(p["sale_price_inr"] for p in options)
    attempts = 0
    exhausted = False

    def find_combination(index, subtotal, selected, used):
        nonlocal attempts, exhausted
        if index == len(candidate_groups):
            return selected.copy()
        quantity, options = candidate_groups[index]
        for product in options:
            attempts += 1
            if attempts > 50000:
                exhausted = True
                return None
            product_id = product["product_id"]
            if used.get(product_id, 0) + quantity > product["stock_quantity"]:
                continue
            new_subtotal = subtotal + quantity * product["sale_price_inr"]
            lower_bound = new_subtotal + minimum_remaining[index + 1]
            if cart_total([{"unit_price_inr": lower_bound, "quantity": 1}]) > limit:
                continue
            used[product_id] = used.get(product_id, 0) + quantity
            selected.append({"product_id": product_id, "title": product["title"], "quantity": quantity, "unit_price_inr": product["sale_price_inr"]})
            result = find_combination(index + 1, new_subtotal, selected, used)
            if result is not None:
                return result
            selected.pop()
            used[product_id] -= quantity
            if exhausted:
                return None
        return None

    selected = find_combination(0, 0, [], {})
    if selected is None:
        if exhausted:
            return {"status": "clarification", "message": "There are too many possible combinations to check at once. Please narrow your request or choose a category.", "items": []}
        if _allow_alternative:
            # Find review-only alternatives without silently relaxing the customer's limit.
            expanded = {**intent, "budget_inr": None}
            alternative = recommend(expanded, MAX_AGENT_BUDGET, preference, categories, _allow_alternative=False, excluded_brands=excluded_brands)
            if alternative["status"] == "ready":
                alternative_total = alternative["total_inr"]
                alternative["requested_budget_inr"] = limit
                if alternative_total <= configured_budget:
                    alternative.update(status="alternative", budget_inr=configured_budget,
                        message=f"No matching combination fits ₹{limit:,}. These alternatives cost ₹{alternative_total:,.2f} after the demo discount. Review and explicitly approve them to exceed your request budget.")
                else:
                    alternative.update(status="alternative_needs_budget", budget_inr=configured_budget, required_budget=alternative_total,
                        message=f"No matching combination fits ₹{limit:,}. These alternatives cost ₹{alternative_total:,.2f} after the demo discount. Increase your configured budget before reviewing them.")
                return alternative
        return {"status": "insufficient_budget", "message": f"I couldn't find an in-stock combination within the ₹{limit:,} limit after the demo discount. Try a higher request budget within your configured limit, fewer items, or different products.", "items": []}
    combined = {}
    for line in selected:
        if line["product_id"] in combined:
            combined[line["product_id"]]["quantity"] += line["quantity"]
        else:
            combined[line["product_id"]] = line.copy()
    lines = list(combined.values())
    total = cart_total(lines)
    if len(candidate_groups) == 1:
        # One product requested: also offer a few other ranked options that fit, clearly as
        # alternatives (the first line is the suggestion; the others are not preselected).
        quantity, options = candidate_groups[0]
        chosen = {line["product_id"] for line in lines}
        alternatives = [{"product_id": p["product_id"], "title": p["title"], "quantity": quantity, "unit_price_inr": p["sale_price_inr"]}
                        for p in options if p["product_id"] not in chosen
                        and cart_total([{"unit_price_inr": p["sale_price_inr"], "quantity": quantity}]) <= limit][:ALTERNATIVES_SHOWN]
    else:
        alternatives = []
    return {"alternatives": alternatives, "status": "ready", "message": "These catalog items are ready for your review. No payment is made.", "items": lines, "total_inr": total, "budget_inr": limit, "remaining_inr": round(limit-total, 2)}


def _direct(state, recommendation, products):
    """True when the customer named a brand or a specific product, so the top pick is what they meant."""
    if state.get("brand") or state.get("brands"):
        return True
    by_id = {p["product_id"]: p for p in products}
    top = by_id.get(recommendation["items"][0]["product_id"])
    asked = [w for w in re.findall(r"[a-z0-9]+", (state.get("query") or "").casefold()) if len(w) > 1]
    title = set(re.findall(r"[a-z0-9]+", top["title"].casefold())) if top else set()
    return len(asked) >= 2 and all(w in title for w in asked)


def plan_turn(previous_state, model_intent, message, cart, configured_budget, preference, categories, fx=None, spent=0):
    """One agent turn after the model has answered: returns (new session state, recommendation).

    configured_budget is the customer's per-order budget: each cart must fit it on its own.

    The model's intent is cleaned up deterministically (themed sets, "X and Y" pairs), merged
    into the session, and the matching search runs. Nothing here can add to the cart or pay.
    Requests the agent must not guess at (another currency, impossible prices, a brand both
    wanted and refused) get a clear question instead of a search.
    """
    products = load_catalog()
    parsed = parse_message(message, {p.get("brand", "") for p in products})
    question = precheck(message, configured_budget, fx=fx)
    if question:
        return dict(previous_state or {}), {**question, "resolved_intent": model_intent}
    missing = named_out_of_stock(message, products)
    if missing:
        # A specific product the catalog has but cannot sell now: say so, never "couldn't find".
        return dict(previous_state or {}), {**out_of_stock_reply(missing, configured_budget, products), "resolved_intent": model_intent}
    intent, optional_from = expand_theme(model_intent, message)
    recipient = gift_recipient(message)
    if recipient and optional_from is None:
        named = [i for i in intent.get("requested_items") or [] if not re.fullmatch(r"(?:gifts?|presents?|something)", i.get("query", "").casefold().strip())]
        if not named:
            intent = {**intent, "clarification_needed": False, "clarification_question": None,
                      "requested_items": [{"query": q, "quantity": 1, "brand_preference": None, "category_hint": None} for q in recipient[1]]}
            optional_from = 1
    intent = split_compound_items(intent)
    intent = _brand_alternatives_as_one_item(intent, parsed)
    brand_only = False
    items = intent.get("requested_items", [])
    brand_words = {w for b in parsed["brands"] for w in query_tokens(b)}
    if parsed["brands"] and (not items or all(query_tokens(i["query"]) <= brand_words for i in items)) and not parsed["refinement"]:
        # "Samsung only, no Apple": no product type named, so show that brand's range and ask.
        brand_only = True
        kind = brand_rival_family(parsed["brands"][0], parsed["excluded_brands"], products)
        intent = {**intent, "clarification_needed": False, "clarification_question": None,
                  "requested_items": [{"query": kind or parsed["brands"][0], "quantity": 1, "brand_preference": parsed["brands"][0], "category_hint": None}]}
        items = intent["requested_items"]
    intent, unsupported = _ground(intent, message, products)
    state = update_session(previous_state, intent, message, cart)
    state["spent"] = spent
    note = ""
    if state.get("budget_max") and state["budget_max"] > configured_budget and not state.get("remaining_budget"):
        # The configured budget is the hard cap; a bigger number in a message never raises it.
        note = ((f" You have ₹{configured_budget:,} left in your ₹{configured_budget + spent:,} budget, so I only searched up to that. " if spent
                 else f" Your budget setting is ₹{configured_budget:,}, so I only searched up to that. ")
                + f"Raise it in preferences to see options up to ₹{state['budget_max']:,}.")
    if not items and state.get("query") and state.get("turn_refines"):
        # "show me alternatives", "under 3000 please": the model may ask a question, but the
        # message is a clear change to the last search.
        recommendation = recommend_session(state, configured_budget, preference, categories)
    elif intent.get("clarification_needed") and not items:
        recommendation = recommend(intent, configured_budget, preference, categories, _allow_alternative=False)
    elif len(items) > 1:
        recommendation = recommend_bundle(intent, state, configured_budget, preference, categories, optional_from)
    elif state.get("query"):
        recommendation = recommend_session(state, configured_budget, preference, categories)
    else:
        recommendation = recommend(intent, configured_budget, preference, categories, _allow_alternative=False,
                                   excluded_brands=state.get("excluded_brands", []))
    if brand_only and recommendation.get("items"):
        brand = parsed["brands"][0]
        kind = intent["requested_items"][0]["query"]
        if kind != brand:
            rival = ", ".join(b.title() for b in parsed["excluded_brands"])
            recommendation["message"] = (f"Team {brand} it is! Since you ruled out {rival}, I've assumed you mean {plural(kind)}. ") + recommendation["message"]
            others = sorted({catalog_family(p) for p in products if p.get("brand") == brand} - {kind, None})
            recommendation["choices"] = [{"label": f"{brand} {plural(o)} instead", "send": f"{brand} {o}"} for o in others[:4]]
        else:
            recommendation["message"] = (f"Here is the {brand} range in this catalog. "
                                         "Tell me the type of product you want and I'll narrow it down. ") + recommendation["message"]
    if note and recommendation.get("status") != "over_limit":   # the over-limit reply already shows the maths
        recommendation["message"] = recommendation.get("message", "") + note
        recommendation["capped_by_configured_budget"] = True
    if claim_caveat(message) and not recommendation.get("items"):
        text, choices = claim_reply(message)
        recommendation = {**recommendation, "status": "clarification", "message": text, "choices": choices + [{"label": "Something else", "focus": True}]}
        caveats = disclosure(unsupported)
    else:
        caveats = disclosure(unsupported) + claim_caveat(message)
    if caveats:
        recommendation["message"] = recommendation.get("message", "") + caveats
        recommendation["grounding"] = {"not_in_catalog": [{"attribute": n, "requested": ph} for n, ph in unsupported],
                                       "claim_caveat": bool(claim_caveat(message))}
        recommendation.setdefault("events", []).append({"event": "GROUNDING_DISCLOSED", "attributes": [n for n, _ in unsupported]})
    if not recommendation.get("items") and categories and recommendation.get("status") in {"clarification", "over_limit"} and state.get("query"):
        # Nothing in the allowed categories: say the preference is the reason when other categories have it.
        elsewhere = recommend_session(state, configured_budget, preference, [])
        if elsewhere.get("items"):
            found_in = sorted({p["category"] for p in products if p["product_id"] in {i["product_id"] for i in elsewhere["items"]}})
            recommendation = {**recommendation, "status": "clarification", "items": [],
                              "message": (f"I found matches in {', '.join(found_in)}, but your preferences only allow "
                                          f"{', '.join(categories)}. Allow that category in preferences if you'd like me to include it."),
                              "choices": [{"label": "Something else", "focus": True}]}
    if READ_ONLY.search(message.casefold()) and recommendation.get("items"):
        # "Just show me", "compare", "ideas": never added automatically, even with auto-add on.
        recommendation["confirmation_required"] = True
        recommendation["read_only"] = True
        recommendation["message"] = recommendation.get("message", "") + " Just showing you options; nothing has been added."
    if recommendation.get("items") and not recommendation.get("confirmation_required") and not _direct(state, recommendation, products):
        # A broad request ("headphones", "a gift for dad") gets picks to choose from with selection
        # boxes; only a direct one (a brand or a named model) may be added automatically.
        recommendation["confirmation_required"] = True
        recommendation["choose"] = True
    shown = [item["product_id"] for item in recommendation.get("items", []) + recommendation.get("alternatives", [])]
    if shown and not recommendation.get("is_bundle"):
        # What "something cheaper / better rated / other options" is compared with next turn.
        earlier = state.get("last_shown", []) if state.get("comparative") == "alternatives" else []
        state["last_top"] = shown[0]
        state["last_shown"] = sorted(set(earlier) | set(shown))
    if recipient and recommendation.get("items"):
        recommendation["message"] = recipient[0] + " " + recommendation.get("message", "")
    recommendation["resolved_intent"] = intent
    return state, recommendation


READ_ONLY = re.compile(r"\b(?:do not|don't|dont|never|without) add(?:ing)?\b|\bjust (?:show|looking|browsing|curious)\b|\bonly show\b|"
                       r"\bcompare\b|\bcomparison\b|\bversus\b|\bvs\.?\b|\bideas?\b|\bbrowse\b|\bexplore\b|\bwhat are my options\b")


def _ground(intent, message, products):
    """Drop requested details the catalog does not record (so they are disclosed, not silently
    "matched"), and keep those it does record as filters. Returns (intent, unsupported)."""
    items = intent.get("requested_items") or []
    kind = item_family(items[0]["query"]) if items else None
    pool = [p for p in products if catalog_family(p) == kind] if kind else products
    supported, unsupported = ground_attributes(message, pool or products)
    if not supported and not unsupported:
        return intent, []
    drop = [phrase for _, phrase in unsupported]
    update = dict(intent.get("update") or {})
    attributes = [a for a in update.get("hard_attributes", []) if not any(phrase_in(w, " ".join(words(a))) for d in drop for w in d.split())]
    attributes += [phrase for _, phrase in supported if phrase not in attributes]
    update["hard_attributes"] = attributes
    cleaned = [{**i, "query": strip_phrases(i["query"], drop) or i["query"]} for i in items]
    return {**intent, "requested_items": cleaned, "update": update}, unsupported


def _brand_alternatives_as_one_item(intent, parsed):
    """"Nike or Adidas running shoes" is one item from either brand, never a two-item bundle."""
    items = intent.get("requested_items") or []
    if len(parsed["brands"]) < 2 or len(items) < 2:
        return intent
    brand_words = {w for b in parsed["brands"] for w in query_tokens(b)}
    kinds = {frozenset(query_tokens(i["query"]) - brand_words) for i in items}
    if len(kinds) != 1:
        return intent
    query = " ".join(w for w in re.findall(r"[a-z0-9]+", items[0]["query"].casefold()) if not query_tokens(w) <= brand_words or not query_tokens(w))
    return {**intent, "requested_items": [{**items[0], "query": query or items[0]["query"], "brand_preference": None}]}


def brand_rival_family(brand, rivals, products):
    """"Samsung only, no Apple": the product type both brands sell most of (phones), else None."""
    if not rivals:
        return None
    counts = {}
    for p in products:
        kind = catalog_family(p)
        if kind and p.get("brand") == brand:
            counts.setdefault(kind, [0, 0])[0] += 1
        if kind and p.get("brand", "").casefold() in rivals:
            counts.setdefault(kind, [0, 0])[1] += 1
    shared = [(min(a, b), a, kind) for kind, (a, b) in counts.items() if a and b]
    return max(shared)[2] if shared else None
