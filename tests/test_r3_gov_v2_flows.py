"""Engine 0.27.0: R3-CANDIDATE-RULES-v2 flows on the synthetic case (DEVELOPMENT, test channel; nothing here is a
person's decision): v2 packets for A and B1, C3 under an exhausted budget (neither the researcher nor a simulated
decision clears an unsupported claim), and the researcher's scope-expansion decline (2026-12-03 section 3) with
positive and negative cases, including the exhausted revision budget."""
import json

from smpf_mas import r3_v2
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.workflow import DecisionError

from tests.r3_helpers import fill_consensus
from tests.test_r3_b3 import r3cfg
from tests.test_r3_gov_v1_flows import V1Flows, to_v1


def V2(**params):
    cfg = r3cfg(r3_ruleset="v2")
    if params:
        cfg["r3_candidate_params"] = params
    return cfg


def v2edit(inner=None):
    def edit(task, out):
        if task in ("translate_qfd", "revise_requirements", "self_revise_requirements"):
            to_v1(out)
            for d in out.get("dr_details") or []:
                d.setdefault("redesign", None)
                for x in d.get("r3_assumptions") or []:
                    x.setdefault("supersedes", [])
        if inner:
            inner(task, out)
    return edit


class V2Flows(V1Flows):
    def new_b1(self, folder, cfg):
        return self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())[1]

    def last_report(self, run, gate):
        return run.ctx.memory.view("human").get(f"gate/{gate}/report")

    def open_codes(self, run, gate):
        return sorted({i["code"] for i in self.last_report(run, gate)["issues"] if i["resolution"] == "open"})


class PacketsV2(V2Flows):
    def test_b1_and_a_packets_carry_v2_and_the_checks_answer_it(self):
        folder = self.folder()
        run = self.new_b1(folder, V2())
        st = self.to_g2(run, folder, v2edit())
        sn = self.packets(run, "structure_needs")
        self.assertTrue(sn and all("+GOV1+GOV2" in pk["handbook_rules"] for pk in sn))
        self.assertIn("v2_text_map", sn[0]["inputs"]["r3"])
        qc = [pk for pk in self.packets(run, "semantic_qc") if pk["inputs"]["gate_id"] == "G1"]
        self.assertTrue(qc[0]["inputs"]["r3_v2"]["assessment_items"])
        rec = run.ctx.memory.view("human").get("gate/G1/semantic_qc")
        self.assertTrue(rec["r3_v2"]["validation"]["complete"])
        rep = self.last_report(run, "G1")
        self.assertEqual(rep["summary"]["r3_candidate_rules"]["ruleset_id"], "R3-CANDIDATE-RULES-v2")
        self.assertNotIn(st["status"], ("failed",))
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V2(), self.runs)
        res = self.drive_a(a, folder, edit=v2edit())
        self.assertEqual(res["status"], "completed", res)
        own = a.ctx.memory.view("human").get("selfcheck/stage1")
        self.assertEqual(own["r3_v2"]["judged_by"], "A self-check (same single LLM, not independent)")
        self.assertTrue(own["r3_v2"]["validation"]["complete"])
        pk = self.packets(a, "structure_needs")[0]
        self.assertNotIn("criterion_clarifications", pk["inputs"])  # A has no runtime researcher

    def test_a_self_check_without_v2_assessments_is_invalid(self):  # T-C1-N2 in A
        folder = self.folder()
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V2(), self.runs)

        def drop(task, out):
            if task == "self_check":
                out["r3_v2_assessments"]["segment_assessments"] = []
        res = self.drive_a(a, folder, edit=v2edit(drop))
        self.assertEqual(res["status"], "failed", res)


def unsupported_ur01(task, out):
    """The checker judges UR01's first segment unsupported, every time."""
    if task == "semantic_qc" and out["gate_id"] == "G1":
        for x in out["r3_v2_assessments"]["segment_assessments"]:
            if x["item_id"].startswith("ur_segment:UR01#"):
                x.update(verdict="does_not_support", reason="the quote does not carry the claim")


class UnsupportedClaimC3(V2Flows):
    def test_neither_researcher_nor_simulation_clears_an_unsupported_claim(self):  # T-C3-N1, T-C3-N2
        folder = self.folder()
        run = self.new_b1(folder, V2(budget_window_auto=1))
        st = self.pump_b1(run, folder, edit=v2edit(unsupported_ur01))
        self.assertEqual(st["status"], "awaiting_human", st)
        req = run.requests()[0]
        claim = [i for i in req["issues"] if i["code"] == r3_v2.CLAIM_UNSUPPORTED]
        self.assertTrue(claim and not claim[0]["waivable"], req["issues"])
        for role in ("researcher", "simulated_researcher"):
            try:
                self.decide(run, "accept", issue_ids=[claim[0]["issue_id"]], role=role)
            except DecisionError:
                pass  # a refusal is fine too: the claim is never cleared by an acceptance
            st = self.pump_b1(run, folder, edit=v2edit(unsupported_ur01))
            self.assertIn(r3_v2.CLAIM_UNSUPPORTED, self.open_codes(run, "G1"))
            self.assertEqual(st["status"], "awaiting_human")
            claim = [i for i in run.requests()[0]["issues"] if i["code"] == r3_v2.CLAIM_UNSUPPORTED]


def expansion_flow(task, out, decline_verdict="decline_acceptable"):
    """G2: the QC flags DR01 (an unrelated, waivable finding) every time and answers the researcher's decline."""
    if task == "semantic_qc" and out["gate_id"] == "G2":
        out["findings"].append({"subject": "DR01", "code": "OTHER", "message": "unrelated finding", "evidence_ids": []})
        for c in out["checklist_results"]:
            if c["item_id"] == "DR01":
                c["verdict"] = "finding"
        for x in out["r3_v2_assessments"]["scope_decline_assessments"]:
            x["verdict"] = decline_verdict
            if decline_verdict != "decline_acceptable":
                x["conditions"]["no_unacceptable_material_risk"] = False


class ScopeDeclineFlows(V2Flows):
    def setup_exhausted(self, verdict="decline_acceptable"):
        folder = self.folder()
        run = self.new_b1(folder, V2(budget_run=1))
        calls = {"n": 0}

        def inner(task, out):
            if task == "translate_qfd":
                calls["n"] += 1
                d = out["dr_details"][0]
                a1 = {"assumption_id": "A1", "statement": "偵測技術可行", "validation_type": "technical_feasibility",
                      "validation_status": "unverified", "evidence": {"supporting_evidence_ids": [],
                                                                      "counterevidence_ids": []},
                      "harm_if_wrong": None, "safeguard": None, "residual_risk": None,
                      "requirement_effect": {"evaluable_as_stated": True}, "validation_plan": None, "supersedes": []}
                if calls["n"] == 1:  # the initial version: an assumption without its validation plan (return)
                    d["r3_assumptions"] = [a1]
                else:  # the revision: the plan added, and a request to extend the scope to DR02
                    d["r3_assumptions"] = [dict(a1, validation_plan={"direction": "原型測試",
                                                                     "responsible_role": "設計團隊",
                                                                     "timing": "原型前"})]
                    out["scope_expansion_requests"] = [{"item_id": "DR02", "reason": "順便調整 DR02 的提示文字",
                                                        "dependency_impact": "不影響 DR01"}]
            expansion_flow(task, out, verdict)
        edit = v2edit(inner)
        st = self.to_g2(run, folder, edit)
        self.assertEqual(st["status"], "awaiting_human", st)
        req = run.requests()[0]
        exp = [i for i in req["issues"] if i["code"] == "R3_SCOPE_EXPANSION_REQUEST"]
        self.assertEqual([i["subject"] for i in exp], ["DR02"], req["issues"])
        return folder, run, edit, req, exp[0]

    def decline(self, exp, **over):
        d = {"issue_id": exp["issue_id"], "rationale": "DR02 的提示文字調整不是必要的",
             "coverage_gap": {"need_ids": [], "gap": "DR02 的提示文字維持原樣", "improvement": "下一版再評估"},
             "risk_statement": "DR02 沒有強制覆核標籤，也沒有第 4 類假設"}
        d.update(over)
        return {"scope_declines": [d]}

    def test_budget_exhausted_plain_return_refused(self):
        folder, run, edit, req, exp = self.setup_exhausted()
        with self.assertRaises(DecisionError) as e:
            self.decide(run, "request_revision", issue_ids=[exp["issue_id"]], role="researcher",
                        target_stage="stage2")
        self.assertIn("C-8 budget", str(e.exception))

    def test_decline_clears_only_the_expansion_after_qc_without_a_revision(self):  # positive, exhausted budget
        folder, run, edit, req, exp = self.setup_exhausted()
        v = run.ctx.memory.view("human")
        ver = v.latest_version("stage2/requirements")
        total = sum(len([h for h in g["history"] if h.get("origin") != "initial"])
                    for g in run.coord.load()["gov"].values())
        other = [i for i in req["issues"] if i["code"] == "SEMANTIC_QC_OTHER"]
        self.assertTrue(other)
        self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="researcher", payload=self.decline(exp))
        st = self.pump_b1(run, folder, edit=edit)
        rep = self.last_report(run, "G2")
        by = {i["issue_id"]: i for i in rep["issues"]}
        self.assertEqual(by[exp["issue_id"]]["resolution"], "waived_by_human")
        self.assertEqual(by[exp["issue_id"]]["detail"]["resolved_by"], "researcher_scope_decline")
        declined = [i for i in rep["issues"] if i["code"] == r3_v2.SCOPE_DECLINED]
        self.assertEqual(declined[0]["detail"]["coverage_gap"]["gap"], "DR02 的提示文字維持原樣")
        self.assertIn("SEMANTIC_QC_OTHER", self.open_codes(run, "G2"))  # an unrelated blocker stays open
        self.assertEqual(st["status"], "awaiting_human")
        self.assertEqual(v.latest_version("stage2/requirements"), ver)  # no output change, no revision
        total2 = sum(len([h for h in g["history"] if h.get("origin") != "initial"])
                     for g in run.coord.load()["gov"].values())
        self.assertEqual(total2, total)  # no budget round
        qc = [r for r in (v.get("gate/G2/semantic_qc", n) for n in range(1, v.latest_version("gate/G2/semantic_qc") + 1))]
        self.assertEqual(qc[-1]["r3_v2"]["assessments"]["scope_decline_assessments"][0]["verdict"],
                         "decline_acceptable")  # the independent QC re-ran on the same version
        self.assertEqual(qc[-1]["subject_ref"]["version"], ver)

    def test_qc_contests_the_decline(self):  # negative: condition 5
        folder, run, edit, req, exp = self.setup_exhausted("decline_not_acceptable")
        self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="researcher", payload=self.decline(exp))
        self.pump_b1(run, folder, edit=edit)
        codes_ = self.open_codes(run, "G2")
        self.assertIn("R3_SCOPE_EXPANSION_REQUEST", codes_)
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, codes_)

    def test_t6_returned_decline_corrected_resent_and_passed_clears_only_the_expansion(self):  # engine 0.45.1
        folder, run, edit, req, exp = self.setup_exhausted("decline_not_acceptable")
        v = run.ctx.memory.view("human")
        ver = v.latest_version("stage2/requirements")
        total = lambda: sum(len([h for h in g["history"] if h.get("origin") != "initial"])  # noqa: E731
                            for g in run.coord.load()["gov"].values())
        total0 = total()
        self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="researcher", payload=self.decline(exp))
        self.pump_b1(run, folder, edit=edit)
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, self.open_codes(run, "G2"))
        first = list(v.get(r3_v2.DECLINE_KEY))
        self.assertEqual(len(first), 1)

        def edit2(task, out):  # the checker rejects the first decline and accepts any other one, by its own item_id
            edit(task, out)
            if task == "semantic_qc" and out["gate_id"] == "G2":
                for x in out["r3_v2_assessments"]["scope_decline_assessments"]:
                    if x["item_id"] != f"scope_decline:{first[0]}":
                        x.update(verdict="decline_acceptable", reason="ok")
                        x["conditions"] = {k: True for k in x["conditions"]}
        req2 = run.requests()[0]
        exp2 = [i for i in req2["issues"] if i["code"] == "R3_SCOPE_EXPANSION_REQUEST"][0]
        self.decide(run, "accept", issue_ids=[exp2["issue_id"]], role="researcher",
                    payload=self.decline(exp2, rationale="更正版：DR02 的提示文字調整不是必要的",
                                         coverage_gap={"need_ids": [], "gap": "更正後如實記錄的缺口",
                                                       "improvement": "下一版再評估"}))
        self.pump_b1(run, folder, edit=edit2)
        declines = v.get(r3_v2.DECLINE_KEY)
        self.assertEqual(len(declines), 2)  # the returned record is kept, not deleted or rewritten
        self.assertEqual(declines[first[0]]["rationale"], "DR02 的提示文字調整不是必要的")
        rep = self.last_report(run, "G2")
        by = {i["issue_id"]: i for i in rep["issues"]}
        self.assertEqual(by[exp2["issue_id"]]["resolution"], "waived_by_human")
        codes_ = self.open_codes(run, "G2")
        self.assertNotIn("R3_SCOPE_EXPANSION_REQUEST", codes_)
        self.assertNotIn(r3_v2.SCOPE_DECLINE_CONTESTED, codes_)
        self.assertIn(r3_v2.SCOPE_DECLINE_SUPERSEDED, {i["code"] for i in rep["issues"]})
        self.assertIn("SEMANTIC_QC_OTHER", codes_)  # an unrelated blocker stays open
        self.assertEqual(v.latest_version("stage2/requirements"), ver)  # no output change, no revision
        self.assertEqual(total(), total0)  # no budget round
        self.assertEqual(len(v.get("gate/G2/semantic_qc")["r3_v2"]["assessments"]["scope_decline_assessments"]), 2)

    def test_t5_a_record_made_before_0451_with_two_declines_is_asked_again_not_guessed(self):  # engine 0.45.1
        import copy
        folder, run, edit, req, exp = self.setup_exhausted("decline_not_acceptable")
        v = run.ctx.memory.view("human")
        self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="researcher", payload=self.decline(exp))
        self.pump_b1(run, folder, edit=edit)
        first = list(v.get(r3_v2.DECLINE_KEY))

        def edit2(task, out):
            edit(task, out)
            if task == "semantic_qc" and out["gate_id"] == "G2":
                for x in out["r3_v2_assessments"]["scope_decline_assessments"]:
                    if x["item_id"] != f"scope_decline:{first[0]}":
                        x.update(verdict="decline_acceptable", reason="ok")
                        x["conditions"] = {k: True for k in x["conditions"]}
        exp2 = [i for i in run.requests()[0]["issues"] if i["code"] == "R3_SCOPE_EXPANSION_REQUEST"][0]
        self.decide(run, "accept", issue_ids=[exp2["issue_id"]], role="researcher",
                    payload=self.decline(exp2, rationale="更正版：DR02 的提示文字調整不是必要的",
                                         coverage_gap={"need_ids": [], "gap": "更正後如實記錄的缺口",
                                                       "improvement": "下一版再評估"}))
        self.pump_b1(run, folder, edit=edit2)
        self.assertNotIn("R3_SCOPE_EXPANSION_REQUEST", self.open_codes(run, "G2"))
        # rewrite the latest QC record into the pre-0.45.1 shape: item-keyed ids, the first answer twice
        n = v.latest_version("gate/G2/semantic_qc")
        legacy = copy.deepcopy(v.get("gate/G2/semantic_qc", n))
        stored = v.get(r3_v2.DECLINE_KEY)
        for i in legacy["r3_v2"]["items"]:
            if i["type"] == "scope_decline":
                i["item_id"] = f"scope_decline:{stored[i['item_id'].split(':', 1)[1]]['item_id']}"
        sda = legacy["r3_v2"]["assessments"]["scope_decline_assessments"]
        sda[:] = [dict(sda[0], item_id="scope_decline:DR02", verdict="decline_not_acceptable") for _ in sda]
        from smpf_mas.agents.quality import QualityChecker
        qc = QualityChecker(run.ctx)
        qc.mem.put("gate/G2/semantic_qc", legacy)
        self.assertTrue(qc.v2_declines_pending("G2"))  # both declines lack their own answer: no guess from the old record
        _, extra = r3_v2.decline_effects(stored, "G2", [{"issue_id": exp2["issue_id"],
                                                         "code": "R3_SCOPE_EXPANSION_REQUEST"}],
                                         legacy["r3_v2"]["assessments"], True)
        self.assertEqual([f[0] for f in extra], [r3_v2.SCOPE_DECLINE_PENDING] * 2)
        before = v.latest_version("gate/G2/semantic_qc")
        st = run.coord.load()  # the gate is checked again (what the next decision does)
        st["status"], st["phase"] = "running", "G2"
        st["open_requests"] = []
        run.coord.save(st)
        self.pump_b1(run, folder, edit=edit2)
        self.assertGreater(v.latest_version("gate/G2/semantic_qc"), before)  # a new independent QC was asked and stored
        new = v.get("gate/G2/semantic_qc", v.latest_version("gate/G2/semantic_qc"))
        self.assertEqual({i["item_id"] for i in new["r3_v2"]["items"] if i["type"] == "scope_decline"},
                         {f"scope_decline:{d}" for d in v.get(r3_v2.DECLINE_KEY)})
        self.assertFalse(qc.v2_declines_pending("G2"))
        codes_ = self.open_codes(run, "G2")
        self.assertNotIn("R3_SCOPE_EXPANSION_REQUEST", codes_)
        self.assertNotIn(r3_v2.SCOPE_DECLINE_PENDING, codes_)
        self.assertNotIn(r3_v2.SCOPE_DECLINE_CONTESTED, codes_)

    def test_refusals_under_the_exhausted_budget(self):  # negative: role, missing gap, request_revision
        folder, run, edit, req, exp = self.setup_exhausted()
        with self.assertRaises(DecisionError):
            self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="simulated_researcher",
                        payload=self.decline(exp))
        with self.assertRaises(DecisionError):
            self.decide(run, "accept", issue_ids=[exp["issue_id"]], role="researcher",
                        payload=self.decline(exp, coverage_gap={"need_ids": [], "gap": ""}))
        with self.assertRaises(DecisionError):
            self.decide(run, "accept", issue_ids=[], role="researcher", payload=self.decline(exp))
        with self.assertRaises(DecisionError):
            self.decide(run, "request_revision", issue_ids=[exp["issue_id"]], role="researcher",
                        target_stage="stage2", payload=self.decline(exp))
        self.assertEqual(run.requests()[0]["request_id"], req["request_id"])  # nothing was decided


def with_sub_aspects(task, out):
    """UR01 kept as one UR with two directly evidenced sub-aspects, each carrying its own v2 text map as the v2
    output schema requires (ENG-B13-01)."""
    if task != "structure_needs":
        return
    n = next(x for x in out["needs"] if x["need_id"] == "UR01")
    d = next(x for x in out["ur_details"] if x["need_id"] == "UR01")
    seg = d["r3_text_map"][0]
    d["sub_aspects"] = []
    for k in ("A", "B"):
        text = f"{n['text']}（{k}）"
        d["sub_aspects"].append({
            "aspect_id": f"UR01-{k}", "text": text, "support_type": d["support_type"],
            "evidence_ids": [seg["evidence_id"]],
            "r3_text_map": [dict(seg, segment=text)]})


class SubAspectTextMapENGB1301(V2Flows):
    """Engine 0.27.1 (ENG-B13-01, found live in build13 B1 on 0.27.0): the v2 schema requires r3_text_map on every
    sub-aspect while the v0.10.7 G1-01 check allowed only four fields, so every B1 output with sub-aspects was
    returned (UR_SUBASPECT_INVALID) and semantic QC never ran (SEMANTIC_QC_NOT_PERFORMED)."""

    def test_unit_extra_field_only_where_given(self):
        from smpf_mas import rules_v0107
        part = {"aspect_id": "UR01-A", "text": "x", "support_type": "direct", "evidence_ids": ["E01"],
                "r3_text_map": []}
        parts = [part, dict(part, aspect_id="UR01-B")]
        v1 = rules_v0107.subaspect_problems("UR01", parts, ["E01"], "direct")
        self.assertTrue(v1 and all("unknown ['r3_text_map']" in p for p in v1), v1)  # v0 / v1 unchanged
        self.assertEqual(rules_v0107.subaspect_problems("UR01", parts, ["E01"], "direct",
                                                        extra_fields=r3_v2.subaspect_extra(V2())), [])
        other = [dict(p, foo=1) for p in parts]  # v2 accepts only r3_text_map, not any field
        self.assertTrue(rules_v0107.subaspect_problems("UR01", other, ["E01"], "direct",
                                                       extra_fields=r3_v2.subaspect_extra(V2())))
        self.assertEqual(r3_v2.subaspect_extra(r3cfg(r3_ruleset="v1")), ())
        self.assertEqual(r3_v2.subaspect_extra({}), ())

    def test_b1_sub_aspects_with_text_maps_reach_semantic_qc(self):
        folder = self.folder()
        run = self.new_b1(folder, V2())
        self.pump_b1(run, folder, edit=v2edit(with_sub_aspects))
        rep = self.last_report(run, "G1")
        codes = {i["code"] for i in rep["issues"]}
        self.assertNotIn("UR_SUBASPECT_INVALID", codes, rep["issues"])
        self.assertNotIn("SEMANTIC_QC_NOT_PERFORMED", codes)
        qc = [pk for pk in self.packets(run, "semantic_qc") if pk["inputs"]["gate_id"] == "G1"]
        self.assertTrue(qc, "semantic QC must run on a B1 output with sub-aspects")
        items = {i["item_id"] for i in qc[0]["inputs"]["r3_v2"]["assessment_items"]}
        self.assertTrue({"ur_segment:UR01-A#1", "ur_segment:UR01-B#1"} <= items
                        or any(i.startswith("ur_segment:UR01-A#") for i in items), sorted(items))
        rec = run.ctx.memory.view("human").get("gate/G1/semantic_qc")
        self.assertTrue(rec["r3_v2"]["validation"]["complete"])
