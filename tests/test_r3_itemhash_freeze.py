"""RD-R3-ITEMHASH-FREEZE-20261209: the item-hash method version is frozen (SMPF-ITEMHASH-1).

Only the method identifier changed (the `-draft` suffix is gone); normalisation, SHA-256 and the whitespace/punctuation
classes are the draft's, so no hash value changes. V-06 is untouched: a FORMAL import still refuses any draft method,
in the engine or in the file. The shared test vectors and the substantive-change tests are in test_r3_itemhash.py
and test_r3_b4.py."""
import copy
import hashlib
import json
import unicodedata
import unittest
from pathlib import Path

from smpf_mas import consensus, itemhash

FIX = Path(__file__).parent / "fixtures" / "r3_exchange"


def _formal_pair(method: str):
    raw = (FIX / "x01_pending_ur_ratings_A.json").read_bytes()
    pending = json.loads(raw)
    sha = hashlib.sha256(raw).hexdigest()
    resp = json.loads((FIX / "x02_ur_consensus_ratings_A_complete.json").read_text(encoding="utf-8"))
    resp.update(evaluation_mode="FORMAL", contains_simulated=False,
                presentation={"session_id": "S", "position_in_session": 1, "order_scheme_id": "t",
                              "version_order_draw": "t", "item_order": [it["need_id"] for it in pending["items"]],
                              "item_order_seed": "t"})
    resp["hash_conventions"] = dict(resp["hash_conventions"], item_hash_method=method)
    return pending, sha, resp


class ItemHashFreeze(unittest.TestCase):
    def test_method_id_is_frozen_and_legacy_id_is_kept(self):
        self.assertEqual(itemhash.METHOD_ID, "SMPF-ITEMHASH-1")
        self.assertFalse(itemhash.METHOD_ID.endswith("-draft"))
        self.assertEqual(itemhash.LEGACY_DRAFT_METHOD_ID, "SMPF-ITEMHASH-1-draft")

    def test_hash_values_are_those_of_the_draft(self):
        text = "使用者能快速確認裝置狀態 "
        expect = hashlib.sha256(unicodedata.normalize("NFC", text.strip()).encode("utf-8")).hexdigest()
        self.assertEqual(itemhash.item_hash(text), expect)

    def test_v06_frozen_engine_method_is_not_refused_but_a_draft_file_is(self):
        pending, sha, resp = _formal_pair(itemhash.METHOD_ID)
        pending["hash_conventions"]["item_hash_method"] = itemhash.METHOD_ID
        probs = consensus.validate_response(5, pending, sha, resp, run_mode="FORMAL", confirmed={}, neutral_seen=set())
        self.assertFalse([p for p in probs if "V-06" in p and "hash method" in p], probs)
        legacy = copy.deepcopy(resp)
        legacy["hash_conventions"]["item_hash_method"] = itemhash.LEGACY_DRAFT_METHOD_ID
        probs = consensus.validate_response(5, pending, sha, legacy, run_mode="FORMAL", confirmed={}, neutral_seen=set())
        self.assertTrue([p for p in probs if "hash method" in p], probs)

    def test_v06_still_refuses_when_the_engine_method_is_a_draft(self):
        from unittest import mock
        pending, sha, resp = _formal_pair(itemhash.LEGACY_DRAFT_METHOD_ID)
        pending["hash_conventions"]["item_hash_method"] = itemhash.LEGACY_DRAFT_METHOD_ID
        with mock.patch.object(itemhash, "METHOD_ID", itemhash.LEGACY_DRAFT_METHOD_ID):
            probs = consensus.validate_response(5, pending, sha, resp, run_mode="FORMAL", confirmed={},
                                                neutral_seen=set())
        self.assertTrue([p for p in probs if "V-06" in p and "not frozen" in p], probs)


if __name__ == "__main__":
    unittest.main()
