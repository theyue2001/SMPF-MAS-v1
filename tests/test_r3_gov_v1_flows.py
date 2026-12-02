"""Engine 0.26.0: R3-CANDIDATE-RULES-v1 flows on the synthetic case (spec section 11: T9-02 / T9-04 / T9-05 / T9-11,
T10-07 / T10-08, T11-01 / T11-04, T8-04 shape, TX-05). DEVELOPMENT, synthetic case, test channel; nothing here is a
person's decision."""
import json

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json

from tests.r3_helpers import fill_consensus
from tests.test_r3_b3 import r3cfg
from tests.test_r3_b6 import Flows


def V1():
    return r3cfg(r3_ruleset="v1")


PLAN = {"direction": "原型測試", "responsible_role": "設計團隊", "timing": "原型前"}
HARM = {"categories": ["privacy"], "description": "他人得知紀錄", "affected_parties": "住戶"}
SG = {"mechanism": "不顯示身分", "fail_state": "data_not_disclosed", "activation": "預設生效", "depends_on": [],
      "undecided_parameters": []}


def assumption(kind):
    base = {"assumption_id": "A1", "statement": "偵測可行且通知只給本人", "validation_status": "unverified",
            "evidence": {"supporting_evidence_ids": [], "counterevidence_ids": []}, "validation_plan": PLAN}
    if kind == "need_response":
        return dict(base, validation_type="need_response", harm_if_wrong=None, safeguard=None, residual_risk=None,
                    requirement_effect={"evaluable_as_stated": True})
    return dict(base, validation_type="product_effect", harm_if_wrong=HARM, safeguard=dict(SG),
                residual_risk={"description": "旁人看見畫面", "severity": "low"},
                requirement_effect={"evaluable_as_stated": True, "meaningful_if_fails": True,
                                    "need_fulfillment_with_safeguard": "partial"})


def to_v1(out):
    for d in out.get("dr_details") or []:
        old = d.pop("r3_assumption", None) or {}
        d.setdefault("r3_justification", {"basis": "reasonable_design_derivation",
                                          "rationale": old.get("rationale") or "回應有證據的需求",
                                          "supporting_evidence_ids": list(old.get("supporting_evidence_ids") or []),
                                          "counterevidence_ids": []})
        d.setdefault("r3_assumptions", [])


def v1edit(inner=None, packets=None):
    def edit(task, out):
        if task in ("translate_qfd", "revise_requirements", "self_revise_requirements"):
            to_v1(out)
        if inner:
            inner(task, out)
    return edit


class V1Flows(Flows):
    def decide(self, run, decision, issue_ids=None, role="synthetic_test_reviewer", payload=None, **kw):
        req = run.requests()[0]
        dec = {"request_id": req["request_id"], "decision": decision, "reviewer_id": "t", "reviewer_role": role,
               "rationale": "test", "channel": "test", **kw}
        if issue_ids is not None:
            dec["issue_ids"] = issue_ids
        if payload is not None:
            dec["payload"] = payload
        return run.submit_decision(dec)

    def to_g2(self, run, folder, edit, seed=970):
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.decide(run, "accept")
            st = self.pump_b1(run, folder, edit=edit)
        if st["status"] == "waiting_user_rating":
            fill_consensus(run, seed=seed)
            st = self.pump_b1(run, folder, edit=edit)
        return st

    def packets(self, run, task):
        out = []
        for p in sorted((run.run_dir / "agent_tasks").glob("*/task.json"), key=lambda x: x.stat().st_mtime_ns):
            pk = read_json(p)
            if pk.get("task") == task:
                out.append(pk)
        return out


class AV1(V1Flows):
    def test_a_packets_carry_v1_and_never_researcher_constraints(self):  # T9-11, TX-05 (A)
        folder = self.folder()
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V1(), self.runs)
        res = self.drive_a(run, folder, edit=v1edit())
        self.assertEqual(res["status"], "completed", res)
        pks = self.packets(run, "translate_qfd")
        self.assertTrue(pks and all("+GOV1" in pk["handbook_rules"] for pk in pks))
        inp = pks[0]["inputs"]
        self.assertIn("v1_assumptions", inp["r3"])
        self.assertEqual(inp["r3"]["candidate_ruleset"], "R3-CANDIDATE-RULES-v1")
        self.assertNotIn("researcher_constraints", inp)
        self.assertNotIn("adjudications", inp)
        self.assertIn("R3 candidate rules v1", pks[0]["instructions"] if "instructions" in pks[0] else
                      json.dumps(pks[0], ensure_ascii=False))
        ev = [e for e in self.events(run, "r3_shared_check") if e["stage"] == "stage2"]
        self.assertEqual(ev[-1]["details"]["ruleset_id"], "R3-CANDIDATE-RULES-v1")

    def test_a_stops_on_the_budget_when_category_4_stays(self):  # T8-04 (budget), T10-13 shape
        folder = self.folder()
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V1(), self.runs)

        def inner(task, out):
            if task == "translate_qfd":
                out["dr_details"][0]["r3_assumptions"] = [assumption("need_response")]
        res = self.drive_a(run, folder, edit=v1edit(inner))
        self.assertEqual(res["status"], "stopped", res)
        st = run.state()
        self.assertEqual((st["stop"]["reason"], st["stop"]["stage"]), ("d04_budget", "stage2"), st["stop"])
        rounds = [e["status"] for e in self.events(run, "d04_round") if e["stage"] == "stage2"]
        self.assertEqual(rounds, ["continue", "continue", "BUDGET"])


class B1V1(V1Flows):
    def mas_v1(self):
        folder = self.folder()
        case, run = self.mas(folder, config=V1(), backend=ClaudeCodeTaskBackend())
        return folder, case, run

    def test_c10c_named_confirmation(self):  # T10-07, T10-08
        folder, case, run = self.mas_v1()

        def inner(task, out):
            if task == "translate_qfd":
                rid = out["requirements"][0]["requirement_id"]
                out["mandatory_review_tags"] = [{"requirement_id": rid, "category": "privacy", "note": "t"}]
                out["dr_details"][0]["r3_assumptions"] = [assumption("harm")]
        edit = v1edit(inner)
        st = self.to_g2(run, folder, edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        conf = [i for i in req["issues"] if i["code"] == "R3_TAGGED_ASSUMPTION_CONFIRM"]
        self.assertEqual(len(conf), 1, [i["code"] for i in req["issues"]])
        self.assertEqual([x["assumption_id"] for x in conf[0]["detail"]["assumptions"]], ["A1"])
        self.assertIn("governance", req)
        ids = [i["issue_id"] for i in req["issues"]]
        with self.assertRaisesRegex(Exception, "simulated"):
            self.decide(run, "accept", issue_ids=ids, role="simulated_researcher")
        with self.assertRaisesRegex(Exception, "assumption_confirmations"):
            self.decide(run, "accept", issue_ids=ids)
        rid = conf[0]["detail"]["requirement_id"]
        self.decide(run, "accept", issue_ids=ids, payload={"assumption_confirmations": [
            {"requirement_id": rid, "assumption_id": "A1", "safeguard_adequate": True, "residual_acceptable": True,
             "meaningful_evaluable": True}]})
        st = self.pump_b1(run, folder, edit=edit)
        g2 = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        self.assertEqual([i["resolution"] for i in g2["issues"] if i["code"] == "R3_TAGGED_ASSUMPTION_CONFIRM"],
                         ["waived_by_human"])
        self.assertNotEqual(st["phase"], "G2", st)
        run.close()

    def test_c10c_no_makes_category_4(self):  # T10-08
        folder, case, run = self.mas_v1()

        def inner(task, out):
            if task == "translate_qfd":
                rid = out["requirements"][0]["requirement_id"]
                out["mandatory_review_tags"] = [{"requirement_id": rid, "category": "privacy", "note": "t"}]
                out["dr_details"][0]["r3_assumptions"] = [assumption("harm")]
        edit = v1edit(inner)
        st = self.to_g2(run, folder, edit, seed=971)
        req = run.requests()[0]
        conf = [i for i in req["issues"] if i["code"] == "R3_TAGGED_ASSUMPTION_CONFIRM"][0]
        rid = conf["detail"]["requirement_id"]
        self.decide(run, "accept", issue_ids=[conf["issue_id"]], payload={"assumption_confirmations": [
            {"requirement_id": rid, "assumption_id": "A1", "safeguard_adequate": False, "residual_acceptable": True,
             "meaningful_evaluable": True, "note": "保存期限未定，safeguard 不足"}]})
        cons = run.ctx.memory.get("human", case.case_id, "human/constraints")
        self.assertEqual([(c["kind"], c["selector"]) for c in cons.values()],
                         [("treat_as_material_block", {"dr": rid, "assumptions": ["A1"]})])
        st = self.pump_b1(run, folder, edit=edit)
        g2 = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        mat = [i for i in g2["issues"] if i["code"] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED" and i["subject"] == rid]
        self.assertEqual(len(mat), 1, [i["code"] for i in g2["issues"]])
        self.assertIn("treat_as_material_block", mat[0]["message"])
        run.close()

    def test_constraints_persist_lock_and_budget(self):  # T9-02, T9-04, T9-05, C-9 lock, C-8 person budget
        folder, case, run = self.mas_v1()
        state = {"n": 0}

        def inner(task, out):
            if task != "translate_qfd":
                return
            state["n"] += 1
            rid = out["requirements"][0]["requirement_id"]
            out["mandatory_review_tags"] = [{"requirement_id": rid, "category": "privacy", "note": "t"}]
            # 1: category 4; 2 (automatic return): relabelled to category 3; 3+: back to category 4
            out["dr_details"][0]["r3_assumptions"] = [assumption("harm" if state["n"] == 2 else "need_response")]
        edit = v1edit(inner)
        st = self.to_g2(run, folder, edit, seed=972)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        recl = [i for i in req["issues"] if i["code"] == "R3_SELF_RECLASSIFY"]
        self.assertEqual(len(recl), 1, [i["code"] for i in req["issues"]])
        rid = recl[0]["subject"]
        with self.assertRaisesRegex(Exception, "not one of"):
            self.decide(run, "request_revision", issue_ids=[recl[0]["issue_id"]], target_stage="stage2",
                        payload={"constraints": [{"selector": {"dr": rid}, "kind": "waive", "text": "豁免"}]})
        self.decide(run, "request_revision", issue_ids=[recl[0]["issue_id"]], target_stage="stage2",
                    payload={"constraints": [{"selector": {"dr": rid}, "kind": "no_auto_downgrade",
                                              "text": "Do not automatically downgrade materiality"}]})
        st = self.pump_b1(run, folder, edit=edit)
        last = self.packets(run, "translate_qfd")[-1]
        self.assertEqual([c["kind"] for c in last["inputs"]["researcher_constraints"]["constraints"]],
                         ["no_auto_downgrade"])
        self.assertIn("not evidence", last["inputs"]["researcher_constraints"]["note"])
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        codes = {i["code"]: i for i in req["issues"]}
        self.assertIn("R3_CONSTRAINT_RULE_CONFLICT", codes)
        self.assertEqual(codes["R3_ASSUMPTION_MATERIAL_UNRESOLVED"]["severity"], "escalate")  # locked: no return
        self.assertIn("locked", codes["R3_ASSUMPTION_MATERIAL_UNRESOLVED"]["message"])
        mat = codes["R3_ASSUMPTION_MATERIAL_UNRESOLVED"]["issue_id"]
        self.decide(run, "request_revision", issue_ids=[mat], target_stage="stage2")  # second person return
        st = self.pump_b1(run, folder, edit=edit)
        req = run.requests()[0]
        mat = [i["issue_id"] for i in req["issues"] if i["code"] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED"]
        with self.assertRaisesRegex(Exception, "C-8 budget"):  # the third person return on the same concern
            self.decide(run, "request_revision", issue_ids=mat, target_stage="stage2")
        with self.assertRaisesRegex(Exception, "only the researcher extends"):
            self.decide(run, "request_revision", issue_ids=mat, target_stage="stage2", role="simulated_researcher",
                        payload={"budget_extension": {"new_information": "explicit_tradeoff", "note": "x"}})
        self.decide(run, "request_revision", issue_ids=mat, target_stage="stage2",
                    payload={"budget_extension": {"new_information": "explicit_tradeoff", "note": "接受縮小"}})
        self.assertEqual(len(self.events(run, "r3_budget_extended")), 1)
        self.assertTrue(self.events(run, "r3_gov_round"))
        run.close()

    def test_c11_adjudication_keeps_the_conflict(self):  # T11-01, T11-04
        folder, case, run = self.mas_v1()

        def inner(task, out):
            if task != "translate_qfd":
                return
            a_, b_ = [r["requirement_id"] for r in out["requirements"]][:2]
            out["dr_conflicts"] = [{"requirement_a": a_, "requirement_b": b_, "context": "夜間使用與安靜需求",
                                    "relation_type": "conflict", "severity": "high", "severity_rationale": "r",
                                    "evidence_ids": [], "counterevidence_ids": [], "mitigation": "分時段",
                                    "alternatives": "一、分時段；二、只在白天", "residual_risk": "夜間需求只部分回應"}]
        edit = v1edit(inner)
        st = self.to_g2(run, folder, edit, seed=973)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G2"), st)
        req = run.requests()[0]
        self.assertIn("adjudicate_conflict", req["allowed_decisions"])
        high = [i for i in req["issues"] if i["code"] == "R3_CONFLICT_HIGH"][0]
        pair = high["subject"][5:]
        env = run.ctx.memory.get("human", case.case_id, "stage2/requirements")
        reqs = {r["requirement_id"]: r for r in env["requirements"]}
        needs = sorted({u for d in pair.split("~") for u in reqs[d]["linked_need_ids"]})
        adj = {"pair": pair, "selected_alternative": "一、分時段", "rationale": "兩方都部分滿足",
               "need_fulfillment": [{"need_id": u, "status": "partial", "unmet": "夜間"} for u in needs],
               "residual_risks": [{"description": "夜間需求部分未滿足", "severity": "low", "categories": []}],
               "mandatory_reviews": [], "revalidation_conditions": [], "constraints_ack": [],
               "implementation": "current"}
        bad = dict(adj, need_fulfillment=adj["need_fulfillment"][:1])
        with self.assertRaisesRegex(Exception, "misses"):
            self.decide(run, "adjudicate_conflict", payload={"adjudication": bad})
        self.decide(run, "adjudicate_conflict", payload={"adjudication": adj})
        st = self.pump_b1(run, folder, edit=edit)
        g2 = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        got = [i for i in g2["issues"] if i["code"] in ("R3_CONFLICT_HIGH", "R3_CONFLICT_ADJUDICATED")]
        self.assertEqual([(i["code"], i["severity"]) for i in got], [("R3_CONFLICT_ADJUDICATED", "info")], got)
        env2 = run.ctx.memory.get("human", case.case_id, "stage2/requirements")
        self.assertEqual([c["severity"] for c in env2["dr_conflicts"]], ["high"])  # the conflict stays, high
        gov = g2["summary"]["r3_governance_v1"]
        self.assertEqual([a["state"] for a in gov["adjudications"]], ["adjudicated"])
        adjs = run.ctx.memory.get("human", case.case_id, "human/adjudications")
        self.assertEqual(len(adjs), 1)
        self.assertEqual(sorted({c["kind"] for c in run.ctx.memory.get("human", case.case_id,
                                                                       "human/constraints").values()}),
                         ["design_direction", "keep_trace", "no_auto_downgrade"])
        self.assertTrue(self.events(run, "r3_adjudication_effective"))
        self.assertFalse([r for r in run.requests() if r["gate_id"] == "G2"])  # the adjudication alone let G2 pass
        from openpyxl import Workbook
        from smpf_mas import r3_export
        from smpf_mas.exports import xlsx_r3
        run.close()
        data = r3_export.gather(run.run_dir)  # D-12 display: decisions apart from evidence, conflict kept
        self.assertEqual([a["state"] for a in data["governance_v1"]["adjudications"]], ["adjudicated"])
        wb = Workbook()
        xlsx_r3.r3_sheets(wb, data)
        self.assertIn("R3研究者決定（非實證）", wb.sheetnames)
        sev = [c.value for r in wb["R3衝突與負向影響"].iter_rows() for c in r if isinstance(c.value, str)
               and "已裁決" in c.value]
        self.assertTrue(sev and sev[0].startswith("high（已裁決 ADJ-"), sev)
        from smpf_mas.runs import open_run
        run = open_run(run.run_dir)
        self.assertNotEqual(st["phase"], "G2", st)
        self.assertFalse([e for e in self.events(run, "gate_check") if e.get("gate_id") == "G2"
                          and "R3_CONSTRAINT_RULE_CONFLICT" in (e["details"].get("open_issue_codes") or [])])
        run.close()

    def test_v0_run_has_no_v1_paths(self):  # TX-02 shape: a v0 R3 run refuses adjudicate_conflict
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())

        def inner(task, out):
            if task != "translate_qfd":
                return
            a_, b_ = [r["requirement_id"] for r in out["requirements"]][:2]
            out["dr_conflicts"] = [{"requirement_a": a_, "requirement_b": b_, "context": "c", "relation_type": "conflict",
                                    "severity": "high", "severity_rationale": "r", "evidence_ids": [],
                                    "counterevidence_ids": [], "mitigation": "m", "alternatives": "a",
                                    "residual_risk": "r"}]
        st = self.to_g2(run, folder, inner, seed=974)
        req = run.requests()[0]
        self.assertNotIn("adjudicate_conflict", req["allowed_decisions"])
        self.assertNotIn("governance", req)
        self.assertTrue(all("+GOV1" not in pk["handbook_rules"] for pk in self.packets(run, "translate_qfd")))
        run.close()
