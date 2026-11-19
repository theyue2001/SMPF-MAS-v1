"""Engine 0.8.0 CSI-0.1 P0 (RD-CSI-20261118): input fidelity and system integrity. No model is called; the
Claude Code subagents are replaced by the v0.10.7 test doubles (tests/test_rules_v0107.answer) plus CSI fields."""
import copy
import dataclasses
import json
import unittest
from pathlib import Path

from smpf_mas import ENGINE_VERSION, csi, decision_package
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt, llm_output_schema
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError, MASRun

from tests.helpers import SYN, SYN_CONFIG, TmpCase
from tests.test_rules_v0107 import answer

V = "v0.10.7"
CSI_V = csi.CSI_VERSION
EV = {"E1": {"evidence_id": "E1", "evidence_type": "quote", "text": "我晚上不想被一直提醒打斷，次數可以自己調就好。"},
      "E2": {"evidence_id": "E2", "evidence_type": "quote", "text": "想知道它為什麼這樣建議我。"},
      "E-FORM-CL01": {"evidence_id": "E-FORM-CL01", "evidence_type": "researcher_inference", "source_id": "FORM",
                      "text": "研究團隊綜整：使用者需要可控制的提醒"}}


def csi_answer(folder: Path, pk: dict, mutate=None, **kw) -> dict:
    """The v0.10.7 test double plus the CSI-0.1 records; `mutate(task, payload, pk)` injects a fault."""
    out = answer(folder, pk, **kw)
    task = pk["task"]
    if task == "translate_qfd":
        for d in out["dr_details"]:
            d.update(dr_type="design_solution", depends_on=[], design_assumptions=[])
    if task == "evaluate_soc":
        out["dimension_rationales"] = [
            {"requirement_id": a["requirement_id"], "dimension": d, "mechanism": "test mechanism",
             "basis": "design_mechanism", "evidence_ids": a.get("evidence_ids") or [], "rationale": "test rationale"}
            for a in out["assessments"] for d in ("comprehensibility", "manageability", "meaningfulness")
            if (a.get("ratings") or {}).get(d) is not None]
        out["abstain_diagnoses"] = []
    if mutate:
        mutate(task, out, pk)
    return out


class CSIFlow(TmpCase):
    mutate = None

    def _case(self, name="syn_csi"):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], name, unrated)

    def _config(self, **over):
        cfg = read_json(SYN_CONFIG)
        cfg.update(handbook_rules=V, config_id="TEST-CSI", csi_rules=CSI_V, **over)
        return cfg

    def _drain(self, run, folder, limit=30):
        st = run.state()
        for _ in range(limit):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                Path(pk["output_path"]).write_text(json.dumps(csi_answer(folder, pk, self.mutate), ensure_ascii=False),
                                                   encoding="utf-8")
        return st

    def start(self, **over):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(**over), backend=ClaudeCodeTaskBackend())
        return case, run, folder

    def report(self, run, case, gate, version=None):
        return run.ctx.memory.get("human", case.case_id, f"gate/{gate}/report", version)

    def decide(self, run, decision, **kw):
        req = run.requests()[0]
        d = {"request_id": req["request_id"], "decision": decision, "reviewer_id": "t1",
             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test"}
        d.update(kw)
        return run.submit_decision(d)

    def to_g2(self, **over):
        """Run to the first G2 request after the importance review (the synthetic G1 issues are accepted)."""
        case, run, folder = self.start(**over)
        for _ in range(8):
            st = self._drain(run, folder)
            req = run.requests()[0] if st["status"] == "awaiting_human" else None
            if req is None:
                break
            if req["gate_id"] == "G1":
                self.decide(run, "accept")
                continue
            if req["gate_id"] == "G2" and "importance_review" in req["required_inputs"]:
                self.decide(run, "provide_input", payload={"importance_review": [
                    {"need_id": u, "action": "accept"} for u in ("UR01", "UR02", "UR03")]})
                continue
            break
        return case, run, folder


# ----------------------------------------------------------------- unit: P0-2 provenance / P0-1 form clues
class TestProvenance(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(csi.provenance_class({"evidence_type": "quote"}), "participant_primary")
        self.assertEqual(csi.provenance_class({"evidence_type": "observation"}), "participant_primary")
        self.assertEqual(csi.provenance_class({"evidence_type": "survey_response"}), "participant_primary")
        self.assertEqual(csi.provenance_class({"evidence_type": "researcher_inference"}), "research_team_synthesis")
        self.assertEqual(csi.provenance_class({"evidence_type": "quote", "source_id": "FORM"}), "research_team_synthesis")
        self.assertEqual(csi.provenance_class({"evidence_type": "unspecified"}), "unspecified")
        self.assertNotIn("ai_derived", {csi.provenance_class(e) for e in EV.values()})  # AI text never enters evidence

    def test_need_clues_become_labelled_synthesis_items_verbatim(self):
        clues = [{"clue_id": "CL01", "text": " 需要可控制的提醒 ", "evidence_ids": ["E1"]}, {"clue_id": "CL02", "text": ""}]
        out = csi.need_clue_evidence("C", clues, set())
        self.assertEqual(len(out), 1)                                           # empty clue: nothing invented
        e = out[0]
        self.assertEqual((e["evidence_id"], e["text"], e["evidence_type"], e["source_id"]),
                         ("E-FORM-CL01", "需要可控制的提醒", "researcher_inference", "FORM"))
        self.assertTrue(e["source_locator"].startswith("FORM:preliminary_findings.need_clues[0]"))
        self.assertIn("E1", e["source_locator"])                                 # the participant evidence it cites
        self.assertEqual(csi.provenance_class(e), "research_team_synthesis")
        self.assertEqual(csi.need_clue_evidence("C", clues, {"E-FORM-CL01"}), [])  # never overwrites an item


# ----------------------------------------------------------------- unit: P0-3 quotations
class TestQuotes(unittest.TestCase):
    def q(self, text, ids=("E1",)):
        return [x[0] for x in csi.quote_findings({"ur_details": [{"need_id": "UR01", "support_note": text,
                                                                    "evidence_ids": list(ids)}]}, EV)]

    def test_verbatim_and_cut_quotes_pass(self):
        self.assertEqual(self.q("E1「我晚上不想被一直提醒打斷」"), [])
        self.assertEqual(self.q("「次數可以自己調」（E1）"), [])
        self.assertEqual(self.q("E1「我晚上不想…自己調就好」"), [])               # cut with an ellipsis
        self.assertEqual(self.q("E1「我晚上，不想被一直提醒打斷！」"), [])          # punctuation is not wording

    def test_paraphrase_inside_quote_marks_is_not_evidence(self):
        self.assertEqual(self.q("E1「晚上不要一直提醒我」"), ["QUOTE_NOT_IN_EVIDENCE"])

    def test_quote_cited_to_the_wrong_item(self):
        self.assertEqual(self.q("E1「它為什麼這樣建議我」"), ["QUOTE_SOURCE_MISATTRIBUTED"])

    def test_short_ids_resolve(self):
        ev = {"E-SRC-INT-S10-0024": {"text": "至少別讓我越看越慌。"}, "E-SRC-INT-S11-0024": {"text": "x"}}
        f = csi.quote_findings({"r": "S10-0024「別讓我越看越慌」"}, ev)
        self.assertEqual(f, [])
        f = csi.quote_findings({"r": "S10-0024「別讓我很慌」"}, ev)
        self.assertEqual([x[0] for x in f], ["QUOTE_NOT_IN_EVIDENCE"])

    def test_repeating_the_systems_own_ur_wording_is_a_reference_not_a_quotation(self):
        env = {"needs": [{"need_id": "UR01", "text": "睡前提醒次數可自行調整", "evidence_ids": ["E1"]}],
               "ur_details": [{"need_id": "UR01", "support_note": "E1 支持「提醒次數可自行調整」", "evidence_ids": ["E1"]}]}
        self.assertEqual(csi.quote_findings(env, EV), [])
        other = {"ur_details": [{"need_id": "UR01", "support_note": "E1 支持「提醒次數可自行調整」"}]}
        self.assertEqual([x[0] for x in csi.quote_findings(other, EV)], ["QUOTE_NOT_IN_EVIDENCE"])
        self.assertEqual(csi.quote_findings(other, EV, internal=csi.internal_texts(env)), [])

    def test_unattributed_label_is_only_recorded_and_design_copy_is_skipped(self):
        self.assertEqual(self.q("顯示「有幫助／沒幫助」按鈕", ids=()), ["QUOTE_UNATTRIBUTED_NOT_FOUND"])
        f = csi.quote_findings({"requirements": [{"requirement_id": "DR01", "requirement_text": "E1「自訂文案」"}]}, EV)
        self.assertEqual(f, [])                                                   # DR wording is design copy


# ----------------------------------------------------------------- unit: P0-6 references, P0-5 impact
def reqs3():
    def r(rid, rels, text=None):
        return {"requirement_id": rid, "requirement_text": text or f"text {rid}",
                "relations": [{"need_id": n, "strength": s} for n, s in rels.items()]}
    return [r("DR01", {"UR01": 9, "UR02": 0}, "主功能；呈現依賴 DR03 的規範，見 UR09"), r("DR02", {"UR01": 0, "UR02": 3}),
            r("DR03", {"UR01": 3, "UR02": 7})]


class TestReferencesAndImpact(unittest.TestCase):
    def test_reference_to_excluded_and_unknown_items(self):
        dets = [{"requirement_id": "DR02", "open_points": "依賴 DR03", "depends_on": ["DR03", "DR02"]}]
        f = csi.reference_findings(reqs3(), dets, {"DR01", "DR02"}, {"UR01", "UR02"}, {"DR03"}, set())
        by = {(x[0], x[1]): x for x in f}
        self.assertIn(("DR_REFERENCE_INVALID", "DR01"), by)
        self.assertEqual(sorted(by[("DR_REFERENCE_INVALID", "DR01")][3]["invalid_refs"]), ["DR03", "UR09"])
        self.assertIn("DR03 (excluded)", by[("DR_REFERENCE_INVALID", "DR01")][2])
        self.assertIn(("DR_REFERENCE_INVALID", "DR02"), by)                        # found in dr_details.open_points
        self.assertEqual(by[("DR_DEPENDS_ON_INVALID", "DR02")][3]["invalid"], ["DR03", "DR02"])
        self.assertIn("DR_REFERENCE_INVALID", csi.NON_WAIVABLE_CODES)
        self.assertEqual(csi.reference_findings(reqs3(), [], {"DR01", "DR02", "DR03"}, {"UR01", "UR02", "UR09"},
                                                set(), set()), [])

    def test_coverage_impact_after_exclusion(self):
        env = {"requirements": reqs3(), "coverage": [
            {"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01", "DR03"]},
            {"need_id": "UR02", "status": "full", "supporting_requirement_ids": ["DR03"]}]}
        got = {x[1]: x for x in csi.coverage_impact(env, {"UR01", "UR02"}, {"DR01", "DR02"}, {"DR03"})}
        self.assertEqual(got["UR01"][0], "COVERAGE_RECHECK_REQUIRED")
        self.assertEqual(got["UR01"][3]["remaining_drs"], ["DR01"])
        self.assertEqual(got["UR02"][0], "COVERAGE_RECHECK_REQUIRED")                # DR02 (r=3) remains
        got = {x[1]: x for x in csi.coverage_impact(env, {"UR01", "UR02"}, {"DR01"}, {"DR02", "DR03"})}
        self.assertEqual(got["UR02"][0], "UR_UNADDRESSED_AFTER_DR_CHANGE")
        eff = csi.effective_coverage(env, {"UR01", "UR02"}, {"DR01"})
        self.assertEqual((eff["UR01"]["recomputed"], eff["UR02"]["recomputed"]), ("needs_recheck", "unaddressed"))

    def test_partial_coverage_is_never_upgraded(self):
        env = {"requirements": reqs3(), "coverage": [
            {"need_id": "UR01", "status": "partial", "supporting_requirement_ids": ["DR01"], "gap": "pain not addressed"}]}
        eff = csi.effective_coverage(env, {"UR01"}, {"DR01", "DR02", "DR03"})
        self.assertEqual((eff["UR01"]["recomputed"], eff["UR01"]["gap"]), ("partial", "pain not addressed"))


# ----------------------------------------------------------------- packets: legacy invariance
class TestPackets(unittest.TestCase):
    def test_contracts(self):
        plain = llm_output_schema("translate_qfd", V)
        item = plain["properties"]["dr_details"]["items"]
        self.assertNotIn("dr_type", item["properties"])                            # v0.10.7 contract unchanged
        self.assertNotIn("basis", item["properties"]["specification_items"]["items"]["properties"])
        c = llm_output_schema("translate_qfd", f"{V}+{CSI_V}")["properties"]["dr_details"]["items"]
        self.assertTrue({"dr_type", "depends_on", "design_assumptions"} <= set(c["required"]))
        soc = llm_output_schema("evaluate_soc", f"{V}+{CSI_V}")
        self.assertTrue({"dimension_rationales", "abstain_diagnoses"} <= set(soc["required"]))
        self.assertNotIn("dimension_rationales", llm_output_schema("evaluate_soc", V)["properties"])

    def test_prompts(self):
        t0, v0 = compose_prompt("qfd_translator", "translate_qfd", V)
        t1, v1 = compose_prompt("qfd_translator", "translate_qfd", f"{V}+{CSI_V}")
        self.assertNotIn("CSI-0.1", t0)
        self.assertIn("+csi01", v1)
        self.assertTrue(t1.startswith(t0))                                         # CSI only appends its rules
        ts, vs = compose_prompt("soc_evaluator", "evaluate_soc", f"{V}+{CSI_V}")
        self.assertIn("never need to say", ts)
        self.assertIn("Do not raise a rating because a DR looks emotionally", ts)


# ----------------------------------------------------------------- runs
class TestCSIRun(CSIFlow):
    def test_config_needs_v0107_and_is_written_into_run_json(self):
        with self.assertRaises(ValueError):
            from smpf_mas.workflow import validate_config
            validate_config({"csi_rules": CSI_V})
        case, run, folder = self.start()
        info = read_json(run.run_dir / "run.json")
        self.assertEqual((info["config"]["csi_rules"], info["engine_version"]), (CSI_V, ENGINE_VERSION))
        self.assertEqual(info["config"]["ur_limit_policy"], "strict_20")
        run.close()

    def test_form_need_clues_are_citable_synthesis_and_cannot_make_a_direct_need(self):
        folder = self._case()
        case = dataclasses.replace(load_case(folder), need_clues=[{"clue_id": "CL01", "text": "研究團隊：需要可調提醒",
                                                                    "evidence_ids": ["E001"]}])
        run = MASRun.create(case, "B1", ClaudeCodeTaskBackend(), self._config(), self.runs)
        evidence = run.ctx.memory.get("human", case.case_id, "input/evidence")
        form = [e for e in evidence if e["evidence_id"] == "E-FORM-CL01"]
        self.assertEqual(len(form), 1)
        self.assertEqual(csi.provenance_class(form[0]), "research_team_synthesis")

        def mutate(task, out, pk):
            if task == "structure_needs":
                out["needs"][0]["evidence_ids"] = ["E-FORM-CL01"]
                out["candidate_needs"][0]["evidence_ids"] = ["E-FORM-CL01"]
        self.mutate = mutate
        self._drain(run, folder, 3)
        rep = self.report(run, case, "G1", 1)
        hit = [i for i in rep["issues"] if i["code"] == "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE"]
        self.assertEqual((len(hit), hit[0]["severity"], hit[0]["waivable"]), (1, "return", False))
        self.assertEqual(rep["summary"]["csi"]["rules"], CSI_V)
        run.close()

    def test_fabricated_quote_returns_to_the_agent_and_cannot_be_accepted(self):
        def mutate(task, out, pk):
            if task == "structure_needs":
                out["ur_details"][0]["support_note"] = "E001「我每天都被提醒煩死了」"
        self.mutate = mutate
        case, run, folder = self.start(max_domain_retries=0)
        self._drain(run, folder, 3)
        rep = self.report(run, case, "G1", 1)
        q = [i for i in rep["issues"] if i["code"] == "QUOTE_NOT_IN_EVIDENCE"]
        self.assertEqual((len(q), q[0]["severity"], q[0]["waivable"]), (1, "return", False))
        req = run.requests()[0]                                                      # retries exhausted -> person
        self.assertNotIn("accept", req["allowed_decisions"])                         # nothing to accept: not waivable
        with self.assertRaises(DecisionError):
            self.decide(run, "accept")
        self.decide(run, "request_revision")                                         # the agent writes it again
        self._drain(run, folder, 3)
        rep = self.report(run, case, "G1")
        q = [i for i in rep["issues"] if i["code"] == "QUOTE_NOT_IN_EVIDENCE"]
        self.assertEqual(q[0]["resolution"], "open")                                 # still there, still open
        led = rep["summary"]["csi"]["recheck_ledger"]                                 # P0-8: every disputed item
        self.assertEqual(led["request_id"], req["request_id"])
        self.assertTrue(led["complete"])
        self.assertEqual(led["rechecked"], len(req["issues"]))
        self.assertIn(("QUOTE_NOT_IN_EVIDENCE", "still_open"), {(x["code"], x["state"]) for x in led["items"]})
        run.close()

    def test_g2_exclusion_rechecks_coverage_dependencies_and_qfd(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["requirements"][0]["requirement_text"] += "；呈現依賴 DR03 的規範"
                out["negative_impacts"] = [{"requirement_id": "DR03", "affected": "UR03", "risk": "test risk",
                                            "evidence_ids": [], "handling_proposal": "test"}]  # opens a G2 request
        self.mutate = mutate
        case, run, folder = self.to_g2()
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        self.decide(run, "explicitly_not_evaluate", subjects=["DR03"])
        self._drain(run, folder)
        rep = self.report(run, case, "G2")
        by = {}
        for i in rep["issues"]:
            by.setdefault(i["code"], []).append(i)
        ref = by["DR_REFERENCE_INVALID"][0]
        self.assertEqual((ref["subject"], ref["severity"], ref["waivable"], ref["resolution"]),
                         ("DR01", "escalate", False, "open"))
        self.assertIn("COVERAGE_RECHECK_REQUIRED", by)                                # UR03 lost DR03, kept DR02
        imp = rep["summary"]["dr_change_impact"]
        self.assertEqual(imp["removed_drs"], ["DR03"])
        self.assertIn("UR03", imp["affected_urs"])
        cmp = imp["full_set_comparison"]
        self.assertIn("with_excluded", cmp)
        self.assertEqual(rep["decision"], "escalate_to_human")
        self.decide(run, "accept")                                                    # cannot waive the reference
        self._drain(run, folder)
        rep = self.report(run, case, "G2")
        states = {i["code"]: i["resolution"] for i in rep["issues"]}
        self.assertEqual(states["DR_REFERENCE_INVALID"], "open")
        self.assertEqual(states["COVERAGE_RECHECK_REQUIRED"], "waived_by_human")     # approved exception
        s = rep["summary"]["csi"]
        self.assertIn("DR_REFERENCE_INVALID", s["non_waivable_open"])
        self.assertIn("COVERAGE_RECHECK_REQUIRED", {x["code"] for x in s["approved_exceptions"]})
        self.assertGreaterEqual(s["issue_states"]["approved_exception"], 1)
        pkg = decision_package.build_package(rep, [], [], run.ctx.memory.get("human", case.case_id, "workflow/waivers"))
        self.assertTrue(pkg["excluded"]["approved_exception"])
        self.assertEqual(pkg["excluded"]["resolved"], [])
        run.close()


class TestCSIG3(CSIFlow):
    def _to_g3(self, mutate):
        self.mutate = mutate
        case, run, folder = self.to_g2()
        for _ in range(8):
            st = self._drain(run, folder)
            if st["status"] != "awaiting_human":
                break
            req = run.requests()[0]
            if req["gate_id"] == "G3" and not {"SOC_WEIGHTS_NOT_APPROVED"} & {i["code"] for i in req["issues"]}:
                break
            review_until_blocked(run, case, max_rounds=1)
        return case, run, folder

    def test_abstain_needs_a_diagnosis_and_soc_insufficiency_is_no_exclusion_basis(self):
        def mutate(task, out, pk):
            if task == "evaluate_soc":
                a = out["assessments"][2]
                a["ratings"]["meaningfulness"] = None
                a["status"] = "abstain"
                out["dimension_rationales"] = [x for x in out["dimension_rationales"]
                                               if not (x["requirement_id"] == a["requirement_id"]
                                                       and x["dimension"] == "meaningfulness")]
        case, run, folder = self._to_g3(mutate)
        reps = [self.report(run, case, "G3", v) for v in range(1, (run.ctx.memory.latest_version(
            "human", "gate/G3/report") or 0) + 1)]
        codes = {i["code"] for r in reps for i in r["issues"]}
        self.assertIn("SOC_ABSTAIN_DIAGNOSIS_MISSING", codes)
        run.close()

    def test_exclusion_basis_required_at_g3(self):
        def mutate(task, out, pk):
            if task == "evaluate_soc":
                a = out["assessments"][2]
                a["ratings"]["meaningfulness"] = None
                a["status"] = "abstain"
                out["dimension_rationales"] = [x for x in out["dimension_rationales"]
                                               if not (x["requirement_id"] == a["requirement_id"]
                                                       and x["dimension"] == "meaningfulness")]
                out["abstain_diagnoses"] = [{"requirement_id": a["requirement_id"], "dimensions": ["meaningfulness"],
                                             "reason": "missing_evidence", "missing": "user goal", "note": None}]
        case, run, folder = self._to_g3(mutate)
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G3")
        ab = [i for i in req["issues"] if i["code"] == "SOC_ABSTAIN"]
        self.assertTrue(ab and "SOC insufficiency is never a reason to exclude" in ab[0]["message"])
        self.assertIn("missing_evidence", ab[0]["message"])
        with self.assertRaises(DecisionError):
            self.decide(run, "explicitly_not_evaluate", subjects=[ab[0]["subject"]])
        with self.assertRaises(DecisionError):
            self.decide(run, "explicitly_not_evaluate", subjects=[ab[0]["subject"]],
                        payload={"exclusion_basis": "soc_insufficient"})
        self.decide(run, "explicitly_not_evaluate", subjects=[ab[0]["subject"]],
                    payload={"exclusion_basis": "design_scope"})
        dec = run.ctx.memory.get("human", case.case_id, "human/decisions")[-1]
        self.assertEqual(dec["payload"]["exclusion_basis"], "design_scope")
        run.close()


if __name__ == "__main__":
    unittest.main()
