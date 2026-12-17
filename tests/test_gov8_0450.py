"""Engine 0.45.0 (B1-GEN8, researcher's authorization of 2026-12-17, DEVELOPMENT, opt-in): GOV-01 per-issue limits, GOV-02
blocking / non-blocking release, GOV-03 convergence record, GOV-04 risk routing.

Synthetic fixtures and scripted state only (no LLM, no run directory, no interview text). A config without the GEN8 value
must behave as before: those parts are checked here against GEN7 and by the existing GEN1-GEN7 test modules.
"""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import r3_audit, r3_gov, r3_gov8, r3_gov_flow
from smpf_mas import r3_b1_general as g
from tests.test_r3_v3 import V3

FIX = Path(__file__).resolve().parent / "fixtures" / "gov8"


def cfg(rule, **extra):
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[g.CONFIG_KEY] = rule
    c.update(extra)
    return c


def gen7():
    return cfg(g.RULE_ID_7)


def gen8(**extra):
    return cfg(g.RULE_ID_8, **extra)


def mk(code, subject="UR01", severity="escalate", waivable=True, evidence=(), message="m", iid=None):
    return {"issue_id": iid or f"id-{code}-{subject}", "code": code, "severity": severity, "waivable": waivable,
            "resolution": "open", "subject": subject, "message": message, "evidence_ids": list(evidence)}


def hist_entry(version, origin, concerns=(), scope=(), states=None, sha=None):
    return {"version": version, "origin": origin, "concerns": list(concerns), "scope_concerns": list(scope),
            "states": states or {}, "changes": {}, "named_concerns": [], "rejected": {},
            "content_sha": sha or f"sha{version}"}


class Log:
    def __init__(self):
        self.events = []

    def event(self, name, **kw):
        self.events.append((name, kw))


class Mem:
    def __init__(self, entries=None):
        self.entries = entries or {}
        self.puts = []
        self.reports = []

    def get_entry(self, key):
        v = self.entries.get(key)
        return {"payload": v, "version": 1} if v is not None else None

    def get(self, key):
        return None

    def put(self, key, value):
        self.puts.append(key)
        if key.startswith("gate/"):
            self.reports.append(copy.deepcopy(value))
        return len(self.puts) + 10


class FakeQC:
    SEMANTIC_KEYS = {"G1": "stage1/needs", "G2": "stage2/requirements"}

    def __init__(self, entries=None):
        self.mem = Mem(entries)

    def _qc_records(self, gate):
        return []


class FakeRun:
    class _Ctx:
        def __init__(self, config):
            self.config = config
            self.condition_id = "B1"
            self.log = Log()

    def __init__(self, config):
        self.ctx = self._Ctx(config)


def report(gate, issues, decision="escalate_to_human", attempt=6, summary=None):
    return {"gate_id": gate, "attempt": attempt, "decision": decision, "issues": issues,
            "checked_at": "2026-12-17T00:00:00+00:00", "checked_by": "quality_checker",
            "numeric_thresholds": "not_calibrated", "input_refs": {}, "summary": summary or {}}


def state(gate="G1", hist=None, progress=None, carried=None):
    st = {"gov": {gate: {"history": hist or [hist_entry(1, "initial")], "extension": None}},
          "gov_progress": {gate: progress or {}}}
    if carried:
        st["gov_carried"] = carried
    return st


def g1_history(concern_rounds):
    """1 initial + 5 automatic rounds; `concern_rounds` = {concern: n rounds it was returned}; the last round closed
    something, so the consecutive-round window restarts (only the per-issue limits are under test)."""
    hist = [hist_entry(1, "initial")]
    for v in range(2, 7):
        scope = [c for c, n in concern_rounds.items() if v - 1 <= n]
        hist.append(hist_entry(v, "auto_return", scope=scope))
    prog = {str(h["version"]): (["a|1", "a|2"] if h["version"] < 6 else ["a|1"]) for h in hist}
    return hist, prog


def route(cfg_, gate, issues, st, entries=None, decision="escalate_to_human"):
    run, qc = FakeRun(cfg_), FakeQC(entries or {"stage1/needs": {"needs": [{"need_id": "UR05"}]},
                                                  "stage2/requirements": {"requirements": [{"requirement_id": "DR01"}]}})
    rep = g.route3(run, st, gate, report(gate, issues, decision), qc)
    return rep, run, qc


def by_code(rep, code, subject):
    return next(i for i in rep["issues"] if i["code"] == code and i["subject"] == subject)


UR07C = "stage1|SEMANTIC_QC_CLASSIFICATION_DOUBT|UR07"
OTHERC = "stage1|SEMANTIC_QC_COMPOUND_NEED|UR05"


class Level(unittest.TestCase):
    def test_level_rule_and_rule_list(self):
        self.assertEqual((g.level(gen8()), g.level(gen7())), (8, 7))
        self.assertEqual(g.RULES[-1], "B1-GEN8")
        self.assertTrue(g.enabled(gen8()) and g.rollback_enabled(gen8()) and g.enabled_tag7(gen8()))
        self.assertEqual(g._rule_of(8), "B1-GEN8")

    def test_the_budgets_and_the_per_issue_limit_are_unchanged(self):
        # GOV-01 changes who a limit applies to, never a limit: every budget parameter is the same as under GEN7
        self.assertEqual(r3_audit.params(gen8()), r3_audit.params(gen7()))
        p = r3_audit.params(gen8())
        self.assertEqual((p["budget_concern_auto"], p["budget_gate"], p["budget_window_auto"], p["budget_run"]),
                         (3, 6, 2, 10))


class Gov01Isolation(unittest.TestCase):
    def ret(self, code, subject):
        return {"issue_id": f"i-{code}-{subject}", "code": code, "subject": subject, "severity": "return",
                "resolution": "open", "waivable": False}

    def test_one_concern_at_its_limit_is_isolated_and_the_other_still_returns(self):
        hist, prog = g1_history({UR07C: 3})
        ret = [self.ret("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR07"), self.ret("SEMANTIC_QC_COMPOUND_NEED", "UR05")]
        ok7, info7 = r3_gov_flow.auto_return(FakeRun(gen7()), state(hist=hist, progress=prog), "G1", {}, copy.deepcopy(ret))
        self.assertFalse(ok7)  # before: one concern at its limit stops the whole batch
        self.assertTrue(any("had 3 automatic rounds" in r for r in info7["reasons"]))
        ok8, info8 = r3_gov_flow.auto_return(FakeRun(gen8()), state(hist=hist, progress=prog), "G1", {}, copy.deepcopy(ret))
        self.assertTrue(ok8, info8["reasons"])
        self.assertEqual(sorted(info8["isolated_concerns"]), [UR07C])
        self.assertEqual(info8["budget"]["concern_auto_cap"], 3)

    def test_isolation_is_not_a_reset_when_every_concern_to_return_is_isolated(self):
        hist, prog = g1_history({UR07C: 3})
        ok, info = r3_gov_flow.auto_return(FakeRun(gen8()), state(hist=hist, progress=prog), "G1", {},
                                           [self.ret("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR07")])
        self.assertFalse(ok)
        self.assertTrue(any("isolated" in r for r in info["reasons"]))

    def test_every_global_stop_stays(self):
        hist, prog = g1_history({})
        ret = [self.ret("SEMANTIC_QC_COMPOUND_NEED", "UR05")]
        # the gate budget: 6 non-initial rounds
        full = hist + [hist_entry(7, "auto_return")]
        prog2 = dict(prog, **{"7": ["a|1"]})
        ok, info = r3_gov_flow.auto_return(FakeRun(gen8()), state(hist=full, progress=prog2), "G1", {}, ret)
        self.assertFalse(ok)
        self.assertTrue(any("revision rounds at G1" in r or "hard ceiling" in r for r in info["reasons"]))
        # the consecutive-round window (2) without progress
        h = [hist_entry(1, "initial"), hist_entry(2, "auto_return"), hist_entry(3, "auto_return")]
        ok, info = r3_gov_flow.auto_return(FakeRun(gen8()), state(hist=h, progress={"1": ["a|1"], "2": ["a|1"], "3": ["a|1"]}),
                                           "G1", {}, ret)
        self.assertFalse(ok)
        self.assertTrue(any("consecutive automatic rounds" in r for r in info["reasons"]))

    def test_below_level_8_nothing_is_isolated(self):
        hist, prog = g1_history({UR07C: 3})
        self.assertEqual(r3_gov_flow.isolated_concerns(FakeRun(gen7()), state(hist=hist, progress=prog), "G1"), {})
        self.assertEqual(r3_gov_flow.isolated_concerns(FakeRun(gen8()), state(hist=hist, progress=prog), "G1"),
                         {UR07C: "per-issue limit: 3 automatic rounds (limit 3)"})

    def test_a_state_entry_cap_isolates_the_subject_s_issues(self):
        hist = [hist_entry(1, "initial", states={"UR07": "a"})] + [
            hist_entry(v, "auto_return", states={"UR07": "ab"[v % 2]}) for v in range(2, 8)]  # entered state 'a' 3 times
        prog = {str(h["version"]): (["a|1", "a|2"] if h["version"] < 7 else ["a|1"]) for h in hist}
        iss = [mk("SEMANTIC_QC_COMPOUND_NEED", "UR07"), mk("SEMANTIC_QC_COMPOUND_NEED", "UR05")]
        iso = r3_gov_flow.isolated_concerns(FakeRun(gen8()), state(hist=hist, progress=prog), "G1", iss)
        self.assertEqual(sorted(iso), ["stage1|SEMANTIC_QC_COMPOUND_NEED|UR07"])


class Gov02Release(unittest.TestCase):
    def setUp(self):
        self.hist, self.prog = g1_history({})

    def run_g1(self, rule_cfg, issues, st=None):
        return route(rule_cfg, "G1", issues, st or state(hist=self.hist, progress=self.prog))

    def test_a_blocking_semantic_issue_is_never_carried_when_the_revision_stops(self):
        # the gate budget is used up: nothing can be returned any more
        full = self.hist + [hist_entry(7, "auto_return")]
        prog = dict(self.prog, **{"7": ["a|1"]})
        for code in ("SEMANTIC_QC_CLASSIFICATION_DOUBT", "SEMANTIC_QC_SOLUTION_AS_NEED", "SEMANTIC_QC_COMPOUND_NEED"):
            issues = [mk(code, "UR05")]
            rep7, _, _ = self.run_g1(gen7(), copy.deepcopy(issues), state(hist=full, progress=prog))
            self.assertEqual(rep7["issues"][0]["resolution"], "carried_forward")  # before: carried, the gate passed
            self.assertEqual(rep7["decision"], "pass")
            rep8, run, _ = self.run_g1(gen8(), copy.deepcopy(issues), state(hist=full, progress=prog))
            self.assertEqual(rep8["issues"][0]["resolution"], "open", code)
            self.assertEqual(rep8["decision"], "escalate_to_human", code)
            self.assertEqual(rep8["summary"]["r3_b1_general_routing"]["support_findings_held_for_a_person"],
                             [rep8["issues"][0]["issue_id"]])

    def test_a_non_blocking_warning_is_carried_with_a_recorded_rule(self):
        full = self.hist + [hist_entry(7, "auto_return")]
        prog = dict(self.prog, **{"7": ["a|1"]})
        st = state(hist=full, progress=prog)
        rep, run, _ = self.run_g1(gen8(), [mk("SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")], st)
        i = rep["issues"][0]
        self.assertEqual((i["resolution"], rep["decision"]), ("carried_forward", "pass"))
        c = st["gov_carried"]["G1"][i["issue_id"]]
        self.assertEqual((c["rule"], c["reason"]), ("B1-GEN8", "budget stop"))
        rel = rep["summary"]["gate_release"]
        self.assertEqual([r["code"] for r in rel["non_blocking"]], ["SEMANTIC_QC_VAGUE_REQUIREMENT"])
        self.assertEqual(rel["non_blocking"][0]["disposition"], "carried_warning")
        self.assertEqual(rel["blocking_open"], [])
        self.assertIn("pass: no blocking issue is open", rel["justification"])
        self.assertFalse(rep["summary"]["r3_b1_general_routing"]["accepted_by_person"])

    def test_the_gate_release_record_has_the_rule_dispositions_and_justification(self):
        issues = [mk("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR05"), mk("SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")]
        rep, run, qc = self.run_g1(gen8(), issues)
        rel = rep["summary"]["gate_release"]
        self.assertEqual((rel["rule"], rel["gate"], rel["decision"]), ("B1-GEN8", "G1", "return_to_domain_agent"))
        self.assertTrue(rel["criteria_is_a_proposal"])
        rows = {r["code"]: r for r in rel["blocking_open"] + rel["non_blocking"]}
        self.assertEqual(rows["SEMANTIC_QC_CLASSIFICATION_DOUBT"]["disposition"], "returned_to_domain_agent")
        self.assertTrue(rows["SEMANTIC_QC_CLASSIFICATION_DOUBT"]["blocking"])
        self.assertFalse(rows["SEMANTIC_QC_VAGUE_REQUIREMENT"]["blocking"])
        self.assertTrue(all(r["justification"] for r in rows.values()))
        ev = [e for e in run.ctx.log.events if e[0] == "r3_gate_release"]
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0][1]["details"]["rule"], "B1-GEN8")
        self.assertEqual(rep["summary"]["risk_routes"][rows["SEMANTIC_QC_CLASSIFICATION_DOUBT"]["issue_id"]]["category"],
                         "classification_or_semantic_error")
        # the stored report validates and is the latest version of the gate report
        self.assertEqual(qc.mem.puts, ["gate/G1/report"])

    def test_every_gate_decision_records_a_release_even_when_nothing_was_routed(self):
        rep, run, qc = self.run_g1(gen8(), [], state(hist=self.hist, progress=self.prog))
        self.assertEqual(rep["decision"], "escalate_to_human")  # the decision passed in is untouched by an empty routing
        self.assertIn("gate_release", rep["summary"])
        self.assertEqual(qc.mem.puts, ["gate/G1/report"])
        rep7, _, qc7 = route(gen7(), "G1", [], state(hist=self.hist, progress=self.prog))
        self.assertNotIn("gate_release", rep7["summary"])
        self.assertEqual(qc7.mem.puts, [])  # GEN7 writes nothing when it routes nothing

    def test_upstream_carried_warnings_are_listed_again_at_the_next_gate(self):
        carried = {"G1": {"a1": {"code": "SEMANTIC_QC_VAGUE_REQUIREMENT", "subject": "UR02", "attempt": 2, "rule": "B1-GEN8",
                                 "reason": "budget stop", "at": "t"},
                          "a2": {"code": "SEMANTIC_QC_VAGUE_REQUIREMENT", "subject": "UR02", "attempt": 4, "rule": "B1-GEN8",
                                 "reason": "budget stop", "at": "t"}}}
        hist = [hist_entry(1, "initial")]
        rep, run, _ = route(gen8(), "G2", [mk("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01")],
                            state("G2", hist=hist, progress={}, carried=carried))
        up = rep["summary"]["gate_release"]["upstream_carried"]
        self.assertEqual([(u["gate"], u["code"], u["subject"], u["attempt"]) for u in up],
                         [("G1", "SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02", 4)])  # the latest attempt only
        self.assertFalse(up[0]["accepted_by_person"])
        ev = [e for e in run.ctx.log.events if e[0] == "r3_gate_release"][0][1]["details"]
        self.assertEqual(ev["upstream_carried"], [("G1", "SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")])
        self.assertEqual(r3_gov8.upstream_carried(carried and {"gov_carried": carried}, "G1"), [])  # nothing is upstream of G1

    def test_the_registry_is_data_driven_and_a_mandatory_code_cannot_be_made_non_blocking(self):
        i = mk("SEMANTIC_QC_CLASSIFICATION_DOUBT")
        self.assertTrue(r3_gov8.is_blocking(i, gen8()))
        self.assertFalse(r3_gov8.is_blocking(i, gen8(r3_gov8=dict(non_blocking_codes=["SEMANTIC_QC_CLASSIFICATION_DOUBT"]))))
        self.assertTrue(r3_gov8.is_blocking(mk("SEMANTIC_QC_VAGUE_REQUIREMENT"),
                                            gen8(r3_gov8=dict(blocking_codes=["SEMANTIC_QC_VAGUE_REQUIREMENT"]))))
        mand = mk("R3_TAGGED_ASSUMPTION_CONFIRM", waivable=False)
        self.assertTrue(r3_gov8.is_blocking(mand, gen8(r3_gov8=dict(non_blocking_codes=["R3_TAGGED_ASSUMPTION_CONFIRM"]))))
        self.assertTrue(r3_gov8.is_blocking(mk("SEMANTIC_QC_SAFEGUARD_UNCLEAR"),
                                            gen8(r3_gov8=dict(non_blocking_codes=["SEMANTIC_QC_SAFEGUARD_UNCLEAR"]))))

    def test_gate_items_no_longer_stay_open_after_a_carried_warning_and_show_it(self):
        full = self.hist + [hist_entry(7, "auto_return")]
        prog = dict(self.prog, **{"7": ["a|1"]})
        from smpf_mas import rules_v0107
        rep0 = report("G1", [mk("SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")],
                      summary={"gate_items": rules_v0107.gate_items_summary("G1", [mk("SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")])})
        self.assertTrue(any(it["status"] == "open" for it in rep0["summary"]["gate_items"]))
        run, qc = FakeRun(gen8()), FakeQC({"stage1/needs": {"needs": []}})
        st = state(hist=full, progress=prog)
        rep = g.route3(run, st, "G1", rep0, qc)
        items = rep["summary"]["gate_items"]
        self.assertFalse(any(it["status"] == "open" for it in items))
        self.assertEqual(sum(it["carried_issues"] for it in items), 1)


class Gov04Routing(unittest.TestCase):
    def setUp(self):
        self.hist, self.prog = g1_history({})

    def test_relation_doubt_is_revised_first_then_stays_a_blocking_issue_for_a_person(self):
        i = mk("SEMANTIC_QC_RELATION_DOUBT", "DR11|UR08")
        self.assertIsNone(g.classify3(i, [i], gen7(), "G2", True, None, set()))  # before: never auto-returned
        self.assertEqual(g.classify3(i, [i], gen8(), "G2", True, None, set()), "revise_first")
        h2 = [hist_entry(1, "initial")]
        rep, run, _ = route(gen8(), "G2", [i], state("G2", hist=h2, progress={}))
        out = rep["issues"][0]
        self.assertEqual((out["severity"], rep["decision"]), ("return", "return_to_domain_agent"))
        self.assertIn("goes to the domain agent first", out["message"])
        # after the per-issue limit (3 rounds) the revision stops: the issue is isolated and a person decides
        c = "stage2|SEMANTIC_QC_RELATION_DOUBT|DR11|UR08"
        h3 = [hist_entry(1, "initial")] + [hist_entry(v, "auto_return", scope=[c]) for v in (2, 3, 4)]
        prog = {"1": ["a|1", "a|2"], "2": ["a|1", "a|2"], "3": ["a|1", "a|2"], "4": ["a|1"]}
        rep, run, _ = route(gen8(), "G2", [mk("SEMANTIC_QC_RELATION_DOUBT", "DR11|UR08")], state("G2", hist=h3, progress=prog))
        out = rep["issues"][0]
        self.assertEqual((out["severity"], out["resolution"], rep["decision"]), ("escalate", "open", "escalate_to_human"))
        self.assertTrue(out["waivable"])  # a person may accept it (explicitly), the engine never does
        self.assertEqual(rep["summary"]["gate_release"]["blocking_open"][0]["disposition"], "isolated_and_escalated")

    def test_the_seven_risk_categories_and_their_routes(self):
        cats = set(r3_gov8.CATEGORY_OF_CODE.values()) | {"mandatory_risk"}
        self.assertEqual(cats, set(r3_gov8.ROUTES))
        self.assertEqual(len(r3_gov8.ROUTES), 7)
        cases = {"DR_TECHNICAL_ASSUMPTION_UNVERIFIED": "reasonable_unverified_assumption",
                 "NEGATIVE_IMPACT_REVIEW": "ordinary_design_tradeoff",
                 "SEMANTIC_QC_CLASSIFICATION_DOUBT": "classification_or_semantic_error",
                 "AGENT_REPORTED_CONFLICT": "moderate_evidence_conflict",
                 "R3_CONFLICT_HIGH": "high_or_unresolved_conflict",
                 "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT": "unsupported_substantive_inference",
                 "R3_TAGGED_ASSUMPTION_CONFIRM": "mandatory_risk"}
        for code, cat in cases.items():
            self.assertEqual(r3_gov8.category_of(mk(code)), cat, code)
        self.assertEqual(r3_gov8.category_of(mk("AGENT_REPORTED_CONFLICT"), "high"), "high_or_unresolved_conflict")
        self.assertIsNone(r3_gov8.category_of(mk("SOME_UNLISTED_CODE")))
        self.assertIn("existing route", r3_gov8.route_of(mk("SOME_UNLISTED_CODE"))["route"])

    def test_mandatory_items_are_never_carried_waived_by_routing_or_made_non_blocking(self):
        for code in ("R3_TAGGED_ASSUMPTION_CONFIRM", "SEMANTIC_QC_SAFEGUARD_INADEQUATE", "SEMANTIC_QC_SAFEGUARD_UNCLEAR",
                     "R3_HARM_TAG_MISSING", "SAFETY_CONTROL_MISSING", "PRIVACY_CONTROL_MISSING"):
            i = mk(code, "DR01", waivable=code.startswith("SEMANTIC"))
            self.assertTrue(r3_gov8.is_mandatory(i), code)
            self.assertTrue(r3_gov8.is_blocking(i, gen8()), code)
            self.assertIsNone(g.classify3(i, [i], gen8(), "G2", True, None, set()), code)  # never routed away from a person
            self.assertEqual(r3_gov8.category_of(i), "mandatory_risk")
        # even with the budget used up and every override, nothing mandatory is carried or auto-approved
        full = self.hist + [hist_entry(7, "auto_return")]
        prog = dict(self.prog, **{"7": ["a|1"]})
        issues = [mk("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", waivable=False), mk("SEMANTIC_QC_SAFEGUARD_UNCLEAR", "DR01")]
        rep, _, _ = route(gen8(r3_gov8=dict(non_blocking_codes=["SEMANTIC_QC_SAFEGUARD_UNCLEAR"])), "G1", issues,
                          state(hist=full, progress=prog))
        self.assertTrue(all(i["resolution"] == "open" for i in rep["issues"]))
        self.assertEqual(rep["decision"], "escalate_to_human")
        self.assertEqual(len(rep["summary"]["gate_release"]["mandatory_review_items"]), 2)
        # a mandatory category in an issue's detail is mandatory too
        self.assertTrue(r3_gov8.is_mandatory(dict(mk("X"), detail={"categories": ["Privacy"]})))
        # the invariant check refuses a carried blocking / mandatory issue
        bad = report("G1", [dict(mk("SEMANTIC_QC_CLASSIFICATION_DOUBT"), resolution="carried_forward")])
        self.assertTrue(r3_gov8.check_invariants(bad, gen8()))
        self.assertEqual(r3_gov8.check_invariants(report("G1", [dict(mk("SEMANTIC_QC_VAGUE_REQUIREMENT"),
                                                                     resolution="carried_forward")]), gen8()), [])

    def test_a_blocking_issue_carried_under_an_older_rule_is_a_persons_issue_again(self):
        i = mk("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR05")
        st = state(hist=self.hist, progress=self.prog,
                   carried={"G1": {i["issue_id"]: {"code": i["code"], "subject": "UR05", "attempt": 3, "rule": "B1-GEN7",
                                                   "reason": "budget stop", "at": "t"}}})
        full = self.hist + [hist_entry(7, "auto_return")]
        st = state(hist=full, progress=dict(self.prog, **{"7": ["a|1"]}), carried=st["gov_carried"])
        rep, _, _ = route(gen8(), "G1", [i], st)
        self.assertEqual((rep["issues"][0]["resolution"], rep["decision"]), ("open", "escalate_to_human"))
        self.assertIn(i["issue_id"], rep["summary"]["r3_b1_general_routing"]["reopened_for_a_person"])

    def test_the_governance_code_writes_only_the_gate_report(self):
        rep, run, qc = route(gen8(), "G1", [mk("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR05")],
                             state(hist=self.hist, progress=self.prog))
        self.assertTrue(all(k == "gate/G1/report" for k in qc.mem.puts))
        self.assertEqual(qc.mem.entries["stage1/needs"], {"needs": [{"need_id": "UR05"}]})  # domain content untouched


class Gov03Convergence(unittest.TestCase):
    def rec(self, st, ver, keys_issues, env, cfg_=None):
        return r3_gov8.convergence_record(st, "G2", ver, keys_issues, env, cfg_ or gen8())

    def test_new_repeated_resolved_and_new_ids(self):
        st = {}
        env1 = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}]}
        env2 = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}, {"requirement_id": "DR03"}]}
        a, b, c = mk("NEGATIVE_IMPACT_REVIEW", "DR01"), mk("ROOF_NEEDS_REVIEW", "DR02"), mk("NEGATIVE_IMPACT_REVIEW", "DR03")
        r1 = self.rec(st, 1, [a, b], env1)
        self.assertEqual((r1["new"], r1["repeated"], r1["resolved"], r1["previous_version"]), (2, 0, 0, None))
        r2 = self.rec(st, 2, [b, c], env2)
        self.assertEqual((r2["new"], r2["repeated"], r2["resolved"], r2["new_ids"], r2["previous_version"]),
                         (1, 1, 1, ["DR03"], 1))
        again = self.rec(st, 2, [b, c], env2)  # a re-check of the same version replaces its own entry
        self.assertEqual((again["new"], again["previous_version"]), (1, 1))

    def test_no_threshold_is_active_by_default_and_nothing_stops(self):
        th = r3_gov8.convergence_settings(gen8())
        self.assertEqual(set(th.values()), {None})
        st = {}
        env = {"requirements": [{"requirement_id": "DR01"}]}
        for v in range(1, 6):
            rec = self.rec(st, v, [mk("NEGATIVE_IMPACT_REVIEW", f"DR{v:02d}")], env)
            self.assertFalse(rec["thresholds_active"] or rec["non_converging"])
        self.assertIsNone(r3_gov8.convergence_stop(st, "G2", gen8()))
        self.assertEqual(rec["proposal_not_active"], r3_gov8.PROPOSED_CONVERGENCE)

    def test_a_researcher_set_threshold_marks_rounds_and_can_stop_the_revision(self):
        c = gen8(r3_gov8=dict(convergence=dict(max_new_over_resolved=1.0, consecutive_non_converging_rounds=2)))
        st = {}
        env = {"requirements": []}
        self.rec(st, 1, [mk("NEGATIVE_IMPACT_REVIEW", "DR01")], env, c)
        r2 = self.rec(st, 2, [mk("NEGATIVE_IMPACT_REVIEW", "DR01"), mk("NEGATIVE_IMPACT_REVIEW", "DR02")], env, c)
        self.assertTrue(r2["non_converging"])
        self.assertIsNone(r3_gov8.convergence_stop(st, "G2", c))  # 1 round in a row
        r3 = self.rec(st, 3, [mk("NEGATIVE_IMPACT_REVIEW", "DR01"), mk("NEGATIVE_IMPACT_REVIEW", "DR02"),
                              mk("NEGATIVE_IMPACT_REVIEW", "DR03")], env, c)
        self.assertEqual(r3["consecutive_non_converging"], 2)
        self.assertIn("researcher-set limit 2", r3_gov8.convergence_stop(st, "G2", c))
        # the stop reaches auto_return as a global reason
        hist = [hist_entry(1, "initial"), hist_entry(2, "auto_return")]
        st["gov"] = {"G2": {"history": hist, "extension": None}}
        st["gov_progress"] = {"G2": {"1": ["a|1", "a|2"], "2": ["a|1"]}}
        ok, info = r3_gov_flow.auto_return(FakeRun(c), st, "G2", {},
                                           [{"issue_id": "x", "code": "R3_UR_DR_RELATION_FLAG", "subject": "DR01",
                                             "severity": "return", "resolution": "open", "waivable": False}])
        self.assertFalse(ok)
        self.assertTrue(any(r.startswith("convergence:") for r in info["reasons"]))

    def test_the_record_is_kept_in_the_gate_history_and_the_release(self):
        env = {"requirements": [{"requirement_id": "DR01"}]}
        run = FakeRun(gen8())
        qc = FakeQC({"stage2/requirements": env})
        st = {"gov": {}}
        rep = report("G2", [mk("NEGATIVE_IMPACT_REVIEW", "DR01")], summary={})
        r3_gov_flow.record_check(run, st, "G2", rep, qc)
        h = st["gov"]["G2"]["history"][-1]
        self.assertEqual(h["convergence"]["new"], 1)
        ev = [e for e in run.ctx.log.events if e[0] == "r3_gov_round"][0][1]["details"]
        self.assertEqual(ev["convergence"]["open_keys"], 1)
        # below level 8 there is no convergence entry and the log event is as before
        run7 = FakeRun(gen7())
        st7 = {"gov": {}}
        r3_gov_flow.record_check(run7, st7, "G2", report("G2", [mk("NEGATIVE_IMPACT_REVIEW", "DR01")]), qc)
        self.assertNotIn("convergence", st7["gov"]["G2"]["history"][-1])
        self.assertNotIn("gov_convergence", st7)


class Replay(unittest.TestCase):
    """The observed failure, replayed from its structural record: G1 final check, UR07's concern at its limit, the concerns
    of UR05 / UR06 / UR08 raised for the first time."""

    def setUp(self):
        self.fx = json.loads((FIX / "g1_final_check_structure.json").read_text(encoding="utf-8"))
        conc = {k: v for k, v in self.fx["concern_rounds"].items()}
        self.hist, self.prog = g1_history(conc)
        self.issues = [mk(i["code"], i["subject"], evidence=i["evidence_ids"]) for i in self.fx["open_issues"]]

    def test_before_all_four_are_carried_and_g1_passes(self):
        rep, run, _ = route(gen7(), "G1", copy.deepcopy(self.issues), state(hist=self.hist, progress=self.prog))
        self.assertEqual(rep["decision"], self.fx["observed"]["decision_after"])
        self.assertEqual(len(rep["summary"]["r3_b1_general_routing"]["carried_forward"]), self.fx["observed"]["carried"])
        self.assertEqual(rep["summary"]["r3_b1_general_routing"]["returned"], [])
        self.assertTrue(any("UR07 had 3 automatic rounds (limit 3)" in r
                            for r in rep["summary"]["r3_b1_general_routing"]["stop_reasons"]))

    def test_after_ur07_is_isolated_and_escalated_and_the_other_three_are_returned(self):
        rep, run, qc = route(gen8(), "G1", copy.deepcopy(self.issues), state(hist=self.hist, progress=self.prog))
        ur07 = by_code(rep, "SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR07")
        self.assertEqual((ur07["severity"], ur07["resolution"]), ("escalate", "open"))
        for code, subj in (("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR05"), ("SEMANTIC_QC_CLASSIFICATION_DOUBT", "UR08"),
                           ("SEMANTIC_QC_SOLUTION_AS_NEED", "UR06")):
            i = by_code(rep, code, subj)
            self.assertEqual((i["severity"], i["resolution"]), ("return", "open"), subj)
        self.assertEqual(rep["decision"], "return_to_domain_agent")
        routing = rep["summary"]["r3_b1_general_routing"]
        self.assertEqual(routing["carried_forward"], [])
        self.assertEqual(sorted(routing["isolated_concerns"]), [UR07C])
        self.assertEqual(routing["isolated_issue_ids"], [ur07["issue_id"]])
        self.assertEqual(len(routing["returned"]), 3)
        self.assertEqual(routing["decision_before"], "escalate_to_human")
        rel = rep["summary"]["gate_release"]
        self.assertEqual({r["subject"]: r["disposition"] for r in rel["blocking_open"]},
                         {"UR07": "isolated_and_escalated", "UR05": "returned_to_domain_agent",
                          "UR08": "returned_to_domain_agent", "UR06": "returned_to_domain_agent"})
        # the gate budget of 6 is not exceeded or reset by this round: 5 used, the next round is the 6th
        self.assertEqual(routing["budget"]["gate_total"], 5)
        self.assertEqual((routing["budget"]["gate_cap"], routing["budget"]["concern_auto_cap"]), (6, 3))

    def test_after_the_last_round_the_unresolved_concerns_are_held_for_a_person_and_never_pass(self):
        # the gate budget is then used up: the three returned concerns, still open, can no longer be revised
        full = self.hist + [hist_entry(7, "auto_return", scope=[
            "stage1|SEMANTIC_QC_CLASSIFICATION_DOUBT|UR05", "stage1|SEMANTIC_QC_CLASSIFICATION_DOUBT|UR08",
            "stage1|SEMANTIC_QC_SOLUTION_AS_NEED|UR06"])]
        prog = dict(self.prog, **{"7": ["a|1"]})
        rep, _, _ = route(gen8(), "G1", copy.deepcopy(self.issues), state(hist=full, progress=prog))
        self.assertEqual(rep["decision"], "escalate_to_human")
        self.assertTrue(all(i["resolution"] == "open" for i in rep["issues"]))
        self.assertEqual(len(rep["summary"]["r3_b1_general_routing"]["support_findings_held_for_a_person"]), 4)

    def test_unaffected_issues_keep_their_old_route(self):
        extra = mk("SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")
        rep, _, _ = route(gen8(), "G1", copy.deepcopy(self.issues) + [extra], state(hist=self.hist, progress=self.prog))
        self.assertEqual(by_code(rep, "SEMANTIC_QC_VAGUE_REQUIREMENT", "UR02")["severity"], "return")  # revisable, not blocking


if __name__ == "__main__":
    unittest.main()
