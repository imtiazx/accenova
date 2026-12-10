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
    return products
