"""Engine 0.21.0: the SIMULATED checklist fill RD-R3-SIMSHEET-20261201 (DEVELOPMENT only, not a researcher judgment).

C-2b: after a revision returned for a material R05 assumption or a high R08 conflict, an agent that lowers that very
label (material true -> false; severity high -> medium / low, or the conflict record dropped) no longer lifts the block
by relabelling alone. A non-waivable person-confirmation issue R3_SELF_DOWNGRADE opens: in B1 only a person's accept
that names the issue clears it (a bulk accept never does; a simulated confirmation is refused when the DRs carry a
safety / privacy / accessibility tag); in A nobody confirms it, so it stays open. The whole revision chain is read, so
another round never launders the downgrade. Live origin: build5 DR03 (R05) and build6 DR09~DR10 (R08).
Engine 0.22.0, C-5b (RD-R3-C5-20261201, researcher decision): the same person confirmation when a material assumption
returned for R05 is reclassified from assumption_to_validate to a resolved class (live build8: DR01, DR04, DR11, DR09).
Engine 0.22.1: also when the R05 block came from a mandatory tag and the agent's own material flag was false (live
build9: DR06 / DR10, privacy); 0.22.0 missed it.
Engine 0.23.0, C-6b (RD-R3-C6-20261201, researcher decision): removing a DR's mandatory review tag (safety / privacy /
accessibility) after a return on R05 (that DR) or R08 (either DR of the pair) opens R3_SELF_UNTAG, handled like
C-2b; a simulated confirmation is always refused (the removed category is a mandatory one).

C-1b: a case may carry the researcher's pre-registered core-need criteria (bundle `background_scope.core_need_criteria`,
pilot folder `run_config.json` `core_need_criteria`). A and B1 get the same list in their stage-1 packet and the shared
R06 check accepts a core status only on it (basis registered_criterion + criterion_ids). A case without a registration
keeps its input hash and the earlier rule. Q1 (a): price / cost wishes are a project constraint; the engine only flags
UR / DR texts naming a price term (info, never blocks).
"""
import copy
import unittest

from smpf_mas import r3_lifecycle as lc
from smpf_mas.agents.backends import ClaudeCodeTaskBackend

from tests.test_r3_b3 import r3cfg
from tests.test_r3_b5 import stage2
from tests.test_r3_b6 import Flows


def _env(severity="high", material=False, cls="reasonable_design_derivation", tags=()):
    env = stage2()
    env["dr_conflicts"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "context": "夜間", "relation_type":
                            "conflict", "severity": severity, "severity_rationale": "r", "evidence_ids": ["E1", "E3"],
                            "counterevidence_ids": [], "mitigation": "分時段", "alternatives": [], "residual_risk": None}]
    env["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_negative", "note": "n"}]
    a = env["dr_details"][0]["r3_assumption"]
    a.update(assumption_class=cls, material=material, material_basis=["decides_need_response"] if material else [],
             validation_direction="原型測試", responsible_role="設計團隊", timing="原型前")
    env["mandatory_review_tags"] = [{"requirement_id": d, "category": c, "note": "synthetic"} for d, c in tags]
    return env


def _revise(base, version, issues, change):
    new = copy.deepcopy(base)
    change(new)
    new["r3_revision_scope"] = lc.scope_of("stage2", base, version, issues, {})
    return new


HIGH = [{"code": "R3_CONFLICT_HIGH", "subject": "roof:DR01~DR02"}]
MATERIAL = [{"code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "subject": "DR01"}]


class DowngradeFindingsC2b(unittest.TestCase):
    def test_a_high_conflict_lowered_after_its_return_needs_a_person(self):
        v1 = _env("high", tags=[("DR02", "privacy")])
        v2 = _revise(v1, 1, HIGH, lambda e: e["dr_conflicts"][0].update(severity="medium"))
        store = {1: v1, 2: v2}
        get = lambda k, v: store.get(v)  # noqa: E731
        found = lc.downgrade_findings("stage2", v2, get, {})
        self.assertEqual([(f[0], f[1], f[2], f[4]) for f in found],
                         [("R3_SELF_DOWNGRADE", "escalate", "roof:DR01~DR02", False)])
        self.assertEqual(found[0][5]["lowered"], "severity high -> medium")
        from smpf_mas.evidence import pii_flags
        self.assertEqual(pii_flags(found[0][3]), [])  # the message travels in A's self-check packet
        self.assertEqual(found[0][5]["mandatory_tags"], ["privacy"])
        self.assertEqual(lc.downgrade_tags("stage2", v2, "roof:DR01~DR02", {}), ["privacy"])
        # another round on something else does not launder it: the chain still reaches v1
        v3 = _revise(v2, 2, [{"code": "R3_COVERAGE_GAP", "subject": "UR01"}], lambda e: None)
        store[3] = v3
        self.assertEqual([f[2] for f in lc.downgrade_findings("stage2", v3, get, {})], ["roof:DR01~DR02"])
        # dropping the conflict record is a downgrade too
        gone = _revise(v1, 1, HIGH, lambda e: e.update(dr_conflicts=[]))
        self.assertIn("no conflict record", lc.downgrade_findings("stage2", gone, get, {})[0][5]["lowered"])
        # the same change after a return on another issue is not this rule (C-2b: after a return on that issue)
        other = _revise(v1, 1, [{"code": "R3_COVERAGE_GAP", "subject": "UR01"}],
                        lambda e: e["dr_conflicts"][0].update(severity="medium"))
        self.assertEqual(lc.downgrade_findings("stage2", other, get, {}), [])
        # the candidate parameter turns it off; stage 1 and an output without a scope have nothing to compare
        off = {"r3_candidate_params": {"self_downgrade_needs_person": False}}
        self.assertEqual(lc.downgrade_findings("stage2", v2, get, off), [])
        self.assertEqual(lc.downgrade_findings("stage2", v1, get, {}), [])
        self.assertEqual(lc.downgrade_findings("stage1", v2, get, {}), [])

    def test_a_material_assumption_lowered_after_its_return_needs_a_person(self):
        v1 = _env(material=True, cls="assumption_to_validate")

        def lower(e):
            e["dr_details"][0]["r3_assumption"].update(material=False, material_basis=[])
        v2 = _revise(v1, 1, MATERIAL, lower)
        store = {1: v1, 2: v2}
        found = lc.downgrade_findings("stage2", v2, lambda k, v: store.get(v), {})
        self.assertEqual([(f[0], f[2]) for f in found], [("R3_SELF_DOWNGRADE", "DR01")])
        self.assertEqual(found[0][5]["lowered"], "material True -> False")
        # C-5b (0.22.0): material kept true, only the class relabelled to a resolved class
        relabel = _revise(v1, 1, MATERIAL, lambda e: e["dr_details"][0]["r3_assumption"].update(
            assumption_class="reasonable_design_derivation"))
        store[3] = relabel
        get = lambda k, v: store.get(v)  # noqa: E731
        found = lc.downgrade_findings("stage2", relabel, get, {})
        self.assertEqual([(f[0], f[2], f[4]) for f in found], [("R3_SELF_RECLASSIFY", "DR01", False)])
        self.assertEqual(found[0][5]["reclassified"], "class assumption_to_validate -> reasonable_design_derivation")
        off = {"r3_candidate_params": {"reclassify_after_return_needs_person": False}}
        self.assertEqual(lc.downgrade_findings("stage2", relabel, get, off), [])
        stricter = _revise(v1, 1, MATERIAL, lambda e: e["dr_details"][0]["r3_assumption"].update(
            assumption_class="no_need_basis_or_material_risk"))
        store[4] = stricter
        self.assertEqual(lc.downgrade_findings("stage2", stricter, get, {}), [])  # not an escape


def material_then_lowered(state):
    """translate_qfd: DR01 carries a material assumption to validate; the scoped revision lowers material to false."""
    def edit(task, out):
        if task != "translate_qfd":
            return
        state["n"] = state.get("n", 0) + 1
        a = out["dr_details"][0]["r3_assumption"]
        a.update(assumption_class="assumption_to_validate", validation_direction="原型測試",
                 responsible_role="設計團隊", timing="原型前")
        if state["n"] == 1:
            a.update(material=True, material_basis=["decides_need_response"])
    return edit


class DowngradeInB1(Flows):
    def decide(self, run, decision, issue_ids=None, role="synthetic_test_reviewer", **kw):
        req = run.requests()[0]
        dec = {"request_id": req["request_id"], "decision": decision, "reviewer_id": "t", "reviewer_role": role,
               "rationale": "test", "channel": "test", **kw}
        if issue_ids is not None:
            dec["issue_ids"] = issue_ids
        return run.submit_decision(dec)

    def downgrade_issue(self, run):
        req = run.requests()[0]
        return req, [i for i in req["issues"] if i["code"] == "R3_SELF_DOWNGRADE"]

    def test_only_a_person_naming_the_downgrade_clears_it(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        edit = material_then_lowered({})
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            from tests.r3_helpers import fill_consensus
            fill_consensus(run, seed=961)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req, down = self.downgrade_issue(run)
        self.assertEqual([(i["subject"], i["severity"], i["waivable"]) for i in down], [("DR01", "escalate", False)])
        self.decide(run, "accept")  # a bulk accept waives the rest but never the downgrade
        st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req2, down2 = self.downgrade_issue(run)
        self.assertEqual([i["subject"] for i in down2], ["DR01"])
        self.decide(run, "accept", issue_ids=[i["issue_id"] for i in req2["issues"]])
        st = self.pump_b1(run, folder, edit=edit)
        g2 = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        self.assertEqual([i["resolution"] for i in g2["issues"] if i["code"] == "R3_SELF_DOWNGRADE"],
                         ["waived_by_human"])
        self.assertNotEqual(st["phase"], "G2", st)
        ev = self.events(run, "r3_downgrade_confirmed")
        self.assertEqual((ev[-1]["details"]["subjects"], ev[-1]["details"]["simulated"]), (["DR01"], False))
        run.close()

    def test_a_simulated_confirmation_is_refused_on_a_tagged_dr(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        state = {"n": 0}

        def edit(task, out):
            if task != "translate_qfd":
                return
            state["n"] += 1
            dr = [r["requirement_id"] for r in out["requirements"]][:2]
            out["mandatory_review_tags"] = [{"requirement_id": dr[1], "category": "safety", "note": "synthetic"}]
            out["dr_conflicts"] = [{"requirement_a": dr[0], "requirement_b": dr[1], "context": "夜間",
                                    "relation_type": "conflict", "severity": "high" if state["n"] == 1 else "medium",
                                    "severity_rationale": "r", "evidence_ids": [], "counterevidence_ids": [],
                                    "mitigation": "分時段", "alternatives": None, "residual_risk": None}]
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            from tests.r3_helpers import fill_consensus
            fill_consensus(run, seed=962)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        high = [i["issue_id"] for i in req["issues"] if i["code"] == "R3_CONFLICT_HIGH"]
        self.assertEqual(len(high), 1, req["issues"])
        self.decide(run, "request_revision", issue_ids=high)   # the person returns the high conflict
        st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req, down = self.downgrade_issue(run)
        self.assertEqual(len(down), 1, req["issues"])
        with self.assertRaisesRegex(Exception, "C-2b"):
            self.decide(run, "accept", issue_ids=[down[0]["issue_id"]], role="simulated_researcher")
        self.assertEqual(self.events(run, "r3_downgrade_confirmed"), [])
        self.decide(run, "accept", issue_ids=[i["issue_id"] for i in req["issues"]])  # a named person confirms
        self.assertEqual(len(self.events(run, "r3_downgrade_confirmed")), 1)
        run.close()


def material_then_reclassified(state):
    """translate_qfd: DR01 carries a material assumption to validate; the scoped revision keeps material true and
    reclassifies it as a reasonable design derivation (the live build8 pattern)."""
    def edit(task, out):
        if task != "translate_qfd":
            return
        state["n"] = state.get("n", 0) + 1
        a = out["dr_details"][0]["r3_assumption"]
        a.update(material=True, material_basis=["decides_need_response"], validation_direction="原型測試",
                 responsible_role="設計團隊", timing="原型前",
                 assumption_class="assumption_to_validate" if state["n"] == 1 else "reasonable_design_derivation")
    return edit


class ReclassifyC5b(Flows):
    decide = DowngradeInB1.decide

    def test_b1_needs_a_named_person_and_a_keeps_it_open(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        edit = material_then_reclassified({})
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            from tests.r3_helpers import fill_consensus
            fill_consensus(run, seed=963)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        rec = [i for i in req["issues"] if i["code"] == "R3_SELF_RECLASSIFY"]
        self.assertEqual([(i["subject"], i["waivable"]) for i in rec], [("DR01", False)])
        self.decide(run, "accept")  # a bulk accept never clears it
        st = self.pump_b1(run, folder, edit=edit)
        req2 = run.requests()[0]
        self.assertEqual([i["subject"] for i in req2["issues"] if i["code"] == "R3_SELF_RECLASSIFY"], ["DR01"])
        self.decide(run, "accept", issue_ids=[i["issue_id"] for i in req2["issues"]])
        ev = self.events(run, "r3_downgrade_confirmed")
        self.assertEqual(ev[-1]["details"]["subjects"], ["DR01"])
        waivers = run.ctx.memory.get("human", case.case_id, "workflow/waivers")
        self.assertIn("C-5b", [w for w in waivers.values() if w.get("code") == "R3_SELF_RECLASSIFY"][0]["rule"])
        run.close()
        a = self.new_a(folder)
        state = {}

        def edit_a(task, out):
            material_then_lowered(state)(task, out)
            if task == "self_revise_requirements":
                for d in out["dr_details"]:
                    if d["requirement_id"] == "DR01":
                        d["r3_assumption"]["assumption_class"] = "reasonable_design_derivation"
        res = self.drive_a(a, folder, edit=edit_a)
        self.assertEqual((res["status"], res["stop"]["stage"]), ("stopped", "stage2"), res)
        opened = {k for h in a._st["self_check"]["stage2"]["history"] for k in h["open"]}
        self.assertIn("stage2:R3_SELF_RECLASSIFY:DR01", opened)


class DowngradeInA(Flows):
    def test_a_downgrade_stays_open_in_a(self):
        folder = self.folder()
        run = self.new_a(folder)
        state = {}

        def edit(task, out):
            material_then_lowered(state)(task, out)
            if task == "self_revise_requirements":  # A lowers its own label instead of fixing the cause
                for d in out["dr_details"]:
                    if d["requirement_id"] == "DR01":
                        d["r3_assumption"].update(material=False, material_basis=[])
        res = self.drive_a(run, folder, edit=edit)
        self.assertEqual((res["status"], res["stop"]["stage"]), ("stopped", "stage2"), res)
        opened = {k for h in run._st["self_check"]["stage2"]["history"] for k in h["open"]}
        self.assertIn("stage2:R3_SELF_DOWNGRADE:DR01", opened)
        self.assertNotIn("stage2:R3_ASSUMPTION_MATERIAL_UNRESOLVED:DR01",
                         run._st["self_check"]["stage2"]["history"][-1]["open"])


CRITERIA = [{"criterion_id": "CC01", "statement": "住戶能自行完成主要洗衣任務", "registered_by": "SIMULATED (test)"}]


def core_edit(basis, ids=None):
    def edit(task, out):
        if task == "structure_needs":
            d = out["ur_details"][0]
            d["core_need"] = {"is_core": True, "basis": basis, "rationale": "the main task fails without it",
                              **({"criterion_ids": ids} if ids is not None else {})}
    return edit


class RegisteredCoreCriteriaC1b(Flows):
    def folder_cc(self, criteria=CRITERIA, name="syn_cc"):
        def edit(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
            if criteria is not None:
                files["run_config.json"]["core_need_criteria"] = criteria
        return self.variant(__import__("tests.helpers", fromlist=["SYN"]).SYN[0], name, edit)

    def test_the_registration_loads_and_a_case_without_one_keeps_its_hash(self):
        from smpf_mas.cases import CaseLoadError, load_case
        plain, cc = load_case(self.folder_cc(None, "syn_plain")), load_case(self.folder_cc())
        self.assertEqual(plain.core_need_criteria, [])
        self.assertNotIn("core_need_criteria", plain.input_payload())
        self.assertEqual(cc.core_need_criteria[0]["criterion_id"], "CC01")
        self.assertIn("core_need_criteria", cc.input_payload())
        self.assertNotEqual(plain.input_hash, cc.input_hash)
        with self.assertRaises(CaseLoadError):
            load_case(self.folder_cc([{"criterion_id": "CC01"}], "syn_bad"))

    def test_the_check_accepts_a_core_status_only_on_the_registration(self):
        from smpf_mas import r3_audit as ra
        crit = ra.registered_criteria(CRITERIA, {})
        self.assertIn("rests on them alone", ra.core_problem(
            {"is_core": True, "basis": "research_goal", "rationale": "r"}, crit))
        self.assertIsNone(ra.core_problem(
            {"is_core": True, "basis": "registered_criterion", "criterion_ids": ["CC01"], "rationale": "r"}, crit))
        self.assertIn("must name registered", ra.core_problem(
            {"is_core": True, "basis": "registered_criterion", "criterion_ids": ["CC09"], "rationale": "r"}, crit))
        self.assertIsNone(ra.core_problem({"is_core": False, "basis": "not_core", "rationale": "none applies"}, crit))
        self.assertIsNone(ra.core_problem({"is_core": None, "basis": "undetermined", "rationale": "CC01?"}, crit))
        self.assertIn("no core-need criteria are registered", ra.core_problem(
            {"is_core": True, "basis": "registered_criterion", "criterion_ids": ["CC01"], "rationale": "r"}, []))
        self.assertEqual(ra.registered_criteria(CRITERIA, {"r3_candidate_params": {"core_by_registered_criteria": False}}),
                         [])

    def packets(self, run, task):
        from smpf_mas.util import read_json
        return [read_json(p / "task.json") for p in sorted((run.run_dir / "agent_tasks").iterdir())
                if read_json(p / "task.json")["task"] == task]

    def test_a_and_b1_get_the_same_registration_and_the_same_check(self):
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        folder = self.folder_cc()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        self.pump_b1(b1, folder, edit=core_edit("research_goal"), rounds=3)
        pk_b1 = self.packets(b1, "structure_needs")[0]["inputs"]["r3"]
        self.assertEqual((pk_b1["core_need_criteria"], pk_b1["core_bases"]),
                         (CRITERIA, ["registered_criterion", "not_core", "undetermined"]))
        g1 = b1.ctx.memory.get("human", case.case_id, "gate/G1/report", 1)
        self.assertEqual([(i["code"], i["subject"]) for i in g1["issues"] if i["code"] == "R3_CORE_NEED_MISSING"],
                         [("R3_CORE_NEED_MISSING", "UR01")])
        b1.close()
        a = self.new_a(folder)
        self.drive_a(a, folder, edit=core_edit("research_goal"), max_rounds=4)
        pk_a = self.packets(a, "structure_needs")[0]["inputs"]["r3"]
        self.assertEqual((pk_a["core_need_criteria"], pk_a["core_bases"]), (pk_b1["core_need_criteria"],
                                                                            pk_b1["core_bases"]))
        rows = [r for e in self.events(a, "r3_shared_check") for r in e["details"]["findings"]
                if r["code"] == "R3_CORE_NEED_MISSING"]
        self.assertTrue(rows and rows[0]["subject"] == "UR01")
        # the registered basis passes the same check
        folder2 = self.folder_cc(name="syn_cc2")
        case2, b1b = self.mas(folder2, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1b, folder2, edit=core_edit("registered_criterion", ["CC01"]), rounds=8)
        self.assertEqual(st["phase"], "G2", st)  # G1 passed on the registered basis
        g1b = b1b.ctx.memory.get("human", case2.case_id, "gate/G1/report")
        self.assertEqual(g1b["decision"], "pass")
        self.assertEqual([i for i in g1b["issues"] if i["code"] == "R3_CORE_NEED_MISSING"], [])
        b1b.close()


class PriceTermsQ1a(unittest.TestCase):
    def test_price_terms_are_flagged_and_never_block(self):
        from smpf_mas import r3_audit as ra
        found = ra.price_findings([{"need_id": "UR01", "text": "希望洗衣服務免費"}, {"need_id": "UR02", "text": "知道機器空檔"}],
                                  "text", "need_id", "UR", {})
        self.assertEqual([(f[0], f[1], f[2], f[5]["terms"]) for f in found], [("R3_PRICE_TERM", "info", "UR01", ["免費"])])
        self.assertEqual(ra.price_findings([{"need_id": "UR01", "text": "希望免費"}], "text", "need_id", "UR",
                                           {"r3_candidate_params": {"price_terms": []}}), [])
        self.assertEqual(ra.RULE_OF_CODE["R3_PRICE_TERM"], "R02-PRICE-SCOPE")


if __name__ == "__main__":
    unittest.main()


def tag_material_then_reclassified(state):
    """translate_qfd: DR01 carries a privacy tag and an assumption to validate that the agent itself marks material
    false, so R05 blocks through R05-MATERIAL-TAG alone; the revision after the return relabels the class to a
    resolved one, still material false (the live build9 pattern: DR06 and DR10)."""
    def edit(task, out):
        if task != "translate_qfd":
            return
        state["n"] = state.get("n", 0) + 1
        dr1 = out["dr_details"][0]["requirement_id"]
        out["mandatory_review_tags"] = [{"requirement_id": dr1, "category": "privacy", "note": "synthetic"}]
        a = out["dr_details"][0]["r3_assumption"]
        a.update(material=False, material_basis=[], validation_direction="原型測試", responsible_role="設計團隊",
                 timing="原型前",
                 assumption_class="assumption_to_validate" if state["n"] == 1 else "reasonable_design_derivation")
    return edit


class TagMaterialReclassifyC5b(Flows):
    """Engine 0.22.1: C-5b also when the block came from a mandatory tag, not from the agent's own material flag.
    0.22.0 read only `material is True`, so the live build9 relabel of DR06 / DR10 (privacy) lifted the block unseen."""
    decide = DowngradeInB1.decide

    def test_the_tag_derived_block_relabelled_after_its_return_needs_a_person(self):
        v1 = _env(material=False, cls="assumption_to_validate", tags=[("DR01", "privacy")])
        relabel = _revise(v1, 1, MATERIAL, lambda e: e["dr_details"][0]["r3_assumption"].update(
            assumption_class="reasonable_design_derivation"))
        store = {1: v1, 2: relabel}
        get = lambda k, v: store.get(v)  # noqa: E731
        found = lc.downgrade_findings("stage2", relabel, get, {})
        self.assertEqual([(f[0], f[2], f[4]) for f in found], [("R3_SELF_RECLASSIFY", "DR01", False)])
        self.assertEqual(found[0][5]["mandatory_tags"], ["privacy"])
        from smpf_mas.evidence import pii_flags
        self.assertEqual(pii_flags(found[0][3]), [])
        # the same relabel after a return on another issue is not this rule
        other = _revise(v1, 1, [{"code": "R3_COVERAGE_GAP", "subject": "UR01"}],
                        lambda e: e["dr_details"][0]["r3_assumption"].update(
                            assumption_class="reasonable_design_derivation"))
        store[3] = other
        self.assertEqual(lc.downgrade_findings("stage2", other, get, {}), [])
        # a class already resolved before the return was never this block: nothing to compare
        resolved = _env(material=False, cls="direct_need_support", tags=[("DR01", "privacy")])
        again = _revise(resolved, 4, MATERIAL, lambda e: e["dr_details"][0]["r3_assumption"].update(
            assumption_class="reasonable_design_derivation"))
        store[4] = resolved
        self.assertEqual(lc.downgrade_findings("stage2", again, get, {}), [])

    def test_b1_opens_it_refuses_a_simulated_confirmation_and_a_named_person_clears_it(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        edit = tag_material_then_reclassified({})
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            from tests.r3_helpers import fill_consensus
            fill_consensus(run, seed=964)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        rec = [i for i in req["issues"] if i["code"] == "R3_SELF_RECLASSIFY"]
        self.assertEqual([(i["subject"], i["waivable"]) for i in rec], [("DR01", False)], req["issues"])
        self.assertNotIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", [i["code"] for i in req["issues"]])
        with self.assertRaisesRegex(Exception, "C-2b / C-5b"):
            self.decide(run, "accept", issue_ids=[rec[0]["issue_id"]], role="simulated_researcher")
        self.assertEqual(self.events(run, "r3_downgrade_confirmed"), [])
        self.decide(run, "accept", issue_ids=[i["issue_id"] for i in req["issues"]])  # a named person confirms
        ev = self.events(run, "r3_downgrade_confirmed")
        self.assertEqual(ev[-1]["details"]["subjects"], ["DR01"])
        run.close()


def tag_then_removed(state, keep_class=True):
    """translate_qfd: DR01 carries a privacy tag and an assumption to validate (agent flag material false), so R05 blocks
    through R05-MATERIAL-TAG; the revision after the return drops the tag (C-6), the class unchanged."""
    def edit(task, out):
        if task not in ("translate_qfd", "self_revise_requirements"):
            return
        state["n"] = state.get("n", 0) + 1
        dr1 = out["dr_details"][0]["requirement_id"]
        out["mandatory_review_tags"] = [] if state["n"] > 1 else [
            {"requirement_id": dr1, "category": "privacy", "note": "synthetic"}]
        a = out["dr_details"][0]["r3_assumption"]
        a.update(material=False, material_basis=[], validation_direction="原型測試", responsible_role="設計團隊",
                 timing="原型前", assumption_class="assumption_to_validate")
    return edit


class TagRemovedC6b(Flows):
    """Engine 0.23.0, C-6b: a mandatory tag removed after a return on that issue needs a named person."""
    decide = DowngradeInB1.decide

    def test_removing_a_mandatory_tag_after_its_return_needs_a_person(self):
        v1 = _env(material=False, cls="assumption_to_validate", tags=[("DR01", "privacy"), ("DR01", "regulatory")])
        untag = _revise(v1, 1, MATERIAL, lambda e: e.update(mandatory_review_tags=[
            t for t in e["mandatory_review_tags"] if t["category"] != "privacy"]))
        store = {1: v1, 2: untag}
        get = lambda k, v: store.get(v)  # noqa: E731
        found = lc.downgrade_findings("stage2", untag, get, {})
        self.assertEqual([(f[0], f[2], f[4]) for f in found], [("R3_SELF_UNTAG", "DR01", False)])
        self.assertEqual(found[0][5]["removed_tags"], {"DR01": ["privacy"]})
        from smpf_mas.evidence import pii_flags
        self.assertEqual(pii_flags(found[0][3]), [])
        # removed together with a class relabel: both are reported, each needs its own named confirmation
        both = _revise(v1, 1, MATERIAL, lambda e: (e.update(mandatory_review_tags=[]), e["dr_details"][0][
            "r3_assumption"].update(assumption_class="reasonable_design_derivation")))
        store[3] = both
        self.assertEqual(sorted(f[0] for f in lc.downgrade_findings("stage2", both, get, {})),
                         ["R3_SELF_RECLASSIFY", "R3_SELF_UNTAG"])
        # a non-mandatory category (regulatory) is not this rule
        reg = _revise(v1, 1, MATERIAL, lambda e: e.update(mandatory_review_tags=[
            t for t in e["mandatory_review_tags"] if t["category"] != "regulatory"]))
        store[4] = reg
        self.assertEqual(lc.downgrade_findings("stage2", reg, get, {}), [])
        # after a return on another issue: not this rule; the parameter turns it off
        other = _revise(v1, 1, [{"code": "R3_COVERAGE_GAP", "subject": "UR01"}],
                        lambda e: e.update(mandatory_review_tags=[]))
        store[5] = other
        self.assertEqual(lc.downgrade_findings("stage2", other, get, {}), [])
        off = {"r3_candidate_params": {"untag_after_return_needs_person": False}}
        self.assertEqual(lc.downgrade_findings("stage2", untag, get, off), [])

    def test_r08_pair_tag_removed_after_its_return(self):
        v1 = _env("high", tags=[("DR02", "safety")])
        untag = _revise(v1, 1, HIGH, lambda e: e.update(mandatory_review_tags=[]))  # severity stays high
        store = {1: v1, 2: untag}
        found = lc.downgrade_findings("stage2", untag, lambda k, v: store.get(v), {})
        self.assertEqual([(f[0], f[2]) for f in found], [("R3_SELF_UNTAG", "roof:DR01~DR02")])
        self.assertEqual(found[0][5]["removed_tags"], {"DR02": ["safety"]})

    def test_b1_opens_it_refuses_any_simulated_confirmation_and_a_named_person_clears_it(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        edit = tag_then_removed({})
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            from tests.r3_helpers import fill_consensus
            fill_consensus(run, seed=965)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        un = [i for i in req["issues"] if i["code"] == "R3_SELF_UNTAG"]
        self.assertEqual([(i["subject"], i["waivable"]) for i in un], [("DR01", False)], req["issues"])
        self.assertNotIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", [i["code"] for i in req["issues"]])
        self.decide(run, "accept")  # a bulk accept never clears it
        st = self.pump_b1(run, folder, edit=edit)
        req = run.requests()[0]
        un = [i for i in req["issues"] if i["code"] == "R3_SELF_UNTAG"]
        self.assertEqual([i["subject"] for i in un], ["DR01"])
        # the DR no longer carries the tag, yet a simulated confirmation is refused: the removed category is mandatory
        with self.assertRaisesRegex(Exception, "C-6b"):
            self.decide(run, "accept", issue_ids=[un[0]["issue_id"]], role="simulated_researcher")
        self.decide(run, "accept", issue_ids=[i["issue_id"] for i in req["issues"]])  # a named person confirms
        ev = self.events(run, "r3_downgrade_confirmed")
        self.assertEqual(ev[-1]["details"]["subjects"], ["DR01"])
        waivers = run.ctx.memory.get("human", case.case_id, "workflow/waivers")
        self.assertIn("C-6b", [w for w in waivers.values() if w.get("code") == "R3_SELF_UNTAG"][0]["rule"])
        run.close()

    def test_a_keeps_it_open(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a(run, folder, edit=tag_then_removed({}))
        self.assertEqual((res["status"], res["stop"]["stage"]), ("stopped", "stage2"), res)
        opened = {k for h in run._st["self_check"]["stage2"]["history"] for k in h["open"]}
        self.assertIn("stage2:R3_SELF_UNTAG:DR01", opened)
