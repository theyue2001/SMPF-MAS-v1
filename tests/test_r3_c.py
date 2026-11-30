"""Engine 0.20.1-0.20.4, R3 C (acceptance): defects the live semantic acceptance run found, kept fixed.

1. An R3 config without `semantic_qc` created a B1 run with no quality-checker round at all (R3_03 多代理系統操作規則:
   at least one independent QC round per stage, semantic QC recorded apart from the hard rules). The R3 test helper
   never answered a semantic_qc packet, so B3-B7 never exercised it.
2. With semantic QC on, the G3 QC packet could be blocked by the outbound identifier check: the stage-3 note listed the
   consensus exchange IDs, whose hash digits can read as a long digit sequence (it depends on the hash).
3. After a person's decision recorded with --no-advance, `next-actions` listed nothing for a running run, so a
   dispatcher that follows the loop strictly stopped (it now lists `advance`).
4. A person's request_revision re-ran the whole stage without an R04 scope: the live need structurer renumbered every
   UR and changed a core status the decision had not named, and the Gate adopted it. Now a same-stage return that
   names issue_ids is bound to their items, and the Gate refuses changes outside them.
5. A scoped revision packet (person's or automatic return) carried the scope but not the bound base output, so the live
   need structurer could not keep the other items unchanged and wrote nothing; the base now travels as previous_output.
6. The audit mirror path was recomputed from the calling engine copy's environment: the person-side consensus import
   ran with the repository engine on a run created inside a package, opened a second mirror elsewhere, and the next
   check marked the run PROVENANCE_COMPROMISED although no output had changed. The path recorded at creation is used.
Everything runs the real engine on the synthetic case with the R3 engineering config.
"""
import json
import unittest
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.evidence import pii_flags
from smpf_mas.workflow import validate_config

from tests.test_r3_b3 import _DROP, r3cfg
from tests.test_r3_b7 import Base


class SemanticQcRequired(unittest.TestCase):
    def test_r3_config_without_semantic_qc_is_refused(self):
        for value in (_DROP, False):
            with self.assertRaises(ValueError) as cm:
                validate_config(r3cfg(semantic_qc=value))
            self.assertIn("R3 needs semantic_qc true", str(cm.exception))
        for value in (None, "yes"):  # the config schema already refuses a non-boolean
            with self.assertRaises(ValueError):
                validate_config(r3cfg(semantic_qc=value))
        validate_config(r3cfg())  # the engineering config carries it


class LiveDefectsStayFixed(Base):
    def test_b1_has_a_qc_round_at_g1_g2_g3_and_no_packet_is_blocked(self):
        folder = self.folder()
        b1, st = self.complete_b1(folder)
        self.assertEqual(st["status"], "completed", st)
        ev = self.events(b1)
        qc_gates = {e.get("gate_id") or (e.get("details") or {}).get("gate_id") for e in ev
                    if e["event_type"] == "agent_task_pending" and (e.get("details") or {}).get("task") == "semantic_qc"}
        qc_gates |= {json.loads(p.read_text(encoding="utf-8"))["inputs"]["gate_id"]
                     for p in (b1.run_dir / "agent_tasks").glob("quality_checker__semantic_qc__*/task.json")}
        self.assertLessEqual({"G1", "G2", "G3"}, qc_gates)
        blocked = [e for e in ev if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])
        soc = b1.ctx.memory.view("human").get("stage3/soc")
        note = " ".join(soc["uncertainties"])
        self.assertNotIn("XSIM-", note)
        self.assertEqual(pii_flags(note), [])
        self.assertTrue(any(e["event_type"] == "user_consensus_applied" and (e.get("details") or {}).get("sources")
                            for e in ev))  # the exchange IDs stay in the log
        b1.close()

    def test_a_no_packet_is_blocked(self):
        folder = self.folder()
        a = self.new_a(folder)
        res = self.drive_a(a, folder)
        self.assertEqual(res["status"], "completed", res)
        blocked = [e for e in self.events(a) if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])


    def test_a_running_run_after_a_decision_lists_advance(self):
        from smpf_mas.runs import next_actions

        def flag(task, out):
            if task == "structure_needs":
                out["needs"][0]["status"] = "needs_review"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=flag)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G1"), st)
        req = b1.requests()[0]
        b1.submit_decision({"request_id": req["request_id"], "decision": "accept", "reviewer_id": "t",
                            "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                            "issue_ids": [i["issue_id"] for i in req["issues"] if i["waivable"]]})
        run_dir = b1.run_dir
        b1.close()
        na = next_actions(run_dir)
        self.assertEqual(na["status"], "running")
        self.assertEqual([a["type"] for a in na["actions"]], ["advance"])


    def test_a_persons_return_is_bound_to_the_issues_it_names(self):
        state = {"n": 0}

        def edit(task, out):
            if task != "structure_needs":
                return
            state["n"] += 1
            if state["n"] == 1:
                out["needs"][1]["status"] = "needs_review"  # UR02: the person returns it
            elif state["n"] == 2:  # the re-run also rewrites UR01: outside the person's scope
                out["needs"][0]["text"] += "（改寫）"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G1"), st)
        req = b1.requests()[0]
        named = [i["issue_id"] for i in req["issues"] if i["subject"] == "UR02"]
        self.assertTrue(named)
        base = {"request_id": req["request_id"], "decision": "request_revision", "reviewer_id": "t",
                "reviewer_role": "synthetic_test_reviewer", "rationale": "fix UR02 only", "channel": "test"}
        with self.assertRaisesRegex(Exception, "not issues of request"):
            b1.submit_decision(dict(base, issue_ids=["no-such-issue"]))
        b1.submit_decision(dict(base, issue_ids=named))
        bound = [e for e in self.events(b1, "r3_revision_scope_bound")]
        self.assertEqual(bound[-1]["details"]["allowed_items"], ["UR02"])
        st = self.pump_b1(b1, folder, edit=edit, rounds=4)
        packets = [json.loads((p / "task.json").read_text(encoding="utf-8"))
                   for p in (b1.run_dir / "agent_tasks").iterdir()]
        scoped = sorted((p for p in packets if p["task"] == "structure_needs" and "revision_scope" in p["inputs"]),
                        key=lambda p: (p["attempt"], p["created_at"]))
        self.assertTrue(scoped)
        self.assertEqual(scoped[0]["inputs"]["revision_scope"]["allowed_items"], ["UR02"])
        base = b1.ctx.memory.get("human", case.case_id, "stage1/needs", 1)
        prev = scoped[0]["inputs"]["previous_output"]  # the bound base travels with the packet, without stamps
        self.assertEqual([n["need_id"] for n in prev["needs"]], [n["need_id"] for n in base["needs"]])
        self.assertFalse({"r3_revision_scope", "r3_deep_review", "targeted_revision"} & set(prev))
        self.assertNotIn("content_sha256", json.dumps(scoped[0]["inputs"]))
        self.assertFalse([p for p in packets if p["task"] == "context_analysis" and p["attempt"] > 1])
        g1 = b1.ctx.memory.get("human", case.case_id, "gate/G1/report")
        oos = [(i["subject"], i["severity"], i["waivable"]) for i in g1["issues"]
               if i["code"] == "R3_REVISION_OUT_OF_SCOPE"]
        self.assertEqual(oos, [("UR01", "return", False)])
        b1.close()

    def test_a_return_without_issue_ids_stays_a_whole_stage_revision(self):
        def flag(task, out):
            if task == "structure_needs":
                out["needs"][1]["status"] = "needs_review"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=flag)
        req = b1.requests()[0]
        b1.submit_decision({"request_id": req["request_id"], "decision": "request_revision", "reviewer_id": "t",
                            "reviewer_role": "synthetic_test_reviewer", "rationale": "redo", "channel": "test"})
        self.assertEqual(self.events(b1, "r3_revision_scope_bound"), [])
        b1.close()


    def test_the_mirror_recorded_at_creation_is_used_whoever_calls(self):
        import os
        import tempfile
        from smpf_mas import control
        from smpf_mas.runs import open_run
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, rounds=3)  # some packets consumed under the first audit root
        run_dir = b1.run_dir
        with control.RunControl(run_dir, read_only=True) as rc:
            first = rc.mirror().path
        b1.close()
        self.assertTrue(first.is_file())
        old = os.environ.get("SMPF_AUDIT_ROOT")
        other = tempfile.mkdtemp(prefix="smpf_other_audit_")
        os.environ["SMPF_AUDIT_ROOT"] = other  # another engine copy / terminal with a different audit root
        try:
            run = open_run(run_dir)
            for _ in range(10):
                st = run.advance()
                if st["status"] == "waiting_user_rating":
                    from tests.r3_helpers import fill_consensus
                    fill_consensus(run)
                    continue
                if st["status"] != "awaiting_agent":
                    break
                for t in st["pending_tasks"]:
                    from tests.helpers import submit_output
                    from tests.r3_helpers import answer
                    pk = json.loads(open(t["packet_path"], encoding="utf-8").read())
                    submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
            run.close()
            res = control.verify_run(run_dir)
            self.assertEqual(res["problems"], [], res)
            self.assertFalse(any(Path(other).rglob("*_mirror.jsonl")))  # nothing written to the other root
            with control.RunControl(run_dir, read_only=True) as rc:
                self.assertEqual(rc.mirror().path, first)
        finally:
            if old is None:
                os.environ.pop("SMPF_AUDIT_ROOT", None)
            else:
                os.environ["SMPF_AUDIT_ROOT"] = old


def _with_pairs():
    """Three DRs; DR01~DR02 has a conflict entry and a roof entry."""
    import copy
    from tests.test_r3_b5 import stage2
    env = stage2()
    dr3 = copy.deepcopy(env["requirements"][1])
    dr3["requirement_id"] = "DR03"
    env["requirements"].append(dr3)
    env["dr_conflicts"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "context": "夜間", "relation_type":
                            "conflict", "severity": "medium", "severity_rationale": "r", "evidence_ids": ["E1"],
                            "counterevidence_ids": [], "mitigation": "分時段", "alternatives": [], "residual_risk": None}]
    env["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_negative", "note": "n"}]
    return env


class PairRecordsAndNotAdoptedR04(unittest.TestCase):
    """Engine 0.20.5 (live build5, G2): a pair's records are their own item; an out-of-scope change is never adopted."""

    def test_a_pair_record_follows_an_allowed_dr_but_never_opens_the_other_dr(self):
        import copy
        from smpf_mas import r3_lifecycle as lc
        base = _with_pairs()
        scope = lc.scope_of("stage2", base, 1, [{"code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "subject": "DR01"}], {})
        self.assertIn("PAIR:DR01~DR02", scope["dependent_items"])
        new = copy.deepcopy(base)
        new["dr_conflicts"][0]["mitigation"] = "條件式：只在白天發聲"   # the allowed DR's conflict with DR02
        self.assertEqual(lc.changed_items("stage2", base, new), ["PAIR:DR01~DR02"])  # not DR02 itself
        self.assertEqual(lc.scope_violations("stage2", base, new, scope), [])
        added = copy.deepcopy(new)
        added["dr_conflicts"].append(dict(new["dr_conflicts"][0], requirement_a="DR01", requirement_b="DR03"))
        self.assertEqual(lc.scope_violations("stage2", base, added, scope), [])  # a new pair of the allowed DR
        other = copy.deepcopy(new)
        other["dr_conflicts"].append(dict(new["dr_conflicts"][0], requirement_a="DR02", requirement_b="DR03"))
        other["requirements"][1]["requirement_text"] = "改寫"
        self.assertEqual(lc.scope_violations("stage2", base, other, scope), ["DR02", "PAIR:DR02~DR03"])
        off = lc.scope_of("stage2", base, 1, [{"code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "subject": "DR01"}],
                          {"r3_candidate_params": {"scope_dependency_authorised": False}})
        self.assertEqual(lc.scope_violations("stage2", base, new, off), ["PAIR:DR01~DR02"])  # strict without the rule
        # D04 progress on a DR issue still sees its pair records (they were part of the DR before 0.20.5)
        self.assertNotEqual(lc.subject_hash("stage2", "DR01", base), lc.subject_hash("stage2", "DR01", new))
        self.assertEqual(lc.subject_hash("stage2", "DR03", base), lc.subject_hash("stage2", "DR03", new))

    def test_after_an_out_of_scope_finding_the_return_stays_on_the_adopted_base(self):
        import copy
        from smpf_mas import r3_lifecycle as lc
        v1 = _with_pairs()
        s1 = lc.scope_of("stage2", v1, 1, [{"code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "subject": "DR01"}], {})
        v2 = copy.deepcopy(v1)
        v2["requirements"][0]["requirement_text"] = "條件式提醒"   # in scope
        v2["requirements"][1]["requirement_text"] = "改寫"         # DR02: outside
        v2["r3_revision_scope"] = s1
        found = lc.scope_findings("stage2", v1, v2, s1)
        self.assertEqual([(f[0], f[2]) for f in found], [("R3_REVISION_OUT_OF_SCOPE", "DR02")])
        ret = [{"code": f[0], "subject": f[2]} for f in found]
        store = {1: v1, 2: v2}
        s2 = lc.return_scope("stage2", v2, 2, ret, {}, lambda k, v: store[v])
        self.assertEqual(s2["base_ref"], s1["base_ref"])  # v1, with its bound hash
        self.assertEqual(s2["allowed_items"], ["DR01"])
        self.assertEqual(s2["not_adopted"], {"version": 2, "items": ["DR02"]})
        self.assertEqual(lc.packet_scope(s2)["not_adopted_items"], ["DR02"])
        self.assertIn("stage2:R3_ASSUMPTION_MATERIAL_UNRESOLVED:DR01", s2["issue_keys"])
        v3 = copy.deepcopy(v2)                                   # the refused change handed back unchanged
        v3["r3_revision_scope"] = s2
        self.assertEqual(lc.scope_violations("stage2", v1, v3, s2), ["DR02"])  # still refused, not laundered
        old = lc.scope_of("stage2", v2, 2, ret, {})               # what 0.20.4 bound: the refused output as base
        self.assertEqual(lc.scope_violations("stage2", v2, v3, old), [])
        # a person who names the refused item authorises it (R04: a person authorises an expansion)
        s_person = lc.return_scope("stage2", v2, 2, ret, {}, lambda k, v: store[v], authorised=("DR02",))
        self.assertEqual((s_person["base_ref"]["version"], s_person["allowed_items"], s_person["not_adopted"]["items"]),
                         (1, ["DR01", "DR02"], []))
        # no refused change, or an output not produced under a scope: the ordinary scope on the current output
        self.assertEqual(lc.return_scope("stage2", v1, 1, [{"code": "X", "subject": "DR03"}], {}, store.get),
                         lc.scope_of("stage2", v1, 1, [{"code": "X", "subject": "DR03"}], {}))

    def test_rules_tell_a_b1_agent_what_a_revision_scope_means(self):
        from smpf_mas.agents.backends import _rules_section
        for task in ("structure_needs", "translate_qfd"):
            text = _rules_section(task, "rules_r3.md")
            self.assertIn("A return bound to a revision scope (R04; condition B1", text)
            self.assertIn("not_adopted_items", text)
        self.assertIn("PAIR:<DRa>~<DRb>", _rules_section("translate_qfd", "rules_r3.md"))


class PreviousOutputInContractForm(Base):
    """Engine 0.20.6 (live build6, G2): the base a scoped return or A's self-revision asks the agent to copy is in the
    output-contract form, so copying it verbatim passes the output schema."""

    def test_contract_form_turns_the_stored_forms_back(self):
        from smpf_mas.agents.domain import contract_form
        stored = {"conflicts": ["[evidence_contradiction] UR01+UR02 | E1,E3 | 兩人偏好相反"],
                  "roof_screening": [{"pair": "DR01~DR02", "screen": "no_flag", "note": None, "pair_id": "x",
                                      "screen_rule_version": "v", "screened_at": "t"}],
                  "r3_revision_scope": {"allowed_items": ["DR01"]}, "requirements": []}
        out = contract_form(stored)
        self.assertEqual(out["conflicts"], [{"kind": "evidence_contradiction", "description": "兩人偏好相反",
                                             "evidence_ids": ["E1", "E3"], "subjects": ["UR01", "UR02"]}])
        self.assertEqual(out["roof_screening"], [{"pair": "DR01~DR02", "screen": "no_flag", "note": None}])
        self.assertNotIn("r3_revision_scope", out)
        self.assertEqual(stored["conflicts"][0][:4], "[evi")  # the stored output itself is untouched

    def test_a_scoped_packet_carries_conflicts_as_objects(self):
        state = {"n": 0}

        def edit(task, out):
            if task != "structure_needs":
                return
            state["n"] += 1
            out.setdefault("conflicts", []).append({"kind": "evidence_contradiction", "description": "偏好相反",
                                                     "evidence_ids": sorted({out["needs"][0]["evidence_ids"][0],
                                                                             out["needs"][1]["evidence_ids"][0]}),
                                                     "subjects": ["UR01", "UR02"]})
            if state["n"] == 1:
                for x in out["evidence_links"]:
                    if x["target_id"] == "UR02":
                        x["role"] = "counterevidence"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        self.pump_b1(b1, folder, edit=edit, rounds=3)
        stored = b1.ctx.memory.get("human", case.case_id, "stage1/needs", 1)
        self.assertTrue(stored["conflicts"] and all(isinstance(c, str) for c in stored["conflicts"]))
        packets = [json.loads((p / "task.json").read_text(encoding="utf-8"))
                   for p in (b1.run_dir / "agent_tasks").iterdir()]
        scoped = [p for p in packets if p["task"] == "structure_needs" and "revision_scope" in p["inputs"]]
        self.assertTrue(scoped)
        prev = scoped[0]["inputs"]["previous_output"]
        self.assertTrue(prev["conflicts"] and all(isinstance(c, dict) for c in prev["conflicts"]))
        b1.close()


class NotAdoptedLive(Base):
    def test_a_refused_change_handed_back_unchanged_is_refused_again(self):
        state = {"n": 0}

        def edit(task, out):
            if task != "structure_needs":
                return
            state["n"] += 1
            if state["n"] == 1:
                for x in out["evidence_links"]:
                    if x["target_id"] == "UR02":
                        x["role"] = "counterevidence"      # G1 returns UR02
            elif state["n"] in (2, 3):
                out["needs"][0]["text"] += "（改寫）"       # UR01: outside the scope, handed back twice
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit, rounds=6)
        reports = [b1.ctx.memory.get("human", case.case_id, "gate/G1/report", v) for v in range(1, 10)]
        reports = [r for r in reports if r]
        by_input = {r["input_refs"]["needs"]["version"]: r for r in reports if (r.get("input_refs") or {}).get("needs")}
        self.assertIn(3, by_input, st)
        oos3 = [i["subject"] for i in by_input[3]["issues"] if i["code"] == "R3_REVISION_OUT_OF_SCOPE"]
        self.assertEqual(oos3, ["UR01"])  # 0.20.4 bound the third answer to v2 and adopted the rewrite
        packets = [json.loads((p / "task.json").read_text(encoding="utf-8"))
                   for p in (b1.run_dir / "agent_tasks").iterdir()]
        scoped = sorted((p for p in packets if p["task"] == "structure_needs" and "revision_scope" in p["inputs"]),
                        key=lambda p: (p["attempt"], p["created_at"]))
        self.assertGreaterEqual(len(scoped), 2)
        self.assertEqual({p["inputs"]["revision_scope"]["base_ref"]["version"] for p in scoped}, {1})
        self.assertEqual(scoped[1]["inputs"]["revision_scope"]["not_adopted_items"], ["UR01"])
        self.assertNotIn("（改寫）", scoped[1]["inputs"]["previous_output"]["needs"][0]["text"])
        st = self.pump_b1(b1, folder, edit=edit)  # the fourth answer keeps UR01 as in the base
        while st["status"] == "awaiting_human" and b1.requests()[0]["gate_id"] == "G1":
            review_until_blocked(b1, case, max_rounds=5)
            st = self.pump_b1(b1, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "G2"), st)
        approved = b1.ctx.memory.get("human", case.case_id, "stage1/needs")
        self.assertNotIn("（改寫）", approved["needs"][0]["text"])
        b1.close()


if __name__ == "__main__":
    unittest.main()
