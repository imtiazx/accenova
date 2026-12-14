"""Write one reference page per catalog category to docs/catalog/, generated from the JSON.

Run from the project root after any catalog change:  .venv\\Scripts\\python scripts\\build_catalog_guides.py
The pages are for people (reviewers, support, the team). The agent gets the same facts at run
time from backend/catalog/guide.py, so the two never disagree. All commercial data is synthetic.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.catalog.guide import ambiguous_words, product_types  # noqa: E402
from backend.catalog.repository import load_catalog  # noqa: E402

OUT = ROOT / "docs" / "catalog"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def money(value):
    return f"₹{value:,}"


def page(category, products, notes):
    prices = [p["sale_price_inr"] for p in products]
    brands = sorted({p["brand"] for p in products})
    lines = [f"# {category}", "",
             f"Generated from `data/Accenova_products_v3.json` by `scripts/build_catalog_guides.py`. "
             "Prices, ratings, stock and tiers are synthetic demo data.", "",
             f"- Products: {len(products)} ({sum(p['stock_quantity'] > 0 for p in products)} in stock)",
             f"- Price range: {money(min(prices))} to {money(max(prices))}",
             f"- Brands: {', '.join(brands)}",
             f"- Product types: {', '.join(product_types(products)[category])}", ""]
    for word, (marker, home) in sorted(notes.items()):
        if home == category:
            lines += [f"> A plain \"{word}\" request means the everyday kind. These are {marker} {word}s and are "
                      f"offered only when the customer asks for that sense.", ""]
    lines += ["| ID | Product | Type | Brand | Sale price | MRP | Tier | Rating | Stock |",
              "|---|---|---|---|---|---|---|---|---|"]
    for p in products:
        lines.append(f"| {p['product_id']} | {p['title']} | {p['features']} | {p['brand']} | {money(p['sale_price_inr'])} "
                     f"| {money(p['mrp_inr'])} | {p['quality_tier']} | {p['rating']} | {p['stock_quantity']} |")
    return "\n".join(lines) + "\n"


def main():
    products = load_catalog()
    notes = ambiguous_words(products)
    OUT.mkdir(parents=True, exist_ok=True)
    index = ["# Catalog reference", "",
             "One page per category, generated from the catalog file. The agent's grounding map is built from the "
             "same data at run time (`backend/catalog/guide.py`).", "", "| Category | Products | Page |", "|---|---|---|"]
    for category in product_types(products):
        items = [p for p in products if p["category"] == category]
        name = f"{items[0]['category_id']}-{slug(category)}.md"
        (OUT / name).write_text(page(category, items, notes), encoding="utf-8")
        index.append(f"| {category} | {len(items)} | [{name}]({name}) |")
    (OUT / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"Wrote {len(index) - 6} category pages to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
