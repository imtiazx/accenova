"""Rank relevant candidates by relevance first, then catalog heuristics."""
PREFERENCES = {"best_value", "premium_quality", "highest_rated", "maximum_savings"}


def rank_products(candidates, preference="best_value"):
    if preference not in PREFERENCES:
        raise ValueError("Unknown ranking preference")

    def key(candidate):
        product, relevance = candidate
        if preference == "maximum_savings":
            scores = (product.get("discount_pct", 0), product.get("savings_inr", 0))
        else:
            field = {"best_value": "value_score", "premium_quality": "premium_score", "highest_rated": "adjusted_rating"}[preference]
            scores = (product.get(field, 0), 0)
        return (-relevance, -scores[0], -scores[1], product["product_id"])

    return sorted(candidates, key=key)
