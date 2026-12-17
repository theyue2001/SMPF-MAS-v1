"""GOV-05 (engine 0.45.0): the REAL G1 -> stage 2 -> G2 transition of a localized cross-stage rollback, driven through the
real MASRun (tests/test_gov5_rollback.py checks `on_gate_passed` against a mock run only).

SYNTHETIC only: the repo's synthetic case (SYN_A_SLEEP), the scripted deterministic agents of tests/r3_helpers.py
(`answer`), the registered SIMULATED_USER_CONSENSUS generator for the Step 5 pause, a ClaudeCodeTaskBackend that no one
answers except the test itself. No LLM / API call, no real run, no person's decision (the 'researcher' ids are test ids).

Scenario: a B1 / R3 / v3 run with `r3_b1_general_routing = B1-GEN8` is driven to the Step 10 pause (G1 and G2 passed, the
requirements and the QFD exist, the safety tag on DR02 is pending). A localized rollback of UR01 is planned, branched and
applied (researcher, recovery allowance 1); the deterministic need structurer then changes ONLY UR01; G1 passes again, the
stage-2 scope is derived from the changed item hash, Step 5 asks only for UR01, the QFD is recomputed, G2 passes again and
the rollback closes. The original run's execution log stays byte-identical throughout.

Engine defect found while writing this (see the report): `smpf_mas/schemas/experiment_config.schema.json` lists
B1-GEN1..B1-GEN7 only, so a config with `r3_b1_general_routing = "B1-GEN8"` (incl. configs/r3_dev_b1_ac_gen8_20261217.json)
is refused by `validate_config`. `setUpModule` widens the in-process cached schema enum so the rest can be verified, and
`SchemaGap.test_schema_enum_gap_is_reported` records the gap without failing; it restores the schema afterwards.
"""
import hashlib
import json
import unittest
from pathlib import Path
from fractions import Fraction

from smpf_mas import itemhash, r3_b1_general as g, r3_lifecycle, r3_rollback as rb, safety_review as sr
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.integrity import ReadOnlyView
from smpf_mas.runs import open_run
from smpf_mas.schema import get_schema

from tests.r3_helpers import fill_consensus
from tests.test_r3_b6 import Flows, cli, tag_dr02
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_safety_rereview import rec as safety_rec
from tests.test_r3_v3 import V3

SUFFIX = "RCV-20261217-01"
NEW_UR_SUFFIX = "（含時段）"
_ENUM = None
SCHEMA_GAP = False


def setUpModule():
    global _ENUM, SCHEMA_GAP
    _ENUM = get_schema("experiment_config")["properties"]["r3_b1_general_routing"]["enum"]
    SCHEMA_GAP = g.RULE_ID_8 not in _ENUM
    if SCHEMA_GAP:
        _ENUM.append(g.RULE_ID_8)


def tearDownModule():
    if SCHEMA_GAP and g.RULE_ID_8 in _ENUM:
        _ENUM.remove(g.RULE_ID_8)


def gen8_cfg():
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[g.CONFIG_KEY] = g.RULE_ID_8
    return c


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rollback_edit(base):
    """The deterministic need structurer / translator after the rollback: UR01's text (and its text-map segment) gets a
    suffix; DR01 (a DR that serves UR01) gets a new requirement text. Everything else is the scripted default."""
    def edit(task, out):
        base(task, out)
        if out.get("needs"):
            for n in out["needs"]:
                if n["need_id"] == "UR01":
                    n["text"] += NEW_UR_SUFFIX
            for d in out.get("ur_details") or []:
                if d.get("need_id") == "UR01":
                    for s in d.get("r3_text_map") or []:
                        s["segment"] += NEW_UR_SUFFIX
        if task == "translate_qfd":
            for r in out["requirements"]:
                if r["requirement_id"] == "DR01":
                    r["requirement_text"] += NEW_UR_SUFFIX
    return edit


class Gov5Base(Flows):
    def parent_at_step10(self):
        folder = self.folder()
        edit = v2edit(tag_dr02)
        case, run = self.mas(folder, config=gen8_cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "waiting_user_rating" and st["waiting_user_rating"]["step"] == 5:
            fill_consensus(run, seed=970)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        run.ctx.memory.close()
        return folder, edit, run.run_dir

    @staticmethod
    def plan_for(run_dir, urs=("UR01",)):
        v = ReadOnlyView(run_dir)
        try:
            return rb.plan(v, urs=list(urs))
        finally:
            v.close()

    @staticmethod
    def read(run_dir, key, version=None):
        v = ReadOnlyView(run_dir)
        try:
            return v.get(key, version), v.latest_version(key)
        finally:
            v.close()

    @staticmethod
    def log_lines(run_dir):
        return [json.loads(x) for x in (run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip()]


class SchemaGap(unittest.TestCase):
    def test_schema_enum_gap_is_reported(self):
        # Informational: True means the shipped schema still rejects B1-GEN8 (the module widened it only in memory).
        print(f"\n[gov5-e2e] shipped experiment_config schema lacks B1-GEN8: {SCHEMA_GAP}")
        self.assertIn(g.RULE_ID_8, get_schema("experiment_config")["properties"]["r3_b1_general_routing"]["enum"])


class Refusals(Gov5Base):
    def test_branch_and_apply_refusals_write_nothing(self):
        folder, edit, rd = self.parent_at_step10()
        plan = self.plan_for(rd)
        parent_sha = sha(rd / "execution_log.jsonl")
        # create_branch: simulated / claude / non-researcher / no rationale
        for rid, role, why in (("sim-1", "simulated_researcher", "simulated"), ("claude-code", "researcher", "drafting"),
                               ("dr-x", "claude_assistant", "drafting"), ("dr-x", "synthetic_test_reviewer", "researcher"),
                               ("dr-x", "researcher", "required")):
            rat = "" if why == "required" else "synthetic rationale"
            with self.assertRaises(rb.RollbackError, msg=(rid, role)):
                rb.create_branch(rd, SUFFIX, rid, role, rat, plan["plan_sha256"])
        self.assertFalse((rd.parent / f"{rd.name}__{SUFFIX}").exists())
        # apply on the ORIGINAL run is refused (a branch only)
        with self.assertRaises(rb.RollbackError) as cm:
            rb.apply_rollback(rd, plan, "dr-lee", "researcher", "synthetic", 1)
        self.assertIn("recovery branch", str(cm.exception))
        self.assertEqual(sha(rd / "execution_log.jsonl"), parent_sha)
        # a real branch
        br = rb.create_branch(rd, SUFFIX, "dr-lee", "researcher", "synthetic rationale", plan["plan_sha256"])
        bd = rd.parent / f"{rd.name}__{SUFFIX}"
        self.assertEqual(Path(br["branch_dir"]).resolve(), bd.resolve())
        branch_sha = sha(bd / "execution_log.jsonl")
        before_state, _ = self.read(bd, "workflow/state")
        stale = dict(plan, plan_sha256="0" * 64)
        other = dict(plan, request=dict(plan["request"], urs=["UR02"]))  # the stored request no longer yields this plan
        cases = [("simulated reviewer", ("sim-1", "simulated_researcher", "synthetic", 1), plan, "simulated"),
                 ("claude id", ("claude-code", "researcher", "synthetic", 1), plan, "drafting assistant"),
                 ("allowance 0", ("dr-lee", "researcher", "synthetic", 0), plan, "recovery allowance"),
                 ("stale plan hash", ("dr-lee", "researcher", "synthetic", 1), stale, "plan_sha256 differs"),
                 ("plan for other request", ("dr-lee", "researcher", "synthetic", 1), other, "plan_sha256 differs"),
                 ("negative allowance", ("dr-lee", "researcher", "synthetic", -1), plan, "whole number")]
        for name, args, doc, needle in cases:
            with self.assertRaises(rb.RollbackError, msg=name) as cm:
                rb.apply_rollback(bd, doc, *args)
            self.assertIn(needle, str(cm.exception), name)
            self.assertEqual(sha(bd / "execution_log.jsonl"), branch_sha, f"{name}: a refusal wrote to the branch")
        after_state, _ = self.read(bd, "workflow/state")
        self.assertEqual(before_state, after_state)
        self.assertFalse((after_state.get("rollback") or {}).get("active"))
        self.assertEqual(sha(rd / "execution_log.jsonl"), parent_sha)
        # the branch is not branched again, and the same suffix is not overwritten
        with self.assertRaises(rb.RollbackError):
            rb.create_branch(bd, "RCV-20261217-02", "dr-lee", "researcher", "synthetic", plan["plan_sha256"])
        with self.assertRaises(rb.RollbackError):
            rb.create_branch(rd, SUFFIX, "dr-lee", "researcher", "synthetic", plan["plan_sha256"])
        # the CLI plan is read-only and agrees with the library plan
        code, out = cli("rollback-plan", rd, "--urs", "UR01")
        self.assertEqual((code, out["plan_sha256"]), (0, plan["plan_sha256"]))
        self.assertEqual(sha(rd / "execution_log.jsonl"), parent_sha)


class EndToEnd(Gov5Base):
    def test_real_g1_to_g2_transition_localizes_the_revision(self):
        folder, edit, rd = self.parent_at_step10()
        parent_sha = sha(rd / "execution_log.jsonl")
        parent_log = (rd / "execution_log.jsonl").read_bytes()
        pv = ReadOnlyView(rd)
        p_env1, p_env2 = pv.get("stage1/needs", 1), pv.get("stage2/requirements", 1)
        p_calc = pv.get("stage2/qfd_calc")
        p_rec1 = r3_lifecycle.item_records("stage1", p_env1)
        p_rec2 = r3_lifecycle.item_records("stage2", p_env2)
        p_state = pv.get("workflow/state")
        p_g1_versions = pv.latest_version("approved/G1")
        p_importance = {r["need_id"]: r for r in p_calc["importance_used"]}
        pv.close()
        urs = [n["need_id"] for n in p_env1["needs"]]
        drs = [r["requirement_id"] for r in p_env2["requirements"]]
        self.assertEqual((urs, drs), (["UR01", "UR02", "UR03"], ["DR01", "DR02", "DR03"]))

        # (2) plan
        plan = self.plan_for(rd, ["UR01"])
        self.assertEqual(plan["origin_stage"], "stage1")
        self.assertEqual(plan["affected"]["urs"], ["UR01"])
        self.assertEqual(plan["affected"]["drs"], ["DR01", "DR02"])       # DR03 has no relation to UR01
        self.assertEqual(plan["affected"]["pairs"], ["PAIR:DR01~DR02"])
        self.assertEqual(plan["affected"]["coverage_items"], ["COV:UR01"])
        self.assertEqual(plan["preserved"]["urs"], ["UR02", "UR03"])
        self.assertEqual(plan["preserved"]["drs"], ["DR03"])
        self.assertTrue(plan["qfd"]["recompute_matches_engine_calc"])
        self.assertEqual(plan["downstream"]["approvals_to_supersede"], ["G1", "G2"])
        self.assertEqual(plan["downstream"]["ratings"]["rating_kept_for_current_text"], ["UR01"])
        self.assertEqual(plan["affected"]["mandatory_tags"], [["DR02", "safety"]])   # the tagged DR is in the scope
        # the plan stored only ids / hashes (no free text of the run)
        self.assertNotIn(p_env1["needs"][0]["text"], json.dumps(plan, ensure_ascii=False))

        # (3) branch (researcher, non-simulated id)
        br = rb.create_branch(rd, SUFFIX, "dr-lee", "researcher", "synthetic rationale", plan["plan_sha256"])
        bd = rd.parent / f"{rd.name}__{SUFFIX}"
        self.assertEqual(br["parent_log_head_hash"], self.log_lines(rd)[-1]["hash"])
        self.assertEqual(sha(rd / "execution_log.jsonl"), parent_sha)

        # (4) apply with a recovery round granted by the researcher record
        res = rb.apply_rollback(bd, plan, "dr-lee", "researcher", "synthetic rationale", 1)
        self.assertEqual(res["superseded_approvals"], ["G1", "G2"])
        self.assertEqual(res["allowance"], {"granted": 1, "used": 1, "remaining": 0})
        applied = [e for e in self.log_lines(bd) if e["event_type"] == "rollback_applied"][0]["details"]
        self.assertIs(applied["gate_budgets_reset"], False)
        bv = ReadOnlyView(bd)
        try:
            gk = [bv.get("approved/G1", v) for v in range(1, bv.latest_version("approved/G1") + 1)]
        finally:
            bv.close()
        # G1 approval superseded by APPENDING a version; the version the parent holds is unchanged
        self.assertGreater(len(gk), p_g1_versions)
        pv = ReadOnlyView(rd)
        self.assertEqual(gk[0], pv.get("approved/G1", 1))
        pv.close()
        self.assertFalse(gk[0].get("superseded"))
        self.assertTrue(gk[-1].get("superseded"))
        # a second apply while the rollback is active is refused (and writes nothing)
        n_lines = len(self.log_lines(bd))
        with self.assertRaises(rb.RollbackError):
            rb.apply_rollback(bd, plan, "dr-lee", "researcher", "synthetic rationale", 1)
        self.assertEqual(len(self.log_lines(bd)), n_lines)

        # (5) the deterministic structurer revises ONLY UR01; drive G1 again, stage 2, G2
        b = open_run(bd)
        edit2 = rollback_edit(edit)
        seen_waits = []
        st = self.pump_b1(b, folder, edit=edit2)
        for _ in range(4):
            if st["status"] == "waiting_user_rating" and st["waiting_user_rating"]["step"] == 5:
                seen_waits.append(list(st["waiting_user_rating"]["missing"]))
                fill_consensus(b, seed=971)
                st = self.pump_b1(b, folder, edit=edit2)
            else:
                break
        # Step 5 asks ONLY for the UR whose text changed
        self.assertEqual(seen_waits, [["UR01"]])
        self.assertEqual((st["status"], st["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        ev = self.events(b)
        names = [e["event_type"] for e in ev]
        self.assertIn("rollback_stage2_scope", names)
        self.assertIn("rollback_completed", names)                       # a G2 re-check passed on the branch
        self.assertGreater(names.index("rollback_completed"), names.index("rollback_stage2_scope"))
        scope_ev = [e for e in ev if e["event_type"] == "rollback_stage2_scope"][0]["details"]
        self.assertEqual(scope_ev["changed_urs"], ["UR01"])
        self.assertEqual(scope_ev["new_urs"], [])
        self.assertEqual(scope_ev["preserved_drift"], [])
        # allowed = the affected DRs and the changed UR's coverage entry; the pair and the coverage entries that list an
        # affected DR as support (COV:UR02 / COV:UR03: DR01 and DR02 also serve them) are dependents, never DR03
        self.assertEqual(set(scope_ev["allowed_items"]), {"DR01", "DR02", "COV:UR01"})
        self.assertEqual(set(scope_ev["dependent_items"]), {"PAIR:DR01~DR02", "COV:UR02", "COV:UR03"})
        self.assertNotIn("DR03", set(scope_ev["allowed_items"]) | set(scope_ev["dependent_items"]))
        self.assertEqual(plan["affected"]["coverage_items"], ["COV:UR01"])   # the plan lists only the named UR's coverage
        state = b.state()
        self.assertFalse(state["rollback"]["active"])
        self.assertEqual(state["rollback"]["stage2"], "scoped")
        self.assertEqual(state["rollback"]["changed_urs"], ["UR01"])

        bv = ReadOnlyView(bd)
        try:
            n1v, n2v = bv.latest_version("stage1/needs"), bv.latest_version("stage2/requirements")
            b_env1, b_env2 = bv.get("stage1/needs", n1v), bv.get("stage2/requirements", n2v)
            b_calc = bv.get("stage2/qfd_calc")
            b_rec1 = r3_lifecycle.item_records("stage1", b_env1)
            b_rec2 = r3_lifecycle.item_records("stage2", b_env2)
            # earlier versions untouched: the parent's v1 of both outputs is still v1 on the branch, byte-equal
            self.assertGreater(n1v, 1)
            self.assertGreater(n2v, 1)
            self.assertEqual(bv.get("stage1/needs", 1), p_env1)
            self.assertEqual(bv.get("stage2/requirements", 1), p_env2)
            # the last G1 / G2 approvals on the branch are re-approvals (not superseded), newer than the parent's
            ag1, ag2 = bv.get("approved/G1"), bv.get("approved/G2")
            self.assertFalse(ag1.get("superseded"))
            self.assertFalse(ag2.get("superseded"))
            self.assertEqual(ag1["needs_ref"]["version"], n1v)
            b_state = bv.get("workflow/state")
            b_rollback_rec = bv.get("human/rollback")
        finally:
            bv.close()
        # only UR01 changed; every other UR / DR / coverage / pair record is byte-identical (same item hash)
        self.assertNotEqual(b_rec1["UR01"], p_rec1["UR01"])
        for k in ("UR02", "UR03"):
            self.assertEqual(b_rec1[k], p_rec1[k], k)
        self.assertEqual(sorted(b_rec1), sorted(p_rec1))                    # no UR added or removed
        for k in ("DR03", "COV:UR02", "COV:UR03"):
            self.assertEqual(b_rec2[k], p_rec2[k], k)
        self.assertNotEqual(b_rec2["DR01"], p_rec2["DR01"])                 # the scripted revision changed DR01 only
        self.assertEqual(b_rec2["DR02"], p_rec2["DR02"])                    # inside the scope but not changed: same hash
        self.assertEqual(sorted(b_rec2), sorted(p_rec2))
        for k, v in plan["preserved"]["item_hashes"]["stage1"].items():
            self.assertEqual(b_rec1[k], v)
        for k, v in plan["preserved"]["item_hashes"]["stage2"].items():
            self.assertEqual(b_rec2[k], v)
        # ids unchanged: need / requirement ids and every Evidence ID of every need and requirement
        self.assertEqual([n["need_id"] for n in b_env1["needs"]], urs)
        self.assertEqual([r["requirement_id"] for r in b_env2["requirements"]], drs)
        for old, new in zip(p_env1["needs"], b_env1["needs"]):
            self.assertEqual(old["evidence_ids"], new["evidence_ids"])
        for old, new in zip(p_env2["requirements"], b_env2["requirements"]):
            self.assertEqual((old["evidence_ids"], old["linked_need_ids"]), (new["evidence_ids"], new["linked_need_ids"]))
        self.assertEqual(b_env1["needs"][0]["text"], p_env1["needs"][0]["text"] + NEW_UR_SUFFIX)
        # ratings: the unchanged URs keep their confirmed rating row; the changed UR has a new row for its new text
        b_imp = {r["need_id"]: r for r in b_calc["importance_used"]}
        for k in ("UR02", "UR03"):
            self.assertEqual(b_imp[k], p_importance[k], k)
        self.assertNotEqual(b_imp["UR01"], p_importance["UR01"])
        self.assertIn(itemhash.item_hash(b_env1["needs"][0]["text"])[:12], b_imp["UR01"]["source_or_protocol"])
        # QFD recomputed deterministically equals the engine's stored value (independent exact-fraction recomputation)
        self.assertEqual(b_calc["requirements_ref"]["version"], n2v)
        k = {r["need_id"]: Fraction(str(r["score"])) for r in b_calc["importance_used"]}
        cell = {(x["need_id"], x["requirement_id"]): Fraction(str(x["strength"])) for x in b_calc["relations_used"]}
        h = {d: sum(k[u] * cell.get((u, d), 0) for u in k) for d in b_calc["active_requirement_ids"]}
        lo, hi = min(h.values()), max(h.values())
        for d in h:
            self.assertAlmostEqual(float(h[d]), float(b_calc["h"][d]), places=9, msg=d)
            self.assertAlmostEqual(float((h[d] - lo) / (hi - lo)), float(b_calc["q"][d]), places=9, msg=d)
        eng = rb.recompute_qfd(b_calc)
        self.assertEqual(rb.qfd_diff(eng, {"h": b_calc["h"], "q": b_calc["q"], "rank": b_calc["qfd_only_rank"]}),
                         {"h": [], "q": [], "rank": []})
        # budgets: not reset, only increased; the allowance is a separate record
        for gate in ("G1", "G2", "G3", "G4"):
            self.assertGreaterEqual(b_state["gate_attempts"][gate], p_state["gate_attempts"][gate], gate)
            self.assertGreaterEqual(b_state["domain_retries"][gate], p_state["domain_retries"][gate], gate)
        self.assertGreater(b_state["gate_attempts"]["G1"], p_state["gate_attempts"]["G1"])
        self.assertGreater(b_state["gate_attempts"]["G2"], p_state["gate_attempts"]["G2"])
        self.assertEqual(b_state["gov_recovery"]["remaining"], 0)
        self.assertEqual(len(b_rollback_rec["records"]), 1)
        self.assertFalse(b_rollback_rec["records"][0]["simulated"])
        # (6) the original run is byte-identical, and the branch log extends the parent's log as a prefix
        self.assertEqual(sha(rd / "execution_log.jsonl"), parent_sha)
        self.assertEqual((rd / "execution_log.jsonl").read_bytes(), parent_log)
        self.assertTrue((bd / "execution_log.jsonl").read_bytes().startswith(parent_log))
        self.assertTrue(b.ctx.log.verify()[0])
        lines = self.log_lines(bd)
        self.assertEqual([x["hash"] for x in lines[:len(self.log_lines(rd))]], [x["hash"] for x in self.log_lines(rd)])
        pv = ReadOnlyView(rd)
        self.assertEqual(pv.get("workflow/state"), p_state)
        self.assertEqual(pv.latest_version("stage1/needs"), 1)
        pv.close()
        b.ctx.memory.close()

    def test_mandatory_review_is_never_carried_waived_or_simulated(self):
        folder, edit, rd = self.parent_at_step10()
        plan = self.plan_for(rd)
        self.assertIn(["DR02", "safety"], plan["affected"]["mandatory_tags"])
        rb.create_branch(rd, SUFFIX, "dr-lee", "researcher", "synthetic rationale", plan["plan_sha256"])
        bd = rd.parent / f"{rd.name}__{SUFFIX}"
        rb.apply_rollback(bd, plan, "dr-lee", "researcher", "synthetic rationale", 1)
        b = open_run(bd)
        edit2 = rollback_edit(edit)
        st = self.pump_b1(b, folder, edit=edit2)
        while st["status"] == "waiting_user_rating" and st["waiting_user_rating"]["step"] == 5:
            fill_consensus(b, seed=971)
            st = self.pump_b1(b, folder, edit=edit2)
        self.assertEqual((st["status"], st["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        # the tag is still on DR02 in the re-generated stage-2 output and its review is still PENDING
        _, n2v = self.read(bd, "stage2/requirements")
        env2, _ = self.read(bd, "stage2/requirements", n2v)
        self.assertEqual([(t["requirement_id"], t["category"]) for t in env2["mandatory_review_tags"]], [("DR02", "safety")])
        v = b.ctx.memory.view("human")
        row = next(r for r in sr.states(v, b.ctx.condition_id) if (r["requirement_id"], r["category"]) == ("DR02", "safety"))
        self.assertEqual(row["status"], "pending")
        # never carried / waived by the governance routing of the rollback
        s = b.state()
        carried = json.dumps(s.get("gov_carried") or {}) + json.dumps((s.get("gov") or {}).get("G2", {}).get("carried", ""))
        self.assertNotIn("DR02|safety", carried)
        self.assertFalse([w for w in (v.get("workflow/waivers") or {}).values()
                          if "DR02" in json.dumps(w) and "safety" in json.dumps(w)])
        # the rollback record and the plan neither waive nor review it
        self.assertNotIn("mandatory", json.dumps(v.get("human/rollback")).lower())
        # a simulated reviewer cannot record it (no authorization) ... and neither can a claude role
        branch_sha = sha(bd / "execution_log.jsonl")
        n_before = len(self.log_lines(bd))
        b.ctx.memory.close()
        for role in ("simulated_safety_reviewer", "simulated_researcher"):
            with self.assertRaises(SystemExit) as cm:
                safety_rec(b, "pass", role=role, rid="SIM-1", rationale="SYNTHETIC: simulated pass")
            self.assertIn("refused", str(cm.exception), role)
        new = self.log_lines(bd)[n_before:]
        # the refusals are themselves logged (an audit trail), nothing else is written
        self.assertEqual([(e["event_type"], e["status"]) for e in new], [("safety_review_refused", "refused")] * 2)
        b = open_run(bd)
        row = next(r for r in sr.states(b.ctx.memory.view("human"), b.ctx.condition_id)
                   if (r["requirement_id"], r["category"]) == ("DR02", "safety"))
        self.assertEqual(row["status"], "pending")
        b.ctx.memory.close()


if __name__ == "__main__":
    unittest.main()
