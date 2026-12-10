"""Offline configuration checks; no SDK or network connection is required."""
import os
import unittest
from unittest.mock import patch

from backend.config import bounded_integer, settings


class ConfigTests(unittest.TestCase):
    def test_defaults_do_not_require_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            config = settings()
        self.assertEqual(config["api_key"], "")
        self.assertEqual(config["model"], "")
        self.assertEqual(config["timeout"], 30)

    def test_invalid_and_out_of_range_values_are_rejected(self):
        for value in ("invalid", "0", "61"):
            with self.subTest(value=value), patch.dict(os.environ, {"TEST_LIMIT": value}):
                with self.assertRaises(ValueError):
                    bounded_integer("TEST_LIMIT", 30, 1, 60)


if __name__ == "__main__":
    unittest.main()
