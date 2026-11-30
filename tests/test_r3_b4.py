"""Engine 0.16.0, R3 B4 (RD-R3-SHEET-20261130: B4, A3, A4, A7): user-consensus ratings for Step 5 and Step 10.

Spec: common analysis rules R09 / Step 5 / Step 10 and D03 (v0.5-R3), the A rule "Step5 UR / Step10 SOC pause for user
consensus", T10 / T11 (05), exchange format R3-ext-0.2-draft X01-X04 with its program-level rules, item hash
SMPF-ITEMHASH-1-draft. Real engine, synthetic case, the registered DEVELOPMENT generator (A7) imported through the
person's import path. No AI k or SOC candidate is produced anywhere in an R3 run.
"""
import copy
import hashlib
import json
import unittest
from pathlib import Path

from smpf_mas import consensus, itemhash, runs
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.isolation import guard
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.schema import validate_named
from smpf_mas.util import ROOT, now_iso, read_json
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, submit_output
from tests.r3_helpers import fill_consensus, waiting
from tests.test_r3_b3 import r3cfg
from tests.r3_helpers import answer

FX = Path(__file__).parent / "fixtures" / "r3_exchange"


def fx(name):
    raw = (FX / name).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


class ExchangeRules(unittest.TestCase):
    """The program-level rules of R3-ext-0.2-draft on its own synthetic fixtures."""

    def test_valid_fixtures_pass_and_schema_negatives_fail(self):
        for name, schema in (("x01_pending_ur_ratings_A.json", "r3x01_pending_ur_ratings"),
                             ("x01_pending_ur_ratings_A_v2_revision.json", "r3x01_pending_ur_ratings"),
                             ("x03_pending_dr_ratings_A.json", "r3x03_pending_dr_ratings")):
            self.assertEqual(validate_named(schema, fx(name)[0]), [], name)
        x01, s01 = fx("x01_pending_ur_ratings_A.json")
        for name in ("x02_ur_consensus_ratings_A_complete.json", "x02_ur_consensus_ratings_A_waiting.json"):
            self.assertEqual(consensus.validate_response(5, x01, s01, fx(name)[0], run_mode="DEVELOPMENT",
                                                         confirmed={}, neutral_seen=set()), [], name)
        x03, s03 = fx("x03_pending_dr_ratings_A.json")
        self.assertEqual(consensus.validate_response(10, x03, s03, fx("x04_soc_consensus_ratings_A.json")[0],
                                                     run_mode="DEVELOPMENT", confirmed={}, neutral_seen=set()), [])
        negatives = sorted(p.name for p in FX.glob("x0[24]_*.json") if "consensus_ratings" not in p.name)
        self.assertEqual(len(negatives), 8)  # AI candidate field, averaged source, null-but-confirmed, position 3, ...
        for name in negatives:
            schema = "r3x02_ur_consensus_ratings" if name.startswith("x02") else "r3x04_soc_consensus_ratings"
            self.assertNotEqual(validate_named(schema, fx(name)[0]), [], name)
        for name in ("x01_rebind_with_substantive_evidence.json", "x01_rerate_without_evidence.json"):
            self.assertNotEqual(validate_named("r3x01_pending_ur_ratings", fx(name)[0]), [], name)

    def test_code_level_rules(self):
        x01, s01 = fx("x01_pending_ur_ratings_A.json")
        good = fx("x02_ur_consensus_ratings_A_complete.json")[0]

        def problems(resp, mode="DEVELOPMENT", confirmed=None, seen=None, pending=(x01, s01)):
            return " | ".join(consensus.validate_response(5, pending[0], pending[1], resp, run_mode=mode,
                                                          confirmed=confirmed or {}, neutral_seen=seen or set()))
        self.assertIn("V-03", problems(fx("V-03_hash_mismatch.json")[0]))
        self.assertIn("V-04", problems(fx("V-04_wrong_group.json")[0]))
        self.assertIn("V-06", problems(fx("V-06_formal_with_simulated.json")[0], mode="FORMAL"))
        bad = copy.deepcopy(good)
        bad["responds_to"]["file_sha256"] = "0" * 64
        self.assertIn("V-02", problems(bad))
        bad = copy.deepcopy(good)
        bad["records"] = bad["records"][1:]
        self.assertIn("V-05", problems(bad))
        bad = copy.deepcopy(good)
        bad["records"][0]["consensus_score"] = 3.0  # what json.loads makes of "3.0"
        self.assertIn("V-07", problems(bad))
        seen = consensus.neutral_cells(5, good)
        self.assertIn("V-18", problems(good, seen=seen))  # one neutral confirmation per item version
        bad = copy.deepcopy(good)
        nc = next(r for r in bad["records"] if r["neutral_confirmation"])["neutral_confirmation"]
        nc["template_sha256"] = "1" * 64
        self.assertIn("V-18", problems(bad))
        conf = {k: (v % 5) + 1 for k, v in consensus.confirmed_cells(5, good).items()}  # a different confirmed score
        self.assertIn("never changed", problems(good, confirmed=conf))
        x01b, s01b = fx("x01_pending_ur_ratings_A_v2_revision.json")
        prev = consensus.confirmed_cells(5, good)
        self.assertEqual(problems(fx("x02_ur_consensus_ratings_A_v2_rebind_and_rerate.json")[0], confirmed=prev,
                                  seen=consensus.neutral_cells(5, good), pending=(x01b, s01b)), "")
        self.assertIn("V-19", problems(fx("V-19_rebind_not_announced.json")[0], confirmed=prev,
                                       pending=(x01b, s01b)))
        self.assertIn("V-23", problems(dict(good, evaluation_mode="FORMAL", contains_simulated=False,
                                            presentation=None), mode="FORMAL",
                                       pending=(dict(x01, evaluation_mode="FORMAL"), s01)))

    def test_v20_v21_the_engine_reproduces_its_change_evidence(self):
        for name in ("V-20_supersedes_mismatch.json", "V-21_classification_not_reproducible.json"):
            doc = fx(name)[0]
            bad = [it for it in doc["items"] if it["change_evidence"] and (
                it["supersedes_item_hash"] != it["change_evidence"]["previous_item_hash"] or
                itemhash.item_hash(it["text"]) != it["change_evidence"]["item_hash"] or
                it["change_evidence"]["classification"] not in ("format_only", "substantive"))]
            reproduced = [it for it in doc["items"] if it["change_evidence"] and it not in bad]
            self.assertTrue(bad or reproduced, name)

    def test_generator_is_development_only_and_needs_a_seed(self):
        x01, s01 = fx("x01_pending_ur_ratings_A.json")
        kw = dict(exchange_id="XSIM-T-0001", created_at="2026-11-30T15:00", confirmed={},
                  source_versions={"system": "smpf_mas_engine", "system_version": "t"})
        with self.assertRaisesRegex(consensus.ConsensusError, "DEVELOPMENT runs only"):
            consensus.simulate_response(5, dict(x01, evaluation_mode="FORMAL"), s01, seed=1, **kw)
        with self.assertRaisesRegex(consensus.ConsensusError, "explicit integer seed"):
            consensus.simulate_response(5, x01, s01, seed=None, **kw)
        a = consensus.simulate_response(5, x01, s01, seed=808, **kw)
        b = consensus.simulate_response(5, x01, s01, seed=808, **kw)
        self.assertEqual(a, b)
        self.assertTrue(a["contains_simulated"])
        self.assertIn("SIMULATED_USER_CONSENSUS", a["note"])
        self.assertTrue(all("SIMULATED_USER_CONSENSUS" in r["confirmed_by"] for r in a["records"]))


class _Flow(TmpCase):
    def folder(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_r3b4", unrated)

    @staticmethod
    def events(run):
        return [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]

    @staticmethod
    def tasks(run):
        return sorted({p.name.split("__")[1] for p in (run.run_dir / "agent_tasks").iterdir()}) \
            if (run.run_dir / "agent_tasks").exists() else []


class R3B1(_Flow):
    def pump(self, run, folder):
        for _ in range(30):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def test_b1_waits_for_step5_and_step10_consensus_and_never_asks_ai(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        cid = case.case_id
        st = self.pump(run, folder)
        while st["status"] == "awaiting_human":  # G1 only
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump(run, folder)
        # Step 5: the list went out when stage 2 began (A3), the QFD translation ran, Step 8 waits
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "G2"))
        w = waiting(run)
        self.assertEqual(w["step"], 5)
        x01 = read_json(run.run_dir / w["export"])
        self.assertEqual(validate_named("r3x01_pending_ur_ratings", x01), [])
        self.assertEqual({it["rating_request"] for it in x01["items"]}, {"new"})
        ev = self.events(run)
        export_at = next(i for i, e in enumerate(ev) if e["event_type"] == "user_rating_export")
        qfd_answered = [i for i, e in enumerate(ev) if e["event_type"] == "agent_task_answered"
                        and any("translate_qfd" in t for t in (e.get("details") or {}).get("tasks") or [])]
        self.assertTrue(qfd_answered and export_at < qfd_answered[0])
        self.assertNotIn("assess_importance", self.tasks(run))
        self.assertIsNone(run.ctx.memory.get("human", cid, "stage2/importance"))
        self.assertFalse(run.requests())  # waiting is not a human request
        na = runs.next_actions(run.run_dir)
        act = next(a for a in na["actions"] if a["type"] == "waiting_user_rating")
        self.assertIn("STOP", act["how"])
        self.assertIn("never rates, imports", act["how"])
        for key in ("importance_review", "importance_records", "soc_rating_review"):
            with self.assertRaisesRegex(DecisionError, "come only from the users' consensus"):
                run._validate_inputs({key: []}, {"reviewer_role": "t", "decided_at": "t"})
        # a refused file stores nothing; the refusal is logged
        sim = consensus.simulate_file(run.ctx, run.run_dir, 5, 808, now_iso())
        bad = read_json(sim["file"])
        bad["records"][0]["consensus_score"] = 9
        bad["exchange_id"] = "XSIM-BAD-0001"
        badp = self.tmp / "bad.json"
        badp.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(consensus.ConsensusError):
            consensus.import_file(run.ctx, run.run_dir, badp, "t", now_iso())
        self.assertEqual(consensus._imports(run.ctx.memory.view("human")), [])
        self.assertTrue(any(e["event_type"] == "user_rating_import_refused" for e in self.events(run)))
        # partial: one UR has no consensus yet -> still waiting; a new list asks only for it
        part = read_json(sim["file"])
        r0 = part["records"][0]
        r0.update(consensus_score=None, rating_status="waiting_user_rating", confirmed_by=None, confirmed_at=None)
        part["exchange_id"] = "XSIM-PART-0001"
        partp = self.tmp / "part.json"
        partp.write_text(json.dumps(part, ensure_ascii=False), encoding="utf-8")
        res = consensus.import_file(run.ctx, run.run_dir, partp, "t", now_iso())
        self.assertEqual((res["confirmed"], res["waiting"]), (len(part["records"]) - 1, 1))
        self.assertEqual(consensus.import_file(run.ctx, run.run_dir, partp, "t", now_iso())["status"],
                         "duplicate_ignored")
        part["note"] = "changed"
        partp.write_text(json.dumps(part, ensure_ascii=False), encoding="utf-8")
        with self.assertRaisesRegex(consensus.ConsensusError, "V-01"):
            consensus.import_file(run.ctx, run.run_dir, partp, "t", now_iso())
        st = run.advance()
        self.assertEqual(st["status"], "waiting_user_rating")
        x01b = read_json(run.run_dir / waiting(run)["export"])
        self.assertEqual([it["need_id"] for it in x01b["items"]], [r0["need_id"]])
        self.assertEqual(x01b["anonymous_version_id"], x01["anonymous_version_id"])
        fill_consensus(run, seed=809)
        st = self.pump(run, folder)
        while st["status"] == "awaiting_human":
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump(run, folder)
        # Step 10 waits in stage 3; no SOC agent task
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "stage3"))
        w = waiting(run)
        self.assertEqual(w["step"], 10)
        x03 = read_json(run.run_dir / w["export"])
        self.assertEqual(validate_named("r3x03_pending_dr_ratings", x03), [])
        self.assertEqual(x03["anonymous_version_id"], x01["anonymous_version_id"])
        fill_consensus(run, seed=810)
        for _ in range(6):
            st = self.pump(run, folder)
            if st["status"] == "completed":
                break
            review_until_blocked(run, case, max_rounds=5)
        self.assertEqual(run.state()["status"], "completed")
        self.assertNotIn("evaluate_soc", self.tasks(run))
        self.assertNotIn("assess_importance", self.tasks(run))
        mem = run.ctx.memory
        c2 = mem.get("human", cid, "stage2/qfd_calc")
        self.assertTrue(all(r["provenance"] == "user_consensus" and r.get("simulated") for r in c2["importance_used"]))
        imps = consensus._imports(mem.view("human"))
        k = {r["need_id"]: r["consensus_score"] for i in imps if i["step"] == 5 for r in i["records"]
             if r["rating_status"] == "confirmed"}
        self.assertEqual({r["need_id"]: r["score"] for r in c2["importance_used"]}, k)
        soc = mem.get("human", cid, "stage3/soc")
        cells = {(r["requirement_id"], r["dimension"]): r["consensus_score"] for i in imps if i["step"] == 10
                 for r in i["records"]}
        self.assertEqual({(a["requirement_id"], d): a["ratings"][d] for a in soc["assessments"]
                          for d in consensus.DIMENSIONS}, cells)
        self.assertIn("SIMULATED_USER_CONSENSUS", soc["uncertainties"][0])
        codes = {c for e in self.events(run) if e["event_type"] == "gate_check"
                 for c in (e.get("details") or {}).get("open_issue_codes") or []}
        self.assertFalse(codes & {"SOC_CANDIDATE_APPROVAL", "IMPORTANCE_AI_CANDIDATE_REVIEW", "IMPORTANCE_MISSING",
                                  "USER_CONSENSUS_K_MISSING"}, codes)
        self.assertEqual(sum(1 for e in self.events(run) if e["event_type"] == "human_decision"
                             and "consensus" in json.dumps(e)), 0)
        from smpf_mas import control
        self.assertEqual(control.verify_run(run.run_dir)["status"], "ok")
        run.close()


class R3A(_Flow):
    def test_a_uses_the_same_pause_and_import_path(self):
        from smpf_mas.baseline import BaselineRun
        folder = self.folder()
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), self.runs)
        self.assertIn("r3_k_export", run.steps)
        self.assertNotIn("stage2_importance", run.steps)
        steps_seen = []
        for _ in range(20):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                steps_seen.append((res["waiting_user_rating"]["step"], res["phase"]))
                fill_consensus(run, seed=900 + len(steps_seen))
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(res["status"], "completed", res)
        self.assertEqual(steps_seen, [(5, "stage2_calc"), (10, "stage3")])
        self.assertNotIn("assess_importance", self.tasks(run))
        self.assertNotIn("evaluate_soc", self.tasks(run))
        ev = self.events(run)
        export_at = next(i for i, e in enumerate(ev) if e["event_type"] == "user_rating_export")
        qfd_pending = next(i for i, e in enumerate(ev) if e["event_type"] == "agent_task_pending"
                           and "translate_qfd" in json.dumps(e))
        self.assertLess(export_at, qfd_pending)  # A3: the Step-5 list precedes the DR translation
        c2 = run.ctx.memory.get("human", run.ctx.case_id, "stage2/qfd_calc")
        self.assertTrue(all(r["provenance"] == "user_consensus" for r in c2["importance_used"]))
        self.assertEqual(len({e["details"]["anonymous_version_id"] for e in ev
                              if e["event_type"] == "user_rating_export"}), 1)


class ItemTextChange(unittest.TestCase):
    """R04 / D03 with SMPF-ITEMHASH-1-draft: a score belongs to one text version."""

    def test_rating_request_follows_the_classification(self):
        prior = {"item_hash": itemhash.item_hash("使用者能快速確認裝置狀態"), "text": "使用者能快速確認裝置狀態",
                 "item_version": "v1"}
        self.assertEqual(consensus.rating_request("使用者能快速確認裝置狀態", prior), {})
        fmt = consensus.rating_request("使用者能快速確認裝置狀態。", prior)
        self.assertEqual((fmt["rating_request"], fmt["change_evidence"]["classification"]),
                         ("format_only_rebind", "format_only"))
        sub = consensus.rating_request("使用者能確認裝置狀態", prior)
        self.assertEqual((sub["rating_request"], sub["supersedes_item_hash"]),
                         ("re_rating_after_substantive_change", prior["item_hash"]))
        self.assertEqual(consensus.rating_request("x", None)["rating_request"], "new")

    def test_a_confirmed_score_counts_only_for_its_own_text(self):
        class V:
            def __init__(self, imports):
                self.d = {consensus.HUMAN_KEY: {"imports": imports}}

            def get(self, k):
                return self.d.get(k)
        h_old = itemhash.item_hash("舊文字")
        imp = {"step": 5, "exchange_id": "X", "contains_simulated": False, "records": [
            {"need_id": "UR01", "item_hash": h_old, "item_version": "v1", "consensus_score": 4,
             "rating_status": "confirmed", "confirmed_at": "t", "confirmed_by": "r"}]}
        st_old = consensus.state(V([imp]), 5, [{"id": "UR01", "text": "舊文字"}])
        st_new = consensus.state(V([imp]), 5, [{"id": "UR01", "text": "新的文字"}])
        self.assertEqual((st_old["complete"], st_old["values"]), (True, {"UR01": 4}))
        self.assertEqual((st_new["complete"], st_new["missing"]), (False, ["UR01"]))


class PackageAndPerson(unittest.TestCase):
    def test_an_execution_package_session_cannot_import_or_simulate(self):
        lay = read_json(ROOT / "configs" / "isolation" / "package_layout.v1.json")
        self.assertIn("consensus-import", lay["engine_commands_denied"])
        self.assertIn("consensus-simulate", lay["engine_commands_denied"])
        import os
        import tempfile
        root = os.path.realpath(tempfile.mkdtemp(prefix="smpf_pkg_"))  # /tmp is a symlink on macOS
        policy = {"engine_commands_denied": lay["engine_commands_denied"], "read_denied": [], "python": None}
        for cmd in ("python -m smpf_mas consensus-import runs/r f.json --imported-by x",
                    "python -m smpf_mas consensus-simulate runs/r --step 5 --seed 1"):
            ok, why, _ = guard._bash(cmd, root, root, policy)
            self.assertFalse(ok, cmd)
            self.assertIn("not available inside an execution package", why)
        ok, _, _ = guard._bash("python -m smpf_mas consensus-status runs/r", root, root, policy)
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
