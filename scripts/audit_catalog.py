"""Audit the GHI catalog for contradictory values and fix them in the JSON and the Excel file.

Run from the project root:  .venv\\Scripts\\python scripts\\audit_catalog.py
It is idempotent: a second run finds nothing to change. It uses only the standard library,
editing the workbook's XML directly so formulas, styles and the Guide sheet are kept.

Rules (each change is listed in docs/CATALOG_AUDIT.md with its old and new value):
1. Token discounts: an MRP only ₹1 (under 1%) above the sale price is not a real offer, yet it
   was tagged "sale offer" and shown as "saves ₹1". The MRP is set to the sale price.
2. Quality tiers: tiers had been assigned by row position (the last rows of every category
   were "premium", so a ₹1,299 Casio F-91W was premium and a ₹7,999 Philips air fryer was
   budget). Each category keeps its number of budget, standard and premium products, now
   ordered by sale price. premium_score follows the workbook formula.
3. Product type wording: products whose type word means something else elsewhere in the
   catalog say which kind they are ("portable musical keyboard", "tree baubles").
Derived fields (discount_pct, savings_inr, value_score, premium_score) are recomputed with the
workbook's own formulas, and the generated search_text phrases are regenerated to match.
"""
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
JSON_PATH = ROOT / "data" / "Accenove_products_v3.json"
XLSX_PATH = ROOT / "data" / "Accenove_products_v3.xlsx"
REPORT_PATH = ROOT / "docs" / "CATALOG_AUDIT.md"
COLUMNS = ["product_id", "category_id", "category", "title", "description", "features", "brand", "mrp_inr", "sale_price_inr",
           "rating", "verified_rating_count", "stock_quantity", "quality_tier", "keywords", "image_path", "image_available",
           "discount_pct", "savings_inr", "adjusted_rating", "value_score", "premium_score", "search_text"]
TIER_WEIGHT = {"budget": 0, "standard": 0.5, "premium": 1}
# Product-type wording that is ambiguous across the catalog: (product id, field, old text, new text, reason).
WORDING = [
    ("GHI-09-024", "features", "Portable keyboard", "Portable musical keyboard",
     "A musical instrument described only as a 'keyboard' was offered for 'a keyboard for work'."),
    ("GHI-09-024", "description", "Yamaha PSR-E373 - Portable keyboard.", "Yamaha PSR-E373 - Portable musical keyboard.",
     "Same as features: say it is a musical keyboard."),
    ("GHI-09-024", "keywords", "| portable keyboard |", "| portable musical keyboard |",
     "The alias 'portable keyboard' also describes computer keyboards."),
    ("GHI-10-015", "keywords", "| tree balls |", "| tree baubles |",
     "Christmas ornaments were tagged as 'balls', so a search for a ball could return them."),
]


def derived(product):
    """Workbook formulas Q to U, so the JSON and the Excel file always agree."""
    mrp, sale = product["mrp_inr"], product["sale_price_inr"]
    discount = round(100 * (mrp - sale) / mrp, 2) if mrp else 0.0
    adjusted = round((product["rating"] * product["verified_rating_count"] + 400) / (product["verified_rating_count"] + 100), 4)
    return {"discount_pct": discount, "savings_inr": mrp - sale, "adjusted_rating": adjusted,
            "value_score": round(100 * (0.7 * adjusted / 5 + 0.3 * discount / 100), 2),
            "premium_score": round(100 * (0.6 * TIER_WEIGHT[product["quality_tier"]] + 0.4 * adjusted / 5), 2)}


def search_text(product, old):
    """Regenerate the phrases that depend on fields this audit can change; keep the rest."""
    parts = old.split(" | ")
    parts = [p for p in parts if not (re.fullmatch(r"[\d.]+% off", p) or re.fullmatch(r"save \d+ rupees", p)
                                      or p in {"discounted product", "sale offer"} or p.endswith(" tier"))]
    stock_at = next((i for i, p in enumerate(parts) if p.startswith(("in stock", "out of stock"))), len(parts))
    parts.insert(stock_at, f"{product['quality_tier']} tier")
    if product["savings_inr"] > 0:
        rating_at = next((i for i, p in enumerate(parts) if p.startswith(("high customer rating", "rating "))), len(parts))
        parts[rating_at:rating_at] = [f"{product['discount_pct']:g}% off", f"save {product['savings_inr']} rupees",
                                      "discounted product", "sale offer"]
    text = " | ".join(parts)
    for field in ("description", "features"):     # wording changes also appear in the search index
        if product["_was"].get(field):
            text = text.replace(product["_was"][field].lower(), product[field].lower())
    if product["_was"].get("keywords"):
        for old_alias, new_alias in product["_was"]["keywords_aliases"]:
            text = text.replace(f"| {old_alias} |", f"| {new_alias} |")
    return text


def audit(products):
    changes = []

    def change(product, field, new, reason):
        old = product[field]
        if old != new:
            changes.append({"product_id": product["product_id"], "title": product["title"], "field": field,
                            "old": old, "new": new, "reason": reason})
            product[field] = new

    for p in products:
        p["_was"] = {}
    by_id = {p["product_id"]: p for p in products}
    for pid, field, old, new, reason in WORDING:
        product = by_id[pid]
        if old in product[field]:
            product["_was"][field] = product[field]
            if field == "keywords":
                product["_was"].setdefault("keywords_aliases", []).append((old.strip(" |"), new.strip(" |")))
            change(product, field, product[field].replace(old, new), reason)
    for p in products:
        if 0 < p["mrp_inr"] - p["sale_price_inr"] and (p["mrp_inr"] - p["sale_price_inr"]) / p["mrp_inr"] < 0.01:
            change(p, "mrp_inr", p["sale_price_inr"],
                   f"MRP was only ₹{p['mrp_inr'] - p['sale_price_inr']} above the sale price, shown as a 'sale offer'.")
    groups = defaultdict(list)
    for p in products:
        groups[p["category_id"]].append(p)
    for items in groups.values():
        counts = {t: sum(p["quality_tier"] == t for p in items) for t in TIER_WEIGHT}
        ordered = sorted(items, key=lambda p: (p["sale_price_inr"], p["product_id"]))
        tiers = ["budget"] * counts["budget"] + ["standard"] * counts["standard"] + ["premium"] * counts["premium"]
        for product, tier in zip(ordered, tiers):
            change(product, "quality_tier", tier,
                   "Tier followed row position, not the product; tiers now follow sale price within the category.")
    for p in products:
        for field, value in derived(p).items():
            change(p, field, value, "Recomputed with the workbook formula after the change above.")
        change(p, "search_text", search_text(p, p["search_text"]), "Search phrases regenerated to match the fields above.")
        del p["_was"]
    return changes


def write_xlsx(products):
    """Update cell values in place (inline strings and numbers) and keep everything else."""
    with zipfile.ZipFile(XLSX_PATH) as source:
        files = {name: source.read(name) for name in source.namelist()}
    sheet = files["xl/worksheets/sheet1.xml"].decode("utf-8")
    row_of = {}
    for number, pid in re.findall(r'<ns0:c r="A(\d+)"[^>]*><ns0:is><ns0:t>(GHI-[\d-]+)</ns0:t>', sheet):
        row_of[pid] = int(number)
    for p in products:
        row = row_of[p["product_id"]]
        for index, field in enumerate(COLUMNS):
            ref = f"{chr(65 + index)}{row}"
            pattern = re.compile(rf'<ns0:c r="{ref}"([^>]*)>(.*?)</ns0:c>')
            match = pattern.search(sheet)
            attrs, inner = match.group(1), match.group(2)
            value = p[field]
            if "<ns0:f>" in inner:          # formula cell: keep the formula, refresh the cached value
                new_inner = re.sub(r"<ns0:v>.*?</ns0:v>", f"<ns0:v>{value}</ns0:v>", inner)
            elif isinstance(value, bool):
                new_inner = f"<ns0:v>{int(value)}</ns0:v>"
            elif isinstance(value, (int, float)):
                new_inner = f"<ns0:v>{value}</ns0:v>"
            else:
                new_inner = f"<ns0:is><ns0:t>{escape(value)}</ns0:t></ns0:is>"
            if new_inner != inner:
                sheet = sheet[:match.start()] + f'<ns0:c r="{ref}"{attrs}>{new_inner}</ns0:c>' + sheet[match.end():]
    files["xl/worksheets/sheet1.xml"] = sheet.encode("utf-8")
    with zipfile.ZipFile(XLSX_PATH, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in files.items():
            target.writestr(name, data)


def short(value):
    text = str(value)
    text = text if len(text) <= 60 else text[:57] + "..."
    return text.replace("|", "\\|")


def changed_part(old, new):
    """For long pipe lists, show only the aliases that differ."""
    if " | " not in str(old):
        return old, new
    before, after = old.split(" | "), new.split(" | ")
    return " | ".join(a for a in before if a not in after), " | ".join(a for a in after if a not in before)


def write_report(changes):
    main = [c for c in changes if not c["reason"].startswith(("Recomputed", "Search phrases"))]
    knock_on = len(changes) - len(main)
    lines = ["# Catalog audit", "",
             "Generated by `scripts/audit_catalog.py`. Contradictory values found in "
             "`data/Accenove_products_v3.json` and `.xlsx`, with the old and new value. Both files were updated together.", "",
             f"Primary changes: {len(main)}. Knock-on recalculations (discount, savings, scores, search phrases): {knock_on}, "
             "made with the workbook's own formulas.", "",
             "| Product | Title | Column | Old value | New value | Why |", "|---|---|---|---|---|---|"]
    for c in main:
        old, new = changed_part(c["old"], c["new"])
        lines.append(f"| {c['product_id']} | {c['title']} | {c['field']} | {short(old)} | {short(new)} | {c['reason']} |")
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    changes = audit(data["products"])
    if not changes:
        print("No contradictions found; nothing changed.")
        return 0
    JSON_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    write_xlsx(data["products"])
    write_report(changes)
    print(f"{len(changes)} values changed; report in {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
