"""Offline catalog retrieval and ranking checks."""
import unittest

from backend.catalog.repository import load_catalog
from backend.catalog.search import search_products
from backend.catalog.ranking import rank_products


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.products = [
            {"product_id": "A", "title": "wireless earbuds", "stock_quantity": 2, "value_score": 10, "premium_score": 20, "adjusted_rating": 3, "discount_pct": 5, "savings_inr": 5},
            {"product_id": "B", "title": "wireless earbuds", "stock_quantity": 1, "value_score": 20, "premium_score": 10, "adjusted_rating": 4, "discount_pct": 10, "savings_inr": 2},
            {"product_id": "C", "title": "wireless earbuds", "stock_quantity": 0, "value_score": 99},
            {"product_id": "D", "title": "wireless speaker", "keywords": "earbuds wireless", "stock_quantity": 1, "value_score": 100},
        ]

    def test_real_catalog_loads_with_unique_ids(self):
        products = load_catalog()
        self.assertEqual(len(products), 250)
        self.assertEqual(len({p["product_id"] for p in products}), 250)

    def test_search_excludes_out_of_stock_and_unrelated(self):
        matches = search_products(self.products, "wireless earbuds")
        self.assertEqual({p["product_id"] for p, _ in matches}, {"A", "B", "D"})
        self.assertEqual(search_products(self.products, "wireless refrigerator"), [])
        self.assertEqual(search_products(self.products, "under 5000 inr"), [])

    def test_ranking_modes_and_relevance_first(self):
        matches = search_products(self.products, "wireless earbuds")
        for preference, expected in (("best_value", "B"), ("premium_quality", "A"), ("highest_rated", "B"), ("maximum_savings", "B")):
            self.assertEqual(rank_products(matches, preference)[0][0]["product_id"], expected)
        with self.assertRaises(ValueError):
            rank_products(matches, "unknown")
