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

from smpf_mas import consensus, r3_audit, safety_review, sandbox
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


class FormalR3EntryAudit(TmpCase):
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

    def test_every_simulated_entry_point_is_refused_on_a_formal_r3_run(self):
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


if __name__ == "__main__":
    unittest.main()
