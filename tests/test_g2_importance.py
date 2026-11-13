"""G2 UR importance (engine 0.5.0, RD-G2IMP-20261113): the QFD translator makes an evidence-bound first
assessment, QC checks it, a person (or a researcher-approved policy) turns it into k_i.

SYNTHETIC ENGINEERING TESTS ONLY. They prove the wiring (schemas, hand-off, gate checks, provenance,
determinism). They say nothing about the validity or reliability of AI importance scores on real
research evidence; that needs the two development cases and is still untested.
"""
import unittest

from smpf_mas import calc, importance
from smpf_mas.agents.backends import FileBackend, llm_output_schema
from smpf_mas.agents.backends import compose_prompt
from smpf_mas.baseline import run_single_llm
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.schema import validate_named
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, open_codes, test_decision


def prop(need_id, score, evidence, status="proposed", rationale="users said this matters (synthetic)", **kw):
    p = {"need_id": need_id, "candidate_score": score, "evidence_ids": evidence, "rationale": rationale,
         "score_source": "ai_estimate", "status": status, "uncertainty_note": None, "rubric_anchor": None}
    p.update(kw)
    return p


GOOD = [prop("UR01", 5, ["E001"]), prop("UR02", 4, ["E002"]), prop("UR03", 3, ["E003"])]


def no_importance(files, proposals=None, keep=()):
    """A case whose structured_needs carry no importance (the research team scored nothing)."""
    for n in files["structured_needs.json"]:
        if n["need_id"] not in keep:
            n["importance"] = None
    if proposals is not None:
        files["importance_proposals.json"] = {"proposals": proposals}


def to_g2(tc, folder_name, proposals, config=None, keep=(), edit=None):
    def e(f):
        no_importance(f, proposals, keep)
        if edit:
            edit(f)
    case, run = tc.mas(tc.variant(SYN[0], folder_name, e), config=config)
    review_until_blocked(run, case)
    return case, run


def accept_all(run, ids=("UR01", "UR02", "UR03")):
    return decide(run, "provide_input", payload={"importance_review": [
        {"need_id": n, "action": "accept"} for n in ids]})


class TestUnitRules(unittest.TestCase):
    NEED = {"need_id": "UR01", "evidence_ids": ["E001"]}
    USABLE = {"E001", "E002"}

    def probs(self, **over):
        return importance.proposal_problems(prop("UR01", 4, ["E001"], **over), self.NEED, self.USABLE)

    def test_valid_candidate_has_no_problem(self):
        self.assertEqual(self.probs(), [])

    def test_score_must_be_integer_1_to_5(self):
        for bad in (0, 6, 2.5, True, "4", -1):
            with self.subTest(score=bad):
                self.assertTrue(self.probs(candidate_score=bad), bad)

    def test_abstain_never_carries_a_score(self):
        self.assertTrue(self.probs(status="abstain", candidate_score=3))
        self.assertEqual(self.probs(status="abstain", candidate_score=None, evidence_ids=[], rationale=""), [])

    def test_proposed_needs_score_evidence_and_rationale(self):
        self.assertTrue(self.probs(candidate_score=None))
        self.assertTrue(self.probs(evidence_ids=[]))
        self.assertTrue(self.probs(rationale="  "))

    def test_evidence_must_exist_and_support_this_ur(self):
        self.assertTrue(self.probs(evidence_ids=["E999"]))                # invented
        self.assertTrue(self.probs(evidence_ids=["E002"]))                # real but not this UR's evidence
        self.assertEqual(self.probs(evidence_ids=["E001", "E002"]), [])   # extra support is fine

    def test_an_ai_candidate_cannot_claim_to_be_a_user_rating(self):
        self.assertTrue(self.probs(score_source="user_original"))

    def test_precedence_ai_lowest_then_user_then_human(self):
        ai = [{"need_id": "UR01", "score": 2, "provenance": "ai_candidate_accepted"}]
        user = [{"need_id": "UR01", "score": 5, "provenance": "existing_rating"}]
        human = [{"need_id": "UR01", "score": 4, "provenance": "human_entry"}]
        self.assertEqual(calc.resolve_importance(["UR01"], [], [], ai)[0], {"UR01": 2})
        self.assertEqual(calc.resolve_importance(["UR01"], user, [], ai)[0], {"UR01": 5})
        self.assertEqual(calc.resolve_importance(["UR01"], user, human, ai)[0], {"UR01": 4})
        self.assertEqual(calc.resolve_importance(["UR01"], [], [], [])[2], ["UR01"])  # missing is not 0

    def test_score_source_labels(self):
        self.assertEqual(importance.score_source_of({"provenance": "existing_rating"}), "user_original")
        self.assertEqual(importance.score_source_of({"provenance": "ai_candidate_accepted"}), "ai_estimate")
        self.assertEqual(importance.score_source_of({"provenance": "human_entry"}), "human_reviewed")

    def test_rubric_is_marked_unratified(self):
        self.assertIs(importance.RUBRIC["ratified"], False)
        self.assertEqual(set(importance.RUBRIC["anchors"]), {"1", "2", "3", "4", "5"})

    def test_agent_contract_is_in_the_prompt_and_output_schema(self):
        text, _ = compose_prompt("qfd_translator", "translate_qfd")
        self.assertIn("importance_proposals", text)
        self.assertIn("RD-G2IMP-20261113", text)
        sch = llm_output_schema("translate_qfd")
        self.assertIn("importance_proposals", sch["required"])
        self.assertNotIn("importance_proposals", llm_output_schema("revise_requirements")["properties"])


class TestIntakeToG2(TmpCase):
    def test_case_without_any_importance_enters_g1(self):
        """Raw research data carries no importance: intake loads, Stage 1 runs, G1 passes."""
        case, run = self.mas(self.variant(SYN[0], "g1only", lambda f: no_importance(f, GOOD)))
        self.assertEqual(case.importance_records, [])
        review_until_blocked(run, case)
        passes = [e["gate_id"] for e in run.ctx.log.read() if e["event_type"] == "gate_pass"]
        self.assertEqual(passes[:1], ["G1"])
        needs = run.ctx.memory.get("human", case.case_id, "stage1/needs")["needs"]
        self.assertTrue(all(n["importance"] is None for n in needs))

    def test_g2_receives_needs_without_importance_and_gets_ai_candidates(self):
        case, run = to_g2(self, "g2cand", GOOD)
        self.assertEqual(run.state()["phase"], "G2")
        mem = run.ctx.memory
        prop_payload = mem.get("human", case.case_id, "stage2/importance")
        self.assertFalse(prop_payload["rubric_ratified"])
        self.assertEqual({p["need_id"]: p["candidate_score"] for p in prop_payload["proposals"]},
                         {"UR01": 5, "UR02": 4, "UR03": 3})
        self.assertTrue(all(p["score_source"] == "ai_estimate" for p in prop_payload["proposals"]))
        self.assertEqual(validate_named("stage2_importance_output", prop_payload), [])
        # default policy: nothing is a score until a person accepts it
        self.assertEqual(open_codes(run), {"IMPORTANCE_AI_CANDIDATE_REVIEW"})
        calc_out = mem.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc_out["status"], "importance_missing")
        self.assertIsNone(calc_out["q"])
        # the request offers the new input path and the old one stays available
        req = run.requests()[0]
        self.assertIn("importance_review", req["required_inputs"])
        self.assertIn("provide_input", req["allowed_decisions"])
        self.assertNotIn("accept", req["allowed_decisions"])  # none of these issues is waivable

    def test_accepted_candidates_feed_the_unchanged_qfd_calculation(self):
        case, run = to_g2(self, "g2accept", GOOD)
        accept_all(run)
        run.advance()
        self.assertNotEqual(run.state()["phase"], "G2")
        calc_out = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc_out["status"], "ok")
        self.assertEqual(calc_out["h"], {"DR01": 39, "DR02": 44, "DR03": 31})  # same as the fixture k = 5/4/3
        used = {r["need_id"]: r for r in calc_out["importance_used"]}
        for nid in used:
            self.assertEqual(used[nid]["provenance"], "ai_candidate_accepted")
            self.assertEqual(used[nid]["score_source"], "ai_estimate")
            self.assertEqual(used[nid]["review_status"], "human_accepted")
            self.assertTrue(used[nid]["evidence_ids"] and used[nid]["rationale"])
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "approved/G2")["importance_ref"]["key"],
                         "stage2/importance")

    def test_user_original_rating_is_kept_and_ai_cannot_replace_it(self):
        # UR01 was rated by the research team (5); the agent also proposes 2 for it
        props = [prop("UR01", 2, ["E001"]), prop("UR02", 4, ["E002"]), prop("UR03", 3, ["E003"])]
        case, run = to_g2(self, "keepuser", props, keep=("UR01",))
        self.assertEqual(open_codes(run), {"IMPORTANCE_AI_CANDIDATE_REVIEW"})
        self.assertEqual({i["subject"] for i in run.requests()[0]["issues"]}, {"UR02", "UR03"})
        report = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        self.assertIn("IMPORTANCE_AI_IGNORED_USER_RATING", {i["code"] for i in report["issues"]})
        with self.assertRaises(DecisionError):  # nor can a person accept an AI value over it here
            decide(run, "provide_input", payload={"importance_review": [{"need_id": "UR01", "action": "accept"}]})
        accept_all(run, ("UR02", "UR03"))
        run.advance()
        used = {r["need_id"]: r for r in run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")["importance_used"]}
        self.assertEqual(used["UR01"]["score"], 5)
        self.assertEqual(importance.score_source_of(used["UR01"]), "user_original")
        self.assertEqual(used["UR02"]["provenance"], "ai_candidate_accepted")

    def test_insufficient_evidence_abstains_and_nothing_is_scored(self):
        props = [prop("UR01", 5, ["E001"]), prop("UR02", 4, ["E002"]),
                 prop("UR03", None, [], status="abstain", rationale="", uncertainty_note="no user-side evidence")]
        case, run = to_g2(self, "abstain", props)
        codes = open_codes(run)
        self.assertEqual(codes, {"IMPORTANCE_AI_CANDIDATE_REVIEW", "IMPORTANCE_AI_ABSTAIN"})
        calc_out = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertIn("UR03", calc_out["importance_missing"])
        self.assertNotIn("UR03", {r["need_id"] for r in calc_out["importance_used"]})
        with self.assertRaises(DecisionError):  # an abstained candidate cannot be accepted, only overridden
            decide(run, "provide_input", payload={"importance_review": [{"need_id": "UR03", "action": "accept"}]})
        with self.assertRaises(DecisionError):  # an override needs the person's own reason
            decide(run, "provide_input", payload={"importance_review": [
                {"need_id": "UR03", "action": "override", "score": 2}]})
        decide(run, "provide_input", payload={"importance_review": [
            {"need_id": "UR01", "action": "accept"}, {"need_id": "UR02", "action": "accept"},
            {"need_id": "UR03", "action": "override", "score": 2, "note": "researcher judgement from raw notes"}]})
        run.advance()
        used = {r["need_id"]: r for r in run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")["importance_used"]}
        self.assertEqual((used["UR03"]["score"], used["UR03"]["score_source"], used["UR03"]["review_status"]),
                         (2, "human_reviewed", "human_override"))
        self.assertIsNone(used["UR03"]["ai_candidate_score"])

    def test_needs_review_candidate_is_flagged_and_still_needs_a_person(self):
        props = [prop("UR01", 5, ["E001"]), prop("UR02", 4, ["E002"]),
                 prop("UR03", 3, ["E003"], status="needs_review", uncertainty_note="single weak source")]
        case, run = to_g2(self, "flag", props)
        self.assertEqual(open_codes(run), {"IMPORTANCE_AI_CANDIDATE_REVIEW", "IMPORTANCE_AI_NEEDS_REVIEW"})

    def test_invalid_candidate_is_returned_to_the_agent_not_scored(self):
        for name, bad in (("range", prop("UR03", 6, ["E003"])), ("invented", prop("UR03", 3, ["E999"])),
                          ("noreason", prop("UR03", 3, ["E003"], rationale="")),
                          ("wrongsupport", prop("UR03", 3, ["E001"])),
                          ("userclaim", prop("UR03", 3, ["E003"], score_source="user_original"))):
            with self.subTest(case=name):
                case, run = to_g2(self, f"bad_{name}", GOOD[:2] + [bad])
                st = run.state()
                self.assertEqual(st["domain_retries"]["G2"], 2)           # returned twice, then to a person
                self.assertIn("IMPORTANCE_PROPOSAL_INVALID", open_codes(run))
                calc_out = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
                self.assertEqual(calc_out["status"], "importance_missing")
                self.assertIsNone(calc_out["h"])                          # affected formal calculation paused
                self.assertIsNone(run.ctx.memory.get("human", case.case_id, "approved/G2"))
                with self.assertRaises(DecisionError):                    # and it cannot be accepted
                    accept_all(run, ("UR03",))

    def test_proposal_for_every_unrated_ur_is_required_once_the_field_is_used(self):
        case, run = to_g2(self, "partial", GOOD[:2])  # none for UR03
        self.assertIn("IMPORTANCE_PROPOSAL_INVALID", open_codes(run))

    def test_legacy_output_without_proposals_keeps_the_old_blocked_path(self):
        case, run = to_g2(self, "legacy", None)
        self.assertEqual(open_codes(run), {"IMPORTANCE_MISSING"})
        decide(run, "provide_input", payload={"importance_records": [
            {"need_id": n, "score": s, "source_or_protocol": "synthetic test entry"}
            for n, s in (("UR01", 5), ("UR02", 4), ("UR03", 3))]})
        run.advance()
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")["h"],
                         {"DR01": 39, "DR02": 44, "DR03": 31})


class TestReportsAndFairness(TmpCase):
    def test_g2_worksheet_shows_the_labelled_candidate_and_the_review_payload(self):
        from smpf_mas import g2_adjudication
        case, run = to_g2(self, "ws", GOOD)
        md, sheet = g2_adjudication.render_report(run, run.requests()[0])
        self.assertIn("ai_estimate", md)
        self.assertIn("未核定", md)
        self.assertEqual({r["need_id"] for r in sheet["provide_input_payload"]["importance_review"]},
                         {"UR01", "UR02", "UR03"})
        self.assertEqual(sheet["provide_input_payload"]["importance_records"], [])

    def test_fairness_profile_counts_k_sources(self):
        from smpf_mas.evaluation.fairness import _k_provenance
        out = _k_provenance({"importance_used": [{"provenance": "ai_candidate_accepted"},
                                                 {"provenance": "ai_candidate_accepted"},
                                                 {"provenance": "existing_rating"}]})
        self.assertEqual(out, {"ai_candidate_accepted": 2, "existing_rating": 1})
        self.assertEqual(_k_provenance(None), {})

    def test_export_labels_the_source_of_each_k(self):
        from smpf_mas.exports.model import collect
        case, run = to_g2(self, "exp", GOOD)
        accept_all(run)
        review_until_blocked(run, case, method_decision=test_decision(case, "multiplicative_step12"))
        model = collect(run.ctx, run.run_dir, draft=True)
        self.assertEqual({n["k_score_source"] for n in model["needs"]}, {"ai_estimate"})
        self.assertEqual({n["k_review_status"] for n in model["needs"]}, {"human_accepted"})
        self.assertTrue(all(n["k_rationale"] and n["k_evidence_ids"] for n in model["needs"]))


class TestPolicy(TmpCase):
    def test_flagged_only_needs_a_recorded_researcher_decision(self):
        case, run = to_g2(self, "pol_nodec", GOOD, config={"importance_human_review_policy": "flagged_only"})
        self.assertIn("IMPORTANCE_POLICY_NOT_APPROVED", open_codes(run))
        calc_out = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc_out["status"], "importance_missing")  # nothing auto-passed without the decision id

    def test_flagged_only_with_decision_passes_clean_candidates_and_holds_the_rest(self):
        props = [prop("UR01", 5, ["E001"]), prop("UR02", 4, ["E002"]),
                 prop("UR03", 3, ["E003"], status="needs_review")]
        cfg = {"importance_human_review_policy": "flagged_only", "importance_policy_decision_id": "RD-SYNTHETIC-TEST"}
        case, run = to_g2(self, "pol_ok", props, config=cfg)
        self.assertEqual(open_codes(run), {"IMPORTANCE_AI_NEEDS_REVIEW"})  # only the flagged one reaches a person
        calc_out = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual({r["need_id"]: r["provenance"] for r in calc_out["importance_used"]},
                         {"UR01": "ai_candidate_auto_passed", "UR02": "ai_candidate_auto_passed"})

    def test_unknown_policy_is_rejected_at_config_validation(self):
        with self.assertRaises(ValueError):
            to_g2(self, "pol_bad", GOOD, config={"importance_human_review_policy": "none"})


class TestDeterminismAndFlow(TmpCase):
    def test_same_valid_values_give_identical_results(self):
        outs = []
        for name in ("rep1", "rep2"):
            case, run = to_g2(self, name, GOOD)
            accept_all(run)
            run.advance()
            c = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
            outs.append((c["h"], c["q"], c["input_hash"]))
        self.assertEqual(outs[0], outs[1])

    def test_full_flow_without_g0_runs_g1_to_g4(self):
        case, run = to_g2(self, "full", GOOD)
        accept_all(run)
        review_until_blocked(run, case, method_decision=test_decision(case, "multiplicative_step12"))
        self.assertEqual(run.state()["status"], "completed")
        passes = [e["gate_id"] for e in run.ctx.log.read() if e["event_type"] == "gate_pass"]
        self.assertEqual(passes, ["G1", "G2", "G3", "G4"])
        pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
        rows = pri["requirements"]
        for field in ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank"):
            self.assertTrue(all(field in r for r in rows), field)  # all three orderings still computed
        self.assertEqual(pri["final_method"], "multiplicative_step12")
        self.assertTrue(run.ctx.log.verify()[0])
        types = {e["event_type"] for e in run.ctx.log.read()}
        self.assertIn("importance_proposed", types)
        self.assertFalse(any("g0" in str(e.get("gate_id")).lower() for e in run.ctx.log.read()))


class _Recording(FileBackend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.seen = []

    def generate(self, task):
        if task.task == "translate_qfd":
            self.seen.append(task.inputs)
        return super().generate(task)


class _LiveLikeOmitting(FileBackend):
    """Looks like a live subagent (provenance claude_code_subagent) that leaves `importance_proposals` out."""
    def generate(self, task):
        res = super().generate(task)
        if task.task == "translate_qfd" and isinstance(res.payload, dict):
            res.payload.pop("importance_proposals", None)
            res.provenance = "claude_code_subagent"
        return res


class TestLiveAgentOmission(TmpCase):
    def test_a_live_agent_that_omits_the_field_is_returned_not_treated_as_legacy(self):
        folder = self.variant(SYN[0], "omit", lambda f: no_importance(f, GOOD))
        case = load_case(folder)
        _, run = self.mas(folder, backend=_LiveLikeOmitting(case.fixture_dir, "synthetic_fixture"))
        review_until_blocked(run, case)
        self.assertIn("IMPORTANCE_PROPOSAL_INVALID", open_codes(run))
        self.assertNotIn("IMPORTANCE_MISSING", open_codes(run))
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "stage2/importance")["proposals"], [])


class TestSingleLLMComparison(TmpCase):
    def test_a_and_b_get_the_same_importance_inputs_and_rubric(self):
        folder = self.variant(SYN[0], "cmp", lambda f: no_importance(f, GOOD))
        case = load_case(folder)
        be_b = _Recording(case.fixture_dir, "synthetic_fixture")
        _, run = self.mas(folder, backend=be_b)
        review_until_blocked(run, case)
        be_a = _Recording(case.fixture_dir, "synthetic_fixture")
        run_single_llm(case, be_a, {}, self.runs)
        for key in ("importance_rubric", "importance_needed_for", "user_importance_ratings"):
            self.assertEqual(be_a.seen[0][key], be_b.seen[0][key], key)

    def test_condition_a_uses_only_valid_candidates_and_labels_them_unreviewed(self):
        folder = self.variant(SYN[0], "a_ok", lambda f: no_importance(f, GOOD))
        case = load_case(folder)
        res = run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), {}, self.runs)
        self.assertEqual(res["failed_stage"], "stage3")  # stage 2 passed; weights are not pre-approved here
        from pathlib import Path
        from smpf_mas.memory import SharedMemory
        from smpf_mas.util import read_json
        info = read_json(Path(res["run_dir"]) / "run.json")
        mem = SharedMemory(Path(res["run_dir"]) / "memory.sqlite", info["case_id"], "A", info["run_id"])
        used = mem.get("human", case.case_id, "stage2/qfd_calc")["importance_used"]
        self.assertEqual({r["provenance"] for r in used}, {"ai_candidate_unreviewed"})
        self.assertEqual({r["review_status"] for r in used}, {"unreviewed_single_llm"})

    def test_condition_a_does_not_score_an_abstained_ur(self):
        props = GOOD[:2] + [prop("UR03", None, [], status="abstain", rationale="")]
        folder = self.variant(SYN[0], "a_abs", lambda f: no_importance(f, props))
        case = load_case(folder)
        res = run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), {}, self.runs)
        self.assertEqual((res["status"], res["failed_stage"]), ("failed", "stage2"))


if __name__ == "__main__":
    unittest.main()
