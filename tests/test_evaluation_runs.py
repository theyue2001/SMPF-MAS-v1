"""Phase 4 evaluation on real synthetic A / B1 / B2 runs: fairness check,
mechanism-ablation integrity, objective metrics, alignment, A/B report, CLI."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from smpf_mas.evaluation.ablation import check_ablation
from smpf_mas.evaluation.cli import register
from smpf_mas.evaluation.fairness import check_fairness
from smpf_mas.evaluation.metrics import (AlignmentError, identity_alignment, load_alignment, pair_metrics,
                                         run_metrics, traceability)
from smpf_mas.evaluation.reader import RunReader, run_items
from smpf_mas.evaluation.report import compare, to_markdown, write_report
from smpf_mas.util import read_json

from tests.fixtures.evaluation.builders import SYN_A, SYN_B, alignment_file, build_runs, copy_run, edit_json


def _tree_hash(d: Path) -> dict:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(d).rglob("*")) if p.is_file()}


def _ids(res, status):
    return {c["id"] for c in res["checks"] if c["status"] == status}


_SHARED = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp(prefix="smpf_eval_"))
    runs = build_runs(SYN_B, tmp / "r")
    _SHARED.update(tmp=tmp, runs=runs, other_case=build_runs(SYN_A, tmp / "o", ("A",)),
                   other_cfg=build_runs(SYN_B, tmp / "c", ("B1",), max_domain_retries=1),
                   before={c: _tree_hash(d) for c, d in runs.items()})


def tearDownModule():
    shutil.rmtree(_SHARED["tmp"], ignore_errors=True)


class EvalRunsCase(unittest.TestCase):
    """Shares one set of synthetic runs per module; tests only read them or copy them."""

    @classmethod
    def setUpClass(cls):
        for k, v in _SHARED.items():
            setattr(cls, k, v)

    def scratch(self, name):
        d = self.tmp / "scratch" / f"{self._testMethodName}_{name}"
        d.parent.mkdir(parents=True, exist_ok=True)
        return d


class TestFairness(EvalRunsCase):
    def test_same_case_and_config_is_fair_with_flags(self):
        res = check_fairness(self.runs)
        self.assertEqual(res["status"], "fair_with_flags", res["refusals"])
        self.assertEqual(res["refusals"], [])
        self.assertTrue({"config_frozen", "model_identity", "synthetic_data"} <= _ids(res, "flag"))
        self.assertTrue({"same_input_hash", "same_config", "same_frozen_flag", "same_versions", "same_declared_model",
                         "same_method_decision", "condition_semantics_A", "condition_semantics_B1",
                         "condition_semantics_B2"} <= _ids(res, "pass"))

    def test_formal_mode_refuses_unfrozen_config(self):
        res = check_fairness(self.runs, formal=True)
        self.assertEqual(res["status"], "refused")
        self.assertIn("config_frozen", _ids(res, "refuse"))

    def test_different_case_is_refused(self):
        res = check_fairness({"A": self.other_case["A"], "B1": self.runs["B1"]})
        self.assertEqual(res["status"], "refused")
        self.assertTrue({"same_case", "same_input_hash"} <= _ids(res, "refuse"))

    def test_different_config_is_refused(self):
        res = check_fairness({"A": self.runs["A"], "B1": self.other_cfg["B1"]})
        self.assertEqual(res["status"], "refused")
        self.assertIn("same_config", _ids(res, "refuse"))

    def test_wrong_condition_semantics_is_refused(self):
        res = check_fairness({"A": self.runs["B2"], "B1": self.runs["B1"]})
        self.assertEqual(res["status"], "refused")
        detail = next(c["detail"] for c in res["checks"] if c["id"] == "condition_semantics_A")
        self.assertIn("run.json says B2", detail)
        self.assertIn("MAS-only governance events", detail)
        res = check_fairness({"A": self.runs["A"], "B1": self.runs["B2"]})
        self.assertIn("condition_semantics_B1", _ids(res, "refuse"))
        self.assertIn("distinct_runs", _ids(check_fairness({"B1": self.runs["B1"], "B2": self.runs["B1"]}), "refuse"))

    def test_tampered_log_is_refused(self):
        a = copy_run(self.runs["A"], self.scratch("x"), "A")
        p = a / "execution_log.jsonl"
        lines = p.read_text(encoding="utf-8").splitlines()
        rec = json.loads(lines[3])
        rec["status"] = "tampered"
        lines[3] = json.dumps(rec, ensure_ascii=False)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        res = check_fairness({"A": a, "B1": self.runs["B1"]})
        self.assertIn("integrity_A", _ids(res, "refuse"))

    def test_config_edited_after_run_is_refused(self):
        a = copy_run(self.runs["A"], self.scratch("x"), "A")
        edit_json(a / "run.json", lambda o: o["config"].update(frozen=True))
        res = check_fairness({"A": a, "B1": self.runs["B1"]})
        self.assertTrue({"integrity_A", "same_config", "same_frozen_flag"} <= _ids(res, "refuse"))


class TestAblationIntegrity(EvalRunsCase):
    def test_real_b1_b2_pass(self):
        res = check_ablation(self.runs["B1"], self.runs["B2"])
        self.assertEqual(res["status"], "pass", res["checks"])
        self.assertEqual(_ids(res, "not_applicable"), {"packets_no_supplementary_context"})
        ev = next(c for c in res["checks"] if c["id"] == "retrieval_absent_in_B2")["evidence"]
        self.assertGreater(ev["retrieve_ablated_rows"], 0)

    def test_tampered_config_fails(self):
        b2 = copy_run(self.runs["B2"], self.scratch("x"), "B2")
        edit_json(b2 / "run.json", lambda o: o["config"].update(max_domain_retries=5))
        res = check_ablation(self.runs["B1"], b2)
        self.assertEqual(res["status"], "fail")
        chk = next(c for c in res["checks"] if c["id"] == "config_identical_except_condition")
        self.assertEqual(chk["status"], "fail")
        self.assertEqual(chk["evidence"]["differing_keys"], ["max_domain_retries"])
        self.assertEqual(chk["evidence"]["config_hash_mismatch"], ["B2"])

    def test_b1_given_as_b2_fails(self):
        res = check_ablation(self.runs["B1"], self.runs["B1"])
        self.assertEqual(res["status"], "fail")
        self.assertTrue({"conditions", "retrieval_switch", "retrieval_absent_in_B2"} <= _ids(res, "fail"))

    def test_task_packets_checked_for_supplementary_context(self):
        root = self.scratch("x")
        dirs = {c: copy_run(self.runs[c], root, c) for c in ("B1", "B2")}
        for c, d in dirs.items():
            edit_json(d / "run.json", lambda o, d=d: o.update(backend={"type": "claude_code",
                                                                       "tasks_dir": str(d / "agent_tasks")}))
            for task in ("translate_qfd", "evaluate_soc"):
                inputs = {"evidence": []}
                if c == "B1":
                    inputs["supplementary_context"] = []
                pk = dirs[c] / "agent_tasks" / f"x__{task}__a1__00000000" / "task.json"
                pk.parent.mkdir(parents=True)
                pk.write_text(json.dumps({"task": task, "agent_id": "x", "inputs": inputs}), encoding="utf-8")
        res = check_ablation(dirs["B1"], dirs["B2"])
        chk = next(c for c in res["checks"] if c["id"] == "packets_no_supplementary_context")
        self.assertEqual(chk["status"], "pass", chk)
        leak = next((dirs["B2"] / "agent_tasks").glob("*evaluate_soc*/task.json"))
        edit_json(leak, lambda o: o["inputs"].update(supplementary_context=[{"key": "stage1/context_analysis"}]))
        res = check_ablation(dirs["B1"], dirs["B2"])
        chk = next(c for c in res["checks"] if c["id"] == "packets_no_supplementary_context")
        self.assertEqual((chk["status"], res["status"]), ("fail", "fail"))


class TestRunMetrics(EvalRunsCase):
    def test_every_metric_has_definition_and_fraction(self):
        for cond, d in self.runs.items():
            with self.subTest(cond=cond):
                m = run_metrics(d)
                for key in ("evidence_traceability", "unsupported_items", "researcher_inference_only",
                            "cross_stage_consistency", "abstention", "human_intervention", "resources"):
                    self.assertTrue(m[key]["definition"], key)
                tr = m["evidence_traceability"]["overall"]
                self.assertEqual((tr["strict"]["numerator"], tr["strict"]["denominator"]), (9, 9))
                self.assertEqual((tr["link_level"]["numerator"], tr["link_level"]["denominator"]), (19, 19))
                self.assertEqual((m["unsupported_items"]["numerator"], m["unsupported_items"]["denominator"]), (0, 9))
                self.assertEqual(m["cross_stage_consistency"]["numerator"], 0)
                self.assertEqual(m["cross_stage_consistency"]["denominator"], 6)
                self.assertIsNone(m["resources"]["tokens_in"])
                self.assertIn("OD-17", m["resources"]["tokens_note"])
                self.assertGreater(m["resources"]["wall_clock_ms"], 0)
        a, b1 = run_metrics(self.runs["A"]), run_metrics(self.runs["B1"])
        self.assertIn("condition A", a["cross_stage_consistency"]["mode"])
        self.assertEqual(a["human_intervention"]["escalations"], 0)
        self.assertEqual(b1["human_intervention"]["escalations"], 3)
        self.assertEqual(b1["human_intervention"]["human_decisions_by_type"], {"accept": 3})
        self.assertEqual(b1["human_intervention"]["reviewer_roles"], ["synthetic_test_reviewer"])

    def test_traceability_counts_invalid_links(self):
        with RunReader(self.runs["B1"]) as r:
            items = copy.deepcopy(run_items(r))
            items["needs"][0]["evidence_ids"] = ["E999"]          # UR01: unknown ID
            items["requirements"][0]["evidence_ids"] = []          # DR01: nothing cited
            items["soc"][1]["evidence_ids"] = ["E001", "E999"]     # SOC DR02: one invalid link
            t = traceability(r, items)
            ov = t["evidence_traceability"]["overall"]
            self.assertEqual([ov[v]["numerator"] for v in ("strict", "lenient", "link_level")], [6, 7, 14])
            self.assertEqual([ov[v]["denominator"] for v in ("strict", "lenient", "link_level")], [9, 9, 16])
            self.assertEqual(t["unsupported_items"]["items"], ["UR:UR01", "DR:DR01"])
            ev = r.evidence()
            ev["E002"]["evidence_type"] = "researcher_inference"
            ev["E003"]["source_locator"] = None
            r.evidence = lambda: ev
            t = traceability(r, run_items(r))
            ov = t["evidence_traceability"]["overall"]
            self.assertEqual((ov["strict"]["numerator"], ov["lenient"]["numerator"]), (2, 8))
            self.assertEqual(t["unsupported_items"]["items"], ["UR:UR03"])
            self.assertEqual(t["researcher_inference_only"]["items"], ["UR:UR02", "DR:DR03"])
            self.assertTrue(any("no source_locator" in x for x in t["evidence_traceability"]["invalid_links"]))

    def test_cross_stage_rewrite_detected(self):
        for cond, kind in (("B1", "rewrite_while_approved"), ("A", "rewrite_after_handoff")):
            with self.subTest(cond=cond):
                d = copy_run(self.runs[cond], self.scratch(cond), cond)
                db = sqlite3.connect(str(d / "memory.sqlite"))
                row = db.execute("SELECT case_id,condition_id,run_id,key,version,payload,payload_hash,evidence_ids,"
                                 "writer,created_at FROM entries WHERE key='stage1/needs' ORDER BY version DESC").fetchone()
                db.execute("INSERT INTO entries(case_id,condition_id,run_id,key,version,payload,payload_hash,"
                           "evidence_ids,writer,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           row[:4] + (row[4] + 1,) + row[5:])
                db.commit()
                db.close()
                cs = run_metrics(d)["cross_stage_consistency"]
                self.assertEqual([v["kind"] for v in cs["violations"]], [kind])
                self.assertEqual((cs["numerator"], cs["denominator"]), (1, 6))


class TestCrossRunMetrics(EvalRunsCase):
    def test_refused_without_alignment(self):
        res = pair_metrics(self.runs["A"], self.runs["B1"], None, 2)
        for m in ("top_k_overlap", "rank_correlation", "classification_kappa", "soc_icc"):
            self.assertEqual(res[m]["status"], "not_computable_without_alignment")
        self.assertIsNone(res["alignment"])

    def test_identity_alignment_is_declared_in_output(self):
        res = pair_metrics(self.runs["A"], self.runs["B1"], identity_alignment("fixture runs"), 2)
        self.assertEqual(res["alignment"]["kind"], "identity_declared")
        self.assertIn("DECLARED BY THE CALLER", res["alignment"]["statement"])
        rc = res["rank_correlation"]["by_ranking"]["weighted_additive_rank"]
        self.assertEqual((rc["spearman_rho"]["value"], rc["kendall_tau_b"]["value"]), (1.0, 1.0))
        self.assertEqual(res["top_k_overlap"]["by_ranking"]["final_order"]["value"], 1.0)
        self.assertEqual(res["classification_kappa"]["by_layer"]["design_category"]["value"], 1.0)
        icc = res["soc_icc"]["by_scope"]["pooled_three_dimensions"]
        self.assertEqual(icc["n_targets"], 9)
        self.assertAlmostEqual(icc["icc_2_1_absolute_agreement"]["value"], 1.0, places=12)

    def test_human_alignment_pairs_items_not_ids(self):
        with RunReader(self.runs["A"]) as ra, RunReader(self.runs["B1"]) as rb:
            ida, idb = ra.run_id, rb.run_id
        path = alignment_file(self.scratch("al.json"), ida, idb)
        res = pair_metrics(self.runs["A"], self.runs["B1"], load_alignment(path), 2)
        self.assertEqual(res["alignment"]["kind"], "human_file")
        rc = res["rank_correlation"]["by_ranking"]["qfd_only_rank"]
        # pairs (DR01,DR01) (DR02,DR03) (DR03,DR02): ranks x=[1,2,3], y=[1,3,2] -> rho 0.5, tau-b 1/3
        self.assertAlmostEqual(rc["spearman_rho"]["value"], 0.5, places=12)
        self.assertAlmostEqual(rc["kendall_tau_b"]["value"], 1 / 3, places=12)
        tk = res["top_k_overlap"]["by_ranking"]["qfd_only_rank"]
        # A top-2 {DR01, DR02} maps to {DR01, DR03}; B1 top-2 {DR01, DR02} -> 1/2
        self.assertEqual((tk["numerator"], tk["denominator"], tk["value"]), (1, 2, 0.5))

    def test_alignment_errors(self):
        with RunReader(self.runs["A"]) as ra, RunReader(self.runs["B1"]) as rb:
            ida, idb = ra.run_id, rb.run_id
        good = read_json(alignment_file(self.scratch("al.json"), ida, idb))
        cases = {
            "unknown_item": lambda o: o["requirements"][0].update({ida: "DR99"}),
            "not_one_to_one": lambda o: o["requirements"][1].update({idb: "DR01"}),
            "run_not_covered": lambda o: o.update(json.loads(json.dumps(o).replace(idb, "RUN-20000101T000000-000000"))),
        }
        for name, edit in cases.items():
            with self.subTest(case=name):
                obj = copy.deepcopy(good)
                edit(obj)
                p = self.scratch(f"{name}.json")
                p.write_text(json.dumps(obj), encoding="utf-8")
                al = load_alignment(p)
                with self.assertRaises(AlignmentError):
                    pair_metrics(self.runs["A"], self.runs["B1"], al, 2)
        bad = dict(good, method="text_similarity")
        p = self.scratch("method.json")
        p.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(AlignmentError):
            load_alignment(p)

    def test_final_order_without_shared_decision_is_not_computable(self):
        a = copy_run(self.runs["A"], self.scratch("x"), "A")
        db = sqlite3.connect(str(a / "memory.sqlite"))
        db.execute("DELETE FROM entries WHERE key='stage4/final_selection'")
        db.commit()
        db.close()
        res = pair_metrics(a, self.runs["B1"], identity_alignment(), 2)
        self.assertEqual(res["rank_correlation"]["by_ranking"]["final_order"]["status"], "not_computable")
        self.assertEqual(res["top_k_overlap"]["by_ranking"]["final_order"]["status"], "not_computable")
        self.assertEqual(res["top_k_overlap"]["by_ranking"]["qfd_only_rank"]["status"], "ok")
        rep = compare({"A": a, "B1": self.runs["B1"]}, identity_alignment(), 2)
        self.assertIn("| final_order | — | 不可計算", to_markdown(rep))

    def test_top_k_needs_explicit_k(self):
        res = pair_metrics(self.runs["A"], self.runs["B1"], identity_alignment(), None)
        self.assertEqual(res["top_k_overlap"]["by_ranking"]["qfd_only_rank"]["status"], "not_computed")
        res = pair_metrics(self.runs["A"], self.runs["B1"], identity_alignment(), 9)
        self.assertEqual(res["top_k_overlap"]["by_ranking"]["qfd_only_rank"]["status"], "not_computable")


class TestReportAndCli(EvalRunsCase):
    def test_compare_writes_json_and_markdown(self):
        rep = compare(self.runs, None, None)
        self.assertEqual(rep["status"], "reported")
        self.assertEqual(rep["comparisons"]["B1_vs_B2"]["ablation_integrity"]["status"], "pass")
        out = write_report(rep, self.scratch("rep"))
        md = Path(out["markdown"]).read_text(encoding="utf-8")
        self.assertIn("公平性檢查", md)
        self.assertIn("不可計算", md)
        self.assertNotIn("winner", json.dumps(rep["comparisons"]).lower())
        self.assertEqual(read_json(out["json"])["status"], "reported")
        refused = compare({"A": self.other_case["A"], "B1": self.runs["B1"]})
        self.assertEqual((refused["status"], refused["runs"]), ("refused", None))
        self.assertIn("不產生比較指標", to_markdown(refused))

    def cli(self, *argv):
        p = argparse.ArgumentParser()
        register(p.add_subparsers(dest="cmd", required=True))
        args = p.parse_args(["eval", *map(str, argv)])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = args.fn(args)
        return rc, json.loads(buf.getvalue())

    def test_cli_subcommands(self):
        a, b1, b2 = (self.runs[c] for c in ("A", "B1", "B2"))
        rc, out = self.cli("check-fairness", "--a", a, "--b1", b1, "--b2", b2)
        self.assertEqual((rc, out["status"]), (0, "fair_with_flags"))
        rc, out = self.cli("check-fairness", "--a", self.other_case["A"], "--b1", b1)
        self.assertEqual((rc, out["status"]), (2, "refused"))
        rc, out = self.cli("ablation-check", "--b1", b1, "--b2", b2)
        self.assertEqual((rc, out["status"]), (0, "pass"))
        rc, out = self.cli("metrics", a, "--with", b1, "--identity-alignment", "--k", 2)
        self.assertEqual(rc, 0)
        self.assertEqual(out["pair"]["alignment"]["kind"], "identity_declared")
        rc, out = self.cli("compare", "--a", a, "--b1", b1, "--b2", b2, "--k", 2, "--identity-alignment",
                           "--out", self.scratch("cli"))
        self.assertEqual((rc, out["status"]), (0, "reported"))
        self.assertTrue(Path(out["markdown"]).exists())

    def test_runs_never_modified(self):
        compare(self.runs, identity_alignment(), 2)
        for c in self.runs:
            run_metrics(self.runs[c])
        self.assertEqual({c: _tree_hash(d) for c, d in self.runs.items()}, self.before)


if __name__ == "__main__":
    unittest.main()
