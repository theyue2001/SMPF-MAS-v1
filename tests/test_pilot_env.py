"""Engine 0.10.1 pilot-testing environment (smpf_mas/pilot/): isolation, reproducibility records, A / B1 / B2 /
exploratory variants end to end on a SYNTHETIC case through the real Claude Code task-packet path (answered by test
doubles), read-only collection, fairness / ablation / variant checks, unfilled expert slots, tamper detection."""
import hashlib
import json
import shutil
import unittest
from pathlib import Path

from smpf_mas.cases import load_case
from smpf_mas.pilot import core, environment as envmod, mechanisms
from smpf_mas.util import ROOT, read_json, write_json

from tests import pilot_smoke_driver as drv
from tests.helpers import TmpCase


def _tree_digest(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.name != ".lock":
            h.update(p.relative_to(d).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


class PilotCase(TmpCase):
    def setUp(self):
        super().setUp()
        self._roots = envmod.PROTECTED_ROOTS
        envmod.PROTECTED_ROOTS = ("07_Pilot_Cases",)  # keep the fingerprint small in tests; behaviour is the same
        self.case = drv.make_case(self.tmp / "case_syn01")
        self.cfg = drv.make_config(self.case, self.tmp / "cfg.json")
        self.root = self.tmp / "pilots"

    def tearDown(self):
        envmod.PROTECTED_ROOTS = self._roots
        super().tearDown()

    def init(self, pid="PIL1", **kw):
        kw.setdefault("variants", ["A", "B1", "B2"])
        return core.init_pilot(pid, self.case, self.cfg, root=self.root, orchestrator_model="test-model", **kw)


class TestMechanisms(unittest.TestCase):
    BASE = {"semantic_qc": True, "classification_replicates": 1, "trace_check_severity": {"TRACE_UR_NOT_ADDRESSED": "escalate"}}

    def test_only_memory_retrieval_is_preregistered(self):
        pre = [m["mechanism"] for m in mechanisms.describe() if m["status"] == "preregistered_primary"]
        self.assertEqual(pre, ["supplementary_memory_retrieval"])
        for mech in ("stage_gates", "deterministic_quality_checks", "human_escalation", "coordinator_governance"):
            with self.assertRaises(mechanisms.VariantError):
                mechanisms.build_variants(self.BASE, ["B1"], {mech: "RD-X"}, "real")

    def test_exploratory_rules(self):
        with self.assertRaises(mechanisms.VariantError):  # real case needs a researcher decision
            mechanisms.build_variants(self.BASE, ["B1"], {"semantic_qc": ""}, "real")
        with self.assertRaises(mechanisms.VariantError):  # already off: nothing to switch off
            mechanisms.build_variants(self.BASE, ["B1"], {"classification_replicates": "RD-X"}, "real")
        with self.assertRaises(mechanisms.VariantError):  # compared with B1
            mechanisms.build_variants(self.BASE, ["A"], {"semantic_qc": "RD-X"}, "real")
        with self.assertRaises(mechanisms.VariantError):  # never in a formal evaluation
            mechanisms.build_variants(dict(self.BASE, formal_evaluation=True), ["B1"], {"semantic_qc": "RD-X"}, "real")
        with self.assertRaises(mechanisms.VariantError):  # B2 is requested as a primary variant
            mechanisms.build_variants(self.BASE, ["B1"], {"supplementary_memory_retrieval": "RD-X"}, "real")
        vs = mechanisms.build_variants(self.BASE, ["A", "B1", "B2"], {"semantic_qc": "RD-X",
                                                                      "trace_check_escalation": "RD-Y"}, "real")
        by = {v["variant_id"]: v for v in vs}
        self.assertEqual(by["A"]["config"], self.BASE)
        self.assertEqual(by["B2"]["config"], self.BASE)  # B2 differs only by engine condition
        self.assertEqual(by["X_semantic_qc_off"]["config_delta"], {"semantic_qc": False})
        self.assertEqual(by["X_trace_check_escalation_off"]["config"]["trace_check_severity"],
                         {"TRACE_UR_NOT_ADDRESSED": "info"})
        self.assertTrue(by["X_semantic_qc_off"]["exploratory"])
        self.assertEqual(by["X_semantic_qc_off"]["engine_condition"], "B1")


class TestPilotInit(PilotCase):
    def test_init_records_and_refusals(self):
        res = self.init()
        pdir = Path(res["pilot_dir"])
        man = core.load_manifest(pdir)
        self.assertEqual(man["case"]["input_hash"], load_case(self.case).input_hash)
        self.assertEqual(load_case(pdir / man["inputs"]["case_copy"]).input_hash, man["case"]["input_hash"])
        self.assertEqual([v["variant_id"] for v in man["variants"]], ["A", "B1", "B2"])
        self.assertTrue(man["preregistration"]["method_decision"])
        self.assertTrue((pdir / "environment" / "code_snapshot.tar.gz").is_file())
        self.assertEqual(man["environment"]["code_fingerprint"]["digest"], envmod.code_fingerprint()["digest"])
        self.assertEqual(man["environment"]["orchestrator_model_declared"], "test-model")
        slot = read_json(pdir / "expert_evaluation" / core.EXPERT_SLOT)
        self.assertIsNone(slot["blind_review_08_02"]["scores"])
        self.assertFalse(slot["filled_by_system"])
        with self.assertRaises(core.PilotError):  # never overwritten
            self.init()
        with self.assertRaises(core.PilotError):  # root inside a protected folder
            core.init_pilot("PIL2", self.case, self.cfg, root=ROOT / "07_Pilot_Cases" / "x")
        ok, _ = core._ledger(pdir).verify()
        self.assertTrue(ok)

    def test_condition_a_needs_preregistration(self):
        cfg = read_json(self.cfg)
        cfg["method_decision"] = None
        write_json(self.cfg, cfg)
        with self.assertRaises(core.PilotError):
            self.init("PIL3")
        self.assertFalse((self.root / "PIL3").exists())
        res = self.init("PIL4", allow_incomplete_preregistration="smoke test of the flag")
        self.assertIn("PREREGISTRATION_INCOMPLETE", [f["code"] for f in res["flags"]])
        self.init("PIL5", variants=["B1", "B2"])  # without A nothing is required

    def test_failed_init_leaves_nothing(self):
        real = envmod.code_archive

        def boom(*a, **k):
            raise OSError("disk full (test)")
        envmod.code_archive = boom
        try:
            with self.assertRaises(OSError):
                self.init("PIL6")
        finally:
            envmod.code_archive = real
        self.assertFalse((self.root / "PIL6").exists())

    def test_source_archive_hashes_only(self):
        import zipfile
        z = self.tmp / "raw.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("interview.txt", "raw text")
        res = self.init("PIL7", source_archives=[z])
        info = read_json(Path(res["pilot_dir"]) / "inputs" / "source_archives.json")["archives"][0]
        self.assertFalse(info["copied_into_pilot"])
        self.assertEqual(info["members"][0]["sha256"], hashlib.sha256(b"raw text").hexdigest())
        self.assertTrue(info["link_status"].startswith("not_hash_linked"))
        self.assertEqual(list(Path(res["pilot_dir"]).rglob("raw.zip")), [])


class TestPilotEndToEnd(PilotCase):
    def test_a_b1_b2_and_exploratory_variant(self):
        res = self.init(exploratory={"semantic_qc": ""})
        pdir = Path(res["pilot_dir"])
        for v in ("A", "B1", "B2", "X_semantic_qc_off"):
            r = core.start_variant(pdir, v, "claude_code", orchestrator_model="test-model")
            self.assertEqual(r["status"], "awaiting_agent")
            self.assertTrue(core._run_dir(pdir, r["binding"]).is_relative_to(pdir))
        with self.assertRaises(core.PilotError):  # a run is never replaced
            core.start_variant(pdir, "A", "claude_code")
        out = drv.drive(pdir, self.case)
        self.assertEqual({r["variant_id"]: r["status"] for r in out["status"]["runs"]},
                         {"A": "completed", "B1": "completed", "B2": "completed", "X_semantic_qc_off": "completed"})
        bs = {b["variant_id"]: b for b in core.bindings(pdir)}
        a_dir = core._run_dir(pdir, bs["A"])
        packets = [read_json(p) for p in sorted(a_dir.glob("agent_tasks/*/task.json"))]
        self.assertEqual(sorted(pk["task"] for pk in packets),
                         ["assess_importance", "context_analysis", "evaluate_soc", "structure_needs", "translate_qfd"])
        # usage: one record per (run, task); the same task_id in B1 and B2 is not a duplicate
        pk = next(core._run_dir(pdir, bs["B1"]).glob("agent_tasks/*/task.json"))
        with self.assertRaises(core.PilotError):
            core.record_usage(pdir, pk, 10)
        core.record_usage(pdir, pk, 10, correction_reason="test correction")
        self.assertEqual(core.usage_by_task(pdir)[(bs["B1"]["run_id"], read_json(pk)["task_id"])]["total_tokens"], 10)
        with self.assertRaises(core.PilotError):  # outside the pilot
            core.record_usage(pdir, ROOT / "07_Pilot_Cases" / "synthetic_01" / "evidence.json", 1)
        # collect is read-only towards the runs
        before = {v: _tree_digest(core._run_dir(pdir, b)) for v, b in bs.items()}
        summary = core.collect(pdir)
        self.assertEqual(before, {v: _tree_digest(core._run_dir(pdir, b)) for v, b in bs.items()})
        self.assertEqual(summary["fairness"], "fair_with_flags")
        self.assertEqual(summary["ablation_B1_B2"], "pass")
        self.assertEqual(summary["exploratory_variants"], [("X_semantic_qc_off", "pass")])
        fair = read_json(pdir / "reports" / "fairness_primary.json")
        self.assertEqual(fair["refusals"], [])
        prompt = next(c for c in fair["checks"] if c["id"] == "prompt_set")
        self.assertEqual(prompt["status"], "pass")
        rank = next(c for c in fair["checks"] if c["id"] == "primary_ranking_method")  # RD-RANKING-STAGE-20261122
        self.assertEqual(rank["status"], "pass")
        sim = next(c for c in fair["checks"] if c["id"] == "simulated_evidence")  # engine 0.11.2 declaration
        self.assertEqual(sim["status"], "flag")
        self.assertEqual(set(sim["values"].values()), {"synthetic_engineering_case"})
        self.assertEqual(read_json(pdir / "pilot_manifest.json")["case"]["evidence_provenance"], "synthetic_engineering_case")
        self.assertEqual(set(rank["values"].values()), {"multiplicative_step12"})
        self.assertIn("translate_qfd", prompt["values"]["A"])
        snap = read_json(pdir / "collected" / "A" / "rep01" / "snapshot.json")
        for key in ("stage1/needs", "stage2/importance", "stage2/requirements", "stage2/qfd_calc", "stage3/soc",
                    "stage3/soc_calc", "stage4/prioritization", "stage4/calc_verification", "stage4/robustness"):
            self.assertIn(key, snap["stage_outputs_latest"], key)
        self.assertIsNone(snap["usage"]["cost_usd"])
        b1 = read_json(pdir / "collected" / "B1" / "rep01" / "snapshot.json")
        self.assertGreater(len(b1["governance"]["human_decisions"]), 0)
        self.assertTrue(b1["governance"]["gate_reports"])
        for t in core.TABLES:
            self.assertTrue((pdir / "collected" / "tables" / f"{t}.csv").is_file(), t)
        rows = (pdir / "collected" / "tables" / "rankings.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(rows), 1 + 4 * 3)  # header + 4 runs x 3 DRs
        md = (pdir / "reports" / "pilot_report.md").read_text(encoding="utf-8")
        self.assertIn("尚未施測", md)
        self.assertIn("合成工程案例，不是研究證據", md)  # evidence-provenance declaration is reported
        self.assertNotIn("better", md.lower().replace("does not judge which condition performed better", ""))
        v = core.verify(pdir)
        self.assertEqual(v["status"], "ok", v["problems"])
        self.assertEqual(v["expert_evaluation"]["status"], "awaiting_expert_assessment")

    def test_code_drift_and_tamper_detection(self):
        pdir = Path(self.init()["pilot_dir"])
        real = envmod.code_fingerprint

        def drifted(*a, **k):
            fp = real(*a, **k)
            files = dict(fp["files"], **{"smpf_mas/calc.py": "0" * 64})
            return dict(fp, files=files, digest="f" * 64)
        envmod.code_fingerprint = drifted
        try:
            with self.assertRaises(core.PilotError):
                core.start_variant(pdir, "A", "claude_code")
            self.assertFalse((pdir / "variants" / "A" / "rep01").exists())  # slot not consumed
            r = core.start_variant(pdir, "A", "claude_code", allow_code_drift="test: acknowledged")
            self.assertTrue(r["binding"]["code_drift_at_start"])
        finally:
            envmod.code_fingerprint = real
        events = [e["event_type"] for e in core._ledger(pdir).read()]
        self.assertIn("code_drift_acknowledged", events)
        # tampering with the input copy is detected and blocks new runs
        man = core.load_manifest(pdir)
        copy = pdir / man["inputs"]["case_copy"] / "evidence.json"
        copy.write_text(copy.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertEqual(core.verify(pdir)["status"], "fail")
        with self.assertRaises(core.PilotError):
            core.start_variant(pdir, "B1", "claude_code")
        # filling the expert slot is reported
        slot = pdir / "expert_evaluation" / core.EXPERT_SLOT
        data = read_json(slot)
        data["blind_review_08_02"]["scores"] = {"E01": 5}
        write_json(slot, data)
        self.assertIn("expert-evaluation slot", " ".join(core.verify(pdir)["problems"]))
        # a changed manifest is no longer a frozen record
        mp = pdir / "pilot_manifest.json"
        mp.write_text(mp.read_text(encoding="utf-8").replace('"PIL1"', '"PILX"', 1), encoding="utf-8")
        with self.assertRaises(core.PilotError):
            core.load_manifest(pdir)


class TestRelativePaths(PilotCase):
    def test_relative_pilot_paths_store_absolute_packet_dirs(self):
        """Found in the live smoke test 2026-11-22: a pilot started with a relative path stored a cwd-relative
        tasks_dir, and the snapshot lost the task timings and usage. Pilot paths are now resolved first."""
        import os
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            res = core.init_pilot("RELP", self.case, self.cfg, ["A"], root="pilots", orchestrator_model="t")
            core.start_variant("pilots/RELP", "A", "claude_code")
        finally:
            os.chdir(cwd)
        pdir = Path(res["pilot_dir"])
        self.assertTrue(pdir.is_absolute())
        b = core.bindings(pdir)[0]
        info = read_json(core._run_dir(pdir, b) / "run.json")
        self.assertTrue(Path(info["backend"]["tasks_dir"]).is_absolute())
        pk = next(core._run_dir(pdir, b).glob("agent_tasks/*/task.json"))
        Path(read_json(pk)["output_path"]).write_text(json.dumps(drv.answer_packet(self.case, read_json(pk))),
                                                      encoding="utf-8")
        core.record_usage(pdir, pk, 123, 3, 456, source="test")
        core.collect(pdir)
        snap = read_json(pdir / "collected" / "A" / "rep01" / "snapshot.json")
        self.assertEqual(snap["usage"]["tasks_with_usage"], 1)
        self.assertEqual(snap["usage"]["total_tokens_reported"], 123)


class TestPilotCLI(PilotCase):
    def test_cli_round_trip(self):
        from smpf_mas.cli import main
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["pilot", "init", "--pilot-id", "CLI1", "--case", str(self.case), "--config", str(self.cfg),
                       "--variants", "A,B1", "--root", str(self.root), "--orchestrator-model", "test-model"])
        self.assertEqual(rc, 0)
        pdir = self.root / "CLI1"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["pilot", "start", str(pdir), "--variant", "A"]), 0)
            self.assertEqual(main(["pilot", "start", str(pdir), "--variant", "A"]), 2)  # refused, not overwritten
            self.assertEqual(main(["pilot", "init", "--pilot-id", "CLI1", "--case", str(self.case), "--config",
                                   str(self.cfg), "--root", str(self.root)]), 2)
            self.assertEqual(main(["pilot", "verify", str(pdir)]), 0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(["pilot", "next", str(pdir)])
        nxt = json.loads(buf.getvalue())
        self.assertEqual(nxt["variants_not_started"], ["B1"])
        self.assertEqual(nxt["runs"][0]["actions"][0]["subagent"], "smpf-single-llm")


if __name__ == "__main__":
    unittest.main()
