"""Engine 0.44.0, second part (researcher's decisions of 2026-12-17 on the 0.44.0 report; DEVELOPMENT, synthetic fixtures only):

  * the Context Analysis Agent may read ONLY its own immediately preceding output of this task in this case (memory.get_previous_own),
    only during a controlled rollback; a plain read, every other key, every other actor and every other writer stay denied;
  * IDS1 reaches G4: a deterministic Evidence ID - UR - DR - QFD relation - SOC - final prioritization trace (no LLM call);
  * after a context-analysis revision the need structurer re-runs only when the needs are materially affected (structural rule);
  * the shared analytical rules (COV1, QFD1, IDS1) are the same keys in the A and the B1 configs; A's recorded config is untouched;
  * a full synthetic B1 run through the four stages and the thirteen steps, with the House of Quality and the numbers verified, and
    the same for A.
No formula, scale, weight, ranking rule or budget (6 / 6 / 2 / 0) is touched; nothing here is a person's decision.
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from smpf_mas import csi, r3_idstab as ids
from smpf_mas import r3_b1_general as g
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.memory import CaseIsolationError, MemoryView, PermissionDenied, SharedMemory
from smpf_mas.util import read_json

from tests.test_r3_b1_general_0390 import conflict_obj, needs_edit
from tests.test_r3_gen7_0440 import _Plumbing, a_cfg, gen_cfg
from tests.test_r3_integration_0300 import Integrated, equal_third_cfg, m2fill
from tests.test_r3_b6 import answer, submit_output

ROOT = Path(__file__).resolve().parents[1]
KEY = "stage1/context_analysis"


# ------------------------------------------------------------------------------------------------ memory
class PreviousOwnOutput(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mem = SharedMemory(Path(self.tmp.name) / "m.sqlite", "C1", "B1", "R1")
        self.ca = MemoryView(self.mem, "context_analyst")

    def tearDown(self):
        self.mem.close()
        self.tmp.cleanup()

    def test_the_analyst_reads_only_its_immediately_preceding_output(self):
        self.assertIsNone(self.ca.get_previous_own(KEY))                      # nothing yet: nothing returned, nothing denied
        self.ca.put(KEY, {"n": 1})
        self.ca.put(KEY, {"n": 2})
        e = self.ca.get_previous_own(KEY)
        self.assertEqual((e["version"], e["payload"]), (2, {"n": 2}))         # the latest stored version = the preceding output
        self.ca.put(KEY, {"n": 3})
        self.assertEqual(self.ca.get_previous_own(KEY)["version"], 3)        # never an older one on request

    def test_a_plain_read_of_the_key_stays_denied_and_so_does_the_latest_version_lookup(self):
        self.ca.put(KEY, {"n": 1})
        with self.assertRaises(PermissionDenied):
            self.ca.get(KEY)
        with self.assertRaises(PermissionDenied):
            self.ca.get_entry(KEY, 1)
        with self.assertRaises(PermissionDenied):
            self.ca.latest_version(KEY)

    def test_no_other_key_no_other_actor_and_no_other_writer(self):
        self.ca.put(KEY, {"n": 1})
        for other in ("stage1/needs", "input/evidence", "stage2/requirements"):
            with self.assertRaises(PermissionDenied):
                self.ca.get_previous_own(other)
        for actor in ("need_structurer", "quality_checker", "coordinator", "qfd_translator", "soc_evaluator", "prioritizer"):
            with self.assertRaises(PermissionDenied, msg=actor):
                MemoryView(self.mem, actor).get_previous_own(KEY)
        # a version written by someone else under this key is not the analyst's own output
        self.mem._db.execute("UPDATE entries SET writer='system_intake' WHERE key=?", (KEY,))
        self.mem._db.commit()
        with self.assertRaises(PermissionDenied):
            self.ca.get_previous_own(KEY)

    def test_the_case_binding_holds_and_every_read_is_audited(self):
        self.ca.put(KEY, {"n": 1})
        with self.assertRaises(CaseIsolationError):
            self.mem.get_previous_own("context_analyst", "OTHER-CASE", KEY)
        self.ca.get_previous_own(KEY)
        from smpf_mas.memory import read_access_log
        ops = [(r["actor"], r["op"], r["key"], r["allowed"]) for r in read_access_log(self.mem.db_path)]
        self.assertIn(("context_analyst", "read_previous", KEY, 1), ops)

    def test_the_other_agents_acl_is_unchanged(self):
        from smpf_mas.memory import ACL
        self.assertEqual(ACL["context_analyst"]["read"], ("input/evidence", "input/contexts", "input/case_meta", "rules/",
                                                          "input/case_background"))
        self.assertEqual(ACL["context_analyst"]["write"], (KEY,))
        self.assertEqual([a for a, m in ACL.items() if "read_previous" in m], ["context_analyst"])


# ------------------------------------------------------------------------------------------------ context impact
def ctxenv(summaries=None, conflicts=(), gaps=(), excluded=(), status="proposed"):
    s = summaries or {"C01": (["E001", "E002"], "alpha"), "C02": (["E003"], "beta")}
    return {"context_summaries": [{"context_id": c, "evidence_ids": list(e), "summary": t} for c, (e, t) in s.items()],
            "conflicts": list(conflicts), "data_gaps": list(gaps), "excluded_evidence": list(excluded), "status": status}


EVID = [{"evidence_id": "E001", "context_id": "C01"}, {"evidence_id": "E002", "context_id": "C01"},
        {"evidence_id": "E003", "context_id": "C02"}, {"evidence_id": "E004", "context_id": "C03"}]
URS = [{"need_id": "UR01", "evidence_ids": ["E001"]}, {"need_id": "UR02", "evidence_ids": ["E003"]}]


class ContextImpact(unittest.TestCase):
    def imp(self, new, prev=None, urs=URS):
        return ids.context_impact(prev or ctxenv(), new, urs, EVID)

    def test_an_identical_revision_affects_nothing(self):
        r = self.imp(ctxenv())
        self.assertEqual((r["material"], r["reasons"], r["reworded_contexts"]), (False, [], []))
        self.assertEqual(r["relied_contexts"], ["C01", "C02"])

    def test_a_reworded_summary_alone_is_reported_but_does_not_re_run_the_needs(self):
        r = self.imp(ctxenv({"C01": (["E001", "E002"], "alpha, corrected"), "C02": (["E003"], "beta")}))
        self.assertFalse(r["material"])
        self.assertEqual(r["reworded_contexts"], ["C01"])

    def test_a_change_of_the_evidence_mapping_of_a_context_the_needs_rely_on_is_material(self):
        r = self.imp(ctxenv({"C01": (["E001"], "alpha"), "C02": (["E003"], "beta")}))
        self.assertTrue(r["material"])
        self.assertEqual(r["reasons"], [{"reason": "context_evidence_changed", "context_id": "C01"}])
        gone = self.imp(ctxenv({"C01": (["E001", "E002"], "alpha")}))
        self.assertEqual([x["context_id"] for x in gone["reasons"]], ["C02"])      # a context that disappeared

    def test_a_change_in_a_context_no_need_relies_on_is_not_material(self):
        prev = ctxenv({"C01": (["E001", "E002"], "alpha"), "C02": (["E003"], "beta"), "C03": (["E004"], "gamma")})
        new = ctxenv({"C01": (["E001", "E002"], "alpha"), "C02": (["E003"], "beta"), "C03": ([], "gamma, changed")})
        self.assertFalse(self.imp(new, prev)["material"])

    def test_evidence_a_need_cites_that_is_newly_excluded_is_material(self):
        r = self.imp(ctxenv(excluded=[{"evidence_id": "E003", "reason": "no consent"}]))
        self.assertEqual(r["reasons"], [{"reason": "cited_evidence_excluded", "evidence_id": "E003"}])
        self.assertFalse(self.imp(ctxenv(excluded=["E004"]))["material"])          # E004 is cited by no need

    def test_a_new_conflict_or_gap_on_cited_evidence_is_material_and_a_removed_one_is_not(self):
        c = {"kind": "other", "evidence_ids": ["E001", "E003"], "subjects": ["C01", "C02"]}
        added = self.imp(ctxenv(conflicts=[c]))
        self.assertEqual([x["reason"] for x in added["reasons"]], ["conflicts_added"])
        removed = self.imp(ctxenv(), prev=ctxenv(conflicts=[c]))
        self.assertFalse(removed["material"])
        self.assertEqual(removed["removed_entries"], 1)
        self.assertTrue(self.imp(ctxenv(gaps=["context C02 has no usable evidence"]))["material"])
        self.assertFalse(self.imp(ctxenv(conflicts=[{"evidence_ids": ["E004"]}]))["material"])

    def test_a_changed_status_is_material_and_an_abstaining_need_does_not_make_its_evidence_relied_on(self):
        self.assertTrue(self.imp(ctxenv(status="needs_review"))["material"])
        urs = [dict(URS[0]), dict(URS[1], status="abstain")]
        self.assertEqual(self.imp(ctxenv(), urs=urs)["relied_contexts"], ["C01"])


# ------------------------------------------------------------------------------------------------ G4 trace
def chain():
    needs = [{"need_id": "UR01", "evidence_ids": ["E001"]}, {"need_id": "UR02", "evidence_ids": ["E002"]}]
    reqs = [{"requirement_id": f"DR{i}", "evidence_ids": ["E001"], "linked_need_ids": ["UR01", "UR02"],
             "relations": [{"need_id": "UR01", "strength": 9}, {"need_id": "UR02", "strength": 3}]} for i in (1, 2)]
    calc2 = {"need_ids": ["UR01", "UR02"], "active_requirement_ids": ["DR1", "DR2"],
             "relations_used": [{"need_id": n, "requirement_id": d, "strength": s} for d in ("DR1", "DR2")
                                for n, s in (("UR01", 9), ("UR02", 3))], "q": {"DR1": 0.0, "DR2": 1.0}}
    calc3 = {"active_requirement_ids": ["DR1", "DR2"], "ratings": {"DR1": {}, "DR2": {}}, "s": {"DR1": 0.5, "DR2": 0.6}}
    pri = {"requirements": [{"requirement_id": "DR1"}, {"requirement_id": "DR2"}]}
    return needs, reqs, calc2, calc3, pri


KNOWN = {"E001", "E002", "E003"}


class G4Trace(unittest.TestCase):
    def run_trace(self, mutate=None):
        parts = list(chain())
        if mutate:
            mutate(*parts)
        return ids.g4_trace(*parts, KNOWN)

    @staticmethod
    def blocking(found):
        return sorted((f[0], f[2]) for f in found if f[1] == "return")

    def test_a_consistent_chain_has_only_the_counts_as_an_info_finding(self):
        found = self.run_trace()
        self.assertEqual(self.blocking(found), [])
        info = [f for f in found if f[0] == ids.TRACE_CHECKED]
        self.assertEqual(len(info), 1)
        self.assertEqual(info[0][5], {"urs": 2, "drs": 2, "relations": 4, "soc": 2, "ranked": 2})

    def test_every_link_of_the_trace_is_checked(self):
        cases = {
            "an unknown evidence id on a UR": (lambda n, r, c2, c3, p: n[0].update(evidence_ids=["E999"]),
                                               [(ids.EVIDENCE_UNKNOWN, "UR01")]),
            "an unknown evidence id on a DR": (lambda n, r, c2, c3, p: r[1].update(evidence_ids=["E888"]),
                                               [(ids.EVIDENCE_UNKNOWN, "DR2")]),
            "a DR linked to an unapproved UR": (lambda n, r, c2, c3, p: r[0].update(linked_need_ids=["UR01", "UR77"]),
                                                [(ids.TRACE_BROKEN, "DR1")]),
            "a QFD relation that differs from the DR's own row": (
                lambda n, r, c2, c3, p: c2["relations_used"][0].update(strength=1), [(ids.TRACE_BROKEN, "DR1")]),
            "a QFD relation to an unapproved DR": (
                lambda n, r, c2, c3, p: c2["relations_used"].append({"need_id": "UR01", "requirement_id": "DR9", "strength": 1}),
                [(ids.TRACE_BROKEN, "DR9")]),
            "a QFD need that is not approved": (lambda n, r, c2, c3, p: c2["need_ids"].append("UR55"),
                                                [(ids.TRACE_BROKEN, "UR55")]),
            "a SOC evaluation of a DR that is not approved": (lambda n, r, c2, c3, p: c3["s"].update(DR8=0.1),
                                                             [(ids.TRACE_BROKEN, "DR8")]),
            "a SOC DR that is not in the QFD calculation": (
                lambda n, r, c2, c3, p: c3["active_requirement_ids"].append("DR2x") or r.append(
                    {"requirement_id": "DR2x", "linked_need_ids": [], "relations": []}),
                [(ids.TRACE_BROKEN, "DR2x")]),
            "a prioritized DR that is not approved": (
                lambda n, r, c2, c3, p: p["requirements"].append({"requirement_id": "DR6"}), [(ids.TRACE_BROKEN, "DR6")]),
            "a duplicate in the prioritization": (
                lambda n, r, c2, c3, p: p["requirements"].append({"requirement_id": "DR1"}), [(ids.DUPLICATE, "DR1")]),
            "a DR with a QFD value missing from the prioritization": (
                lambda n, r, c2, c3, p: p["requirements"].pop(), [(ids.TRACE_BROKEN, "DR2")]),
            "a prioritized DR without a SOC evaluation": (
                lambda n, r, c2, c3, p: (c3["s"].pop("DR2"), c3["ratings"].pop("DR2")), [(ids.TRACE_BROKEN, "DR2")]),
        }
        for name, (mut, want) in cases.items():
            self.assertEqual(self.blocking(self.run_trace(mut)), want, name)

    def test_it_never_calls_a_model_and_never_changes_its_inputs(self):
        parts = chain()
        before = json.dumps(parts, sort_keys=True)
        ids.g4_trace(*parts, KNOWN)
        self.assertEqual(json.dumps(parts, sort_keys=True), before)
        import inspect
        src = inspect.getsource(ids.g4_trace) + inspect.getsource(ids.context_impact)
        for banned in ("backend", "generate", "invoke", "model_version"):
            self.assertNotIn(banned, src.lower())

    def test_the_new_codes_are_blocking_or_info_exactly_as_declared(self):
        self.assertIn(ids.TRACE_BROKEN, ids.RETURN_CODES)
        self.assertIn(ids.TRACE_CHECKED, ids.INFO_CODES)


# ------------------------------------------------------------------------------------------------ rollback end to end
def recording_pump(case, b1, folder, edit, seen, rounds=30):
    """pump_b1 that also keeps every packet's task and inputs keys / previous_output (no case text is printed anywhere)."""
    st = None
    for _ in range(rounds):
        st = b1.advance()
        if st["status"] != "awaiting_agent":
            return st
        for t in st["pending_tasks"]:
            pk = read_json(t["packet_path"])
            seen.append((pk.get("task"), (pk.get("inputs") or {}).get("previous_output"), "downstream effect" in json.dumps(pk)))
            submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
    return b1.state()


class Rollback(_Plumbing):
    def drive(self, name, cfg, edit):
        folder = self.fresh(name)
        case, b1 = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        seen = []
        st = recording_pump(case, b1, folder, edit, seen)
        log = [json.loads(x) for x in (b1.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        return b1, st, log, seen

    @staticmethod
    def ctx_edit(first, second):
        """The context analysis reports conflict `first` in its first output and `second` (None = none) in its second."""
        calls = {"ctx": 0}
        base = needs_edit()

        def run(task, out):
            if task == "context_analysis":
                calls["ctx"] += 1
                c = first if calls["ctx"] == 1 else second
                out["conflicts"] = [c] if c else []
            base(task, out)
        return run, calls

    def test_the_analyst_gets_its_own_preceding_output_only_in_a_rollback_and_only_with_gen7(self):
        first = conflict_obj(["C01", "C02"], kind="other", evidence_ids=("E001", "E002"))
        edit, calls = self.ctx_edit(first, None)
        b7, st7, log7, seen7 = self.drive("g7b_prev_on", gen_cfg(), edit)
        ctx = [prev for task, prev, _n in seen7 if task == "context_analysis"]
        self.assertEqual(len(ctx), 2, [x[:2] for x in seen7])
        self.assertIsNone(ctx[0])                                                # the first run has no earlier output
        self.assertEqual(ctx[1]["version"], 1)                                   # the rollback: only the preceding version
        self.assertIn("E001,E002", json.dumps(ctx[1]["conflicts"]))                # the earlier output itself, not a summary
        self.assertNotIn("case_id", ctx[1])
        ev = [e for e in log7 if e.get("event_type") == "context_analysis_rollback"][0]["details"]
        self.assertEqual((ev["from_version"], ev["to_version"], ev["previous_output_read"]), (1, 2, 1))
        reads = [r for r in __import__("smpf_mas.memory", fromlist=["read_access_log"]).read_access_log(b7.ctx.memory.db_path)
                 if r["actor"] == "context_analyst"]
        self.assertEqual({(r["op"], r["key"], r["allowed"]) for r in reads if r["op"] == "read_previous"},
                         {("read_previous", KEY, 1)})        # (the task packet is written and its answer ingested: two runs)
        self.assertFalse([r for r in reads if r["op"] == "read" and r["key"] == KEY])       # never a plain read
        edit6, _ = self.ctx_edit(first, None)
        _, _, log6, seen6 = self.drive("g7b_prev_off", gen_cfg(g.RULE_ID_6), edit6)
        self.assertEqual([p for t, p, _n in seen6 if t == "context_analysis"], [None])           # GEN6: no rollback, no read

    def test_a_revision_that_does_not_touch_the_needs_leaves_the_need_structurer_alone(self):
        first = conflict_obj(["C01", "C02"], kind="other", evidence_ids=("E001", "E002"))
        edit, calls = self.ctx_edit(first, None)
        b, st, log, seen = self.drive("g7b_not_material", gen_cfg(), edit)
        mem = b.ctx.memory.view("human")
        self.assertEqual((mem.latest_version(KEY), mem.latest_version("stage1/needs")), (2, 1))
        d = [e for e in log if e.get("event_type") == "context_downstream_impact"]
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["status"], d[0]["details"]["needs_materially_affected"]), ("unchanged", False))
        self.assertEqual(d[0]["details"]["removed_entries"] if "removed_entries" in d[0]["details"] else 1, 1)
        self.assertEqual([x[0] for x in seen].count("structure_needs"), 1)                  # not re-executed
        self.assertTrue([e for e in log if e.get("event_type") == "context_rollback_qc_requested"])

    def test_a_new_conflict_on_evidence_the_needs_cite_re_executes_the_need_structurer_once(self):
        first = conflict_obj(["C01", "C02"], kind="other", evidence_ids=("E001", "E002"))
        second = conflict_obj(["C01", "C02"], kind="other", evidence_ids=("E001", "E002", "E003"))
        edit, calls = self.ctx_edit(first, second)
        b, st, log, seen = self.drive("g7b_material", gen_cfg(), edit)
        d = [e for e in log if e.get("event_type") == "context_downstream_impact"]
        self.assertTrue(d and d[0]["details"]["needs_materially_affected"], d)
        self.assertEqual(d[0]["status"], "re-execute")
        self.assertEqual([r["reason"] for r in d[0]["details"]["reasons"]], ["conflicts_added"])
        mem = b.ctx.memory.view("human")
        self.assertGreaterEqual(mem.latest_version("stage1/needs"), 2)                       # re-executed, appended
        self.assertEqual(mem.get("stage1/needs", 1) is not None, True)                      # the first version is kept
        needs_packets = [x for x in seen if x[0] == "structure_needs"]
        self.assertTrue(needs_packets[-1][2], "the re-executed need structurer was told why (structural reasons, no wording)")
        self.assertEqual(st["domain_retries"]["G1"] <= 6, True)                              # the budget is not extended
        self.assertTrue(b.ctx.log.verify()[0])

    def test_the_decision_is_not_made_without_the_rollback_rule(self):
        first = conflict_obj(["C01", "C02"], kind="other", evidence_ids=("E001", "E002"))
        edit, _ = self.ctx_edit(first, None)
        _, _, log, _ = self.drive("g7b_none", gen_cfg(g.RULE_ID_6), edit)
        self.assertFalse([e for e in log if e.get("event_type") == "context_downstream_impact"])


# ------------------------------------------------------------------------------------------------ alignment of A and B1
class SharedRuleAlignment(unittest.TestCase):
    SHARED = ("r3_ruleset", "r3_need_rule", "r3_qfd_rule", "r3_id_stability", "count_cap", "handbook_rules", "rules_overlay",
              "rule_revision", "rating_input_mode", "rating_release_policy", "evaluation_mode", "semantic_qc", "max_domain_retries")

    def load(self, name):
        return json.loads((ROOT / "configs" / name).read_text(encoding="utf-8"))

    def test_the_shared_analytical_keys_are_identical_in_the_a_and_the_b1_config(self):
        a = self.load("r3_dev_a_ac_cov1_qfd1_ids1_20261217.json")
        b = self.load("r3_dev_b1_ac_gen7_20261217.json")
        for k in self.SHARED:
            self.assertEqual(a.get(k), b.get(k), k)
        self.assertEqual((a["r3_need_rule"], a["r3_qfd_rule"], a["r3_id_stability"]), ("COV1", "QFD1", "IDS1"))
        for k in ("soc_weights_approval", "ranking_policy_registration"):
            self.assertEqual(a.get(k), b.get(k), k)                                           # formulas' parameters identical

    def test_the_b1_only_keys_are_not_in_the_a_config_and_a_keeps_its_own_budget_and_handover(self):
        a = self.load("r3_dev_a_ac_cov1_qfd1_ids1_20261217.json")
        for k in ("r3_b1_general_routing", "r3_stage_budget", "r3_revision_log"):
            self.assertNotIn(k, a)
        old = self.load("r3_dev_ac_cov1_qfd1_20261216.json")
        self.assertEqual({k for k in set(a) | set(old) if a.get(k) != old.get(k)}, {"config_id", "description", "r3_id_stability"})
        self.assertEqual((a["r3_a_handover"], a["r3_candidate_params"]), (old["r3_a_handover"], old["r3_candidate_params"]))

    def test_the_recorded_a_config_is_byte_for_byte_untouched(self):
        import hashlib
        import subprocess
        for name in ("r3_dev_ra3_20261215.json", "r3_dev_ac_cov1_qfd1_20261216.json"):
            now = hashlib.sha256((ROOT / "configs" / name).read_bytes()).hexdigest()
            then = subprocess.run(["git", "show", f"0b97270:configs/{name}"], cwd=ROOT, capture_output=True).stdout
            self.assertEqual(now, hashlib.sha256(then).hexdigest(), name)

    def test_both_conditions_get_the_same_shared_rule_tags_and_the_same_shared_prompt_text(self):
        from smpf_mas.agents import backends
        a, b = self.load("r3_dev_a_ac_cov1_qfd1_ids1_20261217.json"), self.load("r3_dev_b1_ac_gen7_20261217.json")
        ra, rb = csi.packet_rules(a), csi.packet_rules(b)
        for tag in ("+COV1", "+QFD1", "+IDS1"):
            self.assertIn(tag, ra)
            self.assertIn(tag, rb)
        for tag in ("+GEN7", "+RLOG1", "+BUD1"):
            self.assertNotIn(tag, ra)
        for task in ("structure_needs", "translate_qfd"):
            pa = backends.compose_prompt("single_llm", task, ra)
            pb = backends.compose_prompt("need_structurer" if task == "structure_needs" else "qfd_translator", task, rb)
            for marker in ("IDS1", "COV1"):
                if marker in pa:
                    self.assertIn(marker, pb)


# ------------------------------------------------------------------------------------------------ full synthetic stack
def full_cfg(b1: bool):
    cfg = equal_third_cfg(True, rlog=b1)
    cfg["r3_need_rule"] = "COV1"
    cfg["r3_qfd_rule"] = "QFD1"
    cfg["r3_id_stability"] = ids.RULE_ID
    cfg["count_cap"] = {"max_ur": 10, "max_dr": 20}
    if b1:
        cfg[g.CONFIG_KEY] = g.RULE_ID_7
        cfg["r3_stage_budget"] = "BUD1"
    return cfg


class FullStack(Integrated):
    """A synthetic B1 run and a synthetic A run through the four stages and thirteen steps with COV1 + QFD1 + IDS1 (+ GEN7, BUD1,
    RLOG1 for B1): completed, the G4 trace holds, the House of Quality and the workbook are produced, and the numbers verify."""

    def check_numbers(self, run, doc):
        from smpf_mas import r3_export as rx
        view = run.ctx.memory.view("human")
        ver = view.get("stage4/calc_verification")
        self.assertEqual(ver["status"], "verified", ver)
        self.assertEqual((ver["mismatches"], ver["rank_mismatches"]), ([], []))
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])

    def test_b1_completes_all_four_stages_with_the_trace_the_house_of_quality_and_verified_numbers(self):
        from smpf_mas.exports.check import pdf_text, workbook_text
        from smpf_mas.exports.runner import export_run
        folder = self.fresh("g7b_full_b1")
        edit = __import__("tests.test_r3_gov_v2_flows", fromlist=["v2edit"]).v2edit()
        case, b1, st = self.b1_to_step10(folder, full_cfg(True), edit)
        st = self.finish_b1(b1, folder, edit)
        self.assertEqual(st["status"], "completed", st)
        self.assertTrue(b1.ctx.log.verify()[0])
        view = b1.ctx.memory.view("human")
        issues = []
        for v in range(1, (view.latest_version("gate/G4/report") or 0) + 1):
            issues += (view.get("gate/G4/report", v) or {}).get("issues") or []
        trace = [i for i in issues if i["code"] == ids.TRACE_CHECKED]
        self.assertTrue(trace, "the G4 trace ran and reported its counts")
        self.assertEqual([i for i in issues if i["code"] in ids.RETURN_CODES], [])
        m = re.search(r"(\d+) URs, (\d+) DRs, (\d+) QFD relations, (\d+) SOC evaluations, (\d+) prioritized", trace[-1]["message"])
        self.assertTrue(m, trace[-1]["message"])
        urs, drs, rels, soc, ranked = map(int, m.groups())
        self.assertTrue(urs > 0 and drs > 0 and rels >= drs and soc == ranked == drs, m.groups())
        out = export_run(b1.run_dir)
        self.assertEqual(out["export_check"]["status"], "pass", out["export_check"])
        doc = read_json(out["x05"]["path"])
        self.assertEqual(doc["release"]["analysis_status"], "complete")
        self.check_numbers(b1, doc)
        self.assertTrue(pdf_text(out["pdf"]) and workbook_text(out["xlsx"]))                # the two deliverables exist and read
        budgets = (b1.state().get("revision_budget") or {})
        self.assertLessEqual(sum(b1.state().get("domain_retries", {}).values()), 14)
        self.assertEqual(budgets.get("G4", 0) if isinstance(budgets, dict) else 0, 0)

    def test_a_completes_with_the_same_trace_and_verified_numbers_and_logs_it(self):
        from smpf_mas.exports.runner import export_run
        folder = self.fresh("g7b_full_a")
        a, st = self.a_run(folder, full_cfg(False))
        self.assertEqual(st["status"], "completed", st)
        log = [json.loads(x) for x in (a.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        tr = [e for e in log if e.get("event_type") == "id_trace_checked"]
        self.assertEqual([e["status"] for e in tr], ["ok"])
        self.assertEqual(tr[0]["details"]["findings"]["blocking"], 0)
        out = export_run(a.run_dir)
        self.assertEqual(out["export_check"]["status"], "pass", out["export_check"])
        self.check_numbers(a, read_json(out["x05"]["path"]))

    def test_a_without_ids1_has_no_trace_event(self):
        folder = self.fresh("g7b_full_a_off")
        cfg = full_cfg(False)
        cfg.pop("r3_id_stability")
        a, st = self.a_run(folder, cfg)
        self.assertEqual(st["status"], "completed", st)
        log = (a.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("id_trace_checked", log)

    def test_a_broken_trace_stops_a_at_stage_4_and_blocks_b1_at_g4(self):
        from unittest import mock
        broken = [(ids.TRACE_BROKEN, "return", "DR1", "x", False, {"id": "DR1"}, [])]
        folder = self.fresh("g7b_broken_a")
        with mock.patch.object(ids, "g4_trace", return_value=broken):
            a, st = self.a_run(folder, full_cfg(False))
        self.assertEqual(st["status"], "failed", st)
        self.assertIn("IDS1 trace", json.dumps(st, ensure_ascii=False))
        folder2 = self.fresh("g7b_broken_b1")
        edit = __import__("tests.test_r3_gov_v2_flows", fromlist=["v2edit"]).v2edit()
        with mock.patch.object(ids, "g4_trace", return_value=broken):
            case, b1, st = self.b1_to_step10(folder2, full_cfg(True), edit)
            st = self.finish_b1(b1, folder2, edit)
        self.assertNotEqual(st["status"], "completed", st)
        view = b1.ctx.memory.view("human")
        rep = view.get("gate/G4/report") or {}
        self.assertIn(ids.TRACE_BROKEN, {i["code"] for i in rep.get("issues") or []})
        self.assertTrue(all(i["severity"] == "blocked" for i in rep["issues"] if i["code"] == ids.TRACE_BROKEN))


for _name in [n for n in dir(Integrated) if n.startswith("test_")]:
    if _name not in FullStack.__dict__:
        setattr(FullStack, _name, None)
for _name in [n for n in dir(_Plumbing) if n.startswith("test_")]:
    if _name not in Rollback.__dict__:
        setattr(Rollback, _name, None)


if __name__ == "__main__":
    unittest.main()
