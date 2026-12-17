"""GOV-05 (engine 0.45.0): controlled cross-stage localized rollback - plan, branch, apply, recovery allowance.

STRUCTURAL synthetic data only (ids, numbers, placeholder strings; no interview text, no LLM, no real run). The run
has the shape of the observed B1 run: 10 URs, 15 DRs, every DR with exactly one positive relation; UR05-UR08 carry
G1 concerns; DR05, DR06, DR07, DR08, DR11, DR13, DR14, DR15 depend on them."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import control, itemhash, r3_lifecycle, r3_rollback as rb, scoring
from smpf_mas.execlog import ExecutionLog
from smpf_mas.integrity import ReadOnlyView
from smpf_mas.memory import SharedMemory
from smpf_mas.util import now_iso, write_json

CASE, COND, RUN = "SYN_GOV5_CASE", "B1", "RUN-SYN-GOV5"
URS = [f"UR{i:02d}" for i in range(1, 11)]
DRS = [f"DR{i:02d}" for i in range(1, 16)]
# every DR has exactly one positive relation (the observed shape)
UPSTREAM = {"DR01": "UR01", "DR02": "UR02", "DR03": "UR03", "DR04": "UR04", "DR05": "UR05", "DR06": "UR06",
            "DR07": "UR07", "DR08": "UR08", "DR09": "UR09", "DR10": "UR10", "DR11": "UR08", "DR12": "UR01",
            "DR13": "UR08", "DR14": "UR08", "DR15": "UR08"}
STRENGTH = {"DR01": 9, "DR02": 7, "DR03": 5, "DR04": 3, "DR05": 7, "DR06": 7, "DR07": 9, "DR08": 9, "DR09": 5,
            "DR10": 3, "DR11": 5, "DR12": 3, "DR13": 3, "DR14": 3, "DR15": 3}
K = {"UR01": 3.2, "UR02": 3.4, "UR03": 3.0, "UR04": 2.4, "UR05": 4.6, "UR06": 2.6, "UR07": 3.2, "UR08": 3.8,
     "UR09": 3.0, "UR10": 2.8}
AFFECTED_URS = ["UR05", "UR06", "UR07", "UR08"]
AFFECTED_DRS = ["DR05", "DR06", "DR07", "DR08", "DR11", "DR13", "DR14", "DR15"]
PRESERVED_URS = ["UR01", "UR02", "UR03", "UR04", "UR09", "UR10"]
PRESERVED_DRS = ["DR01", "DR02", "DR03", "DR04", "DR09", "DR10", "DR12"]
G1_ISSUES = {"UR05": ("SEMANTIC_QC_CLASSIFICATION_DOUBT", ["E025", "E026"]),
             "UR06": ("SEMANTIC_QC_SOLUTION_AS_NEED", ["E048"]),
             "UR07": ("SEMANTIC_QC_CLASSIFICATION_DOUBT", ["E044", "E041"]),
             "UR08": ("SEMANTIC_QC_CLASSIFICATION_DOUBT", ["E059", "E058"])}


def _needs_env():
    return {"needs": [{"need_id": u, "text": f"placeholder text {u}", "evidence_ids": [f"E1{i:02d}"],
                       "experience_level": "functional", "design_category": "performance"}
                      for i, u in enumerate(URS, 1)],
            "ur_details": [{"need_id": u, "note": "n"} for u in URS],
            "evidence_links": [{"evidence_id": f"E1{i:02d}", "target_id": u, "role": "direct_support"}
                               for i, u in enumerate(URS, 1)],
            "candidate_needs": [{"candidate_id": f"C{i:02d}", "formal_need_ids": [u]} for i, u in enumerate(URS, 1)]}


def _req_env():
    reqs, details, notes, cov = [], [], [], []
    for d in DRS:
        up = UPSTREAM[d]
        reqs.append({"requirement_id": d, "requirement_text": f"placeholder requirement {d}",
                     "evidence_ids": ["E200"], "linked_need_ids": [up], "status": "proposed",
                     "relations": [{"need_id": u, "strength": (STRENGTH[d] if u == up else 0)} for u in URS]})
        details.append({"requirement_id": d, "primary_need_ids": [up],
                        "r3_assumptions": [{"assumption_id": f"{d}-A1"}]})
        notes.append({"requirement_id": d, "need_id": up, "reason": "r"})
    for u in URS:
        cov.append({"need_id": u, "status": "full", "supporting_requirement_ids": [d for d in DRS if UPSTREAM[d] == u]})
    return {"requirements": reqs, "dr_details": details, "relation_notes": notes, "coverage": cov,
            "dr_conflicts": [{"requirement_a": "DR07", "requirement_b": "DR15", "severity": "high"},
                             {"requirement_a": "DR01", "requirement_b": "DR02", "severity": "low"}],
            "roof": [{"requirement_a": "DR07", "requirement_b": "DR15", "correlation": "negative"},
                     {"requirement_a": "DR03", "requirement_b": "DR04", "correlation": "positive"}],
            "mandatory_review_tags": [{"requirement_id": "DR07", "category": "privacy", "note": "x"},
                                      {"requirement_id": "DR01", "category": "safety", "note": "x"}],
            "negative_impacts": [], "evidence_links": []}


def _calc_doc(env2):
    rel = {(u, d): (STRENGTH[d] if UPSTREAM[d] == u else 0) for u in URS for d in DRS}  # all 150 cells, zeros included
    h = scoring.decimal_inputs_calculator().qfd_importance(K, DRS, rel)
    q = scoring.minmax_qfd(h)
    return {"active_requirement_ids": DRS, "need_ids": URS,
            "importance_used": [{"need_id": u, "score": K[u], "item_hash": itemhash.item_hash(f"placeholder text {u}")}
                                for u in URS],
            "relations_used": [{"need_id": u, "requirement_id": d, "strength": s} for (u, d), s in sorted(rel.items())],
            "h": h, "q": q, "qfd_only_rank": scoring.qfd_only_ranks(q),
            "requirements_ref": {"key": "stage2/requirements", "version": 1}}


def build_run(root: Path, through: str = "G1", name: str = "RUN") -> Path:
    """A synthetic run directory: memory + hash-chained log + control plane. through = the last approved gate."""
    d = root / name
    d.mkdir(parents=True)
    write_json(d / "run.json", {"run_id": RUN, "condition_id": COND, "case_id": CASE, "config": {}, "backend": {}})
    with mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}, clear=True):
        control.init_run(d, RUN, COND)
    log = ExecutionLog(d / "execution_log.jsonl", RUN, COND, CASE)
    log.event("run_created", status="created")
    mem = SharedMemory(d / "memory.sqlite", CASE, COND, RUN, log=log)
    try:
        env1, env2 = _needs_env(), _req_env()
        calc = _calc_doc(env2)
        mem.put("system_intake", CASE, "input/evidence",  None, [{"evidence_id": f"E{i:03d}", "text": f"placeholder {i}"}
                                                                  for i in range(1, 200)])
        mem.put("need_structurer", CASE, "stage1/needs", None, env1)
        mem.put("coordinator", CASE, "approved/G1", None,
                {"approved_need_ids": URS, "needs_ref": {"key": "stage1/needs", "version": 1}, "waived_issue_ids": []})
        mem.put("qfd_translator", CASE, "stage2/requirements", None, env2)
        mem.put("deterministic_calculator", CASE, "stage2/qfd_calc", None, calc)
        issues = [{"issue_id": f"g1{u}", "code": c, "subject": u, "evidence_ids": ev, "resolution": "carried_forward",
                   "severity": "escalate", "waivable": True} for u, (c, ev) in G1_ISSUES.items()]
        mem.put("quality_checker", CASE, "gate/G1/report", None, {"gate_id": "G1", "issues": issues, "decision": "pass"})
        mem.put("quality_checker", CASE, "gate/G1/semantic_qc", None,
                {"findings": [{"code": c.replace("SEMANTIC_QC_", ""), "subject": u, "evidence_ids": ev}
                              for u, (c, ev) in G1_ISSUES.items()]})
        g2 = [{"issue_id": "g2a", "code": "SEMANTIC_QC_RELATION_DOUBT", "subject": "DR11|UR08", "evidence_ids": ["E059", "E058"],
               "resolution": "open", "severity": "escalate", "waivable": True},
              {"issue_id": "g2b", "code": "SEMANTIC_QC_RELATION_DOUBT", "subject": "DR10|UR10", "evidence_ids": ["E080"],
               "resolution": "open", "severity": "escalate", "waivable": True},
              {"issue_id": "g2c", "code": "R3_TAGGED_ASSUMPTION_CONFIRM", "subject": "DR01", "evidence_ids": [],
               "resolution": "open", "severity": "escalate", "waivable": False}]
        mem.put("quality_checker", CASE, "gate/G2/report", None, {"gate_id": "G2", "issues": g2,
                                                                  "decision": "escalate_to_human"})
        mem.put("coordinator", CASE, "human/requests", None,
                {"REQ-G2-1": {"request_id": "REQ-G2-1", "gate_id": "G2", "gate_attempt": 7, "kind": "gate",
                              "issues": g2, "evidence_ids": [], "allowed_decisions": ["accept", "pause"],
                              "required_inputs": [], "status": "open", "created_at": now_iso()}})
        st = {"phase": "stage2", "status": "awaiting_human", "open_requests": ["REQ-G2-1"],
              "gate_attempts": {"G1": 6, "G2": 7, "G3": 0, "G4": 0}, "domain_retries": {"G1": 5, "G2": 6, "G3": 0, "G4": 0},
              "stage_attempts": {}, "stage_progress": {}, "revision_notes": {}, "retry_agents": {}, "r3_scope": {},
              "history": [], "gov_carried": {"G1": {f"c{u}": {"code": c, "subject": u, "attempt": 6}
                                                    for u, (c, _) in G1_ISSUES.items()}}}
        mem.put("coordinator", CASE, "workflow/state", None, st)
        # Step 5 ratings: confirmed per item hash of the UR text
        recs = [{"need_id": u, "item_hash": itemhash.item_hash(f"placeholder text {u}"), "consensus_score": int(K[u]),
                 "rating_status": "confirmed", "confirmed_at": now_iso(), "item_version": "v1"} for u in URS]
        mem.put("human", CASE, "human/consensus", None, {"imports": [{"step": 5, "exchange_id": "X1",
                                                                     "contains_simulated": True, "records": recs}]})
        if through in ("G2", "G3"):
            mem.put("coordinator", CASE, "approved/G2", None,
                    {"requirements_ref": {"key": "stage2/requirements", "version": 1},
                     "calc_ref": {"key": "stage2/qfd_calc", "version": 1}, "active_requirement_ids": DRS})
        if through == "G3":
            mem.put("coordinator", CASE, "approved/G3", None, {"calc_ref": {"key": "stage3/soc_calc", "version": 1},
                                                              "active_requirement_ids": DRS})
    finally:
        mem.close()
    return d


def _tree(d: Path) -> dict:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*"))
            if p.is_file() and p.name not in (".run.lock",)}


def _env_audit(root):
    return mock.patch.dict(os.environ, {"SMPF_AUDIT_ROOT": str(root / "audit")})


class RollbackBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        p = _env_audit(self.tmp)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}, clear=True)
        q.start()
        self.addCleanup(q.stop)

    def plan(self, run, **kw):
        v = ReadOnlyView(run)
        try:
            return rb.plan(v, **kw)
        finally:
            v.close()


class OriginStage(RollbackBase):
    def test_stage2_issue_with_upstream_concern_originates_in_stage1(self):
        run = build_run(self.tmp)
        v = ReadOnlyView(run)
        try:
            idx, conc = rb.issue_index(v), rb.upstream_concerns(v)
        finally:
            v.close()
        o = rb.origin_of(idx["g2a"], conc)  # DR11|UR08: UR08 has carried G1 concerns citing the same evidence
        self.assertEqual(o["stage"], "stage1")
        self.assertEqual(o["urs"], ["UR08"])
        self.assertEqual(o["shared_evidence"], ["E058", "E059"])
        self.assertIn("g1_carried_item", o["basis"])

    def test_stage2_issue_without_upstream_concern_stays_in_stage2(self):
        run = build_run(self.tmp)
        v = ReadOnlyView(run)
        try:
            idx, conc = rb.issue_index(v), rb.upstream_concerns(v)
        finally:
            v.close()
        self.assertEqual(rb.origin_of(idx["g2b"], conc)["stage"], "stage2")  # DR10|UR10: no concern on UR10
        self.assertEqual(rb.origin_of(idx["g2c"], conc)["stage"], "stage2")  # a DR's tagged assumption

    def test_g1_issue_and_context_issue(self):
        run = build_run(self.tmp)
        v = ReadOnlyView(run)
        try:
            idx, conc = rb.issue_index(v), rb.upstream_concerns(v)
        finally:
            v.close()
        self.assertEqual(rb.origin_of(idx["g1UR05"], conc)["stage"], "stage1")
        ctx = {"issue_id": "x", "gate": "G1", "code": "X", "subject": "stage1/context_analysis", "evidence_ids": []}
        self.assertEqual(rb.origin_of(ctx, conc)["stage"], "context")
        conflict = {"issue_id": "y", "gate": "G1", "code": "AGENT_REPORTED_CONFLICT", "subject": "context_analyst"}
        self.assertEqual(rb.origin_of(conflict, conc)["stage"], "context")

    def test_plan_from_issue_ids_localises_to_ur08(self):
        run = build_run(self.tmp)
        doc = self.plan(run, issue_ids=["g2a"])
        self.assertEqual(doc["origin_stage"], "stage1")
        self.assertEqual(doc["affected"]["urs"], ["UR08"])
        self.assertEqual(doc["affected"]["drs"], ["DR08", "DR11", "DR13", "DR14", "DR15"])

    def test_only_stage2_origin_needs_no_rollback(self):
        run = build_run(self.tmp)
        with self.assertRaises(rb.RollbackError):
            self.plan(run, issue_ids=["g2b", "g2c"])


class AffectedAndPreserved(RollbackBase):
    def setUp(self):
        super().setUp()
        self.run = build_run(self.tmp)
        self.doc = self.plan(self.run, urs=AFFECTED_URS)

    def test_affected_and_preserved_sets(self):
        a, p = self.doc["affected"], self.doc["preserved"]
        self.assertEqual(a["urs"], AFFECTED_URS)
        self.assertEqual(a["drs"], AFFECTED_DRS)
        self.assertEqual(p["urs"], PRESERVED_URS)
        self.assertEqual(p["drs"], PRESERVED_DRS)
        self.assertEqual(a["sole_upstream_drs"], AFFECTED_DRS)  # each depends on the affected URs alone
        self.assertEqual(a["pairs"], ["PAIR:DR07~DR15"])
        self.assertEqual(a["coverage_items"], [f"COV:{u}" for u in AFFECTED_URS])
        self.assertEqual({t[0] for t in a["mandatory_tags"]}, {"DR07"})
        self.assertIn("DR07-A1", a["assumption_ids"]["DR07"])

    def test_preserved_hashes_equal_item_records(self):
        v = ReadOnlyView(self.run)
        try:
            e = rb._stage_envs(v)
        finally:
            v.close()
        r1 = r3_lifecycle.item_records("stage1", e["env1"])
        r2 = r3_lifecycle.item_records("stage2", e["env2"])
        h = self.doc["preserved"]["item_hashes"]
        self.assertEqual(h["stage1"], {u: r1[u] for u in PRESERVED_URS})
        self.assertEqual(set(h["stage2"]), set(PRESERVED_DRS) | {"PAIR:DR01~DR02", "PAIR:DR03~DR04"} |
                         {f"COV:{u}" for u in PRESERVED_URS})
        for k, hv in h["stage2"].items():
            self.assertEqual(hv, r2[k])
        # nothing is both affected and preserved
        self.assertFalse(set(h["stage1"]) & set(AFFECTED_URS))
        self.assertFalse(set(h["stage2"]) & set(AFFECTED_DRS))
        self.assertTrue(rb.verify_preserved(self.doc, ReadOnlyView(self.run))["ok"])

    def test_verify_preserved_detects_a_change(self):
        # a new version of the stage-2 output that alters DR01 (a preserved item) is caught
        mem = SharedMemory(self.run / "memory.sqlite", CASE, COND, RUN)
        try:
            env2 = mem.get("qfd_translator", CASE, "stage2/requirements")
            env2["requirements"][0]["requirement_text"] = "altered"
            mem.put("qfd_translator", CASE, "stage2/requirements", None, env2)
        finally:
            mem.close()
        res = rb.verify_preserved(self.doc, ReadOnlyView(self.run))
        self.assertFalse(res["ok"])
        self.assertEqual(res["changed"]["stage2"], ["DR01"])

    def test_downstream_and_importance_binding(self):
        d = self.doc["downstream"]
        self.assertEqual(d["approvals_to_supersede"], ["G1"])
        self.assertEqual(set(d["importance_bound_to_item_hash"]), set(AFFECTED_URS))
        for u, rec in d["importance_bound_to_item_hash"].items():
            self.assertEqual(rec["item_hash"], itemhash.item_hash(f"placeholder text {u}"))
        # ratings are bound to the item hash of the CURRENT text: all are kept while the text is unchanged
        self.assertEqual(d["ratings"]["rating_kept_for_current_text"], AFFECTED_URS)
        self.assertEqual(d["ratings"]["no_rating_for_current_text"], [])

    def test_plan_is_read_only_and_reproducible(self):
        before = _tree(self.run)
        again = self.plan(self.run, urs=AFFECTED_URS)
        self.assertEqual(_tree(self.run), before)
        self.assertEqual(again["plan_sha256"], self.doc["plan_sha256"])

    def test_approvals_through_g3_are_all_listed(self):
        run = build_run(self.tmp, through="G3", name="RUN3")
        doc = self.plan(run, urs=["UR05"])
        self.assertEqual(doc["downstream"]["approvals_to_supersede"], ["G1", "G2", "G3"])


class QfdRecompute(RollbackBase):
    def setUp(self):
        super().setUp()
        self.run = build_run(self.tmp)
        v = ReadOnlyView(self.run)
        try:
            self.calc = rb._stage_envs(v)["calc2"]
        finally:
            v.close()

    def test_unchanged_case_reproduces_engine_values(self):
        out = rb.recompute_qfd(self.calc)
        for d in DRS:
            self.assertAlmostEqual(out["h"][d], self.calc["h"][d], places=9)
            self.assertAlmostEqual(out["q"][d], self.calc["q"][d], places=9)
            self.assertEqual(out["rank"][d], self.calc["qfd_only_rank"][d])
        self.assertTrue(self.plan(self.run, urs=AFFECTED_URS)["qfd"]["recompute_matches_engine_calc"])

    def test_change_confined_to_affected_rows(self):
        # UR05 / UR06 change (k and a relation); DR08 (the h maximum) and DR13-15 (the minimum) are untouched -> Min-Max anchors stay
        base = rb.recompute_qfd(self.calc)
        after = rb.recompute_qfd(self.calc, k_over={"UR05": 4.0, "UR06": 3.0}, rel_over={("UR06", "DR06"): 5})
        diff = rb.qfd_diff(base, after)
        self.assertEqual(diff["h"], ["DR05", "DR06"])
        self.assertEqual(diff["q"], ["DR05", "DR06"])  # the anchors did not move: no other Q changes
        for d in set(DRS) - {"DR05", "DR06"}:
            self.assertEqual(after["h"][d], base["h"][d])

    def test_anchor_change_reaches_every_q(self):
        base = rb.recompute_qfd(self.calc)
        after = rb.recompute_qfd(self.calc, k_over={"UR08": 1.0})  # DR08 is the h maximum
        diff = rb.qfd_diff(base, after)
        self.assertEqual(set(diff["h"]), {"DR08", "DR11", "DR13", "DR14", "DR15"})
        self.assertGreater(len(diff["q"]), len(diff["h"]))  # renormalisation reaches rows whose h did not change
        reach = rb.qfd_reach(self.calc, AFFECTED_DRS)
        self.assertTrue(reach["q_reaches_all_rows"])
        self.assertFalse(rb.qfd_reach(self.calc, ["DR01", "DR02"])["q_reaches_all_rows"])


class BranchAndApply(RollbackBase):
    def setUp(self):
        super().setUp()
        self.run = build_run(self.tmp)
        self.doc = self.plan(self.run, urs=AFFECTED_URS)

    def branch(self, run=None, suffix="RCV-20261217-01"):
        return rb.create_branch(run or self.run, suffix, "R-1", "researcher", "recovery of G1 concerns",
                                self.doc["plan_sha256"])

    def test_branch_preserves_original_and_records_lineage(self):
        before = _tree(self.run)
        rec = self.branch()
        self.assertEqual(_tree(self.run), before)  # byte-identical, every file
        dest = Path(rec["branch_dir"])
        self.assertTrue((dest / rb.BRANCH_FILE).exists())
        log = ExecutionLog(dest / "execution_log.jsonl", RUN, COND, CASE)
        self.assertTrue(log.verify()[0])
        last = log.read()[-1]
        self.assertEqual(last["event_type"], "recovery_branch_created")
        self.assertEqual(last["details"]["parent_log_head_hash"], rec["parent_log_head_hash"])
        parent = ExecutionLog(self.run / "execution_log.jsonl", RUN, COND, CASE).read()
        self.assertEqual(parent[-1]["hash"], rec["parent_log_head_hash"])
        self.assertEqual(log.read()[:-1], parent)  # the parent's history is the branch's prefix, unchanged
        self.assertTrue(ExecutionLog(self.run / "execution_log.jsonl", RUN, COND, CASE).verify()[0])

    def test_branch_of_a_branch_refused_and_reviewer_checked(self):
        rec = self.branch()
        with self.assertRaises(rb.RollbackError):
            rb.create_branch(rec["branch_dir"], "RCV-20261217-02", "R-1", "researcher", "x")
        with self.assertRaises(rb.RollbackError):
            rb.create_branch(self.run, "RCV-20261217-03", "R-1", "simulated_researcher", "x")
        with self.assertRaises(rb.RollbackError):
            rb.create_branch(self.run, "bad suffix", "R-1", "researcher", "x")

    def _apply(self, dest, rounds=1, **kw):
        return rb.apply_rollback(dest, self.doc, kw.get("rid", "R-1"), kw.get("role", "researcher"),
                                 kw.get("why", "recovery"), rounds)

    def test_apply_supersedes_append_only_and_scopes_the_state(self):
        dest = Path(self.branch()["branch_dir"])
        parent_before = _tree(self.run)
        res = self._apply(dest)
        self.assertEqual(res["superseded_approvals"], ["G1"])
        self.assertEqual(_tree(self.run), parent_before)  # the original run is never written
        v = ReadOnlyView(dest)
        try:
            # approvals: the old version stays, a marker is appended
            self.assertEqual(v.latest_version("approved/G1"), 2)
            self.assertFalse(v.get("approved/G1", 1).get("superseded"))
            self.assertTrue(v.get("approved/G1", 2)["superseded"])
            st = v.get("workflow/state")
            self.assertEqual(st["phase"], "stage1")
            self.assertEqual(st["status"], "running")
            self.assertEqual(st["r3_scope"]["stage1"]["allowed_items"], AFFECTED_URS)
            self.assertEqual(st["retry_agents"]["stage1"], ["need_structurer"])
            self.assertEqual(st["open_requests"], [])
            self.assertEqual(v.get("human/requests")["REQ-G2-1"]["status"], "withdrawn")
            self.assertTrue(st["rollback"]["active"])
            self.assertEqual(st["domain_retries"], {"G1": 5, "G2": 6, "G3": 0, "G4": 0})  # no budget reset
            self.assertEqual(st["gate_attempts"], {"G1": 6, "G2": 7, "G3": 0, "G4": 0})
            self.assertEqual(st["gov_recovery"]["remaining"], 0)
            rec = v.get("human/rollback")["records"][0]
            self.assertTrue(rec["applied"] and not rec["simulated"])
            # the earlier versions of every domain output are untouched
            self.assertEqual(v.latest_version("stage1/needs"), 1)
            self.assertEqual(v.latest_version("stage2/requirements"), 1)
            # preserved items still byte-identical
            self.assertTrue(rb.verify_preserved(self.doc, v)["ok"])
        finally:
            v.close()
        log = ExecutionLog(dest / "execution_log.jsonl", RUN, COND, CASE)
        self.assertTrue(log.verify()[0])
        kinds = [r["event_type"] for r in log.read()]
        self.assertIn("approval_superseded", kinds)
        self.assertEqual(kinds[-1], "rollback_applied")
        self.assertFalse(log.read()[-1]["details"]["gate_budgets_reset"])

    def test_recovery_budget_guard(self):
        dest = Path(self.branch()["branch_dir"])
        before = _tree(dest)
        with self.assertRaises(rb.RollbackError) as cm:
            self._apply(dest, rounds=0)
        self.assertIn("recovery allowance", str(cm.exception))
        self.assertEqual(_tree(dest), before)  # refused before anything was written
        self._apply(dest, rounds=1)  # one round granted and used ...
        # ... a second rollback on the same branch needs the first to finish, and a new grant
        st = rb._get(ReadOnlyView(dest), "workflow/state")
        self.assertTrue(st["rollback"]["active"])
        with self.assertRaises(rb.RollbackError):
            self._apply(dest, rounds=1)
        v = ReadOnlyView(dest)
        try:
            self.assertEqual(rb.allowance(rb.records_of(v)), {"granted": 1, "used": 1, "remaining": 0})
        finally:
            v.close()

    def test_allowance_arithmetic(self):
        self.assertEqual(rb.allowance([]), {"granted": 0, "used": 0, "remaining": 0})
        recs = [{"recovery_rounds": 2, "applied": True}, {"recovery_rounds": 1, "applied": True, "simulated": True}]
        self.assertEqual(rb.allowance(recs), {"granted": 2, "used": 2, "remaining": 0})  # a simulated grant never counts

    def test_simulated_and_non_researcher_reviewers_refused(self):
        dest = Path(self.branch()["branch_dir"])
        before = _tree(dest)
        for role in ("simulated_researcher", "designated_reviewer", "claude_code"):
            with self.assertRaises(rb.RollbackError):
                self._apply(dest, role=role)
        with self.assertRaises(rb.RollbackError):
            self._apply(dest, rid="claude-session")
        with self.assertRaises(rb.RollbackError):
            self._apply(dest, why="  ")
        self.assertEqual(_tree(dest), before)

    def test_apply_refused_on_the_original_run(self):
        before = _tree(self.run)
        with self.assertRaises(rb.RollbackError):
            rb.apply_rollback(self.run, self.doc, "R-1", "researcher", "x", 1)
        self.assertEqual(_tree(self.run), before)

    def test_stale_plan_refused(self):
        dest = Path(self.branch()["branch_dir"])
        mem = SharedMemory(dest / "memory.sqlite", CASE, COND, RUN)
        try:
            env2 = mem.get("qfd_translator", CASE, "stage2/requirements")
            env2["requirements"][1]["requirement_text"] = "changed after the plan"
            mem.put("qfd_translator", CASE, "stage2/requirements", None, env2)
        finally:
            mem.close()
        with self.assertRaises(rb.RollbackError) as cm:
            self._apply(dest)
        self.assertIn("plan_sha256", str(cm.exception))

    def test_plan_on_the_original_is_unchanged_after_all_of_it(self):
        before = _tree(self.run)
        dest = Path(self.branch()["branch_dir"])
        self._apply(dest)
        self.assertEqual(_tree(self.run), before)
        self.assertTrue(ExecutionLog(self.run / "execution_log.jsonl", RUN, COND, CASE).verify()[0])


class WorkflowHook(RollbackBase):
    """on_gate_passed with a minimal run object (the hook reads and writes the state dict and the log only)."""

    def _hook_run(self, dest):
        from smpf_mas.agents.quality import QualityChecker
        log = ExecutionLog(dest / "execution_log.jsonl", RUN, COND, CASE)
        mem = SharedMemory(dest / "memory.sqlite", CASE, COND, RUN, log=log)
        ctx = mock.Mock()
        ctx.log, ctx.config = log, {}
        ctx.memory = mem
        return mem, ctx, mock.patch.object(QualityChecker, "__init__", lambda s, c: setattr(s, "mem", mem.view("quality_checker")))

    def _setup(self):
        run = build_run(self.tmp)
        doc = self.plan(run, urs=AFFECTED_URS)
        dest = Path(rb.create_branch(run, "RCV-20261217-01", "R-1", "researcher", "r", doc["plan_sha256"])["branch_dir"])
        rb.apply_rollback(dest, doc, "R-1", "researcher", "r", 1)
        return run, doc, dest

    def test_g1_repass_unchanged_goes_back_to_g2_recheck(self):
        _, doc, dest = self._setup()
        mem, ctx, patch = self._hook_run(dest)
        try:
            st = dict(mem.get("coordinator", CASE, "workflow/state"))
            # G1 passes again with the identical needs (a new approval referencing the same needs version)
            mem.put("coordinator", CASE, "approved/G1", None,
                    {"approved_need_ids": URS, "needs_ref": {"key": "stage1/needs", "version": 1}, "waived_issue_ids": []})
            st["phase"] = "stage2"
            with patch:
                rb.on_gate_passed(types.SimpleNamespace(ctx=ctx), st, "G1")
            self.assertEqual(st["rollback"]["stage2"], "not_needed")
            self.assertEqual(st["phase"], "G2")
            self.assertTrue(st["rollback"]["active"])
            with patch:
                rb.on_gate_passed(types.SimpleNamespace(ctx=ctx), st, "G2")
            self.assertFalse(st["rollback"]["active"])
        finally:
            mem.close()

    def test_g1_repass_with_changed_ur_scopes_stage2_to_its_drs(self):
        _, doc, dest = self._setup()
        mem, ctx, patch = self._hook_run(dest)
        try:
            env1 = mem.get("need_structurer", CASE, "stage1/needs")
            for n in env1["needs"]:
                if n["need_id"] == "UR08":
                    n["text"] = "revised placeholder text UR08"
            v2 = mem.put("need_structurer", CASE, "stage1/needs", None, env1)
            mem.put("coordinator", CASE, "approved/G1", None,
                    {"approved_need_ids": URS, "needs_ref": {"key": "stage1/needs", "version": v2}, "waived_issue_ids": []})
            st = dict(mem.get("coordinator", CASE, "workflow/state"))
            st["phase"] = "stage2"
            with patch:
                rb.on_gate_passed(types.SimpleNamespace(ctx=ctx), st, "G1")
            self.assertEqual(st["rollback"]["changed_urs"], ["UR08"])
            self.assertEqual(st["rollback"]["preserved_drift"], {"stage1": []})
            scope = st["r3_scope"]["stage2"]
            self.assertEqual(sorted(scope["allowed_items"]), sorted(["DR08", "DR11", "DR13", "DR14", "DR15", "COV:UR08"]))
            self.assertIn("PAIR:DR07~DR15", scope["dependent_items"])
            # the revised text has NO confirmed rating (item hash differs): Step 5 asks only for UR08
            v = mem.view("deterministic_calculator")
            from smpf_mas import consensus
            needs = env1["needs"]
            stt = consensus.state(v, 5, consensus.step_items(5, needs))
            self.assertEqual(stt["missing"], ["UR08"])
        finally:
            mem.close()


import types  # noqa: E402  (used by WorkflowHook)


class PackageSessionGuard(RollbackBase):
    def test_branch_and_apply_refused_inside_a_package_session(self):
        from smpf_mas import cli
        run = build_run(self.tmp)
        doc = self.plan(run, urs=AFFECTED_URS)
        write_json(self.tmp / "plan.json", doc)
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            (self.tmp / "smpf_package.json").write_text("{}", encoding="utf-8")
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
                a = argparse.Namespace(run_dir=str(run), suffix="RCV-20261217-01", reviewer_id="R-1",
                                       reviewer_role="researcher", rationale="r", plan=None)
                with self.assertRaises(SystemExit) as cm:
                    cli.cmd_rollback_branch(a)
                self.assertIn("refused", str(cm.exception))
                b = argparse.Namespace(branch_dir=str(run), plan=str(self.tmp / "plan.json"), reviewer_id="R-1",
                                       reviewer_role="researcher", rationale="r", recovery_rounds=1)
                with self.assertRaises(SystemExit) as cm2:
                    cli.cmd_rollback_apply(b)
                self.assertIn("refused", str(cm2.exception))
            self.assertFalse((self.tmp / "RUN__RCV-20261217-01").exists())
        finally:
            os.chdir(cwd)

    def test_plan_command_is_read_only_and_writes_only_to_out(self):
        from smpf_mas import cli
        run = build_run(self.tmp)
        before = _tree(run)
        out = self.tmp / "out"
        a = argparse.Namespace(run_dir=str(run), urs="UR05,UR06,UR07,UR08", issues=None, origin=None, out=str(out))
        with mock.patch("sys.stdout", new=mock.MagicMock()):
            cli.cmd_rollback_plan(a)
        self.assertEqual(_tree(run), before)
        self.assertTrue((out / "rollback_plan.json").exists() and (out / "rollback_plan.md").exists())
        doc = json.loads((out / "rollback_plan.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["affected"]["drs"], AFFECTED_DRS)
        self.assertNotIn("placeholder", (out / "rollback_plan.md").read_text(encoding="utf-8"))  # ids only, no run text


if __name__ == "__main__":
    unittest.main()
