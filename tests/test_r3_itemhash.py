"""SMPF-ITEMHASH-1-draft in the engine (R3 B4; DEC-04, applied to the engine by RD-R3-SHEET-20261130 A1/A4).

The 22 classification vectors and the error vector of exchange format R3-ext-0.2-draft (copied verbatim to
tests/fixtures/r3_itemhash_test_vectors.json) must give the same hashes and classes in the engine copy.
"""
import json
import unittest
from pathlib import Path

from smpf_mas import itemhash

VECTORS = json.loads((Path(__file__).parent / "fixtures" / "r3_itemhash_test_vectors.json").read_text(encoding="utf-8"))


class ItemHashVectors(unittest.TestCase):
    def test_method_and_allowlist_match_the_vector_file(self):
        self.assertEqual(itemhash.METHOD_ID, VECTORS["method_id"])
        self.assertEqual("".join(sorted(itemhash.PUNCTUATION)), "".join(sorted(VECTORS["punctuation_allowlist"])))

    def test_all_classification_vectors(self):
        self.assertEqual(len(VECTORS["vectors"]), 22)
        for v in VECTORS["vectors"]:
            with self.subTest(v["id"]):
                ev = itemhash.classify(v["old_text"], v["new_text"], v["format_only_classes"])
                self.assertEqual(ev["previous_item_hash"], v["expected_previous_item_hash"])
                self.assertEqual(ev["item_hash"], v["expected_item_hash"])
                self.assertEqual(ev["classification"], v["expected_classification"])
                self.assertEqual(ev["method_id"], "SMPF-ITEMHASH-1-draft")

    def test_error_vector_and_unknown_class(self):
        for v in VECTORS["error_vectors"]:
            with self.subTest(v["id"]), self.assertRaises(ValueError):
                itemhash.item_hash(v["text"])
        with self.assertRaises(ValueError):
            itemhash.classify("a", "b", ["letters"])


if __name__ == "__main__":
    unittest.main()
