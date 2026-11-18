"""0.6.1 G1 partial revision + batch review (方案 C, RD-G1C-20261118; handbook v0.10.7 runs only):
merge, exclusion_kind, candidate-record updates, person-added conflicts, UR_LIMIT_EXCEEDED answered by
per-UR decisions (never waived), read-only pre-check, v0.10.7 records reaching revise_needs."""
import json
import unittest
from pathlib import Path

from smpf_mas import adjudication as adj
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json


from tests.helpers import TmpCase
from tests.test_rules_v0107 import TestV0107Run, answer, g1_env


def request(issues):
    return {"issues": [dict(i, resolution="open") for i in issues]}


LIMIT = {"issue_id": "L1", "code": "UR_LIMIT_EXCEEDED", "subject": "stage1/needs", "waivable": False,
         "severity": "escalate", "message": "21 > 20"}


def base_env(n=4):
    env = g1_env(n)
    env["conflicts"] = []
    return env


def payload(*needs, candidates=None, **kw):
    p = {"needs": list(needs), "conflicts": [], "other_issues": []}
    if candidates is not None:
        p["candidates"] = candidates
    p.update(kw)
    return p


EV = {f"E{i}": {"evidence_id": f"E{i}", "evidence_type": "quote", "participant_id": f"P{i}",
                "consent_status": "approved_for_processing"} for i in range(1, 9)}
AUTH = {"deidentified": True, "research_use_approved": True, "external_ai_processing_approved": True}


def check(p, env=None, req=None, v0107=True, **kw):
    return adj.validate(p, env or base_env(), req or request([LIMIT]), EV, AUTH, v0107=v0107, **kw)


MERGE = ({"need_id": "UR02", "action": "merge", "merge_into": "UR01", "rationale": "same purpose"},
         {"need_id": "UR01", "action": "revise", "text": "merged text", "rationale": "merged wording"})


class TestValidation(unittest.TestCase):
    def test_merge_only_in_v0107_runs(self):
        with self.assertRaises(adj.AdjudicationError):
            check(payload(*MERGE), v0107=False)
        rec = check(payload(*MERGE))
        self.assertEqual(adj.merges_of(rec), {"UR02": "UR01"})

    def test_merge_needs_a_revised_target(self):
        with self.assertRaises(adj.AdjudicationError):  # no decision on the target
            check(payload(MERGE[0]))
        with self.assertRaises(adj.AdjudicationError):  # target unknown
            check(payload(dict(MERGE[0], merge_into="UR99"), MERGE[1]))
        with self.assertRaises(adj.AdjudicationError):  # merge takes no change fields
            check(payload(dict(MERGE[0], text="x"), MERGE[1]))

    def test_limit_is_answered_by_decisions_not_by_accept(self):
        # a complete record no longer needs an 'accept' of the non-waivable limit issue
        rec = check(payload(*MERGE))
        self.assertEqual(rec["other_issues"], [])
        with self.assertRaises(adj.AdjudicationError):
            check(payload(*MERGE, other_issues=[{"issue_id": "L1", "response": "accept", "rationale": "x"}]))

    def test_exclusion_kind(self):
        ex = {"need_id": "UR03", "action": "exclude", "exclusion_kind": "project_constraint", "rationale": "cost"}
        self.assertEqual(check(payload(ex))["needs"][0]["exclusion_kind"], "project_constraint")
        with self.assertRaises(adj.AdjudicationError):
            check(payload(dict(ex, exclusion_kind="because_of_the_limit")))
        with self.assertRaises(adj.AdjudicationError):
            check(payload(ex), v0107=False)

    def test_candidate_updates(self):
        ok = {"candidate_id": "C03", "formal_need_ids": [], "disposition": "not_carried", "reason": "context evidence"}
        rec = check(payload(candidates=[ok]))
        self.assertEqual(rec["candidates"][0]["candidate_id"], "C03")
        for bad in ({"candidate_id": "C03", "formal_need_ids": ["UR01"], "disposition": "not_carried", "reason": "x"},
                    {"candidate_id": "C03", "remove_evidence_ids": ["E9"], "reason": "x"},
                    {"candidate_id": "C99", "disposition": "kept", "reason": "x"},
                    {"candidate_id": "C03", "disposition": "not_carried", "formal_need_ids": []}):
            with self.assertRaises(adj.AdjudicationError, msg=bad):
                check(payload(candidates=[bad]))
        with self.assertRaises(adj.AdjudicationError):  # pointing at a UR that is merged away
            check(payload(*MERGE, candidates=[{"candidate_id": "C03", "formal_need_ids": ["UR02"], "reason": "x"}]))

    def test_merge_re_points_candidates(self):
        rec = check(payload(*MERGE))
        self.assertEqual([(c["candidate_id"], c["formal_need_ids"], c["disposition"]) for c in rec["candidates"]],
                         [("C02", ["UR01"], "merged")])

    def test_added_conflict(self):
        add = {"kind": "interpretation_dispute", "evidence_ids": ["E1"], "description": "S01 vs S09",
               "resolution": "participant_difference", "rationale": "different people"}
        rev = {"need_id": "UR01", "action": "revise", "text": "neutral", "add_conflicts": [add], "rationale": "r"}
        rec = check(payload(rev))
        self.assertEqual(rec["added_conflicts"][0]["conflict_text"], "[interpretation_dispute] UR01 | E1 | S01 vs S09")
        with self.assertRaises(adj.AdjudicationError):  # evidence not cited by the UR
            check(payload(dict(rev, add_conflicts=[dict(add, evidence_ids=["E2"])])))
        with self.assertRaises(adj.AdjudicationError):
            check(payload(dict(rev, add_conflicts=[dict(add, resolution=None)])))

    def test_correct_details(self):
        cd = {"support_type": "inferred", "support_note": "reminders are direct; C10 is an inference",
              "integration_note": "C01 and C02 only"}
        rev = {"need_id": "UR01", "action": "revise", "correct_details": cd, "rationale": "r"}
        rec = check(payload(rev))
        self.assertEqual(rec["needs"][0]["correct_details"], cd)
        for bad in ({"support_type": "certain"}, {"support_note": " "}, {"other": "x"}, {}, "text"):
            with self.subTest(bad), self.assertRaises(adj.AdjudicationError):
                check(payload(dict(rev, correct_details=bad)))
        with self.assertRaises(adj.AdjudicationError):  # only a revise decision of a v0.10.7 run
            check(payload(dict(rev, action="keep")))
        with self.assertRaises(adj.AdjudicationError):
            check(payload(rev), v0107=False)
        # a revise decision with only correct_details is a change; the fidelity check compares the exact values
        rec = check(payload(rev))
        not_applied = adj.check_fidelity(base_env(), base_env(), rec)
        self.assertEqual([m.split()[1] for _, _, m in not_applied],
                         ["ur_details.support_type", "ur_details.support_note", "ur_details.integration_note"])
        applied = base_env()
        applied["ur_details"] = [dict(d, **cd) if d["need_id"] == "UR01" else d for d in applied["ur_details"]]
        self.assertEqual(adj.check_fidelity(base_env(), applied, rec), [])

    def test_projection(self):
        rec = check(payload(*MERGE, {"need_id": "UR03", "action": "exclude", "exclusion_kind": "project_constraint",
                                     "rationale": "r"}))
        pr = adj.projection(base_env(), rec)
        self.assertEqual((pr["before"], pr["after"], pr["within_limit"]), (4, 2, True))
        self.assertEqual(pr["excluded"], [{"need_id": "UR03", "kind": "project_constraint"}])
        self.assertEqual(adj.projection(base_env(), rec, prior_excluded=["UR04"])["after"], 1)


class TestFidelity(unittest.TestCase):
    def setUp(self):
        self.base = base_env()
        self.rec = check(payload(*MERGE))

    def revised(self, **over):
        env = json.loads(json.dumps(self.base))
        env["needs"] = [dict(n, text="merged text", evidence_ids=["E1", "E2"]) if n["need_id"] == "UR01" else n
                        for n in env["needs"] if n["need_id"] != "UR02"]
        for c in env["candidate_needs"]:
            if c["candidate_id"] == "C02":
                c.update(formal_need_ids=["UR01"], disposition="merged")
        env.update(over)
        return env

    def test_correct_application(self):
        env = self.revised()
        self.assertEqual(adj.check_fidelity(self.base, env, self.rec), [])
        self.assertEqual(adj.check_candidates(self.base, env, self.rec), [])

    def test_merged_ur_left_in_place(self):
        env = self.revised()
        env["needs"].append(next(n for n in self.base["needs"] if n["need_id"] == "UR02"))
        self.assertIn("ADJUDICATION_NOT_APPLIED", {c for c, _, _ in adj.check_fidelity(self.base, env, self.rec)})

    def test_target_lost_the_merged_evidence(self):
        env = self.revised()
        env["needs"][0]["evidence_ids"] = ["E1"]
        self.assertIn("ADJUDICATION_NOT_APPLIED", {c for c, _, _ in adj.check_fidelity(self.base, env, self.rec)})

    def test_candidate_not_re_pointed(self):
        env = self.revised(candidate_needs=self.base["candidate_needs"])
        self.assertTrue(adj.check_candidates(self.base, env, self.rec))


class TestPrecheckPure(unittest.TestCase):
    def test_preview(self):
        out = adj.precheck({"g1_adjudication": payload(*MERGE)}, base_env(21), request([LIMIT]), EV, AUTH, v0107=True)
        self.assertTrue(out["valid"], out)
        self.assertEqual((out["projection"]["before"], out["projection"]["after"]), (21, 20))
        self.assertNotIn("UR_LIMIT_EXCEEDED", {f["code"] for f in out["g1_findings_preview"]})
        row = next(r for r in out["preview"] if r["need_id"] == "UR01")
        self.assertEqual(row["after"]["evidence_added"], ["E2"])
        out = adj.precheck(payload(MERGE[0]), base_env(), request([LIMIT]), EV, AUTH, v0107=True)
        self.assertFalse(out["valid"])
        self.assertTrue(out["errors"])

    def test_still_over_the_limit_is_shown_not_hidden(self):
        out = adj.precheck(payload(), base_env(22), request([LIMIT]), EV, AUTH, v0107=True)
        self.assertTrue(out["valid"])
        self.assertFalse(out["projection"]["within_limit"])
        self.assertIn("UR_LIMIT_EXCEEDED", {f["code"] for f in out["g1_findings_preview"]})


# ----------------------------------------------------------------- run flow: targeted G1 revision (test double)
def revise_answer(pk: dict, leave_merged=False) -> dict:
    """A faithful need structurer for revise_needs: applies exactly the person's decisions."""
    prev, human = pk["inputs"]["previous_output"], pk["inputs"]["human_adjudication"]
    self_test = {"needs": human["needs"], "candidates": human.get("candidates") or []}
    base = {"needs": prev["needs"], "candidate_needs": prev["candidate_needs"]}
    absorbed = adj.absorbed_evidence(base, self_test)
    merges = adj.merges_of(self_test)
    decided = {e["need_id"]: e for e in human["needs"]}
    needs = []
    for n in prev["needs"]:
        e = decided.get(n["need_id"])
        if e and e["action"] == "merge" and not leave_merged:
            continue
        if e and e["action"] == "revise":
            exp = adj.expected_need(n, e, absorbed.get(n["need_id"]))
            n = dict(n, **{k: exp[k] for k in ("text", "experience_level", "design_category", "evidence_ids")})
        needs.append(dict(n, status="proposed"))
    cands = {c["candidate_id"]: dict(c) for c in prev["candidate_needs"]}
    for u in self_test["candidates"]:
        exp = adj.expected_candidate(cands[u["candidate_id"]], u)
        cands[u["candidate_id"]].update(exp, reason=u.get("reason"))
    return {"case_id": pk["case_id"], "needs": needs, "uncertainties": [], "conflicts": prev["conflicts"],
            "status": "proposed", "dedup_review": {"performed": True, "merges": [{"from": [m], "into": [t]}
                                                                                 for m, t in merges.items()],
                                                   "splits": [], "note": None},
            "classification_review": [], "candidate_needs": list(cands.values()),
            "ur_details": [dict(d, integration_note=f"merged {[m for m, t in merges.items() if t == d['need_id']]} "
                                                    f"(human decision)")
                           if d["need_id"] in merges.values() else d
                           for d in prev["ur_details"] if d["need_id"] not in merges],
            "limit_note": prev.get("limit_note"),
            "revision_log": [{"need_id": e["need_id"], "applied": True, "note": None} for e in human["needs"]]}


class TestTargetedRunV0107(TmpCase):
    _case, _config, _answer = TestV0107Run._case, TestV0107Run._config, TestV0107Run._answer

    def _to_g1(self, n_urs=21):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(ur_limit_policy="strict_20"), backend=ClaudeCodeTaskBackend())
        packets = []
        for _ in range(10):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            self._answer(st, folder, packets, n_urs=n_urs)
        return case, run, folder

    def _decision(self, req, **kw):
        return dict({"request_id": req["request_id"], "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer",
                     "rationale": "test", "channel": "test"}, **kw)

    def _adjudication(self, req):
        decisions = [
            {"need_id": "UR21", "action": "merge", "merge_into": "UR01", "rationale": "same purpose (test)"},
            {"need_id": "UR01", "action": "revise", "text": "merged UR01 (test)", "rationale": "merged wording"},
            {"need_id": "UR20", "action": "exclude", "exclusion_kind": "project_constraint", "rationale": "cost (test)"}]
        others = [{"issue_id": i["issue_id"], "response": "accept", "rationale": "test"} for i in req["issues"]
                  if i["resolution"] == "open" and i["waivable"] and not adj.subject_urs(i["subject"])
                  and i["code"] != "AGENT_REPORTED_CONFLICT"]
        decided = {"UR21", "UR01", "UR20"}
        for i in req["issues"]:
            for u in adj.subject_urs(i["subject"]):
                if u not in decided:
                    decided.add(u)
                    decisions.append({"need_id": u, "action": "keep", "rationale": "test"})
        return {"needs": decisions, "conflicts": [], "other_issues": others}

    def test_partial_revision_resolves_the_limit_and_keeps_the_trace(self):
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        self.assertIn("UR_LIMIT_EXCEEDED", {i["code"] for i in req["issues"]})
        # pre-check on the gate request: preview only, nothing recorded
        draft = {"g1_adjudication": self._adjudication(req), "partial": False}
        log_before = (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        decisions_before = run.ctx.memory.get("human", case.case_id, "human/decisions")
        pre = run.precheck_adjudication(draft)
        self.assertTrue(pre["valid"], pre)
        self.assertEqual((pre["projection"]["before"], pre["projection"]["after"]), (21, 19))
        self.assertEqual((run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8"), log_before)
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "human/decisions"), decisions_before)
        self.assertEqual(run.requests()[0]["request_id"], req["request_id"])
        # targeted revision: open the adjudication request, then the per-UR decisions
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        areq = run.requests()[0]
        self.assertEqual(areq["kind"], "adjudication")
        run.submit_decision(self._decision(areq, decision="provide_input", payload=draft))
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        (task,) = st["pending_tasks"]
        pk = read_json(task["packet_path"])
        self.assertEqual(pk["task"], "revise_needs")
        self.assertIn("candidate_needs", pk["inputs"]["previous_output"])  # 0.6.1 fix
        self.assertTrue(pk["inputs"]["human_adjudication"]["candidates"])  # merge re-points C21
        Path(pk["output_path"]).write_text(json.dumps(revise_answer(pk), ensure_ascii=False), encoding="utf-8")
        run.advance()
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        codes = {i["code"] for i in g1["issues"]}
        self.assertNotIn("UR_LIMIT_EXCEEDED", codes)
        self.assertEqual([i["code"] for i in g1["issues"] if i["severity"] == "return"], [])
        self.assertFalse(codes & {"ADJUDICATION_FIDELITY_V0107", "ADJUDICATION_NOT_APPLIED", "CANDIDATE_TRACE_INVALID",
                                  "CANDIDATE_TRACE_INCOMPLETE", "UNADJUDICATED_UR_CHANGED"}, codes)
        excl = run.ctx.memory.get("human", case.case_id, "workflow/exclusions")
        self.assertEqual(excl["G1"], ["UR20"])  # the merge is not an exclusion
        env = run.ctx.memory.get("human", case.case_id, "stage1/needs")
        ur01 = next(n for n in env["needs"] if n["need_id"] == "UR01")
        self.assertNotIn("UR21", {n["need_id"] for n in env["needs"]})
        self.assertTrue(set(ur01["evidence_ids"]) >= set(next(n for n in read_json(
            folder / "structured_needs.json"))["evidence_ids"]))
        rec = run.ctx.memory.get("human", case.case_id, "human/G1/adjudication")["adjudication"]
        self.assertEqual(rec["projection"]["after"], 19)

    def test_unfaithful_revision_goes_back_to_the_agent(self):
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        draft = {"g1_adjudication": self._adjudication(req), "partial": False}
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        run.submit_decision(self._decision(run.requests()[0], decision="provide_input", payload=draft))
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        Path(pk["output_path"]).write_text(json.dumps(revise_answer(pk, leave_merged=True), ensure_ascii=False),
                                           encoding="utf-8")
        st = run.advance()
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertIn("ADJUDICATION_NOT_APPLIED", {i["code"] for i in g1["issues"]})
        self.assertEqual(g1["decision"], "return_to_domain_agent")

    def test_still_over_the_limit_keeps_g1_blocked(self):
        case, run, folder = self._to_g1(n_urs=22)
        req = run.requests()[0]
        draft = {"g1_adjudication": self._adjudication(req), "partial": False}  # 22 -> 20? merge+exclude = 20
        draft["g1_adjudication"]["needs"] = [e for e in draft["g1_adjudication"]["needs"] if e["need_id"] != "UR20"]
        draft["g1_adjudication"]["needs"].append({"need_id": "UR20", "action": "keep", "rationale": "test"})
        pre = run.precheck_adjudication(draft)
        self.assertEqual((pre["projection"]["after"], pre["projection"]["within_limit"]), (21, False))
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        run.submit_decision(self._decision(run.requests()[0], decision="provide_input", payload=draft))
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        Path(pk["output_path"]).write_text(json.dumps(revise_answer(pk), ensure_ascii=False), encoding="utf-8")
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_human")
        req2 = run.requests()[0]
        lim = [i for i in req2["issues"] if i["code"] == "UR_LIMIT_EXCEEDED"]
        self.assertEqual((len(lim), lim[0]["waivable"]), (1, False))
        self.assertNotIn("accept", req2["allowed_decisions"])  # only a scope decision or a revision moves G1
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))


if __name__ == "__main__":
    unittest.main()
