"""The two designated development scenarios as FULLY SYNTHETIC fixtures (2026-12-08): autonomous end-to-end DEVELOPMENT
runs of A and B1, and their isolated execution packages.

Scenarios (researcher's designation, 2026-12-08): industrial-design student stress (SYN_R3_DESIGN_STRESS) and AI smart
air conditioner (SYN_R3_SMART_AC). Both are invented here: no participant, quote or context comes from, or is derived
from, any real research data (checked below against the development-case registry, which fingerprints the real cases).

Test doubles, all labelled: the subagents' answers are the scripted fixture answers (tests/r3_helpers.answer); Step 5 /
Step 10 use the registered generator SIMULATED_USER_CONSENSUS through the person's import path; gate decisions use the
role synthetic_test_reviewer on the test channel; the core-need criteria are a SIMULATED registration. Nothing here is
a person's decision, a rating or an approval. Engine, formulas, rules and revision budgets are the repository's, used
as they are; config = configs/synthetic_r3_engineering_test_v3_ra1.json (r3_ruleset v3, R-A1). DEVELOPMENT only,
allow_formal_run=false.
"""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import dev_cases
from smpf_mas import evidence as ev
from smpf_mas import r3_export as rx
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import load_case
from smpf_mas.exports.runner import export_run
from smpf_mas.isolation import package as iso
from smpf_mas.util import read_json

from tests.r3_helpers import fill_consensus
from tests.test_r3_gov_v2_flows import V2Flows, v2edit

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("SYN_R3_DESIGN_STRESS", "SYN_R3_SMART_AC")
FOLDERS = ROOT / "tests" / "fixtures" / "r3_two_scenarios"
BUNDLES = ROOT / "tests" / "fixtures" / "r3_semantic"
CONFIG = ROOT / "configs" / "synthetic_r3_engineering_test_v3_ra1.json"
MODEL = "claude-sonnet-5-5"
REAL_DEV_CASES = ("TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8")
SEEDS = {"SYN_R3_DESIGN_STRESS": {"A": 7101, "B1": 7201}, "SYN_R3_SMART_AC": {"A": 7301, "B1": 7401}}


def cfg() -> dict:
    return read_json(CONFIG)


def wrong_role_then_fixed(calls):
    """A's self-revision branch: UR02's support is first labelled counterevidence, the self-revision restores it."""
    def edit(task, out):
        calls.append(task)
        if task == "structure_needs":
            for x in out["evidence_links"]:
                if x["target_id"] == "UR02":
                    x["role"] = "counterevidence"
        if task == "self_revise_needs":
            for x in out["evidence_links"]:
                if x["target_id"] == "UR02":
                    x["role"] = "direct_support"
            for r in out["revision_log"]:
                r.update(applied=True, note="role restored from the excerpt")
    return edit


class Fixtures(unittest.TestCase):
    def test_synthetic_answer_free_bundles_without_identifiers_or_real_overlap(self):
        for cid in SCENARIOS:
            with self.subTest(cid):
                bundle = BUNDLES / f"{cid}.json"
                b = read_json(bundle)
                case = load_case(bundle)
                self.assertEqual((case.case_id, case.case_type), (cid, "synthetic"))
                self.assertEqual(len(case.evidence), 10)
                # the package copy carries no answer: no URs, DRs, relations or scores
                self.assertEqual(sorted(b), sorted(read_json(BUNDLES / "SYN_R3_LAUNDRY_CC.json")))
                self.assertEqual(b["need_importance"]["records"], [])
                self.assertEqual(ev.pii_flags(json.dumps(b, ensure_ascii=False)), [])
                # SIMULATED registration of the core-need criteria, from main_tasks only
                self.assertTrue(all("SIMULATED" in c["registered_by"] for c in case.core_need_criteria))
                # the scripted-answer folder holds the same evidence text
                folder = load_case(FOLDERS / cid)
                self.assertEqual([e["text"] for e in folder.evidence], [e["text"] for e in case.evidence])
                # no item in common with any registered development case (the real cases included)
                ov = dev_cases.overlap(bundle)
                self.assertEqual(ov["status"], "NO_OVERLAP_FOUND", ov)
                reg = {c["case_id"] for c in dev_cases.load_registry()["cases"]}
                self.assertTrue(set(REAL_DEV_CASES) <= reg)


class EndToEnd(V2Flows):
    def folder_of(self, cid):
        dst = self.tmp / cid
        shutil.copytree(FOLDERS / cid, dst)
        return dst

    STAGE_OF_GATE = {"G1": "stage1", "G2": "stage2", "G3": "stage3"}

    def drive_b1(self, run, folder, seed, edit, max_rounds=40):
        """Autonomous B1: scripted subagents; every human branch answered by a labelled test double with an explicit,
        bounded policy: at most one request_revision per gate (naming the open issues), otherwise a named accept when
        the engine allows it, otherwise pause (= explicit termination; never forced through)."""
        st, seen, revised = None, [], set()
        for _ in range(max_rounds):
            st = self.pump_b1(run, folder, edit=edit)
            seen.append(st["status"])
            if st["status"] == "waiting_user_rating":
                fill_consensus(run, seed=seed)
            elif st["status"] == "awaiting_human":
                req = run.requests()[0]
                allowed, gate = req["allowed_decisions"], req.get("gate_id")
                open_ids = [i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"]
                if "request_revision" in allowed and gate not in revised and gate in self.STAGE_OF_GATE and open_ids:
                    revised.add(gate)
                    seen.append(f"double:request_revision:{gate}")
                    self.decide(run, "request_revision", issue_ids=open_ids, target_stage=self.STAGE_OF_GATE[gate])
                elif "accept" in allowed:
                    seen.append(f"double:accept:{gate}")
                    self.decide(run, "accept", issue_ids=open_ids or None)
                else:
                    seen.append(f"double:pause:{gate}")
                    self.decide(run, "pause")
                    break
            else:
                break
        return st, seen

    def check_export(self, run, cond, cid):
        res = export_run(run.run_dir)
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        self.assertEqual((res["analysis_status"], res["analysis_status_r3"], res["ranks_publishable"]),
                         ("complete", "complete", True))
        doc = read_json(res["x05"]["path"])
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertEqual((doc["condition"], doc["evaluation_mode"], doc["contains_simulated"]),
                         (cond, "DEVELOPMENT", True))
        self.assertEqual({x["requirement_id"] for x in doc["scores"]}, {f"DR0{i}" for i in range(1, 6)})
        self.assertEqual({r["step"] for r in doc["r3_audit"]["rating_records"]}, {5, 10})
        return res

    def test_a_runs_end_to_end_with_one_self_revision(self):
        for cid in SCENARIOS:
            with self.subTest(cid):
                folder = self.folder_of(cid)
                a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg(), self.runs)
                calls = []
                res = self.drive_a(a, folder, edit=v2edit(wrong_role_then_fixed(calls)))
                self.assertEqual(res["status"], "completed", res)
                self.assertIn("self_revise_needs", calls)  # the revision branch was exercised
                v2 = a.ctx.memory.get("human", a.ctx.case_id, "stage1/needs", 2)
                self.assertEqual({x["role"] for x in v2["evidence_links"] if x["target_id"] == "UR02"},
                                 {"direct_support"})
                self.check_export(a, "A", cid)

    def test_b1_runs_end_to_end_through_g1_to_g4(self):
        for cid in SCENARIOS:
            with self.subTest(cid):
                folder = self.folder_of(cid)
                b1 = self.new_b1(folder, cfg())
                st, seen = self.drive_b1(b1, folder, SEEDS[cid]["B1"], v2edit())
                self.assertEqual(st["status"], "completed", (st, seen))
                self.assertIn("waiting_user_rating", seen)
                self.assertTrue(self.packets(b1, "semantic_qc"), "independent semantic QC ran")
                self.check_export(b1, "B1", cid)

    @staticmethod
    def mislabel_once(n, with_reason):
        """The first need structuring mislabels UR02's support as counterevidence (the defect A self-revises). Every
        regeneration restores it; `with_reason` adds the revision-log reason (only reaches the checker with RLOG1)."""
        def edit(task, out):
            if task != "structure_needs":
                return
            n["structure_needs"] += 1
            ur02 = [x for x in out["evidence_links"] if x["target_id"] == "UR02"]
            if n["structure_needs"] == 1:
                for x in ur02:
                    x["role"] = "counterevidence"
            elif with_reason:
                out["revision_log"] = [{"subject": "UR02", "field": "evidence_links", "change_type": "removed",
                                        "reason": f"{x['evidence_id']} removed from the counterevidence of UR02 "
                                                  "because the excerpt states the need (mislabelled earlier)"}
                                       for x in ur02]
        return edit

    def test_b1_gate_issue_default_config_terminates_within_the_budget(self):
        """Default v3_ra1 config (no revision-log channel for B1, RD-R3-IMPL-RECOMMENDATIONS-20261204 #13): the gate
        opens R3_COUNTEREVIDENCE_REMOVED, the person-side double requests one revision, D04 stops the automatic rounds
        within the budget and the double pauses. Bounded, explicit, nothing forced through, no complete release."""
        for cid in SCENARIOS:
            with self.subTest(cid):
                folder = self.folder_of(cid)
                b1 = self.new_b1(folder, cfg())
                n = {"structure_needs": 0}
                st, seen = self.drive_b1(b1, folder, SEEDS[cid]["B1"] + 50, v2edit(self.mislabel_once(n, True)))
                self.assertIn("double:request_revision:G1", seen)
                self.assertEqual(seen[-1], "double:pause:G1")
                self.assertTrue(st["d04_stops"], st)
                self.assertLessEqual(st["domain_retries"]["G1"], cfg()["max_domain_retries"])
                self.assertLessEqual(n["structure_needs"], 8)
                self.assertEqual(st["status"], "awaiting_human")
                open_codes = self.open_codes(b1, "G1")
                self.assertIn("R3_COUNTEREVIDENCE_REMOVED", open_codes)

    def test_b1_gate_issue_with_the_revision_log_channel_completes(self):
        """Same mislabel with the existing opt-in channel (r3_revision_log RLOG1, engine 0.30.0): the regeneration's
        reason reaches the independent checker, the double judges it justified, and the run completes."""
        for cid in SCENARIOS:
            with self.subTest(cid):
                folder = self.folder_of(cid)
                b1 = self.new_b1(folder, dict(cfg(), r3_revision_log="RLOG1"))
                n = {"structure_needs": 0}
                st, seen = self.drive_b1(b1, folder, SEEDS[cid]["B1"] + 60, v2edit(self.mislabel_once(n, True)))
                self.assertGreaterEqual(n["structure_needs"], 2, seen)
                self.assertEqual(st["status"], "completed", (st, seen))
                self.check_export(b1, "B1", cid)


class Packages(unittest.TestCase):
    """The isolated A / B1 development packages of both scenarios: integrity, input equivalence, one model, T16-3."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_two_scen_"))
        cls.recs = {cid: iso.build(BUNDLES / f"{cid}.json", out_root=cls.tmp / "pk", config_path=CONFIG,
                                   model_id=MODEL, build_id=f"ISO-UT-{cid}", audit_base=cls.tmp / "audit")
                    for cid in SCENARIOS}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_pairs_verify_and_preflight(self):
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        for cid, rec in self.recs.items():
            with self.subTest(cid):
                a = Path(rec["packages"]["A"]["project_root"])
                b = Path(rec["packages"]["B1"]["project_root"])
                for p in (a, b):
                    self.assertTrue(iso.verify_package(p)["ok"], iso.verify_package(p))
                    self.assertTrue(iso.preflight(p, home=home)["ok"], iso.preflight(p, home=home))
                ids = [read_json(p / iso.PACKAGE_FILE) for p in (a, b)]
                self.assertEqual({i["case"]["case_id"] for i in ids}, {cid})
                self.assertEqual(len({i["case"]["input_hash"] for i in ids}), 1)  # input equivalence
                self.assertEqual({(i.get("model_registration") or {}).get("model_id") for i in ids}, {MODEL})
                self.assertEqual({i["parallel_execution"]["allowed"] for i in ids}, {False})  # T16-3
                self.assertEqual({i.get("real_case_approval") for i in ids}, {None})
                vp = iso.verify_pair(a, b)
                res = {c["check"]: c["result"] for c in vp["checks"]}
                self.assertEqual(vp["status"], "UNCONFIRMED", vp)  # model unknown, T16, resource limits: by design
                for k in ("common_files_identical", "experiment_parameters", "separate_roots_and_storage",
                          "package_integrity:A_Single_LLM", "package_integrity:B_SMPF_MAS"):
                    self.assertEqual(res[k], "pass", (k, vp))
                self.assertEqual(res["model_identity"], "unconfirmed")
                self.assertEqual(res["parallel_isolation"], "unconfirmed")
                # the package's case copy is the answer-free bundle, byte for byte
                case_copy = a / "cases" / f"{cid}.json"
                self.assertEqual(case_copy.read_bytes(), (BUNDLES / f"{cid}.json").read_bytes())
                self.assertFalse(any((a / "cases").rglob("structured_needs.json")))


if __name__ == "__main__":
    unittest.main()
