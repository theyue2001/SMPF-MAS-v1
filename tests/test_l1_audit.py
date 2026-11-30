"""HIL-reduction P2c: L1 correction audit - record only; Gate decisions are unchanged by it."""
import unittest

from smpf_mas import l1_audit
from smpf_mas.agents.backends import ClaudeCodeTaskBackend

from tests.helpers import SYN, TmpCase, log_events
from tests.test_phase3_claude_code import Driver

BEFORE = {"status": "proposed", "uncertainties": ["a"],
          "requirements": [{"requirement_id": "DR01", "requirement_text": "x", "qfd_raw": 1},
                           {"requirement_id": "DR02", "requirement_text": "y", "qfd_raw": 2}],
          "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "+"}]}


def after(**ch):
    out = {"status": "proposed", "uncertainties": ["a"],
           "requirements": [dict(r) for r in BEFORE["requirements"]], "roof": [dict(r) for r in BEFORE["roof"]]}
    out.update(ch)
    return out


class TestAuditPure(unittest.TestCase):
    ISSUE = {"issue_id": "i1", "code": "QFD_RAW_INVALID", "subject": "DR01", "resolution": "open"}

    def test_identical_output_has_empty_diff(self):
        d = l1_audit.diff_stage_output(BEFORE, after())
        self.assertEqual((d["added"], d["removed"], d["changed"], d["top_level_changed"]), ([], [], [], []))

    def test_change_inside_named_item_is_in_scope(self):
        a = after()
        a["requirements"][0]["qfd_raw"] = 3
        r = l1_audit.audit(BEFORE, a, [self.ISSUE], [])
        self.assertEqual(r["diff"]["changed"], [{"list": "requirements", "item_id": "DR01", "fields": ["qfd_raw"]}])
        self.assertEqual(r["outside_issue_scope"], [])
        self.assertEqual(r["resolved"], ["QFD_RAW_INVALID|DR01"])
        self.assertTrue(r["decides_nothing"])

    def test_change_outside_named_items_is_reported(self):
        a = after()
        a["requirements"][1]["requirement_text"] = "reworded"
        r = l1_audit.audit(BEFORE, a, [self.ISSUE], [self.ISSUE])
        self.assertEqual(r["outside_issue_scope"], ["requirements:DR02"])
        self.assertEqual(r["persisting"], ["QFD_RAW_INVALID|DR01"])

    def test_added_removed_and_top_level(self):
        a = after(status="abstain")
        a["requirements"].append({"requirement_id": "DR03", "requirement_text": "z"})
        del a["requirements"][0]
        r = l1_audit.audit(BEFORE, a, [self.ISSUE], [])
        self.assertEqual(r["diff"]["added"], ["requirements:DR03"])
        self.assertEqual(r["diff"]["removed"], ["requirements:DR01"])
        self.assertEqual(r["diff"]["top_level_changed"], ["status"])
        self.assertEqual(r["outside_issue_scope"], ["requirements:DR03"])

    def test_roof_pair_is_matched_regardless_of_order_and_counter_accumulates(self):
        a = after()
        a["roof"][0] = {"requirement_a": "DR02", "requirement_b": "DR01", "correlation": "-"}
        r = l1_audit.audit(BEFORE, a, [{"issue_id": "i2", "code": "ROOF_X", "subject": "DR01-DR02",
                                        "resolution": "open"}], [], previous_tries={"ROOF_X|DR01-DR02": 1})
        self.assertEqual(r["diff"]["changed"][0]["fields"], ["correlation", "requirement_a", "requirement_b"])
        self.assertEqual(r["outside_issue_scope"], [])
        self.assertEqual(r["tries"], {"ROOF_X|DR01-DR02": 2})

    def test_no_named_item_means_everything_is_outside(self):
        a = after()
        a["requirements"][0]["qfd_raw"] = 9
        r = l1_audit.audit(BEFORE, a, [{"issue_id": "i3", "code": "X", "subject": "-", "resolution": "open"}], [])
        self.assertEqual(r["outside_issue_scope"], ["requirements:DR01"])


class TestAuditInEngine(TmpCase):
    def test_return_retry_is_audited_and_decision_path_unchanged(self):
        case, run = self.mas(SYN[0], backend=ClaudeCodeTaskBackend())
        # 0.13.0 (D07): an unreadable answer is now a technical retry; a schema-invalid one still returns to the agent
        drv = Driver(SYN[0], schema_invalid_once=True)
        for _ in range(12):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_tasks"])
        self.assertEqual(len(log_events(run, "return_to_domain_agent")), 1)
        ev = log_events(run, "l1_correction_audit")
        self.assertEqual(len(ev), 1)
        det = ev[0]["details"]
        self.assertTrue(det["decides_nothing"])
        self.assertEqual(det["before_ref"]["key"], "stage1/needs")
        self.assertGreater(det["after_ref"]["version"], det["before_ref"]["version"])
        self.assertTrue(run.ctx.log.verify()[0])


if __name__ == "__main__":
    unittest.main()
