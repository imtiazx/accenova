"""A compact map of what the store sells, built from the catalog file at start-up.

The model never sees products, prices or stock (the backend owns those). It does need to know
which kinds of product exist, so it can word a request the way the catalog does ("computer
keyboard" for work, "musical keyboard" only when the customer asks for music) and can say
plainly when the store has no such thing instead of inventing one.

Everything here is derived from data/Accenova_products_v3.json; nothing is typed in by hand, so
the map cannot drift from the catalog. scripts/build_catalog_guides.py writes the same facts to
docs/catalog/ for people.
"""
from collections import OrderedDict
from functools import lru_cache

from backend.catalog.repository import load_catalog
from backend.catalog.search import SPECIALISED_SENSES


def product_types(products):
    """Category -> distinct product types (the catalog's own 'features' wording), in catalog order."""
    types = OrderedDict()
    for product in products:
        kinds = types.setdefault(product["category"], [])
        kind = product["features"].strip().casefold()
        if kind not in kinds:
            kinds.append(kind)
    return types


def ambiguous_words(products):
    """Product words with a specialised sense in the catalog, e.g. keyboard -> musical keyboard."""
    notes = {}
    for marker in SPECIALISED_SENSES:
        for product in products:
            kind = product["features"].casefold().split()
            if marker in kind and kind[-1] != marker:
                notes.setdefault(kind[-1], (marker, product["category"]))
    return notes


@lru_cache(maxsize=1)
def model_catalog_map():
    """Text appended to the model's instructions: categories, product types and sense notes."""
    products = load_catalog()
    lines = ["Store catalog map (types only; the backend has the products, prices and stock):"]
    for category, kinds in product_types(products).items():
        lines.append(f"- {category}: {', '.join(kinds)}")
    for word, (marker, category) in sorted(ambiguous_words(products).items()):
        lines.append(f"A plain '{word}' means the everyday kind. Use '{marker} {word}' (category {category}) "
                     f"only when the customer asks for that.")
    lines.append("If the customer wants a kind of product that is not in this map, say the store does not "
                 "sell it and suggest the closest listed type. Never invent products, brands or prices.")
    return "\n".join(lines)
