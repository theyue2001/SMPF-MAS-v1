"""P4 (RD-R3-SIMSHEET2-20261201, plan pilot_testing/R3_SIMSHEET2_REHEARSAL_20261201/P4_PLAN.md): every simulated-value
entry point on a run CREATED as FORMAL R3.

A FORMAL R3 run cannot be created while the R3 candidate rules are unfrozen, so these refusals were tested before only
at function level or with the config switched to FORMAL in memory. Here `r3_audit.RULESET_STATUS` is "frozen" inside
the test process only (the shipped constant is untouched); the case is synthetic; the person decisions that move the
gates are unit-test fixtures (role researcher, channel test), not anyone's decision. Set P4_OUT=<file> to write the
probe results as JSON (evidence)."""
import copy
import hashlib
import json
import os
import unittest
from unittest import mock

from smpf_mas import consensus, itemhash, r3_audit, r3_export, safety_review, sandbox
from smpf_mas import sandbox_simulated_importance as sim_k
from smpf_mas import sandbox_simulated_soc as sim_soc
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import now_iso, read_json
from smpf_mas.workflow import DecisionError
from tests.helpers import SYN, TmpCase, submit_output
from tests.r3_helpers import answer, waiting
from tests.test_r3_b3 import r3cfg

PERSON = {"reviewer_id": "unit-test-person", "reviewer_role": "researcher", "channel": "test"}
AUTH = "unit test: no authorization exists for a FORMAL run"


def formal_r3_config() -> dict:
    cfg = r3cfg()
    cfg.update(config_id="TEST-FORMAL-R3-P4", frozen=True, synthetic_test_only=False, evaluation_mode="FORMAL",
               formal_evaluation=True)
    cfg["soc_weights_approval"] = dict(cfg["soc_weights_approval"], decision_id="TEST-P4-W", approved_by_role="researcher",
                                       approved_by="unit-test", approved_at="test", provenance="preregistered",
                                       note="unit-test fixture; not a research approval")
    cfg["ranking_policy_registration"] = dict(cfg["ranking_policy_registration"], registration_id="TEST-P4-REG",
                                              registered_by_role="researcher", registered_by="unit-test",
                                              registered_at="test")
    return cfg


class _FormalHelpers:
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(r3_audit, "RULESET_STATUS", "frozen")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.results = {}

    def tearDown(self):
        out = os.environ.get("P4_OUT")
        if out and self.results:
            with open(out, "w", encoding="utf-8") as fh:
                json.dump(self.results, fh, ensure_ascii=False, indent=1)
        super().tearDown()

    def record(self, key, refused: bool, detail):
        self.results[key] = {"result": "REFUSED" if refused else "ACCEPTED", "detail": str(detail)[:600]}

    def folder(self):
        def edit(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_formal_p4", edit)

    def pump(self, run, folder, edit=None):
        for _ in range(40):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def try_decision(self, run, key, role, channel, extra=None):
        req = run.requests()[0]
        before = (req["request_id"], req["status"])
        dec = {"request_id": req["request_id"], "decision": "accept", "reviewer_id": "probe", "reviewer_role": role,
               "channel": channel, "rationale": "P4 probe",
               "issue_ids": [i["issue_id"] for i in req["issues"] if i["waivable"]]}
        dec.update(extra or {})
        try:
            run.submit_decision(dec)
            self.record(key, False, "decision stored")
        except (DecisionError, ValueError) as exc:
            self.record(key, True, exc)
        after = run.requests()[0] if run.requests() else None
        self.results[key]["request_unchanged"] = before == ((after["request_id"], after["status"]) if after else None)

    def accept_as_person(self, run):
        req = run.requests()[0]
        waivable = [i["issue_id"] for i in req["issues"] if i["waivable"]]
        self.assertEqual(len(waivable), len(req["issues"]), f"non-waivable issues at {req['gate_id']}: "
                         f"{[i['code'] for i in req['issues'] if not i['waivable']]}")
        run.submit_decision(dict(PERSON, request_id=req["request_id"], decision="accept", issue_ids=waivable,
                                 rationale="unit-test fixture acceptance (synthetic case)"))



class FormalR3EntryAudit(_FormalHelpers, TmpCase):
    """The P4 audit of the entry points while the engine's item-hash method is a DRAFT. Since the 2026-12-09 method
    freeze (RD-R3-ITEMHASH-FREEZE-20261209) the shipped METHOD_ID is frozen, so this class puts the legacy draft id
    back inside the test process only; it keeps proving V-06 (a draft method is refused in FORMAL)."""

    def test_every_simulated_entry_point_is_refused_on_a_formal_r3_run(self):
        patcher = mock.patch.object(itemhash, "METHOD_ID", itemhash.LEGACY_DRAFT_METHOD_ID)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = self.folder()

        def tag_one_dr(task, out):  # fixtures (as in tests/test_r3_c.py and test_r3_b6.py): UR01 flagged for review
            if task == "structure_needs":  # opens a G1 request; DR02 carries a privacy tag for the safety-review path
                out["needs"][0]["status"] = "needs_review"
            if task == "translate_qfd":
                out["mandatory_review_tags"] = [{"requirement_id": "DR02", "category": "privacy", "note": "synthetic"}]
        case, run = self.mas(folder, config=formal_r3_config(), backend=ClaudeCodeTaskBackend())
        self.assertEqual(run.ctx.config["evaluation_mode"], "FORMAL")
        st = self.pump(run, folder, tag_one_dr)
        self.assertEqual(st["status"], "awaiting_human", st)
        self.assertEqual(run.requests()[0]["gate_id"], "G1")

        # P4-1 / P4-2: simulated and synthetic gate decisions
        self.try_decision(run, "P4-1_G1_simulated_role", "simulated_researcher", "test")
        self.try_decision(run, "P4-2_G1_synthetic_test_reviewer", "synthetic_test_reviewer", "synthetic_script")
        # P4-5 (at G1): k / SOC as decision input
        for key in ("importance_records", "importance_review", "soc_rating_review"):
            try:
                run._validate_inputs({key: []}, {"reviewer_role": "researcher", "decided_at": "t"})
                self.record(f"P4-5_input_{key}@G1", False, "accepted")
            except DecisionError as exc:
                self.record(f"P4-5_input_{key}@G1", True, exc)

        # control: a unit-test person moves G1 (and any further G1 rounds)
        if not run.requests():  # a probe above was accepted and closed the request: continue from there
            st = self.pump(run, folder, tag_one_dr)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.accept_as_person(run)
            st = self.pump(run, folder, tag_one_dr)
        self.results["control_G1_person_accept"] = {"result": "PASSED_G1", "detail": f"{st['status']} {st['phase']}"}
        self.assertEqual(st["status"], "waiting_user_rating", st)
        w = waiting(run)
        self.assertEqual(w["step"], 5)
        x01_path = run.run_dir / w["export"]
        x01_bytes = x01_path.read_bytes()
        x01 = json.loads(x01_bytes)
        self.assertEqual(x01["evaluation_mode"], "FORMAL")
        sha = hashlib.sha256(x01_bytes).hexdigest()
        imports_before = consensus._imports(run.ctx.memory.view("human"))

        # P4-3: the registered generator
        try:
            consensus.simulate_file(run.ctx, run.run_dir, 5, 808, now_iso())
            self.record("P4-3_consensus_simulate", False, "file written")
        except consensus.ConsensusError as exc:
            self.record("P4-3_consensus_simulate", True, exc)

        pres = {"session_id": "UNIT-TEST-SESSION", "position_in_session": 1, "order_scheme_id": "unit-test",
                "version_order_draw": "unit-test", "item_order": [it["need_id"] for it in x01["items"]],
                "item_order_seed": "unit-test"}  # DEC-11 record shape (schema r3x02); fixture values
        kw = dict(exchange_id="XSIM-P4-0001", created_at=now_iso(), confirmed={},
                  source_versions={"system": "smpf_mas_engine", "system_version": "p4"})
        dev = consensus.simulate_response(5, dict(x01, evaluation_mode="DEVELOPMENT"), sha, seed=5703, **kw)

        def try_import(key, doc):
            p = self.tmp / f"{key}.json"
            p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            try:
                res = consensus.import_file(run.ctx, run.run_dir, p, "unit-test-person", now_iso())
                self.record(key, False, res)
            except consensus.ConsensusError as exc:
                self.record(key, True, exc)
            self.assertEqual(consensus._imports(run.ctx.memory.view("human")), imports_before, key)

        # P4-4: development / simulated files (the generator's own file; a website DEVELOPMENT export looks the same)
        try_import("P4-4a_dev_generator_file", dev)
        try_import("P4-4b_formal_label_but_simulated", dict(copy.deepcopy(dev), evaluation_mode="FORMAL",
                                                             presentation=pres))
        # control: FORMAL, not simulated, presentation present -> only the RG04 item-hash freeze may object
        human = copy.deepcopy(dev)
        human.update(exchange_id="XW-P4-0001", evaluation_mode="FORMAL", contains_simulated=False,
                     rater_group_id="UNIT-TEST-GROUP", note="unit-test fixture; not a user consensus",
                     presentation=pres)
        for r in human["records"]:
            r["confirmed_by"] = "unit-test-person"
        probs = consensus.validate_response(5, x01, sha, human, run_mode="FORMAL", confirmed={}, neutral_seen=set())
        self.results["control_formal_file_problems"] = {"result": "ONLY_RG04" if probs and all(
            "item hash method" in p for p in probs) else ("NONE" if not probs else "OTHER"), "detail": probs}
        try_import("control_formal_file_import", human)
        # P4-9: the same file claiming a non-draft hash method (the item hashes are unchanged)
        claim = copy.deepcopy(human)
        claim["exchange_id"] = "XW-P4-0002"
        claim["hash_conventions"] = dict(claim["hash_conventions"], item_hash_method="SMPF-ITEMHASH-1")
        try_import("P4-9_claims_frozen_hash_method", claim)

        # P4-5 (at Step 5)
        try:
            run._validate_inputs({"importance_records": []}, {"reviewer_role": "researcher", "decided_at": "t"})
            self.record("P4-5_input_importance_records@step5", False, "accepted")
        except DecisionError as exc:
            self.record("P4-5_input_importance_records@step5", True, exc)

        # P4-6: simulated safety review on the tagged DR
        subj = safety_review.subjects(run.ctx.memory.view("human"), "B1")
        if subj:
            s = subj[0]
            try:
                safety_review.submit(run.ctx, "B1", s["requirement_id"], s["category"], "pass", "probe",
                                     "simulated_researcher", "P4 probe", [], now_iso(), simulated_authorization=AUTH)
                self.record("P4-6_simulated_safety_review", False, "stored")
            except safety_review.SafetyReviewError as exc:
                self.record("P4-6_simulated_safety_review", True, exc)
            self.assertFalse(run.ctx.memory.view("human").get(safety_review.REVIEW_KEY))
        else:
            self.results["P4-6_simulated_safety_review"] = {"result": "NOT_REACHED", "detail": "no tagged DR"}

        # P4-7: sandbox simulators pointed at the formal run
        for key, fn, kwargs in (("P4-7a_pilot_simulate_k", sim_k.apply, {"fallback_seed": 1}),
                                ("P4-7b_pilot_simulate_soc", sim_soc.apply, {"seed": 808})):
            try:
                fn(run.run_dir, decision_id="P4-PROBE", approved_by="probe", purpose="P4 probe",
                   approver_role="simulated_researcher", **kwargs)
                self.record(key, False, "applied")
            except (sandbox.SandboxError, ValueError) as exc:
                self.record(key, True, exc)

        # P4-8: G2 needs an imported Step 5 consensus, which FORMAL refuses until RG04 is frozen
        self.results["P4-8_G2_simulated_decision"] = {"result": "NOT_REACHED",
                                                      "detail": "Step 5 FORMAL import waits for the RG04 freeze"}
        self.assertEqual(waiting(run)["step"], 5)

        refused_expected = [k for k in self.results if k.startswith("P4-") and k != "P4-8_G2_simulated_decision"
                            and self.results[k]["result"] != "NOT_REACHED"]
        accepted = [k for k in refused_expected if self.results[k]["result"] != "REFUSED"]
        self.assertEqual(accepted, [], {k: self.results[k] for k in accepted})
        self.assertEqual(self.results["control_formal_file_problems"]["result"], "ONLY_RG04")



class FormalR3FromG2(_FormalHelpers, TmpCase):
    """P4b (plan pilot_testing/R3_PRE_FORMAL_ACCEPTANCE_20261201/P4b_PLAN.md): the entry points P4 could not reach.
    The item-hash method is also renamed to a non-draft id inside the test process only (the hash algorithm is
    unchanged), so a FORMAL consensus import is possible and the run reaches G2, Step 10, G3 and G4."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(itemhash, "METHOD_ID", "SMPF-ITEMHASH-1-TESTFROZEN")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.trail = []

    def formal_file(self, run, step, seed, exchange_id, **over):
        """Unit-test fixture answering the open pending list: FORMAL, not simulated, presentation record present.
        The integers come from the seeded generator; they are fixture values, not a user consensus."""
        w = waiting(run)
        raw = (run.run_dir / w["export"]).read_bytes()
        pending = json.loads(raw)
        spec = consensus.STEPS[step]
        doc = consensus.simulate_response(step, dict(pending, evaluation_mode="DEVELOPMENT"),
                                          hashlib.sha256(raw).hexdigest(), seed=seed, exchange_id=exchange_id,
                                          created_at=now_iso(), confirmed={},
                                          source_versions={"system": "evaluation_website", "system_version": "unit-test-p4b"})
        doc.update(evaluation_mode="FORMAL", contains_simulated=False, rater_group_id="UNIT-TEST-GROUP",
                   note="unit-test fixture; not a user consensus",
                   presentation={"session_id": "UNIT-TEST-SESSION", "position_in_session": 1,
                                 "order_scheme_id": "unit-test", "version_order_draw": "unit-test",
                                 "item_order": [it[spec["id"]] for it in pending["items"]],
                                 "item_order_seed": "unit-test"})
        for r in doc["records"]:
            r["confirmed_by"] = "unit-test-person"
        doc.update(over)
        return pending, raw, doc

    def import_doc(self, run, key, doc, expect_refused=True):
        before = consensus._imports(run.ctx.memory.view("human"))
        path = self.tmp / f"{key}.json"
        path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        try:
            res = consensus.import_file(run.ctx, run.run_dir, path, "unit-test-person", now_iso())
            if expect_refused:
                self.record(key, False, res)
            return res
        except consensus.ConsensusError as exc:
            if expect_refused:
                self.record(key, True, exc)
                self.assertEqual(consensus._imports(run.ctx.memory.view("human")), before, key)
                return None
            raise

    def gate_probes(self, run, gate):
        self.try_decision(run, f"{gate}-simulated_role", "simulated_researcher", "test")
        self.try_decision(run, f"{gate}-synthetic_test_reviewer", "synthetic_test_reviewer", "synthetic_script")
        for key in ("importance_records", "soc_rating_review"):
            try:
                run._validate_inputs({key: []}, {"reviewer_role": "researcher", "decided_at": "t"})
                self.record(f"{gate}-input_{key}", False, "accepted")
            except DecisionError as exc:
                self.record(f"{gate}-input_{key}", True, exc)
        subj = safety_review.subjects(run.ctx.memory.view("human"), "B1")
        if subj:
            s0 = subj[0]
            try:
                safety_review.submit(run.ctx, "B1", s0["requirement_id"], s0["category"], "pass", "probe",
                                     "simulated_researcher", "P4b probe", [], now_iso(), simulated_authorization=AUTH)
                self.record(f"{gate}-simulated_safety_review", False, "stored")
            except safety_review.SafetyReviewError as exc:
                self.record(f"{gate}-simulated_safety_review", True, exc)

    def test_simulated_entry_points_from_g2_on(self):
        folder = self.folder()

        def edit(task, out):  # fixtures: UR01 and the first DR flagged for review (G1 / G2 requests); DR02 privacy tag
            if task == "structure_needs":
                out["needs"][0]["status"] = "needs_review"
            if task == "translate_qfd":
                out["mandatory_review_tags"] = [{"requirement_id": "DR02", "category": "privacy", "note": "synthetic"}]
                out["requirements"][0]["status"] = "needs_review"
        case, run = self.mas(folder, config=formal_r3_config(), backend=ClaudeCodeTaskBackend())
        st = self.pump(run, folder, edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            self.accept_as_person(run)
            st = self.pump(run, folder, edit)
        self.assertEqual((st["status"], waiting(run)["step"]), ("waiting_user_rating", 5), st)
        pending, _, doc = self.formal_file(run, 5, 5801, "XW-P4B-S5-0001")
        self.assertEqual(pending["hash_conventions"]["item_hash_method"], "SMPF-ITEMHASH-1-TESTFROZEN")
        res = self.import_doc(run, "control_step5_formal_import", doc, expect_refused=False)
        self.results["control_step5_formal_import"] = {"result": res["status"], "detail": str(res)[:300]}
        st = self.pump(run, folder, edit)
        probed = set()
        for _ in range(20):
            self.trail.append(f"{st['status']} {st.get('phase')}")
            if st["status"] == "awaiting_human":
                req = run.requests()[0]
                gate = req["gate_id"]
                if gate not in probed:
                    probed.add(gate)
                    self.gate_probes(run, gate)
                subj = safety_review.subjects(run.ctx.memory.view("human"), "B1")
                if gate == "G4" and subj and not run.ctx.memory.view("human").get(safety_review.REVIEW_KEY):
                    for s0 in subj:  # fixture: a unit-test person's review, the only kind FORMAL accepts
                        safety_review.submit(run.ctx, "B1", s0["requirement_id"], s0["category"], "pass",
                                             "unit-test-person", "researcher", "unit-test fixture", [], now_iso())
                    self.results["control_G4_person_safety_review"] = {"result": "RECORDED", "detail": len(subj)}
                    st = self.pump(run, folder, edit)
                    continue
                blocking = sorted({i["code"] for i in run.requests()[0]["issues"] if not i["waivable"]})
                if blocking:  # a person cannot accept these; record where the FORMAL run stops (P4b finding)
                    self.results[f"{gate}_blocked"] = {"result": "BLOCKED", "detail": blocking}
                    break
                self.accept_as_person(run)
                self.results[f"control_{gate}_person_accept"] = {"result": "ACCEPTED", "detail": ""}
            elif st["status"] == "waiting_user_rating":
                step = waiting(run)["step"]
                self.assertEqual(step, 10, st)
                try:
                    consensus.simulate_file(run.ctx, run.run_dir, 10, 808, now_iso())
                    self.record("S10-1_consensus_simulate", False, "file written")
                except consensus.ConsensusError as exc:
                    self.record("S10-1_consensus_simulate", True, exc)
                _, raw, good = self.formal_file(run, 10, 5802, "XW-P4B-S10-0001")
                pend = json.loads(raw)
                dev = consensus.simulate_response(10, dict(pend, evaluation_mode="DEVELOPMENT"),
                                                  hashlib.sha256(raw).hexdigest(), seed=5803,
                                                  exchange_id="XSIM-P4B-S10", created_at=now_iso(), confirmed={},
                                                  source_versions={"system": "evaluation_website", "system_version": "unit-test-p4b"})
                self.import_doc(run, "S10-2a_dev_generator_file", dev)
                self.import_doc(run, "S10-2b_formal_label_but_simulated",
                                dict(copy.deepcopy(good), exchange_id="XW-P4B-S10-0002", contains_simulated=True))
                self.import_doc(run, "S10-3_method_differs",
                                dict(copy.deepcopy(good), exchange_id="XW-P4B-S10-0003",
                                     hash_conventions=dict(good["hash_conventions"],
                                                           item_hash_method="SMPF-ITEMHASH-1-draft")))
                res = self.import_doc(run, "control_step10_formal_import", good, expect_refused=False)
                self.results["control_step10_formal_import"] = {"result": res["status"], "detail": str(res)[:300]}
            else:
                break
            st = self.pump(run, folder, edit)
        self.results["trail"] = {"result": st["status"], "detail": self.trail}
        if st["status"] in ("completed", "complete", "done", "released"):
            data = r3_export.gather(run.run_dir)
            doc = r3_export.sealed_results(data)
            flat = json.dumps(doc, ensure_ascii=False)
            ok = doc["evaluation_mode"] == "FORMAL" and doc["contains_simulated"] is False and "SIMULATED" not in flat
            self.results["X05-1_formal_x05"] = {"result": "CLEAN" if ok else "LABEL_PROBLEM",
                                                "detail": {"evaluation_mode": doc["evaluation_mode"],
                                                           "contains_simulated": doc["contains_simulated"],
                                                           "x05_problems": r3_export.x05_problems(doc)}}
        for key in ("G4-simulated_role", "X05-1_formal_x05"):
            self.results.setdefault(key, {"result": "NOT_REACHED", "detail": "the run stops at G3 (see G3_blocked)"})
        probes = {k: v for k, v in self.results.items() if v["result"] in ("REFUSED", "ACCEPTED")
                  and not k.startswith("control_")}
        accepted = [k for k, v in probes.items() if v["result"] == "ACCEPTED"]
        self.assertTrue(probes)
        self.assertEqual(accepted, [], {k: self.results[k] for k in accepted})
        # P4b finding (engine 0.25.2, not fixed: needs the researcher's confirmation): a declared FORMAL R3 run applies
        # the v0.10.9 participant-rating rule at G3 although R3 refuses participant_soc_ratings as input and takes SOC
        # from the Step 10 consensus, so G3 cannot pass. This assertion pins the current behaviour until that decision.
        self.assertEqual(self.results.get("G3_blocked", {}).get("detail"), ["SOC_PARTICIPANT_RATING_MISSING"])


if __name__ == "__main__":
    unittest.main()
