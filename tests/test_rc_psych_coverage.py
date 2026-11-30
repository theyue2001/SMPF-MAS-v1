"""ENG-RC-PSYCH (proposal P3, presentation only): psychological-support items carried only by URs without an
emotion category are listed in the G1 coverage record. No issue is raised and nothing is decided."""
import unittest

from smpf_mas import rules_v0108 as r


def audit(eid, nids, psych=True, status="supports_existing_ur"):
    return {"evidence_id": eid, "status": status, "need_ids": nids, "psychological_support_signal": psych,
            "reason": None}


class TestPsychCoverage(unittest.TestCase):
    needs = [{"need_id": "UR01", "design_category": "function", "secondary_categories": [], "evidence_ids": ["E1", "E2"]},
             {"need_id": "UR02", "design_category": "function", "secondary_categories": ["emotion"],
              "evidence_ids": ["E3"]},
             {"need_id": "UR03", "design_category": "emotion", "secondary_categories": [], "evidence_ids": ["E4"]}]

    def cov(self, audits, active=("UR01", "UR02", "UR03")):
        env = {"needs": self.needs, "evidence_audit": audits}
        offered = {a["evidence_id"]: {} for a in audits}
        return r.evidence_coverage(env, offered, set(active))

    def test_function_only_carriage_is_listed(self):
        out = self.cov([audit("E1", ["UR01"]), audit("E2", ["UR01"], psych=False), audit("E3", ["UR02"]),
                        audit("E4", ["UR03"])])
        self.assertEqual(out["psychological_support_only_in_non_emotion_urs"],
                         [{"evidence_id": "E1", "need_ids": ["UR01"]}])

    def test_a_secondary_or_primary_emotion_ur_counts_as_carrying(self):
        out = self.cov([audit("E3", ["UR02"]), audit("E4", ["UR03"]), audit("E1", ["UR01", "UR03"])])
        self.assertEqual(out["psychological_support_only_in_non_emotion_urs"], [])

    def test_removed_urs_and_unreached_items_are_not_listed(self):
        out = self.cov([audit("E1", ["UR01"]), audit("E2", [], status="context_only")], active=("UR02", "UR03"))
        self.assertEqual(out["psychological_support_only_in_non_emotion_urs"], [])

    def test_no_issue_code_and_the_existing_fields_are_unchanged(self):
        out = self.cov([audit("E1", ["UR01"])])
        self.assertIn("coverage_share", out)
        self.assertIn("no threshold", out["note"])


if __name__ == "__main__":
    unittest.main()
