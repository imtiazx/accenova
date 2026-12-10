"""Build catalog-priced suggestions without granting checkout authority."""
from backend.catalog.repository import load_catalog
from backend.catalog.search import search_products
from backend.catalog.ranking import rank_products
from backend.catalog.search import tokens
from backend.services.shopping_session import family, recommend_session

MAX_AGENT_BUDGET = 25000


def recommend_bundle(intent, state, configured_budget, preference, categories):
    """Choose one catalog candidate per requested item within the shared limit."""
    products = load_catalog()
    groups = []
    events = [{"event": "INTENT_UPDATED"}]
    for item in intent["requested_items"]:
        item_family = family(item["query"])
        if item_family:
            item_state = {**state, "query": item["query"], "family": item_family,
                          "brand": item.get("brand_preference"), "quantity": item["quantity"]}
            item_state.pop("target_price", None)
            result = recommend_session(item_state, configured_budget, preference, categories, candidate_limit=750, include_relaxed=True)
            options = result.get("items", [])
            events.extend(result.get("events", []))
        else:
            matches = search_products(products, item["query"])
            matches = [(p, score) for p, score in matches
                       if p["stock_quantity"] >= item["quantity"]
                       and (not categories or p.get("category") in categories)
                       and p.get("brand", "").casefold() not in state.get("excluded_brands", [])
                       and (not item.get("brand_preference") or p.get("brand", "").casefold() == item["brand_preference"].casefold())
                       and all(tokens(a) <= tokens(" ".join(str(p.get(k, "")) for k in ("title", "description", "features", "keywords"))) for a in state.get("hard_attributes", []))]
            options = [{"product_id": p["product_id"], "title": p["title"], "quantity": item["quantity"],
                        "unit_price_inr": p["sale_price_inr"], "stock_quantity": p["stock_quantity"],
                        "match_type": "EXACT_MATCH", "relaxed_constraints": []}
                       for p, _ in rank_products(matches, preference)]
            events.append({"event": "CATALOG_SEARCH", "candidate_count": len(options)})
        if not options:
            return {"status": "clarification", "message": "I could not find every requested item within your limits. Please adjust the request.", "items": [], "events": events}
        groups.append(options)
    limit = min(configured_budget, state.get("budget_max", configured_budget))
    if state.get("remaining_budget"):
        limit = max(0, limit - sum(x["unit_price_inr"] * x["quantity"] for x in state.get("cart", [])))
    attempts = 0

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
            if new_total > limit or used.get(product_id, 0) + quantity > line["stock_quantity"]:
                continue
            used[product_id] = used.get(product_id, 0) + quantity
            selected.append(line)
            found = choose(index + 1, new_total, selected, used)
            if found is not None:
                return found
            selected.pop()
            used[product_id] -= quantity
        return None

    exact_groups = groups
    groups = [[line for line in group if line["match_type"] == "EXACT_MATCH"] for group in exact_groups]
    selected = choose(0, 0, [], {})
    if not selected and attempts <= 50000:
        groups = exact_groups
        selected = choose(0, 0, [], {})
    if not selected:
        return {"status": "insufficient_budget", "message": "I could not find a complete bundle within your limits. Try a different selection.", "items": [], "events": events}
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
    return {"status": "ready", "message": "Here is a complete bundle. Please review it before adding it to your cart.", "items": lines,
            "is_bundle": True, "confirmation_required": True, "total_inr": total, "budget_inr": limit, "events": events}


def cart_total(lines):
    subtotal = sum(line["unit_price_inr"] * line["quantity"] for line in lines)
    discount = min(1000, round(subtotal * 0.1, 2))
    return round(subtotal - discount, 2)


def recommend(intent, configured_budget, preference=None, categories=None, _allow_alternative=True):
    """Return either a validated suggestion or a clear next step."""
    if not 1 <= configured_budget <= MAX_AGENT_BUDGET:
        raise ValueError("Budget must be between 1 and 25000 rupees")
    if intent["clarification_needed"]:
        return {"status": "clarification", "message": intent["clarification_question"], "items": []}
    requested_budget = intent["budget_inr"]
    if requested_budget and requested_budget > MAX_AGENT_BUDGET:
        return {"status": "over_maximum", "message": "The agent budget cannot exceed ₹25,000. Please choose a lower budget.", "items": []}
    if requested_budget and requested_budget > configured_budget:
        return {"status": "increase_budget", "message": f"Your request mentions ₹{requested_budget:,}. Increase your configured budget to at least that amount to continue.", "required_budget": requested_budget, "items": []}
    limit = min(configured_budget, requested_budget or configured_budget)
    products = load_catalog()
    candidate_groups = []
    for item in intent["requested_items"]:
        matches = search_products(products, item["query"])
        if categories:
            matches = [(p, relevance) for p, relevance in matches if p["category"] in categories]
        if item["brand_preference"]:
            matches = [(p, relevance) for p, relevance in matches if item["brand_preference"].casefold() in p["brand"].casefold()]
        matches = [(p, relevance) for p, relevance in matches if p["stock_quantity"] >= item["quantity"]]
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
            alternative = recommend(expanded, MAX_AGENT_BUDGET, preference, categories, _allow_alternative=False)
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
    return {"status": "ready", "message": "These catalog items are ready for your review. No payment is made.", "items": lines, "total_inr": total, "budget_inr": limit, "remaining_inr": round(limit-total, 2)}
