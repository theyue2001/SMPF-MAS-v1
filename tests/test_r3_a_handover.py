"""Engine 0.28.0: condition A's pre-registered handover R-A1 (researcher's choice in the build14 review; consolidated
report section 2.4 / 2.5). Synthetic case, test channel, DEVELOPMENT; nothing here is a person's decision.

Within the budget A revises as before. When the C-8 budget is used up and only tier T5 / T6 issues are open, an
`r3_a_handover: "R-A1"` run hands over with those issues as unresolved, non-blocking limitations; any other open
issue keeps the stop. A config without the key behaves as engine 0.27.1. The tier table agrees with B1: every T5 / T6
code is one B1 may carry on with (waivable), every code B1 may never waive blocks A too.
"""
import json
import unittest

from openpyxl import load_workbook

from smpf_mas import r3_a_handover as ra1
from smpf_mas import r3_audit
from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import SEMANTIC_QC_CODES, SEMANTIC_QC_CODES_V1, ClaudeCodeTaskBackend
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests.test_r3_b6 import cli
from tests.test_r3_gov_v2_flows import V2, V2Flows, v2edit


def V2RA1(ruleset="v2", **params):
    cfg = V2(**params)
    cfg[ra1.CONFIG_KEY] = ra1.RULE_ID
    cfg["r3_ruleset"] = ruleset  # engine 0.29.0: "v3" = v2 plus D-17 (OTHER (a) in R-A1)
    return cfg


def self_check_says(*codes, stage="stage1", subject="UR01"):
    """A's own self-check reports the same finding(s) on UR01 every round; the self-revision changes nothing."""
    def inner(task, out):
        if task == "self_check" and out["stage"] == stage:
            for c in codes:
                out["findings"].append({"subject": subject, "code": c, "message": f"own check: {c}",
                                        "evidence_ids": []})
            for c in out["checklist_results"]:
                if c["item_id"] == subject:
                    c["verdict"] = "finding"
    return v2edit(inner)


class TierTable(unittest.TestCase):
    def test_handover_tiers_are_what_b1_may_carry_on_with(self):
        handover = ra1.T5_CLASSIFICATION | ra1.T6_ADVISORY
        for c in handover:
            self.assertNotIn(c, r3_audit.NON_WAIVABLE)
            self.assertNotIn(f"SEMANTIC_QC_{c}", r3_audit.NON_WAIVABLE)
            self.assertIn(ra1.tier(c), ra1.HANDOVER_TIERS)
        qc = {c for c in handover if c in SEMANTIC_QC_CODES}  # B1 registers every QC finding waivable
        self.assertEqual(handover - qc, {"R3_COVERAGE_GAP"})

    def test_everything_b1_may_never_waive_blocks_a(self):
        for c in sorted(r3_audit.NON_WAIVABLE) + ["SCHEMA_INVALID", "R3_SAFETY_REVIEW_PENDING"]:
            self.assertNotIn(ra1.tier(c), ra1.HANDOVER_TIERS, c)

    def test_approved_tiers_and_open_choices(self):
        self.assertEqual(ra1.tier("CLASSIFICATION_DOUBT"), "T5")
        self.assertEqual(ra1.tier("COMPOUND_NEED"), "T6")
        self.assertEqual(ra1.tier("R3_COVERAGE_GAP"), "T6")
        self.assertEqual(ra1.tier("R3_CORE_UNDETERMINED"), "T3")
        self.assertEqual(ra1.tier("R3_COVERAGE_CORE_PARTIAL"), "T3")
        self.assertEqual(ra1.tier("EVIDENCE_DOES_NOT_SUPPORT"), "T2")
        self.assertEqual(ra1.tier("R3_COUNTEREVIDENCE_UNHANDLED"), "T2")
        self.assertEqual(ra1.tier("SAFEGUARD_UNCLEAR"), "T4")
        self.assertEqual(ra1.tier("OTHER"), "OTHER_UNRESTRICTED")  # (a) needs the v3 agent rule: blocks in v2
        self.assertEqual(ra1.tier("OTHER", V2RA1(ruleset="v3")), "T6")  # RD-R3-D17-20261203: OTHER (a)
        self.assertEqual(ra1.tier("R3_COUNTEREVIDENCE_REMOVED"), "T2")  # engine 0.29.0 (P-4)
        for c in ("CONSTRAINT_NOT_REFLECTED", "ADJUDICATION_NOT_REFLECTED", "R3_EVIDENCE_LINK_INVALID", "NEW_CODE"):
            self.assertEqual(ra1.tier(c), "UNLISTED", c)  # not in the approved table: blocks
        self.assertEqual({ra1.tier(c) for c in SEMANTIC_QC_CODES_V1} - {"UNLISTED"},
                         {"T2", "T4", "T5", "T6", "OTHER_UNRESTRICTED"})

    def test_decide_needs_only_handover_tiers(self):
        i = lambda c: {"issue_key": f"stage1:{c}:UR01", "code": c}  # noqa: E731
        self.assertTrue(ra1.decide([i("CLASSIFICATION_DOUBT"), i("COMPOUND_NEED")])["allowed"])
        self.assertFalse(ra1.decide([i("CLASSIFICATION_DOUBT"), i("OTHER")])["allowed"])
        self.assertFalse(ra1.decide([i("CLASSIFICATION_DOUBT"), i("R3_CORE_UNDETERMINED")])["allowed"])
        self.assertFalse(ra1.decide([])["allowed"])

    def test_opt_in_and_only_with_the_v1_family(self):
        self.assertFalse(ra1.enabled(V2()))
        self.assertTrue(ra1.enabled(V2RA1()))
        cfg = V2RA1()
        cfg.pop("r3_ruleset")
        self.assertFalse(ra1.enabled(cfg))


class HandoverFlows(V2Flows):
    def new_a(self, folder, cfg):
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        return BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)

    def test_without_the_key_a_still_stops_on_the_budget(self):  # engine 0.27.1 behaviour kept
        folder = self.folder()
        run = self.new_a(folder, V2())
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "stopped", res)
        st = run.state()
        self.assertEqual((st["stop"]["reason"], st["stop"]["stage"]), ("d04_budget", "stage1"))
        self.assertEqual(self.events(run, "r3_a_handover"), [])

    def test_only_t5_t6_left_hands_over_as_recorded_limitations(self):
        folder = self.folder()
        run = self.new_a(folder, V2RA1())
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT", "COMPOUND_NEED"))
        self.assertEqual(res["status"], "completed", res)
        rounds = [e["status"] for e in self.events(run, "d04_round") if e["stage"] == "stage1"]
        self.assertEqual(rounds[-1], "BUDGET")  # same budget as before (D-19 unchanged)
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["handover"])
        self.assertEqual(sorted(ho[0]["details"]["tiers"].values()), ["T5", "T6"])
        lim = run.state()["self_check"]["stage1"]["handover"]["limitations"]
        self.assertEqual(sorted(x["code"] for x in lim), ["CLASSIFICATION_DOUBT", "COMPOUND_NEED"])
        self.assertTrue(all(x["basis"] == ra1.BASIS for x in lim))
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["schema_errors"], [])
        rel = out["release"]
        self.assertEqual(rel["analysis_status"], "complete")
        self.assertEqual(sorted(x["code"] for x in rel["a_handover_limitations"]),
                         ["CLASSIFICATION_DOUBT", "COMPOUND_NEED"])
        recs = [r for r in out["r3_audit"]["issue_records"] if r.get("exception_basis") == ra1.BASIS]
        self.assertEqual(len(recs), 2, out["r3_audit"]["issue_records"])
        for r in recs:  # unresolved, never "approved_exception" (nobody accepted it) and never "verified_corrected"
            self.assertEqual((r["status"], r["blocking"], r["verified_by"]), ("unresolved", False, None))
            self.assertEqual(r["affected_ids"], ["UR01"])
        exp = export_run(run.run_dir)
        doc = read_json(exp["x05"]["path"])
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertIn("R-A1", doc["note"])
        self.assertEqual(len([r for r in doc["r3_audit"]["issue_records"]
                              if r.get("exception_basis") == ra1.BASIS]), 2)
        ws = load_workbook(exp["xlsx"])["R3發布狀態"]
        cells = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=2).value for r in range(1, ws.max_row + 1)}
        self.assertIn("A 交棒限制（R-A1）", cells)
        self.assertIn("未經人接受", cells["A 交棒限制（R-A1）"])

    def test_other_still_stops_in_a_v2_run(self):  # (a) needs the v3 agent rule that restricts OTHER
        folder = self.folder()
        run = self.new_a(folder, V2RA1())
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT", "OTHER"))
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(run.state()["stop"]["reason"], "d04_budget")
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["stop"])
        self.assertEqual([k.split(":")[1] for k in ho[0]["details"]["blocking"]], ["OTHER"])

    def test_other_is_advisory_in_a_v3_run(self):  # RD-R3-D17-20261203: OTHER (a)
        folder = self.folder()
        run = self.new_a(folder, V2RA1(ruleset="v3"))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT", "OTHER"))
        self.assertEqual(res["status"], "completed", res)
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["handover"])
        self.assertEqual(sorted(ho[0]["details"]["tiers"].values()), ["T5", "T6"])

    def test_an_evidence_fidelity_finding_still_stops(self):  # T2
        folder = self.folder()
        run = self.new_a(folder, V2RA1())
        res = self.drive_a(run, folder, edit=self_check_says("EVIDENCE_DOES_NOT_SUPPORT"))
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(run.state()["stop"]["reason"], "d04_budget")
        self.assertEqual(json.dumps(run.state()["self_check"]["stage1"].get("handover")), "null")


if __name__ == "__main__":
    unittest.main()
