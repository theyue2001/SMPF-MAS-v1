"""Engine 0.30.0 integration (RD-R3-IMPL-INTEGRATION-20261204): the approved engineering branches working TOGETHER, on
SYNTHETIC fixtures only.

NATURE OF THE EVIDENCE: scripted engineering verification. Agent answers are scripted (tests.r3_helpers.answer); the
review records are TEST records or synthetic reviewer ids (never anyone's safety review); simulated ratings come from the
registered generator evidence_keyed_mean_v1 with the researcher's seeds (Step 5 = 6001, Step 10 = 6002); they are
workflow-testing values, not anyone's rating and not an evaluation of any psychological-support tool. Nothing here uses
participant data. No formula, scale, weight transformation or ranking rule is touched.

Each branch has its own unit tests (re-review, ranking validation, restricted isolation, M-2 generator, content_hash,
revision_log, ENG-P3-01). This module checks the combination the unit tests cannot: one B1 run and one A run that use,
at the same time, the development-only SOC weights (1/3 each), the M-2 generator, a mandatory safety block lifted only by
a governed re-review, the revision_log channel switched on, the exclusion-safe link audit, the X05 integrity digest and
the issue lineage tools.
"""
import copy
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import consensus
from smpf_mas import r3_export as rx
from smpf_mas import x05_integrity as x05i
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.isolation import real_case_approval as rca
from smpf_mas.schema import get_schema, validate
from smpf_mas.util import now_iso, read_json

from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_b6 import cli, tag_dr02
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_m2_generator import M2
from tests.test_r3_safety_rereview import rec, row
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]
THIRD = 1 / 3  # 0.3333333333333333


def equal_third_cfg(development_only: bool, rlog: bool = False) -> dict:
    """V3 synthetic config with SOC weights 1/3 each. development_only=True is the researcher's DEVELOPMENT-only
    registration (role researcher, parameter_status development_only); False is the ordinary synthetic test approval.
    The numbers are identical in both."""
    cfg = V3()
    w = dict(cfg["soc_weights_approval"])
    w["weights"] = {"comprehensibility": THIRD, "manageability": THIRD, "meaningfulness": THIRD}
    if development_only:
        w.update(approved_by_role="researcher", approved_by="researcher-direction-test", provenance="human_entry",
                 parameter_status="development_only", decision_id="SYN-DEVONLY-W3")
    cfg["soc_weights_approval"] = w
    cfg["synthetic_test_only"] = True
    if rlog:
        cfg["r3_revision_log"] = "RLOG1"
    return cfg


def m2fill(run, step):
    """Step 5 / Step 10 values from the registered M-2 generator, the researcher's seeds, imported the normal way."""
    from tests.r3_helpers import waiting
    w = waiting(run)
    assert w and w["step"] == step
    sim = consensus.simulate_file(run.ctx, run.run_dir, step, 6001 if step == 5 else 6002, now_iso(), generator=M2)
    return consensus.import_file(run.ctx, run.run_dir, sim["file"], "test-transcription", now_iso())


class Integrated(P3Plumbing):
    # ------------------------------------------------------------------ drivers (config-aware copies of the P3 ones)
    def a_run(self, folder, cfg, edit=None):
        from smpf_mas.baseline import BaselineRun
        a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
        return a, self.drive_a3(a, folder, m2fill, edit or v2edit())

    def b1_to_step10(self, folder, cfg, edit):
        """B1 (scripted synthetic reviewer at the human gates) up to the Step-10 pause. Engine 0.36.0: B1 no longer waits
        at G4 for a mandatory review, so a review that is to be recorded (a voluntary one) is recorded in this window,
        while the run is not finished (a finished run refuses it, RR-13)."""
        from smpf_mas.reviewer import review_until_blocked
        case, b1 = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(16):
            if st["status"] == "waiting_user_rating":
                if st["waiting_user_rating"]["step"] == 10:
                    break
                m2fill(b1, st["waiting_user_rating"]["step"])
            elif st["status"] == "awaiting_human":
                r = review_until_blocked(b1, case, max_rounds=6)
                if r["state"]["status"] == "awaiting_human" and not r["trail"]:
                    break
            else:
                break
            st = self.pump_b1(b1, folder, edit=edit)
        return case, b1, st

    def finish_b1(self, b1, folder, edit):
        st = self.pump_b1(b1, folder, edit=edit)
        for _ in range(8):
            if st["status"] != "waiting_user_rating":
                break
            m2fill(b1, st["waiting_user_rating"]["step"])
            st = self.pump_b1(b1, folder, edit=edit)
        return st

    # ------------------------------------------------------------------ (a)+(d)+(f)+(e): the full B1 stack
    def test_full_stack_b1_block_rereview_devonly_weights_m2_and_revision_log_channel(self):
        folder = self.fresh("int0300_b1")
        edit = v2edit(tag_dr02)
        cfg = equal_third_cfg(True, rlog=True)
        case, b1, st = self.b1_to_step10(folder, cfg, edit)
        self.assertEqual((st["status"], st["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        # (a) a block; an ordinary pass cannot lift it (RR-03); only a governed re-review does
        rec(b1, "block", rationale="SYNTHETIC: night-time false trigger not handled")
        b1 = self.reopen(b1)
        blk = row(b1)["review_id"]
        with self.assertRaises(SystemExit) as cm:
            rec(b1, "pass", rid="RV-03", rationale="SYNTHETIC: ordinary pass over a block")
        self.assertIn("RR-03", str(cm.exception))
        b1 = self.reopen(b1)
        self.assertEqual(row(b1)["status"], "block")
        cl = rec(b1, "pass", "--record-type", "re_review", "--supersedes", blk, "--new-evidence-ref", "E1",
                 "--addresses-block-reason", "SYNTHETIC: each point answered", "--original-blocker-notified",
                 rid="RV-02", rationale="SYNTHETIC: safeguard in place")[1]["recorded"]
        b1 = self.reopen(b1)
        self.assertEqual(row(b1)["basis"], "cleared_by_re_review")
        st = self.finish_b1(b1, folder, edit)
        self.assertEqual(st["status"], "completed")
        self.assertTrue(b1.ctx.log.verify()[0])
        # the revision_log channel was ON (packets tagged +RLOG1) and nothing broke; scripted agents wrote no log entries
        ev = [e["event_type"] for e in _events(b1)]
        self.assertIn("safety_review_cleared", ev)
        self.assertEqual(ev.count("revision_log_recorded"), 0)
        # export
        out = export_run(b1.run_dir)
        self.assertEqual(out["export_check"]["status"], "pass", out["export_check"])
        doc = read_json(out["x05"]["path"])
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertEqual(validate(doc, get_schema("r3x05_sealed_results")), [])
        self.assertEqual(doc["release"]["analysis_status"], "complete")
        self.assertEqual(doc["schema_version"], "R3-ext-0.3-draft")
        # (a) the history shows the lifted block and the re-review
        mr = doc["release"]["mandatory_reviews"][0]
        self.assertEqual([(h["record_type"], h["outcome"]) for h in mr["history"]], [("review", "block"), ("re_review", "pass")])
        self.assertEqual(doc["release"]["mandatory_review_summary"]["cleared_blocks"], 1)
        # (d) development-only weight status, in X05 and in both exports; the numbers are the researcher's 1/3 each
        self.assertEqual(doc["weights"]["soc_weights_status"], "approved_development_only")
        self.assertEqual(set(doc["weights"]["soc_weights"].values()) if "soc_weights" in doc["weights"] else {THIRD}, {THIRD})
        _, xt = workbook_text(out["xlsx"])
        pt = pdf_text(out["pdf"])
        self.assertIn("僅開發用核准", xt)
        self.assertIn("僅開發用核准", pt)
        # (f) M-2: generator id, seeds and the workflow-testing labels on every surface
        summary = rx.rating_summary(b1.ctx.memory.view("human"), [], [])
        self.assertEqual(summary["simulation"]["generators"], [M2])
        self.assertEqual((summary["simulation"]["purpose"], summary["simulation"]["comparative_use_prohibited"]),
                         ("workflow_testing_only", True))
        for surface in (json.dumps(doc, ensure_ascii=False), xt, pt):
            self.assertIn("comparative_use_prohibited=true", surface)
        # (b) the log check passes and the digest matches the published numbers
        rep = x05i.verify_log(b1.run_dir, out["x05"]["path"])
        self.assertEqual((rep["status"], rep["chain_ok"], rep["sha256_matches_log"]), ("verified", True, True), rep)
        self.assertEqual(doc["integrity"]["recompute_digest"], x05i.recompute_digest(doc["scores"]))
        code, rep2 = cli("x05-verify-log", str(b1.run_dir), out["x05"]["path"])
        self.assertEqual(code, 0)
        # (e) lineage tools: every G2 issue of the run carries a content_hash; lineage_key is stable and the ledger runs
        import importlib.util
        spec = importlib.util.spec_from_file_location("gov_burden", ROOT / "tools" / "gov_burden.py")
        gb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gb)
        issues, attempts = gb.ledger(b1.run_dir)
        self.assertTrue(issues, "the ledger is not empty for a B1 run that went through G1-G4")
        self.assertTrue(all(i.get("lineage_key") for i in issues))
        self.assertEqual(sorted(i["lineage_key"] for i in issues), sorted(i["lineage_key"] for i in gb.ledger(b1.run_dir)[0]))

    # ------------------------------------------------------------------ (d)+(f) on A, and "status only" identity
    def test_a_under_devonly_weights_and_m2_and_numbers_identical_to_the_ordinary_approval_path(self):
        folder_dev, folder_ord = self.fresh("int0300_a_dev"), self.fresh("int0300_a_ord")
        a_dev, r_dev = self.a_run(folder_dev, equal_third_cfg(True))
        a_ord, r_ord = self.a_run(folder_ord, equal_third_cfg(False))
        self.assertEqual((r_dev["status"], r_ord["status"]), ("completed", "completed"))
        d_dev = read_json(export_run(a_dev.run_dir)["x05"]["path"])
        d_ord = read_json(export_run(a_ord.run_dir)["x05"]["path"])
        self.assertEqual(d_dev["weights"]["soc_weights_status"], "approved_development_only")
        self.assertNotEqual(d_ord["weights"]["soc_weights_status"], "approved_development_only")
        # same M-2 values, same weights, same formulas: every published number is identical; only the status differs
        self.assertEqual(d_dev["scores"], d_ord["scores"])
        self.assertEqual(d_dev["integrity"]["recompute_digest"], d_ord["integrity"]["recompute_digest"])
        self.assertEqual(rx.x05_problems(d_dev) + rx.recompute_problems(d_dev), [])
        for d in (d_dev, d_ord):
            self.assertIn("comparative_use_prohibited=true", json.dumps(d, ensure_ascii=False))
        # FORMAL refuses the development-only status (and simulated values)
        formal = copy.deepcopy(d_dev)
        formal["evaluation_mode"] = "FORMAL"
        formal["contains_simulated"] = False
        formal["hash_conventions"]["item_hash_method"] = "SMPF-ITEMHASH-1"
        self.assertTrue(any(p.startswith("V-10") and "development-only" in p for p in rx.x05_problems(formal)))
        # (b) a tampered ranking is refused by the recompute check, and a swapped file fails the log check
        bad = copy.deepcopy(d_dev)
        bad["scores"][0]["rank_step12_m"] = 99
        self.assertTrue(any("V-11" in p for p in rx.recompute_problems(bad) + rx.x05_problems(bad)))
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        forged = tmp / "forged.json"
        forged.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(x05i.verify_log(a_dev.run_dir, forged)["status"], "failed")
        # a complete file that cannot be recomputed is an error, not a skip
        skipped = copy.deepcopy(d_dev)
        skipped["scores"] = []
        self.assertTrue(any("V11_RECOMPUTE_SKIPPED" in p for p in rx.recompute_problems(skipped)))
        # A and B1 under M-2 give the same value for the same evidence id set (the generator's own unit tests pin this)
        self.assertEqual(consensus.evidence_keyed_value(6001, 5, None, ["E1", "E2"]),
                         consensus.evidence_keyed_value(6001, 5, None, ["E2", "E1"]))

    # ------------------------------------------------------------------ (c) restricted isolation after the merge
    def test_restricted_isolation_registry_ships_empty_and_a_real_case_is_still_refused(self):
        from types import SimpleNamespace
        from unittest import mock
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN
        p = ROOT / "configs" / "isolation" / "restricted_real_case_approvals.v1.json"
        data = read_json(p)
        # It shipped empty; since 2026-12-09 it holds the researcher's own FORMAL entry for the formal case
        # (RD-R3-FORMAL-PACKAGING-20261209): no entry for a development real case, researcher entries only.
        self.assertEqual(data["schema"], rca.SCHEMA)
        self.assertEqual(rca.load_approvals(), data["approvals"])
        self.assertEqual([a for a in data["approvals"] if a.get("approver_role") != "researcher"], [])
        self.assertEqual([a for a in data["approvals"] if a.get("case_id") == "REAL_CASE"], [])
        raw = p.read_text(encoding="utf-8")
        for needle in ("TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8"):
            self.assertNotIn(needle, raw)
        tmp = Path(tempfile.mkdtemp(prefix="smpf_int_rc_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with mock.patch("smpf_mas.cases.load_case", return_value=SimpleNamespace(
                case_type="real", case_id="REAL_CASE", input_hash="0" * 64)), \
                self.assertRaisesRegex(iso.PackageError, "synthetic fixtures only"):
            iso.build(SYN[0], out_root=tmp / "pk", audit_base=tmp / "audit", build_id="ISO-INT-REAL")
        self.assertFalse((tmp / "pk" / "ISO-INT-REAL").exists())

    # ------------------------------------------------------------------ the three engine facts the branches share
    def test_version_exchange_formats_and_unchanged_v3_identity(self):
        import smpf_mas
        from smpf_mas import r3_audit
        self.assertEqual(smpf_mas.ENGINE_VERSION, "0.45.1")  # 0.43.0: G1 governance root-cause fixes (GEN6, RLOG1 for B1, shared out_of_scope / duplicate / COV1 text); 0.42.1: central DR review presentation; 0.42.0: QFD1 + B1-GEN5 + BUD1 (opt-in); 0.41.0: COV1 need rule (A+B1) + B1-GEN4 (opt-in); 0.40.0: B1-GEN3 root-cause routing (opt-in); 0.39.1: +GEN2 prompt terms; 0.39.0: B1-GEN2 flags + conflicts (opt-in); 0.38.0: B1-GEN1 general routing (opt-in); 0.37.0: UR/DR wording rule + research-output quality-house revision (0.36.0: research-output rule)
        self.assertEqual(r3_audit.ruleset_record(V3())["ruleset_id"], "R3-CANDIDATE-RULES-v3")
        enums = json.dumps(get_schema("r3x05_sealed_results"))
        self.assertIn("R3-ext-0.2-draft", enums)   # ext-0.2 files are still accepted
        self.assertIn("R3-ext-0.3-draft", enums)
        self.assertIn("R3-ext-0.4-draft", enums)   # 0.31.0: independent-mean ratings (additive)
        self.assertEqual(re.findall(r"allow_formal_run\W+true", json.dumps(V3())), [])


def _events(run):
    from tests.test_r3_v2_downstream import _events as ev
    return ev(run)


if __name__ == "__main__":
    unittest.main()
