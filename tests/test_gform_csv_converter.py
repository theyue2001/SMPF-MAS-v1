"""Google Forms route (DEVELOPMENT, SYNTHETIC): CSV -> X02A -> engine -> X03 -> CSV -> X04A -> engine -> X05, plus the
converter's refusals. Needs an interpreter with reportlab / openpyxl (the engine's export)."""
import json
import tempfile
import unittest
from pathlib import Path

from tools import r3_gform_rehearsal as reh


class GoogleFormsRehearsal(unittest.TestCase):
    def test_end_to_end_rehearsal_and_converter_checks(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "reh"
            self.assertEqual(reh.main(["--out", str(out)]), 0)
            res = json.loads((out / "rehearsal_result.json").read_text(encoding="utf-8"))
            for c in ("A", "B1"):
                self.assertEqual(res["engine"][c]["final_status"], "completed")
                self.assertEqual(res["engine"][c]["export_check"], "pass")
            self.assertTrue(all(v["as_expected"] for v in res["negatives"].values()), res["negatives"])
            self.assertTrue(res["engine"]["pair_check"]["consistent"])
            # below the release threshold: accepted, nothing filled, the run keeps waiting with a new pending list
            ins = res["engine_insufficient_flow"]
            self.assertTrue(all(v["waiting"] == 6 and v["confirmed"] == 0 for v in ins["import"].values()))
            self.assertTrue(all(v["status"] == "waiting_user_rating" for v in ins["after_import"].values()))

    def test_registered_rating_policy_reaches_x01_and_the_formal_view_of_the_converted_file_is_clean(self):
        """RD-R3-RATING-POLICY-20261212 in the (proposed) formal config -> both pending lists carry it, and the converted
        aggregate files raise no refusal under FORMAL rules (V-35 policy, V-23 per-participant presentation)."""
        r4 = Path(__file__).resolve().parents[1] / "docs" / "formal_prep_20261214" / (
            "experiment_config_FORMAL_INPATIENT_SUPPORT_01_R4_READY_TO_SIGN.json")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "reh"
            self.assertEqual(reh.main(["--out", str(out), "--policy-config", str(r4)]), 0)
            res = json.loads((out / "rehearsal_result.json").read_text(encoding="utf-8"))
            want = {"min_valid_responses": 5, "status": "RESEARCHER_APPROVED", "approval_ref": "RD-R3-RATING-POLICY-20261212"}
            for step in ("5", "10"):
                self.assertEqual(res["steps"][step]["x01_x03_release_policy"], {"A": want, "B1": want})
                self.assertEqual(res["steps"][step]["formal_view_of_same_file"], [])


if __name__ == "__main__":
    unittest.main()
