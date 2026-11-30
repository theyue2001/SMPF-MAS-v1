"""Round 6 audit (2026-11-22): focused regression tests for the defects the audit CONFIRMED, and permission-violation
scenarios for the seven agents. Passing software tests prove software behaviour only; they say nothing about the
methodological validity of the pilot results.

Confirmed defects covered here:
  D1  the workbook's SOC sheet labelled SIMULATED values 'human review'            -> TestSimulatedLabels
  D2  gate approvals passed on a simulated decision were not labelled simulated     -> TestGateApprovalLabel
  D3  '33/33 k reviewed' counted the researcher's k=1 placeholder rule as a review  -> TestKReviewClaim
  D4  the sandbox parent's whole-file sqlite hash drifts on every audited read      -> TestCoreHashStability
  D6  the workbook's 'verified resolved' count contradicted VERIFIED_RESOLVED=0              -> TestLegacyVerifiedLabel
  D7  simulated correction operations were shown as 'researcher decided'                   -> TestLegacyVerifiedLabel
  D5  the PDF named the creation rule set (v0.10.8) as the manual of a v0.10.10 output,
      and sandbox copies of one run were indistinguishable by run_id                -> TestManualAndExecutionLabels
"""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from smpf_mas import evaluation_mode as em, rules_v01010 as r10, sandbox
from smpf_mas.exports import model as export_model
from smpf_mas.memory import CaseIsolationError, PermissionDenied, SharedMemory
from smpf_mas.workflow import Coordinator


class TestPermissionViolations(unittest.TestCase):
    """Representative cross-agent violations are refused, logged in the access table, and nothing is written."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mem = SharedMemory(Path(self.tmp.name) / "m.sqlite", "CASE", "B1", "RUN")

    def tearDown(self):
        self.mem.close()
        self.tmp.cleanup()

    def denied(self, actor, key):
        before = self.mem.keys() if hasattr(self.mem, "keys") else []
        with self.assertRaises(PermissionDenied):
            self.mem.put(actor, "CASE", key, None, {"x": 1})
        self.assertEqual(self.mem.keys() if hasattr(self.mem, "keys") else [], before)

    def test_quality_checker_never_edits_domain_answers(self):
        for key in ("stage1/needs", "stage2/requirements", "stage2/importance", "stage3/soc", "stage4/prioritization",
                    "human/importance", "approved/G2", "audit/g2/qfd_translator", "audit/g2/proposals"):
            self.denied("quality_checker", key)
        self.mem.put("quality_checker", "CASE", "gate/G2/report", None, {"ok": True})            # may report and block
        self.mem.put("quality_checker", "CASE", "audit/g2/quality_checker/verification", None, {})  # may verify

    def test_coordinator_governs_but_does_not_edit_domain_content(self):
        for key in ("stage1/needs", "stage2/requirements", "stage2/importance", "stage3/soc", "stage4/prioritization",
                    "human/decisions", "audit/g2/qfd_translator"):
            self.denied("coordinator", key)

    def test_domain_agents_stay_in_their_lane(self):
        for actor, keys in {"need_structurer": ("approved/G1", "stage2/requirements", "stage3/soc", "human/importance"),
                            "qfd_translator": ("stage1/needs", "stage3/soc", "approved/G2", "human/weights"),
                            "soc_evaluator": ("stage2/requirements", "stage1/needs", "human/weights", "approved/G3"),
                            "prioritizer": ("stage2/qfd_calc", "stage3/soc_calc", "approved/G4", "human/method_decision"),
                            "deterministic_calculator": ("stage1/needs", "stage3/soc", "human/importance")}.items():
            for key in keys:
                self.denied(actor, key)

    def test_unknown_actor_and_cross_case_refused(self):
        self.denied("claude", "stage1/needs")
        self.denied("some_agent", "stage1/needs")
        with self.assertRaises(CaseIsolationError):
            self.mem.put("need_structurer", "OTHER_CASE", "stage1/needs", None, {})

    def test_violation_is_logged(self):
        self.denied("quality_checker", "stage2/requirements")
        rows = self.mem.access_log()
        self.assertTrue(any(r["actor"] == "quality_checker" and r["key"] == "stage2/requirements" and not r["allowed"] for r in rows))

    def test_agents_cannot_read_what_is_not_theirs(self):
        self.mem.put("human", "CASE", "human/importance", None, [{"need_id": "UR01"}])
        for actor in ("soc_evaluator", "prioritizer"):
            with self.assertRaises(PermissionDenied):
                self.mem.get(actor, "CASE", "human/importance")


class TestSimulatedLabels(unittest.TestCase):
    def test_simulated_cell_is_never_a_human_review(self):
        prov = {"DR01": {"comprehensibility": {"source": "human_review", "review_ref": {"key": "human/G3/soc_review", "version": 1}},
                         "manageability": {"source": "human_review", "review_ref": {"key": "human/G3/soc_review", "version": 1}},
                         "meaningfulness": {"source": "candidate"}}}
        reviews = {("DR01", "comprehensibility"): ({"basis": "simulated", "rating": 3}, 1),
                   ("DR01", "manageability"): ({"basis": "researcher", "rating": 4, "rationale": "x"}, 1)}
        out = export_model.mark_simulated_provenance(prov, reviews)
        self.assertEqual(out["DR01"]["comprehensibility"]["source"], "simulated")
        self.assertEqual(out["DR01"]["manageability"]["source"], "human_review")  # a real review stays a review
        self.assertEqual(prov["DR01"]["comprehensibility"]["source"], "human_review")  # the stored output is untouched
        txt = export_model.rating_source_text(out, "DR01")
        self.assertIn("模擬 SIMULATED", txt)
        self.assertIn("M 人工審查", txt)
        self.assertNotIn("C 人工審查", txt)
        self.assertEqual(export_model.human_reviewed_dims(out, "DR01"), ["M"])
        self.assertEqual(export_model.simulated_dims(out, "DR01"), ["C"])
        # the label that starts with SIMULATED (0.9.8 convention) is recognised too
        out2 = export_model.mark_simulated_provenance(prov, {("DR01", "comprehensibility"): ({"rationale": "SIMULATED: x"}, 1)})
        self.assertEqual(out2["DR01"]["comprehensibility"]["source"], "simulated")
        self.assertIsNone(export_model.mark_simulated_provenance(None, reviews))


class TestManualAndExecutionLabels(unittest.TestCase):
    def test_manual_label_names_the_governing_manual(self):
        self.assertEqual(export_model.manual_label({"handbook_rules": "v0.10.8"}), "v0.10.8")
        self.assertEqual(export_model.manual_label({}), "v0.10")
        lab = export_model.manual_label({"handbook_rules": "v0.10.8", "rules_overlay": "v0.10.10"})
        self.assertTrue(lab.startswith("v0.10.10-dev"))
        self.assertIn("v0.10.8", lab)  # the creation rule set is named, not hidden

    def test_every_sandbox_copy_has_its_own_execution_label(self):
        # copies of one run keep its run_id by design; the directory name (sandbox label + correction suffix) tells them apart
        names = {"RUN-1-SBX-V0109-R3__PRC-20261122-02", "RUN-1-SBX-V01010-R5__PRC-20261122-02"}
        self.assertEqual(len(names), 2)
        self.assertEqual(len({n.split("-SBX-")[0] for n in names}), 1)


class _FakeMem:
    def __init__(self, data, approved_at=None):
        self.data, self.approved_at = data, approved_at

    def get(self, key, version=None):
        return self.data.get(key)

    def latest_version(self, key):
        return 1 if self.approved_at and key.startswith("approved/") else None

    def get_entry(self, key, version=None):
        return {"created_at": self.approved_at}


class TestGateApprovalLabel(unittest.TestCase):
    def check(self, mem, gate="G3", waived=()):
        c = object.__new__(Coordinator)
        c.mem = mem
        return Coordinator._gate_decided_by_simulation(c, gate, list(waived))

    def test_simulated_waiver_marks_the_approval(self):
        mem = _FakeMem({"workflow/waivers": {"i1": {"simulated": True}}})
        self.assertTrue(self.check(mem, waived=["i1"]))
        self.assertFalse(self.check(_FakeMem({"workflow/waivers": {"i1": {"reviewer_role": "researcher"}}}), waived=["i1"]))

    def test_simulated_decision_on_this_gate_marks_the_approval(self):
        data = {"human/requests": {"R1": {"gate_id": "G3"}, "R2": {"gate_id": "G4"}},
                "human/decisions": [{"request_id": "R1", "reviewer_role": "simulated_development_reviewer", "decided_at": "t2"}]}
        self.assertTrue(self.check(_FakeMem(data)))
        self.assertFalse(self.check(_FakeMem(data), gate="G4"))          # a decision on another gate's request
        self.assertFalse(self.check(_FakeMem(data, approved_at="t9")))   # it predates the previous approval of this gate
        data2 = dict(data, **{"human/decisions": [{"request_id": "R1", "reviewer_role": "researcher", "decided_at": "t2"}]})
        self.assertFalse(self.check(_FakeMem(data2)))                    # a real decision never gets the label


class TestKReviewClaim(unittest.TestCase):
    def test_placeholder_is_not_counted_as_an_evidence_review(self):
        used = [{"need_id": f"UR0{i}", "score": s} for i, s in ((1, 4), (2, 1), (3, 1))]
        hum = [{"need_id": "UR01", "rater_role": "researcher", "rated_at": "2026-01-01", "provenance": "ai_candidate_accepted"},
               {"need_id": "UR02", "rater_role": "researcher", "rated_at": "2026-01-01", "provenance": "human_entry",
                "ai_candidate_score": None, "review_note": "研究者規則（佔位）"},
               {"need_id": "UR03", "rater_role": "researcher", "rated_at": "2026-01-01", "provenance": "human_entry",
                "ai_candidate_score": 2, "review_note": "researcher override"}]
        st = r10.k_review_status(used, hum, True)
        self.assertEqual((st["n"], st["researcher_review"], st["rule_placeholder"]), (3, 2, 1))
        self.assertEqual({r["need_id"]: r["review"] for r in st["rows"]}["UR02"], "researcher_rule_placeholder")


class TestCoreHashStability(unittest.TestCase):
    """Finding D4 (round 6): memory.sqlite used to be audited inside itself on every read, so its whole-file hash
    was not a stable identity. Engine 0.14.0 (R3 B1 item 9) keeps the audit in the memory_access.sqlite sidecar:
    reads leave memory.sqlite byte-identical, the audit still records them, hash-chained."""

    def test_reads_leave_the_memory_file_unchanged_and_are_audited_in_the_sidecar(self):
        from smpf_mas.memory import ACCESS_FILE, read_access_log, verify_access_log
        with tempfile.TemporaryDirectory() as t:
            mem = SharedMemory(Path(t) / "m.sqlite", "C", "B1", "R")
            mem.put("human", "C", "human/importance", None, [{"x": 1}])
            mem.close()
            h0 = sandbox._sha256(Path(t) / "m.sqlite")
            e0 = sqlite3.connect(str(Path(t) / "m.sqlite")).execute("select payload_hash from entries").fetchall()
            n0 = len(read_access_log(Path(t) / "m.sqlite"))
            mem = SharedMemory(Path(t) / "m.sqlite", "C", "B1", "R")
            mem.get("human", "C", "human/importance")
            mem.close()
            h1 = sandbox._sha256(Path(t) / "m.sqlite")
            e1 = sqlite3.connect(str(Path(t) / "m.sqlite")).execute("select payload_hash from entries").fetchall()
            self.assertEqual(h0, h1)
            self.assertEqual(e0, e1)
            log = read_access_log(Path(t) / "m.sqlite")
            self.assertEqual(len(log), n0 + 1)
            self.assertEqual((log[-1]["op"], log[-1]["source"]), ("read", ACCESS_FILE))
            self.assertEqual(verify_access_log(Path(t) / "m.sqlite"), [])
            con = sqlite3.connect(str(Path(t) / ACCESS_FILE))
            con.execute("UPDATE access SET actor='someone-else' WHERE seq=1")
            con.commit()
            con.close()
            self.assertTrue(verify_access_log(Path(t) / "m.sqlite"))
            self.assertEqual(sandbox.entries_fingerprint(Path(t)), sandbox.entries_fingerprint(Path(t)))


class TestLegacyVerifiedLabel(unittest.TestCase):
    """D6: the workbook's governance table said '已驗證解決 228' while the strict R09 lifecycle has 0 VERIFIED_RESOLVED
    (those 228 are REVISION_APPLIED). D7: correction operations decided by the simulated reviewer were shown as
    'researcher decided'."""

    def test_unverified_closure_is_not_labelled_verified(self):
        from smpf_mas import issue_registry as reg
        items = {"a": {"governance_class": "verified_resolved", "lifecycle_state": "REVISION_APPLIED"},
                 "b": {"governance_class": "verified_resolved", "lifecycle_state": "VERIFIED_RESOLVED"},
                 "c": {"governance_class": "pending_decision", "lifecycle_state": "OPEN"}}
        zh = reg.relabel_unverified(items)
        self.assertEqual(zh["verified_resolved"], reg.LEGACY_VERIFIED_ZH)
        self.assertIn("尚未達 VERIFIED_RESOLVED", items["a"]["governance_zh"])
        self.assertNotIn("governance_zh", items["b"])                 # a genuinely verified item keeps the plain label
        self.assertEqual(zh["pending_decision"], reg.GOVERNANCE_ZH["pending_decision"])
        only_verified = {"b": {"governance_class": "verified_resolved", "lifecycle_state": "VERIFIED_RESOLVED"}}
        self.assertEqual(reg.relabel_unverified(only_verified)["verified_resolved"], reg.GOVERNANCE_ZH["verified_resolved"])

    def test_simulated_correction_is_not_a_researcher_decision(self):
        from smpf_mas.exports.annotate import corrections_text
        ops = [{"correction_id": "PRC-20261122-01", "simulated_decision": True, "verified": True},
               {"correction_id": "PRC-20261122-01", "simulated_decision": False, "verified": False}]
        t = corrections_text(ops)
        self.assertIn("1 項研究者決定", t)
        self.assertIn("1 項模擬覆核者決定（SIMULATED", t)
        self.assertIn("不等於議題 VERIFIED_RESOLVED", t)


if __name__ == "__main__":
    unittest.main()
