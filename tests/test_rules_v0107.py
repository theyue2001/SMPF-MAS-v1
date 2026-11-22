"""0.6.0 handbook v0.10.7 rules (RD-V0107-20261117): deterministic G1/G2 checks, packets, run flow, legacy invariance."""
import json
import unittest
from itertools import combinations
from pathlib import Path

from smpf_mas import authority, rules_v0107
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt, llm_output_schema
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, SYN_CONFIG, TmpCase, test_decision

V = "v0.10.7"


# ----------------------------------------------------------------- unit: G1
def need(nid, ev=("E1",)):
    return {"case_id": "C", "need_id": nid, "text": f"need {nid}", "experience_level": "behavioral",
            "design_category": "use", "evidence_ids": list(ev), "importance": None, "status": "proposed"}


def g1_env(n=3, **over):
    needs = [need(f"UR{i:02d}", (f"E{i}",)) for i in range(1, n + 1)]
    env = {"needs": needs,
           "candidate_needs": [{"candidate_id": f"C{i:02d}", "text": "c", "evidence_ids": [f"E{i}"],
                                "disposition": "kept", "formal_need_ids": [f"UR{i:02d}"], "reason": None}
                               for i in range(1, n + 1)],
           "ur_details": [{"need_id": f"UR{i:02d}", "support_type": "direct", "support_note": None,
                           "integration_note": None} for i in range(1, n + 1)],
           "limit_note": None}
    env.update(over)
    return env


def codes(findings):
    return {f[0] for f in findings}


def g1(env):
    return rules_v0107.g1_findings(env, env["needs"], {n["need_id"] for n in env["needs"]})


class TestG1Rules(unittest.TestCase):
    def test_clean_output_has_no_findings(self):
        self.assertEqual(g1(g1_env()), [])

    def test_ur_limit(self):
        self.assertNotIn("UR_LIMIT_EXCEEDED", codes(g1(g1_env(20))))
        f = [x for x in g1(g1_env(21, limit_note="two needs differ in purpose")) if x[0] == "UR_LIMIT_EXCEEDED"]
        self.assertEqual(len(f), 1)
        code, sev, subj, msg, waivable, content, _ = f[0]
        self.assertEqual((sev, waivable), ("escalate", False))  # a person adjusts scope; never waived, never deleted
        self.assertIn("two needs differ in purpose", msg)
        self.assertEqual(content["formal_urs"], 21)

    def test_candidate_trace(self):
        self.assertIn("CANDIDATE_TRACE_MISSING", codes(g1(g1_env(candidate_needs=[]))))
        env = g1_env()
        env["candidate_needs"] = env["candidate_needs"][:2]  # UR03 formed from no candidate
        self.assertIn("CANDIDATE_TRACE_INCOMPLETE", codes(g1(env)))
        env = g1_env()
        env["candidate_needs"][0]["disposition"] = "kept_somehow"
        self.assertIn("CANDIDATE_TRACE_INVALID", codes(g1(env)))
        env = g1_env()
        env["candidate_needs"][0]["formal_need_ids"] = ["UR99"]
        self.assertIn("CANDIDATE_TRACE_INVALID", codes(g1(env)))

    def test_merge_needs_rationale_and_keeps_evidence(self):
        env = g1_env()
        env["candidate_needs"].append({"candidate_id": "C04", "text": "c", "evidence_ids": ["E9"],
                                       "disposition": "merged", "formal_need_ids": ["UR01"], "reason": "same purpose"})
        env["candidate_needs"][0]["disposition"] = "merged"
        got = codes(g1(env))
        self.assertIn("INTEGRATION_RATIONALE_MISSING", got)
        self.assertIn("CANDIDATE_EVIDENCE_DROPPED", got)  # E9 of C04 not cited by UR01
        env["ur_details"][0]["integration_note"] = "same core purpose, context and expected result"
        env["needs"][0]["evidence_ids"] = ["E1", "E9"]
        self.assertEqual(g1(env), [])

    def test_not_carried_goes_to_a_person(self):
        env = g1_env()
        env["candidate_needs"].append({"candidate_id": "C09", "text": "solution idea", "evidence_ids": ["E2"],
                                       "disposition": "not_carried", "formal_need_ids": [], "reason": "pure solution"})
        f = [x for x in g1(env) if x[0] == "CANDIDATE_NOT_CARRIED"]
        self.assertEqual((f[0][1], f[0][4]), ("escalate", True))

    def test_support_types(self):
        env = g1_env()
        env["ur_details"][0]["support_type"] = "insufficient"
        env["ur_details"][1]["support_type"] = "inferred"
        env["ur_details"] = env["ur_details"][:2]
        got = {x[0]: x for x in g1(env)}
        self.assertEqual(got["UR_SUPPORT_INSUFFICIENT"][1], "escalate")
        self.assertEqual(got["UR_SUPPORT_INFERRED"][1], "info")
        self.assertEqual(got["UR_DETAIL_MISSING"][2], "UR03")


# ----------------------------------------------------------------- unit: G2
def req(rid, rels, ev=("E1",)):
    return {"case_id": "C", "requirement_id": rid, "requirement_text": f"text {rid}",
            "linked_need_ids": [n for n, s in rels.items() if s and s > 0], "evidence_ids": list(ev),
            "relations": [{"need_id": n, "strength": s, "direction": "positive" if s else "none"} for n, s in rels.items()],
            "status": "proposed"}


def g2_env(n_dr=3):
    needs = {"UR01": need("UR01", ("E1",)), "UR02": need("UR02", ("E2",))}
    reqs = [req(f"DR{i:02d}", {"UR01": 7, "UR02": 0}, ("E1",)) for i in range(1, n_dr + 1)]
    reqs[0] = req("DR01", {"UR01": 7, "UR02": 9}, ("E1", "E2"))
    env = {"requirements": reqs, "roof": [],
           "dr_details": [{"requirement_id": r["requirement_id"], "core_name": f"解方{r['requirement_id']}",
                           "design_objective": "o", "trigger_context": "t", "system_behavior": "b",
                           "observable_result": None, "verification": "v",
                           "primary_need_ids": r["linked_need_ids"][:1], "secondary_need_ids": r["linked_need_ids"][1:],
                           "specification_items": [], "open_points": None} for r in reqs],
           "relation_notes": [{"requirement_id": r["requirement_id"], "need_id": rel["need_id"], "reason": "why",
                               "evidence_ids": [{"UR01": "E1", "UR02": "E2"}[rel["need_id"]]]}
                              for r in reqs for rel in r["relations"] if rel["strength"]],
           "coverage": [{"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01"], "gap": None,
                         "disposition_proposal": None},
                        {"need_id": "UR02", "status": "full", "supporting_requirement_ids": ["DR01"], "gap": None,
                         "disposition_proposal": None}],
           "negative_impacts": [],
           "roof_screening": [{"pair": f"{a}~{b}", "screen": "no_flag", "note": None}
                              for a, b in combinations([r["requirement_id"] for r in reqs], 2)]}
    return env, needs


def g2(env, needs, excluded=frozenset()):
    act = {r["requirement_id"] for r in env["requirements"]} - set(excluded)
    return rules_v0107.g2_findings(env, needs, act, set(excluded))


class TestG2Rules(unittest.TestCase):
    def test_clean_output_has_no_findings(self):
        env, needs = g2_env()
        self.assertEqual(g2(env, needs), [])

    def test_dr_limit(self):
        env, needs = g2_env(26)
        f = [x for x in g2(env, needs) if x[0] == "DR_LIMIT_EXCEEDED"]
        self.assertEqual((f[0][1], f[0][4]), ("escalate", False))
        env, needs = g2_env(25)
        self.assertNotIn("DR_LIMIT_EXCEEDED", codes(g2(env, needs)))

    def test_dr_details(self):
        env, needs = g2_env()
        env["dr_details"] = env["dr_details"][1:]
        self.assertIn("DR_DETAIL_MISSING", codes(g2(env, needs)))
        env, needs = g2_env()
        env["dr_details"][0]["core_name"] = " "
        self.assertIn("DR_DETAIL_INCOMPLETE", codes(g2(env, needs)))
        env, needs = g2_env()
        env["dr_details"][0]["secondary_need_ids"] = []  # UR02 has r>0 but is neither primary nor secondary
        self.assertIn("DR_UR_ROLE_MISMATCH", codes(g2(env, needs)))
        env, needs = g2_env()
        env["dr_details"][0]["specification_items"] = [
            {"item": "提醒次數上限", "value": "3", "source": "user_statement", "status": "approved", "evidence_ids": []}]
        got = codes(g2(env, needs))
        self.assertIn("SPEC_ITEM_APPROVAL_CLAIMED", got)
        self.assertIn("SPEC_ITEM_SOURCE_UNSUPPORTED", got)

    def test_relation_reasons(self):
        env, needs = g2_env()
        env["relation_notes"] = [x for x in env["relation_notes"] if (x["requirement_id"], x["need_id"]) != ("DR01", "UR02")]
        f = [x for x in g2(env, needs) if x[0] == "RELATION_REASON_MISSING"]
        self.assertEqual(f[0][2], "DR01|UR02")
        env, needs = g2_env()
        env["relation_notes"][0]["evidence_ids"] = ["E7"]
        self.assertIn("RELATION_EVIDENCE_OFF_CHAIN", codes(g2(env, needs)))

    def test_coverage(self):
        env, needs = g2_env()
        env["coverage"] = env["coverage"][:1]
        self.assertIn("COVERAGE_MISSING", codes(g2(env, needs)))
        env, needs = g2_env()
        env["coverage"][1]["supporting_requirement_ids"] = ["DR02"]  # DR02 has r=0 to UR02
        self.assertIn("COVERAGE_LINK_MISMATCH", codes(g2(env, needs)))
        env, needs = g2_env()
        env["coverage"][1].update(status="partial", gap="night use not covered", disposition_proposal="add a DR")
        f = [x for x in g2(env, needs) if x[0] == "COVERAGE_GAP"]
        self.assertEqual((f[0][1], f[0][4]), ("escalate", True))
        self.assertIn("night use not covered", f[0][3])
        env, needs = g2_env()
        got = codes(g2(env, needs, excluded={"DR01"}))  # the only supporting DR excluded by a person
        self.assertIn("COVERAGE_GAP_AFTER_EXCLUSION", got)
        self.assertNotIn("COVERAGE_LINK_MISMATCH", got)

    def test_negative_effects_stay_out_of_the_matrix(self):
        env, needs = g2_env()
        env["requirements"][1]["relations"][1]["direction"] = "negative"
        self.assertIn("NEGATIVE_IN_MAIN_MATRIX", codes(g2(env, needs)))
        env, needs = g2_env()
        env["negative_impacts"] = [{"requirement_id": "DR02", "affected": "UR02", "risk": "more prompts at night",
                                    "evidence_ids": ["E2"], "handling_proposal": "quiet hours"}]
        f = [x for x in g2(env, needs) if x[0] == "NEGATIVE_IMPACT_REVIEW"]
        self.assertEqual((f[0][1], f[0][4]), ("escalate", True))

    def test_roof_screening(self):
        env, needs = g2_env()
        env["roof_screening"] = env["roof_screening"][:1]
        f = [x for x in g2(env, needs) if x[0] == "ROOF_SCREENING_INCOMPLETE"]
        self.assertEqual(f[0][5], {"missing": 2, "expected": 3})
        env, needs = g2_env()
        env["roof_screening"][0]["screen"] = "conflict"
        self.assertIn("ROOF_DEEP_REVIEW_MISSING", codes(g2(env, needs)))
        env["roof"] = [{"requirement_a": "DR02", "requirement_b": "DR01", "correlation": "weak_negative",
                        "rationale": "r", "evidence_ids": ["E1"], "status": "proposed"}]
        self.assertNotIn("ROOF_DEEP_REVIEW_MISSING", codes(g2(env, needs)))  # pair order does not matter
        env["roof_screening"][0]["screen"] = "high_risk"
        self.assertIn("ROOF_HIGH_RISK", codes(g2(env, needs)))
        env, needs = g2_env()
        env["roof_screening"].append({"pair": "DR01~DR02", "screen": "no_flag", "note": None})
        self.assertIn("ROOF_SCREENING_DUPLICATE", codes(g2(env, needs)))
        env, needs = g2_env()
        self.assertNotIn("ROOF_SCREENING_INCOMPLETE", codes(g2(env, needs, excluded={"DR03"})))

    def test_stamps(self):
        env, _ = g2_env()
        rules_v0107.stamp_roof_screening(env, "2026-11-17T00:00:00Z")
        s = env["roof_screening"][0]
        self.assertEqual((s["pair_id"], s["screen_rule_version"], s["screened_at"]),
                         ("DR01~DR02", rules_v0107.ROOF_SCREEN_RULE_VERSION, "2026-11-17T00:00:00Z"))


class TestItemsAndAuthority(unittest.TestCase):
    def test_every_code_has_a_gate_item_and_an_explicit_authority_rule(self):
        table = authority.known_codes()
        for code in rules_v0107.ISSUE_CODES:
            self.assertIn(code, table, code)
            gate = "G1" if code.startswith(("UR_", "CANDIDATE_", "INTEGRATION_")) else "G2"
            item = rules_v0107.gate_item(gate, code)
            self.assertIn(item, [i for i, _ in rules_v0107.GATE_ITEMS[gate]])

    def test_item_mapping(self):
        self.assertEqual(rules_v0107.gate_item("G1", "UR_LIMIT_EXCEEDED"), "G1-04")
        self.assertEqual(rules_v0107.gate_item("G1", "SEMANTIC_QC_CLASSIFICATION_DOUBT"), "G1-03")
        self.assertEqual(rules_v0107.gate_item("G2", "IMPORTANCE_AI_CANDIDATE_REVIEW"), "G2-01")
        self.assertEqual(rules_v0107.gate_item("G2", "COVERAGE_GAP"), "G2-03")
        self.assertEqual(rules_v0107.gate_item("G2", "ROOF_HIGH_RISK"), "G2-04")
        self.assertEqual(rules_v0107.gate_item("G2", "AGENT_REPORTED_CONFLICT"), "G2-05")
        self.assertIsNone(rules_v0107.gate_item("G3", "SOC_ABSTAIN"))
        items = rules_v0107.gate_items_summary("G2", [
            {"code": "COVERAGE_GAP", "resolution": "open"}, {"code": "ROOF_HIGH_RISK", "resolution": "waived_by_human"}])
        by = {i["item_id"]: i for i in items}
        self.assertEqual((by["G2-03"]["status"], by["G2-04"]["status"], by["G2-04"]["waived_issues"]), ("open", "pass", 1))
        self.assertEqual(len(items), 5)


class TestPacketsAndLegacy(unittest.TestCase):
    def test_legacy_prompts_and_schemas_unchanged(self):
        for task in ("structure_needs", "translate_qfd", "revise_requirements", "semantic_qc", "evaluate_soc"):
            agent = {"structure_needs": "need_structurer", "translate_qfd": "qfd_translator",
                     "revise_requirements": "qfd_translator", "semantic_qc": "quality_checker",
                     "evaluate_soc": "soc_evaluator"}[task]
            self.assertEqual(compose_prompt(agent, task), compose_prompt(agent, task, "v0.10"))
            self.assertNotIn("+r0107", compose_prompt(agent, task)[1])
            props = llm_output_schema(task)["properties"]
            for k in rules_v0107.V0107_STAGE1_KEYS + rules_v0107.V0107_STAGE2_KEYS:
                self.assertNotIn(k, props)
        self.assertIn("importance_proposals", llm_output_schema("translate_qfd")["properties"])

    def test_v0107_packets(self):
        s1 = llm_output_schema("structure_needs", V)
        for k in rules_v0107.V0107_STAGE1_KEYS:
            self.assertIn(k, s1["required"])
        s2 = llm_output_schema("translate_qfd", V)
        self.assertNotIn("importance_proposals", s2["properties"])
        for k in rules_v0107.V0107_STAGE2_KEYS:
            self.assertIn(k, s2["required"])
        self.assertNotIn("screened_at", s2["properties"]["roof_screening"]["items"]["properties"])  # engine stamp
        self.assertIn("proposals", llm_output_schema("assess_importance", V)["properties"])
        text, ver = compose_prompt("qfd_translator", "translate_qfd", V)
        self.assertIn("+r0107", ver)
        self.assertIn("roof_screening", text)
        self.assertIn("Handbook v0.10.7 rules", text)
        text, ver = compose_prompt("evaluate_soc" and "soc_evaluator", "evaluate_soc", V)
        self.assertNotIn("+r0107", ver)  # G3 rules are kept as they were


# ----------------------------------------------------------------- run flow with subagent packets (test double)
def answer(folder: Path, pk: dict, n_urs=None) -> dict:
    task, cid = pk["task"], pk["case_id"]
    if task == "context_analysis":
        ids = [e["evidence_id"] for e in pk["inputs"]["evidence"]]
        return {"case_id": cid, "context_summaries": [{"context_id": "UNSPECIFIED", "evidence_ids": ids,
                                                       "summary": "synthetic test summary"}],
                "risks": [], "uncertainties": [], "conflicts": [], "status": "proposed"}
    if task == "structure_needs":
        needs = read_json(folder / "structured_needs.json")
        for n in needs:
            n.update(status="proposed", importance=None)
        if n_urs:  # many URs on the same three evidence items (UR-limit test)
            base = needs
            needs = [dict(base[i % 3], need_id=f"UR{i + 1:02d}", text=f"{base[i % 3]['text']} #{i + 1}")
                     for i in range(n_urs)]
        cands = [{"candidate_id": f"C{i + 1:02d}", "text": n["text"], "evidence_ids": n["evidence_ids"],
                  "disposition": "kept", "formal_need_ids": [n["need_id"]], "reason": None} for i, n in enumerate(needs)]
        det = [{"need_id": n["need_id"], "support_type": "direct", "support_note": None, "integration_note": None}
               for n in needs]
        return {"case_id": cid, "needs": needs, "uncertainties": [], "conflicts": [], "status": "proposed",
                "dedup_review": {"performed": True, "merges": [], "splits": [], "note": None},
                "classification_review": [], "candidate_needs": cands, "ur_details": det,
                "limit_note": "test: no further integration" if n_urs and n_urs > 20 else None}
    if task == "assess_importance":
        by = {n["need_id"]: n for n in pk["inputs"]["approved_needs"]}
        return {"case_id": cid, "uncertainties": [], "conflicts": [], "status": "proposed", "proposals": [
            {"need_id": nid, "candidate_score": 3, "evidence_ids": by[nid]["evidence_ids"][:1],
             "rationale": "synthetic test rationale", "score_source": "ai_estimate", "status": "proposed",
             "uncertainty_note": None, "rubric_anchor": "3"} for nid in pk["inputs"]["importance_needed_for"]]}
    if task == "translate_qfd":
        reqs = read_json(folder / "qfd_requirements.json")
        ev = {n["need_id"]: n["evidence_ids"] for n in pk["inputs"]["approved_needs"]}
        for r in reqs:
            r["status"] = "proposed"
        pos = {(r["requirement_id"], x["need_id"]): x["strength"] for r in reqs for x in r["relations"] if x["strength"]}
        det = []
        for r in reqs:
            linked = sorted((x for x in r["relations"] if x["strength"]), key=lambda x: -x["strength"])
            det.append({"requirement_id": r["requirement_id"], "core_name": f"核心解方{r['requirement_id']}",
                        "design_objective": "o", "trigger_context": "t", "system_behavior": "b",
                        "observable_result": None, "verification": "v",
                        "primary_need_ids": [linked[0]["need_id"]], "secondary_need_ids": [x["need_id"] for x in linked[1:]],
                        "specification_items": [], "open_points": None})
        ids = [r["requirement_id"] for r in reqs]
        return {"case_id": cid, "requirements": reqs, "mandatory_review_tags": [], "uncertainties": [], "conflicts": [],
                "status": "proposed", "dr_details": det,
                "relation_notes": [{"requirement_id": d, "need_id": u, "reason": "synthetic", "evidence_ids": ev[u][:1]}
                                   for (d, u) in pos],
                "coverage": [{"need_id": u, "status": "full",
                              "supporting_requirement_ids": sorted({d for (d, x) in pos if x == u}), "gap": None,
                              "disposition_proposal": None} for u in ev],
                "negative_impacts": [],
                "roof_screening": [{"pair": f"{a}~{b}", "screen": "synergy" if (a, b) == ("DR01", "DR02") else "no_flag",
                                    "note": "shared setting" if (a, b) == ("DR01", "DR02") else None}
                                   for a, b in combinations(ids, 2)],
                "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive",
                          "rationale": "synthetic", "evidence_ids": ["E001"], "status": "proposed"}]}
    if task == "evaluate_soc":
        soc = read_json(folder / "soc_assessments.json")
        for a in soc:
            a["status"] = "proposed"
        return {"case_id": cid, "assessments": soc, "uncertainties": [], "conflicts": [], "status": "proposed"}
    raise AssertionError(task)


class TestV0107Run(TmpCase):
    def _case(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_v0107", unrated)

    def _config(self, **over):
        cfg = read_json(SYN_CONFIG)
        cfg.update(handbook_rules=V, config_id="TEST-V0107", **over)
        return cfg

    def _answer(self, st, folder, packets, **kw):
        for t in st["pending_tasks"]:
            pk = read_json(t["packet_path"])
            packets.append(pk)
            Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk, **kw), ensure_ascii=False), encoding="utf-8")

    def test_full_run_under_v0107(self):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(), backend=ClaudeCodeTaskBackend())
        packets, stage2_batch = [], None
        for _ in range(30):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            if {t["task"] for t in st["pending_tasks"]} >= {"assess_importance", "translate_qfd"}:
                stage2_batch = sorted((t["subagent"], t["task"]) for t in st["pending_tasks"])
            self._answer(st, folder, packets)
        # stage 2: the need structurer's k packet and the translator's DR packet go out together
        self.assertEqual(stage2_batch, [("smpf-need-structurer", "assess_importance"),
                                        ("smpf-qfd-translator", "translate_qfd")])
        self.assertTrue(all(p.get("handbook_rules") == V and "+r0107" in p["prompt_version"]
                            for p in packets if p["task"] != "context_analysis"))
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report", 1)
        self.assertEqual([i["item_id"] for i in g1["summary"]["gate_items"]], ["G1-01", "G1-02", "G1-03", "G1-04"])
        # G2 stops for the k review: every candidate is reviewed by a person (development / pilot policy)
        self.assertEqual(st["status"], "awaiting_human")
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        self.assertEqual({i["code"] for i in req["issues"] if i["resolution"] == "open"}, {"IMPORTANCE_AI_CANDIDATE_REVIEW"})
        imp = run.ctx.memory.get("human", case.case_id, "stage2/importance")
        self.assertEqual((imp["proposed_by"], imp["rubric_version"]), ("need_structurer", rules_v0107.K_ANCHORS_VERSION))
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"importance_review": [{"need_id": u, "action": "accept"}
                                                               for u in ("UR01", "UR02", "UR03")]}})
        for _ in range(10):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            self._answer(st, folder, packets)
        review_until_blocked(run, case, max_rounds=5)  # G3 SOC candidate approval (synthetic reviewer)
        for _ in range(5):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            self._answer(st, folder, packets)
        review_until_blocked(run, case, max_rounds=5)
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G4")
        base = {"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test"}
        with self.assertRaises(DecisionError):  # v0.10.7: M is the primary ranking, P the sensitivity analysis
            run.submit_decision(dict(base, payload={"method_decision": test_decision(case, "weighted_additive_step13")}))
        run.submit_decision(dict(base, payload={"method_decision": test_decision(case, "multiplicative_step12")}))
        review_until_blocked(run, case, max_rounds=5)
        self.assertEqual(run.state()["status"], "completed")
        env = run.ctx.memory.get("human", case.case_id, "stage2/requirements")
        self.assertTrue(all(s["screen_rule_version"] == rules_v0107.ROOF_SCREEN_RULE_VERSION for s in env["roof_screening"]))
        self.assertEqual(len(env["roof_screening"]), 3)
        g2 = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        self.assertEqual([i["status"] for i in g2["summary"]["gate_items"]], ["pass"] * 5)
        self.assertEqual([p["task"] for p in packets],
                         ["context_analysis", "structure_needs", "assess_importance", "translate_qfd", "evaluate_soc"])
        # export + the check after G4 (not a gate)
        from openpyxl import load_workbook
        from smpf_mas.exports.runner import export_run
        res = export_run(run.run_dir)
        self.assertEqual(res["status"], "FINAL")
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        self.assertTrue(Path(res["export_check"]["path"]).exists())
        self.assertNotIn("export_check", {p.name.split(".")[0] for p in (run.run_dir / "exports").iterdir()})
        ws = load_workbook(res["xlsx"], read_only=True)["設計要求DR"]
        head = next(ws.iter_rows(min_row=1, max_row=1, max_col=3, values_only=True))
        row2 = next(ws.iter_rows(min_row=2, max_row=2, max_col=3, values_only=True))
        self.assertEqual(head, ("DR ID", "核心解方名稱", "詳細說明"))
        self.assertEqual(row2[:2], ("DR01", "核心解方DR01"))
        chk = read_json(res["export_check"]["path"])
        self.assertFalse(chk["is_gate"])
        self.assertEqual({c["id"]: c["result"] for c in chk["checks"]}["PDF_AXIS_NAMES"], "pass")

    def test_ur_limit_goes_to_the_researcher(self):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(ur_limit_policy="strict_20"), backend=ClaudeCodeTaskBackend())
        packets = []
        for _ in range(10):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            self._answer(st, folder, packets, n_urs=21)
        req = run.requests()[0]
        lim = [i for i in req["issues"] if i["code"] == "UR_LIMIT_EXCEEDED"]
        self.assertEqual(len(lim), 1)
        self.assertFalse(lim[0]["waivable"])
        self.assertIn("explicitly_not_evaluate", req["allowed_decisions"])
        run.submit_decision({"request_id": req["request_id"], "decision": "explicitly_not_evaluate",
                             "subjects": ["UR21"], "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer",
                             "rationale": "scope adjusted (test)", "channel": "test"})
        run.advance()
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertNotIn("UR_LIMIT_EXCEEDED", {i["code"] for i in g1["issues"]})

    def test_condition_a_runs_v0107_with_the_same_structured_io(self):
        """Engine 0.10.1: A is no longer refused under v0.10.7; it answers the same assess_importance and v0.10.7
        translate_qfd packets as B (no Gate), and its k come only from `valid` AI candidates (OD-28)."""
        from smpf_mas.baseline import BaselineRun, steps_for
        from smpf_mas.cases import load_case
        folder = self._case()
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), self._config(), self.runs)
        self.assertEqual(run.steps, steps_for(self._config()))
        self.assertIn("stage2_importance", run.steps)
        self.assertNotIn("stage4_checks", run.steps)  # v0.10.8 only
        packets = []
        for _ in range(12):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                packets.append(pk)
                Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(res["status"], "completed", res)
        self.assertEqual([pk["task"] for pk in packets],
                         ["context_analysis", "structure_needs", "assess_importance", "translate_qfd", "evaluate_soc"])
        self.assertTrue(all(pk["agent_id"] == "single_llm" and pk["handbook_rules"] == V for pk in packets))
        qfd = next(pk for pk in packets if pk["task"] == "translate_qfd")
        self.assertIn("handbook_v0107", qfd["inputs"])
        self.assertNotIn("importance_needed_for", qfd["inputs"])  # k candidates come from assess_importance
        self.assertIn("+r0107", qfd["prompt_version"])
        mem = run.ctx.memory
        imp = mem.get("human", run.ctx.case_id, "stage2/importance")
        self.assertEqual(imp["needs_ref"]["key"], "stage1/needs")
        self.assertEqual(imp["proposed_by"], "single_llm")
        calc2 = mem.get("human", run.ctx.case_id, "stage2/qfd_calc")
        self.assertEqual(calc2["status"], "ok")
        self.assertTrue(calc2["importance_used"])
        self.assertTrue(all(r["provenance"] == "ai_candidate_unreviewed" for r in calc2["importance_used"]))
        env2 = mem.get("human", run.ctx.case_id, "stage2/requirements")
        self.assertIn("roof_screening", env2)  # v0.10.7 stage-2 keys kept and stamped as in B
        self.assertEqual(len(res["rankings"]), len(env2["requirements"]))


if __name__ == "__main__":
    unittest.main()
