"""Engine side of O-P3-03 (dual-track ranking validation) and the X05 / website exchange upgrade R3-ext-0.3-draft
(RD-R3-RANKING-20261204; researcher directions 3 and 6: S4 Q-1..Q-7, development-only SOC weight approval).

Synthetic fixtures only (the SYN case of tests/helpers); scripted agents and the registered SIMULATED_USER_CONSENSUS
generator: scripted engineering verification, not a live-agent run, not a human review. No formula, scale, weight
transformation or ranking rule is touched; the checks only read what the pinned calculator published.
"""
import copy
import hashlib
import json
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import r3_export as rx
from smpf_mas import x05_integrity as x05i
from smpf_mas.exports.runner import export_run
from smpf_mas.schema import get_schema, validate
from smpf_mas.util import read_json

from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_b3 import r3cfg
from tests.test_r3_v3 import V3


def dev_only_weights():
    cfg = V3()
    w = dict(cfg["soc_weights_approval"])
    w.update(approved_by_role="researcher", approved_by="researcher-direction-test", provenance="human_entry",
             parameter_status="development_only", decision_id="SYN-DEVONLY-W1")
    cfg["soc_weights_approval"] = w
    cfg["synthetic_test_only"] = True
    return cfg


class Digest(unittest.TestCase):
    ROWS = [{"requirement_id": "DR02", "h_raw": 12, "q_normalized": 1.0, "s_weighted": 0.5, "m_step12": 0.5,
             "p_step13_baseline": 0.75, "rank_qfd_only": 1, "rank_step12_m": 1, "rank_step13_baseline": 1,
             "p_step13_sensitivity": [{"alpha_qfd": 0.9, "beta_soc": 0.1, "p": 0.95, "rank": 1},
                                      {"alpha_qfd": 0.1, "beta_soc": 0.9, "p": 0.55, "rank": 1}]},
            {"requirement_id": "DR01", "h_raw": 3, "q_normalized": 0.0, "s_weighted": 0.2, "m_step12": 0.0,
             "p_step13_baseline": 0.1, "rank_qfd_only": 2, "rank_step12_m": 2, "rank_step13_baseline": 2,
             "p_step13_sensitivity": [{"alpha_qfd": 0.9, "beta_soc": 0.1, "p": 0.02, "rank": 2},
                                      {"alpha_qfd": 0.1, "beta_soc": 0.9, "p": 0.18, "rank": 2}]}]

    def test_e18_canonical_text_is_order_and_key_order_independent(self):
        a = x05i.recompute_digest(self.ROWS)
        shuffled = copy.deepcopy(self.ROWS)[::-1]
        for r in shuffled:
            r["p_step13_sensitivity"].reverse()
        reordered = [dict(sorted(r.items(), reverse=True)) for r in shuffled]
        self.assertEqual(a, x05i.recompute_digest(reordered))
        self.assertRegex(a, r"^[0-9a-f]{64}$")
        txt = x05i.canonical_text(self.ROWS)
        self.assertTrue(txt.startswith("SMPF-RECOMPUTE-DIGEST-1\n"))
        self.assertIn("DR01|h=3.000000000000|q=0.000000000000", txt)  # plain %.12f text, no JSON float rendering
        self.assertLess(txt.index("DR01"), txt.index("DR02"))

    def test_digest_changes_with_any_published_number_and_distinguishes_null(self):
        base = x05i.recompute_digest(self.ROWS)
        for field, val in (("h_raw", 13), ("m_step12", 0.5000000001), ("rank_step12_m", 2), ("q_normalized", None)):
            t = copy.deepcopy(self.ROWS)
            t[0][field] = val
            self.assertNotEqual(base, x05i.recompute_digest(t), field)
        t = copy.deepcopy(self.ROWS)
        t[0]["p_step13_sensitivity"][0]["rank"] = 2
        self.assertNotEqual(base, x05i.recompute_digest(t))
        t = copy.deepcopy(self.ROWS)
        t[0]["p_step13_sensitivity"][0]["p"] = 0.95 + 1e-9  # beyond twelve decimals is not seen, within is
        self.assertNotEqual(base, x05i.recompute_digest(t))


class SealedX05(P3Plumbing):
    def sealed(self, cfg=None, seed=8101):
        folder = self.folder()
        if cfg is None:
            a = self.new_a3(folder)
        else:
            from smpf_mas.baseline import BaselineRun
            from smpf_mas.agents.backends import ClaudeCodeTaskBackend
            from smpf_mas.cases import load_case
            a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
        self.assertEqual(self.drive_a3(a, folder, self.seeds(seed))["status"], "completed")
        return a, rx.sealed_results(rx.gather(a.run_dir), [], "EXP-EXT03")

    def test_new_x05_is_ext03_and_carries_a_matching_digest(self):
        a, doc = self.sealed()
        self.assertEqual(doc["schema_version"], "R3-ext-0.3-draft")
        self.assertEqual(doc["integrity"]["digest_method"], "SMPF-RECOMPUTE-DIGEST-1")
        self.assertEqual(doc["integrity"]["recompute_digest"], x05i.recompute_digest(doc["scores"]))
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertEqual(validate(doc, get_schema("r3x05_sealed_results")), [])

    def test_e19_numbers_edited_after_sealing_are_refused_with_or_without_the_digest(self):
        a, good = self.sealed()
        doc = json.loads(json.dumps(good))
        doc["scores"][0]["m_step12"] = 0.123       # numbers changed, digest left: DIGEST_MISMATCH
        probs = rx.x05_problems(doc)
        self.assertTrue(any("V-11b" in p and "DIGEST_MISMATCH" in p for p in probs), probs)
        with self.assertRaisesRegex(rx.SealRefused, "V-11b"):
            rx.seal(a.ctx, a.run_dir, doc)
        doc["integrity"] = x05i.integrity_block(doc["scores"])  # digest recomputed too: the pinned recompute catches it
        self.assertEqual(rx.x05_problems(doc), [])
        self.assertTrue(any("V-11" in p for p in rx.recompute_problems(doc)))
        with self.assertRaisesRegex(rx.SealRefused, "V-11"):
            rx.seal(a.ctx, a.run_dir, doc)
        self.assertFalse((a.run_dir / rx.SEALED_DIR).exists())

    def test_ext03_needs_integrity_and_ext02_without_it_is_still_accepted(self):
        a, good = self.sealed()
        no_integrity = json.loads(json.dumps(good))
        no_integrity.pop("integrity")
        self.assertTrue(any("needs integrity.recompute_digest" in p for p in rx.x05_problems(no_integrity)))
        old = json.loads(json.dumps(no_integrity))
        old["schema_version"] = "R3-ext-0.2-draft"
        self.assertEqual(rx.x05_problems(old) + rx.recompute_problems(old), [])  # an older file still validates
        wrong = json.loads(json.dumps(good))
        wrong["integrity"]["digest_method"] = "SOMETHING-ELSE"
        self.assertTrue(any("digest_method" in p for p in rx.x05_problems(wrong)) or
                        any("schema" in p for p in rx.x05_problems(wrong)))
        bad_ver = json.loads(json.dumps(good))
        bad_ver["schema_version"] = "R3-ext-0.9-draft"
        self.assertTrue(any(p.startswith("schema") for p in rx.x05_problems(bad_ver)))

    def test_q3_a_complete_file_that_cannot_be_recomputed_is_an_error_not_a_skip(self):
        a, good = self.sealed()
        doc = json.loads(json.dumps(good))
        doc["scores"][0]["q_normalized"] = None
        probs = rx.recompute_problems(doc)
        self.assertTrue(any("V11_RECOMPUTE_SKIPPED" in p for p in probs), probs)
        doc2 = json.loads(json.dumps(good))
        doc2["scores"] = []
        self.assertTrue(any("V11_RECOMPUTE_SKIPPED" in p for p in rx.recompute_problems(doc2)))
        part = json.loads(json.dumps(good))
        part["release"]["analysis_status"] = "partial"   # not complete: nothing to recompute, nothing skipped
        self.assertEqual(rx.recompute_problems(part), [])

    def test_sealed_files_carry_the_digest_and_the_log_check_passes(self):
        a, _ = self.sealed()
        first = export_run(a.run_dir)
        path = first["x05"]["path"]
        doc = read_json(path)
        self.assertEqual(doc["integrity"]["recompute_digest"], x05i.recompute_digest(doc["scores"]))
        rep = x05i.verify_log(a.run_dir, path)
        self.assertEqual((rep["status"], rep["chain_ok"], rep["sha256_matches_log"]), ("verified", True, True), rep)
        self.assertEqual(rep["problems"], [])

    def test_e20_verify_log_reports_a_swapped_file_a_broken_chain_and_an_unknown_exchange(self):
        a, _ = self.sealed()
        path = Path(export_run(a.run_dir)["x05"]["path"])
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in a.run_dir.rglob("*") if p.is_file()}
        # (1) the file's bytes changed (numbers and digest rewritten consistently): the log still names the old sha
        doc = read_json(path)
        doc["scores"][0]["m_step12"] = 0.5
        doc["integrity"] = x05i.integrity_block(doc["scores"])
        forged = tmp / path.name
        forged.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rep = x05i.verify_log(a.run_dir, forged)
        self.assertEqual(rep["status"], "failed")
        self.assertFalse(rep["sha256_matches_log"])
        self.assertTrue(any("differs from the sealed event" in p for p in rep["problems"]))
        # (2) an exchange id the log never sealed
        doc2 = read_json(path)
        doc2["exchange_id"] = "EXP-NEVER-SEALED-0001"
        other = tmp / "other.json"
        other.write_text(json.dumps(doc2), encoding="utf-8")
        rep = x05i.verify_log(a.run_dir, other)
        self.assertEqual(rep["status"], "failed")
        self.assertTrue(any("no r3_x05_sealed event" in p for p in rep["problems"]))
        # (3) a broken log chain, on a copy of the run
        copy_dir = tmp / "run_copy"
        shutil.copytree(a.run_dir, copy_dir, ignore=shutil.ignore_patterns("*.sqlite*"))
        log = copy_dir / "execution_log.jsonl"
        lines = log.read_text(encoding="utf-8").splitlines()
        rec = json.loads(lines[1])
        rec["stage"] = "tampered"
        lines[1] = json.dumps(rec, ensure_ascii=False)
        log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rep = x05i.verify_log(copy_dir, path)
        self.assertFalse(rep["chain_ok"])
        self.assertEqual(rep["status"], "failed")
        # (4) read-only: the original run and the sealed file did not change
        after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in a.run_dir.rglob("*") if p.is_file()}
        self.assertEqual({p: h for p, h in before.items() if "memory" not in p.name}, {
            p: after[p] for p in before if "memory" not in p.name})
        # (5) a missing file is reported, not raised
        self.assertEqual(x05i.verify_log(a.run_dir, tmp / "absent.json")["status"], "failed")

    def test_verify_log_cli_exit_codes(self):
        from tests.test_r3_b6 import cli
        a, _ = self.sealed()
        path = export_run(a.run_dir)["x05"]["path"]
        code, rep = cli("x05-verify-log", str(a.run_dir), path)
        self.assertEqual((code, rep["status"]), (0, "verified"), rep)
        before = Path(path).read_bytes()
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        forged = tmp / "forged.json"
        d = read_json(path)
        d["exchange_id"] = "EXP-NEVER-SEALED-0002"
        forged.write_text(json.dumps(d), encoding="utf-8")
        code, rep = cli("x05-verify-log", str(a.run_dir), forged)
        self.assertEqual((code, rep["status"]), (1, "failed"), rep)
        self.assertEqual(Path(path).read_bytes(), before)

    # ------------------------------------------------------------------ development-only SOC weights
    def test_development_only_weight_approval_is_distinct_from_formal_in_x05_and_exports(self):
        a, doc = self.sealed(cfg=dev_only_weights())
        self.assertEqual(doc["weights"]["soc_weights_status"], "approved_development_only")
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        self.assertEqual(validate(doc, get_schema("r3x05_sealed_results")), [])
        out = export_run(a.run_dir)
        from openpyxl import load_workbook
        wb = load_workbook(out["xlsx"], read_only=True, data_only=True)
        cells = [c for r in wb["排序政策"].iter_rows(values_only=True) for c in r if isinstance(c, str)]
        self.assertTrue(any("僅開發用核准" in c and "不是正式核准" in c for c in cells), cells[:30])
        from smpf_mas.exports.check import pdf_text
        self.assertIn("僅開發用核准", pdf_text(out["pdf"]))

    def test_formal_x05_refuses_development_only_weights_and_marked_status_needs_the_researcher_role(self):
        a, doc = self.sealed(cfg=dev_only_weights())
        formal = json.loads(json.dumps(doc))
        formal["evaluation_mode"] = "FORMAL"
        formal["contains_simulated"] = False
        formal["hash_conventions"]["item_hash_method"] = "SMPF-ITEMHASH-1"
        probs = rx.x05_problems(formal)
        self.assertTrue(any(p.startswith("V-10") and "development-only" in p for p in probs), probs)
        # unmarked researcher approval is unchanged ("approved"); a marked one by a non-researcher is only a test record
        self.assertEqual(rx.soc_weights_status({"approved_by_role": "researcher", "decision_id": "X"}, {"a": 1}), "approved")
        self.assertEqual(rx.soc_weights_status({"approved_by_role": "synthetic_test_reviewer",
                                                "parameter_status": "development_only"}, {"a": 1}), "development_test")
        self.assertEqual(rx.soc_weights_status({"approved_by_role": "researcher",
                                                "parameter_status": "development_test"}, {"a": 1}), "approved")
        self.assertEqual(rx.soc_weights_status({}, None), "missing")

    def test_formal_config_refuses_development_only_weights(self):
        from smpf_mas import rules_r3, workflow
        cfg = dev_only_weights()
        cfg.update(evaluation_mode="FORMAL", frozen=True, synthetic_test_only=False)
        with self.assertRaisesRegex(ValueError, "development_only"):
            workflow._check_formal_config(cfg)
        self.assertTrue(any("development_only" in p for p in rules_r3.config_problems(cfg)))


WEB_SCHEMA = Path(os.environ.get("SMPF_WEB_REPO", str(Path.home() / "smpf-eval-web"))) / "resources" / "schemas" \
    / "x05_sealed_results.schema.json"


@unittest.skipUnless(WEB_SCHEMA.exists(), "the local website repository is not present")
class WebSchemaAccepts(P3Plumbing):
    """The website's X05 schema (resources/schemas, separate repository, branch dev/r3-ext-0.3) accepts what this engine
    writes. Read-only; no database, no website code."""
    sealed = SealedX05.sealed

    def test_website_schema_accepts_a_new_ext03_x05_with_integrity_and_dev_only_status(self):
        web = json.loads(WEB_SCHEMA.read_text(encoding="utf-8"))
        for cfg in (None, dev_only_weights()):
            self.tearDown()  # a fresh scratch folder per variant (the fixture folder name is fixed)
            self.setUp()
            a, doc = self.sealed(cfg=cfg)
            self.assertEqual(validate(doc, web), [], cfg is None)
        self.assertEqual(doc["weights"]["soc_weights_status"], "approved_development_only")

    def test_website_schema_accepts_the_o_p3_02_history_fields_and_refuses_a_record_without_kind(self):
        web = json.loads(WEB_SCHEMA.read_text(encoding="utf-8"))
        a, doc = self.sealed()
        doc = json.loads(json.dumps(doc))
        rec = {"review_id": "MR-DR02-safety#1", "record_type": "re_review", "record_kind": "PERSON", "outcome": "pass",
               "supersedes_id": "MR-DR02-safety#0", "reviewer_id": "reviewer-r1", "reviewer_role": "safety_reviewer",
               "dr_item_hash": "a" * 64, "change_basis": ["dr_text_changed"], "recorded_at": "2026-12-04T10:00:00+08:00"}
        mr = {"review_id": "MR-DR02-safety", "tag": "safety", "target_ids": ["DR02"], "status": "passed",
              "reviewer_role": "safety_reviewer", "reviewed_at": "2026-12-04T10:00:00+08:00", "conditions": None,
              "responsible_role": None, "timing": None, "history": [rec], "record_type": "re_review",
              "record_kind": "PERSON", "basis": "cleared_by_re_review", "block_confirmed": False,
              "cleared_block_review_id": "MR-DR02-safety#0", "rereview_count": 1}
        doc["release"]["mandatory_reviews"] = [mr]
        self.assertEqual(validate(doc, web), [])
        bad = json.loads(json.dumps(doc))
        del bad["release"]["mandatory_reviews"][0]["history"][0]["record_kind"]
        self.assertTrue(validate(bad, web))
        # and the old shape (no new fields) still validates
        old = json.loads(json.dumps(doc))
        for k in ("history", "record_type", "record_kind", "basis", "block_confirmed", "cleared_block_review_id", "rereview_count"):
            del old["release"]["mandatory_reviews"][0][k]
        self.assertEqual(validate(old, web), [])

    @unittest.skipUnless(os.environ.get("SMPF_WEB_SCHEMA_SYNC") == "1",
                         "integration check: set SMPF_WEB_SCHEMA_SYNC=1 once both repositories carry the merged schema")
    def test_engine_and_website_x05_schemas_are_identical(self):
        eng = json.loads((Path(__file__).resolve().parents[1] / "smpf_mas" / "schemas"
                          / "r3x05_sealed_results.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(eng, json.loads(WEB_SCHEMA.read_text(encoding="utf-8")),
                         "run tools/sync_x05_schema_to_web.py after merging the engine schema")


class FixtureSamples(unittest.TestCase):
    def test_the_documented_samples_validate_against_both_versions(self):
        sample = Path(__file__).resolve().parents[1] / "docs" / "r3_exchange_samples"
        found = sorted(sample.glob("*sealed*.json"))
        for f in found:  # whatever sealed_results samples the repo carries still validate (ext-0.2 stays accepted)
            d = read_json(f)
            if d.get("exchange_type") == "sealed_results":
                self.assertEqual(validate(d, get_schema("r3x05_sealed_results")), [], f.name)


if __name__ == "__main__":
    unittest.main()
