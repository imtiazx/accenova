"""Find in-stock products using catalog descriptions, not generated price text."""
import re

STOP_WORDS = {"a", "an", "and", "for", "in", "the", "with", "under", "price", "rs", "inr", "rupees", "available", "stock"}


def tokens(text):
    return {word for word in re.findall(r"[a-z0-9]+", str(text).lower()) if word not in STOP_WORDS and not word.isdigit()}


def search_products(products, query, category=None):
    """Return (product, relevance) pairs; all meaningful query words must match."""
    query_words = tokens(query)
    if not query_words:
        return []
    matches = []
    for product in products:
        if product.get("stock_quantity", 0) <= 0 or (category and product.get("category") != category):
            continue
        title_words = tokens(product.get("title", ""))
        fields = ("title", "description", "features", "brand", "keywords")
        searchable = set().union(*(tokens(product.get(field, "")) for field in fields))
        if query_words <= searchable:
            matches.append((product, len(query_words & title_words)))
    return matches
