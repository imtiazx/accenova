"""Read the synthetic catalog from its single authoritative local file."""
import json
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "Accenove_products_v3.json"


def load_catalog(path=CATALOG_PATH):
    """Return catalog records; reject an invalid top-level structure or duplicate IDs."""
    with Path(path).open(encoding="utf-8") as catalog_file:
        data = json.load(catalog_file)
    products = data.get("products") if isinstance(data, dict) else None
    if not isinstance(products, list):
        raise ValueError("Catalog must contain a products array")
    ids = [product.get("product_id") for product in products if isinstance(product, dict)]
    if len(ids) != len(products) or any(not isinstance(value, str) or not value for value in ids) or len(ids) != len(set(ids)):
        raise ValueError("Catalog product IDs must be present and unique")
    # A record with an impossible price, stock or score is left out rather than trusted: it can
    # never be recommended or priced. Descriptive text is data only and is never followed.
    return [product for product in products if valid_record(product)]


def _number(value, low, high):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and low <= value <= high


def valid_record(product):
    return (_number(product.get("sale_price_inr"), 1, 10_000_000) and _number(product.get("mrp_inr"), 1, 10_000_000)
            and isinstance(product.get("stock_quantity"), int) and not isinstance(product.get("stock_quantity"), bool)
            and product["stock_quantity"] >= 0
            and all(_number(product.get(field), 0, 100) for field in ("value_score", "premium_score"))
            and _number(product.get("rating"), 0, 5) and _number(product.get("adjusted_rating", 0), 0, 5)
            and isinstance(product.get("title"), str) and isinstance(product.get("category"), str))
