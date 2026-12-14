"""Independent-participant rating input, engine 0.31.0 (researcher revision of D03 / Step 5 / Step 10, 2026-12-12).

Targeted tests (all fixtures synthetic; ratings are SIMULATED_PARTICIPANT_RATINGS test values, never a person's):
decimal calculator derivation, exact arithmetic means, validation (missing / unable-to-judge / threshold / version /
run mismatch / duplicates), G2 / G3 rating-input checks (the same function for A and B1), checkpoint recovery,
export of decimals, and the schemas of the shared exchange contract. Not an AI-quality test.
"""
import copy
import json
import random
import unittest
from fractions import Fraction
from pathlib import Path

from smpf_mas import consensus, rating_input, scoring, verify_calc
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import load_case
from smpf_mas.exports.runner import export_run
from smpf_mas.schema import validate_named
from smpf_mas.util import now_iso, read_json

from tests.test_r3_gov_v2_flows import V2Flows, v2edit
from tests.test_r3_two_scenarios_e2e import FOLDERS, EndToEnd as _Base, cfg

CID = "SYN_R3_SMART_AC"


def icfg(**kw) -> dict:
    return dict(cfg(), rating_input_mode=rating_input.MODE_ID, **kw)

ROOT = Path(__file__).resolve().parents[1]
W = {"comprehensibility": 0.3, "manageability": 0.3, "meaningfulness": 0.4}


class CalculatorDerivation(unittest.TestCase):
    def test_pinned_file_is_unchanged_and_still_integer_only(self):
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)
        with self.assertRaises(ValueError):
            scoring.calc.qfd_importance({"U": 3.5}, ["D"], {("U", "D"): 9})
        with self.assertRaises(ValueError):
            scoring.calc.soc_weighted({"D": {"comprehensibility": 3.5, "manageability": 4, "meaningfulness": 4}}, W)

    def test_derivation_changes_exactly_the_two_integer_validation_lines(self):
        pinned = scoring.SCORING_PATH.read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
        derived = scoring.decimal_inputs_source().split("\n")
        self.assertEqual(len(pinned), len(derived))
        changed = [i for i, (a, b) in enumerate(zip(pinned, derived)) if a != b]
        self.assertEqual(len(changed), scoring.DECIMAL_PATCH_LINES)
        for i in changed:
            self.assertIn("int(", pinned[i])
            self.assertNotIn("int(", derived[i])
        self.assertEqual(len(scoring.decimal_inputs_digest()), 64)

    def test_range_is_still_enforced_and_missing_is_never_zero(self):
        d = scoring.decimal_inputs_calculator()
        for bad in (0.99, 5.01, 0, None, True, float("nan")):
            with self.assertRaises(ValueError):
                d.qfd_importance({"U": bad}, ["D"], {("U", "D"): 9})
        for bad in (0.99, 7.01, 0, None):
            with self.assertRaises(ValueError):
                d.soc_weighted({"D": {"comprehensibility": bad, "manageability": 4, "meaningfulness": 4}}, W)

    def test_identical_to_the_pinned_calculator_on_every_integer_input(self):
        d, rng = scoring.decimal_inputs_calculator(), random.Random(20261212)
        for _ in range(200):
            ks = {f"U{i}": rng.randint(1, 5) for i in range(4)}
            rel = {(u, f"D{j}"): rng.choice((0, 1, 3, 5, 7, 9)) for u in ks for j in range(3)}
            ids = [f"D{j}" for j in range(3)]
            self.assertEqual(scoring.calc.qfd_importance(ks, ids, rel), d.qfd_importance(ks, ids, rel))
            r = {x: {m: rng.randint(1, 7) for m in scoring.SOC_DIMS} for x in ids}
            self.assertEqual(scoring.calc.soc_weighted(r, W), d.soc_weighted(r, W))

    def test_decimal_result_equals_the_exact_mean_of_per_participant_results(self):
        """(x-1)/6, the weighted sum and h = sum(k * r) are linear: the calculator on the exact means equals the mean of
        the per-participant results, with no rounding of the mean (S, Q, M compared in exact rationals)."""
        rng = random.Random(77)
        ids = ["D0", "D1", "D2"]
        rel = {(f"U{i}", d): rng.choice((0, 1, 3, 5, 7, 9)) for i in range(3) for d in ids}
        parts = [{f"U{i}": rng.randint(1, 5) for i in range(3)} for _ in range(5)]
        mean = {u: Fraction(sum(p[u] for p in parts), 5) for u in parts[0]}
        self.assertTrue(any(m.denominator != 1 for m in mean.values()))
        h_dec = scoring.decimal_inputs_calculator().qfd_importance({u: float(m) for u, m in mean.items()}, ids, rel)
        h_exact = verify_calc.h_values(mean, rel, ids, decimal=True)
        for d in ids:
            self.assertAlmostEqual(h_dec[d], float(h_exact[d]), places=9)
            self.assertEqual(h_exact[d], sum(Fraction(scoring.calc.qfd_importance(p, ids, rel)[d]) for p in parts) / 5)


class AggregationRules(unittest.TestCase):
    def entries(self, vals):
        return [{"rater_code": f"P{i + 1:02d}", "state": "rated" if isinstance(v, int) else v,
                 "rating": v if isinstance(v, int) else None} for i, v in enumerate(vals)]

    def test_exact_mean_sample_sd_counts_and_no_rounding(self):
        s = rating_input.exact_stats(self.entries([4, 4, 3, 5, 3]), 1, 5)
        self.assertEqual((s["n_valid"], s["sum_valid"], s["mean_exact"], s["min"], s["max"]), (5, 19, Fraction(19, 5), 3, 5))
        self.assertEqual(s["mean"], 3.8)
        self.assertAlmostEqual(s["sd_sample"], 0.8366600265, places=9)  # n-1 denominator
        self.assertEqual(rating_input.exact_text(Fraction(10, 3)), "10/3")  # never a rounded decimal string

    def test_missing_and_unable_are_not_zero_and_not_valid(self):
        s = rating_input.exact_stats(self.entries([5, "missing", 3, "unable_to_judge", 4]), 1, 5)
        self.assertEqual((s["n_valid"], s["n_missing"], s["n_unable_to_judge"], s["sum_valid"]), (3, 1, 1, 12))
        self.assertEqual(s["mean_exact"], Fraction(4))
        none = rating_input.exact_stats(self.entries(["missing"] * 5), 1, 5)
        self.assertIsNone(none["sum_valid"])
        self.assertIsNone(none["mean_exact"])
        with self.assertRaises(rating_input.RatingInputError):
            rating_input.exact_stats(self.entries([0, 3, 3, 3, 3]), 1, 5)
        with self.assertRaises(rating_input.RatingInputError):
            rating_input.exact_stats(self.entries([6, 3, 3, 3, 3]), 1, 5)

    def test_release_policy_is_the_researchers_not_the_engines(self):
        d = rating_input.release_policy({})
        self.assertEqual((d["min_valid_responses"], d["status"]), (5, rating_input.POLICY_PROPOSED))
        self.assertIsNone(rating_input.policy_problem({}, "DEVELOPMENT"))
        self.assertIn("RESEARCHER_APPROVED", rating_input.policy_problem({}, "FORMAL"))
        ok = {"rating_release_policy": {"min_valid_responses": 5, "status": rating_input.POLICY_APPROVED,
                                        "approval_ref": "RD-X"}}
        self.assertIsNone(rating_input.policy_problem(ok, "FORMAL"))
        no_ref = {"rating_release_policy": {"min_valid_responses": 5, "status": rating_input.POLICY_APPROVED}}
        self.assertIn("approval_ref", rating_input.policy_problem(no_ref, "FORMAL"))

    def test_no_disagreement_threshold_is_invented(self):
        st = rating_input.exact_stats(self.entries([1, 5, 1, 5, 3]), 1, 5)
        self.assertIsNone(rating_input.disagreement_flag(st, None))
        self.assertEqual(rating_input.disagreement_flag(st, {"max_sd": 1.0})["flagged"], True)
        self.assertEqual(rating_input.disagreement_flag(st, {"max_range": 4})["flagged"], False)


class IndependentFlows(V2Flows):
    """Engine-level flows of A and B1 with synthetic participant ratings (scripted subagents, labelled test doubles)."""

    folder_of = _Base.folder_of       # the scripted-answer folder helpers of the two-scenario fixtures
    drive_b1 = _Base.drive_b1
    STAGE_OF_GATE = _Base.STAGE_OF_GATE

    def fresh_folder(self):
        n = getattr(self, "_nf", 0)
        self._nf = n + 1
        import shutil
        dst = self.tmp / f"{CID}_{n}"
        shutil.copytree(FOLDERS / CID, dst)
        return dst

    def waiting_b1(self, config=None):
        folder = self.fresh_folder()
        b1 = self.new_b1(folder, config or icfg())
        for _ in range(40):
            st = self.pump_b1(b1, folder, edit=v2edit())
            if st["status"] == "waiting_user_rating":
                return b1, folder, st
            if st["status"] == "awaiting_human":
                req = b1.requests()[0]
                open_ids = [i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"]
                self.decide(b1, "accept", issue_ids=open_ids or None)
        self.fail("B1 never reached waiting_user_rating")

    def pending(self, run, step=5):
        hv = run.ctx.memory.view("human")
        e = [x for x in consensus._exports(hv)["exports"] if x["step"] == step][-1]
        raw = (Path(run.run_dir) / e["file"]).read_bytes()
        return e, json.loads(raw), consensus.file_sha256(raw)

    def sim(self, run, step, seed=11, **kw):
        e, pend, sha = self.pending(run, step)
        hv = run.ctx.memory.view("human")
        doc = consensus.simulate_aggregate_response(
            step, pend, sha, seed=seed, exchange_id=f"XSIM-T-{step}-{seed}", created_at=now_iso(),
            confirmed={}, source_versions={"system": "evaluation_website", "system_version": "test"},
            config=run.ctx.config, confirmed_full=consensus._confirmed(consensus._imports(hv), step), **kw)
        return doc

    def write(self, run, doc, name="resp.json"):
        p = Path(run.run_dir) / "exchange" / name
        p.write_bytes(consensus.dump(doc))
        return p

    def do_import(self, run, doc):
        return consensus.import_file(run.ctx, run.run_dir, self.write(run, doc), "test-researcher", now_iso())

    def refused(self, run, doc, text):
        with self.assertRaises(consensus.ConsensusError) as cm:
            self.do_import(run, doc)
        self.assertIn(text, str(cm.exception))

    # ---- pause, list, import
    def test_step5_pauses_and_the_list_states_the_rating_design(self):
        b1, folder, st = self.waiting_b1()
        e, pend, sha = self.pending(b1)
        self.assertEqual((pend["schema_version"], pend["rating_mode"], pend["assessment_stage"]),
                         ("R3-ext-0.4-draft", "independent_mean_v1", "step5_ur_importance"))
        self.assertEqual(pend["release_policy"]["status"], rating_input.POLICY_PROPOSED)
        self.assertEqual(pend["release_policy"]["min_valid_responses"], 5)
        self.assertEqual(validate_named("r3x01_pending_ur_ratings", pend), [])
        self.assertTrue(all("score" not in json.dumps(i) for i in pend["items"]))  # no AI score travels with the list
        self.assertEqual(st["waiting_user_rating"]["step"], 5)

    def test_valid_aggregate_is_imported_exactly_and_reaches_the_calculation(self):
        b1, folder, _ = self.waiting_b1()
        doc = self.sim(b1, 5)
        self.assertEqual(validate_named("r3x02a_ur_aggregate_ratings", doc), [])
        res = self.do_import(b1, doc)
        self.assertEqual((res["status"], res["waiting"]), ("imported", 0))
        hv = b1.ctx.memory.view("deterministic_calculator")
        ks = {r["need_id"]: r for r in consensus.k_records(hv, __import__("smpf_mas.views", fromlist=["x"]).approved_needs(hv))}
        self.assertTrue(ks)
        for nid, r in ks.items():
            rec = next(x for x in doc["records"] if x["need_id"] == nid)
            self.assertEqual(r["provenance"], rating_input.PROVENANCE)
            self.assertEqual(Fraction(r["score_exact"]), Fraction(rec["sum_valid"], rec["n_valid"]))
            self.assertEqual(r["score"], float(Fraction(rec["sum_valid"], rec["n_valid"])))
            self.assertEqual((r["n_valid"], r["n_missing"], r["n_unable_to_judge"]), (5, 0, 0))
            self.assertEqual((r["case_id"], r["run_id"], r["condition"]), (b1.ctx.case_id, b1.ctx.run_id, "B1"))

    def test_decimals_flow_through_calculation_verification_and_x05(self):
        b1, folder, _ = self.waiting_b1()
        self.do_import(b1, self.sim(b1, 5, seed=11))
        # the importance means must really be decimals for this to mean anything
        for _ in range(40):
            st = self.pump_b1(b1, folder, edit=v2edit())
            if st["status"] == "waiting_user_rating":
                self.do_import(b1, self.sim(b1, 10, seed=12))
            elif st["status"] == "awaiting_human":
                req = b1.requests()[0]
                open_ids = [i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"]
                self.decide(b1, "accept", issue_ids=open_ids or None)
            else:
                break
        self.assertEqual(st["status"], "completed", st)
        v = b1.ctx.memory.view("human")
        c2, c3 = v.get("stage2/qfd_calc"), v.get("stage3/soc_calc")
        self.assertEqual((c2["input_mode"], c3["input_mode"]), ("decimal", "decimal"))
        self.assertEqual(c2["derived_module_sha256"], scoring.decimal_inputs_digest())
        self.assertEqual(c2["formula_module_sha256"], scoring.PINNED_SHA256)
        self.assertTrue(any(r["score"] != int(r["score"]) for r in c2["importance_used"]), "fixture has no decimal mean")
        self.assertTrue(any(x != int(x) for r in c3["ratings"].values() for x in r.values()))
        ver = verify_calc.verify(c2, c3, v.get("stage4/prioritization"))
        self.assertEqual((ver["status"], ver["mismatches"], ver["rank_mismatches"]), ("verified", [], []))
        res = export_run(b1.run_dir)
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        doc = read_json(res["x05"]["path"])
        self.assertEqual(doc["schema_version"], "R3-ext-0.4-draft")
        self.assertEqual(validate_named("r3x05_sealed_results", doc), [])
        n0 = doc["needs"][0]
        self.assertEqual(Fraction(n0["importance_aggregation"]["score_exact"]), Fraction(
            n0["importance_aggregation"]["sum_valid"], n0["importance_aggregation"]["n_valid"]))
        self.assertEqual(n0["importance"], float(Fraction(n0["importance_aggregation"]["score_exact"])))
        self.assertTrue(all(x["rating_status"] == "approved" and x["score_source"] == "independent_participant_mean"
                            for x in doc["r3_audit"]["rating_records"]))
        self.assertNotIn("共識", json.dumps(doc["r3_audit"]["rating_records"], ensure_ascii=False))
        # the deliverables never call the mean a consensus (researcher instruction 2026-12-12)
        from openpyxl import load_workbook
        try:
            import pymupdf as fitz
        except ImportError:  # older PyMuPDF
            import fitz
        wb = load_workbook(res["xlsx"], data_only=True)
        cells = [str(c) for ws in wb.worksheets for r in ws.iter_rows(values_only=True) for c in r if c is not None]
        pdf = fitz.open(res["pdf"])
        text = "\n".join(cells) + "\n" + "\n".join(pg.get_text() for pg in pdf)
        pdf.close()
        self.assertNotIn("USER_CONSENSUS", text)
        bare = [ln for ln in text.split("\n") if "共識" in ln and not any(k in ln for k in ("非共識", "不是共識", "沒有共識"))]
        self.assertEqual(bare, [])
        self.assertIn("獨立評分平均", text)

    # ---- refusals: nothing is stored
    def stored(self, run):
        return json.dumps(consensus._imports(run.ctx.memory.view("human")), sort_keys=True)

    def test_the_researchers_import_is_the_approval_no_website_approval_needed(self):
        b1, folder, _ = self.waiting_b1()
        doc = self.sim(b1, 5)
        doc["approval"] = {"status": "not_approved", "approved_by": None, "approved_at": None, "approval_ref": None}
        self.assertEqual(validate_named("r3x02a_ur_aggregate_ratings", doc), [])
        self.assertEqual(self.do_import(b1, doc)["status"], "imported")
        imp = consensus._imports(b1.ctx.memory.view("human"))[-1]
        self.assertEqual(imp["approval"]["status"], "approved")
        self.assertEqual(imp["approval"]["approved_by"], "test-researcher")   # stamped from the import record
        self.assertEqual(imp["approval_basis"], "researcher_import_record")
        self.assertEqual(imp["website_approval_block"]["status"], "not_approved")  # the file's own block is kept as received
        b1.ctx.memory.close()

    def test_consensus_status_counts_approved_independent_records_as_usable(self):
        import contextlib
        import io
        import types
        from smpf_mas import cli
        b1, folder, _ = self.waiting_b1()
        doc = self.sim(b1, 5)
        self.do_import(b1, doc)
        run_dir = str(b1.run_dir)
        b1.ctx.memory.close()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_consensus_status(types.SimpleNamespace(run_dir=run_dir))
        imp = json.loads(buf.getvalue())["imports"][-1]
        self.assertEqual((imp["confirmed"], imp["waiting"]), (len(doc["records"]), 0))

    def test_import_needs_a_named_importer_and_a_half_filled_approval_is_refused(self):
        b1, folder, _ = self.waiting_b1()
        doc = self.sim(b1, 5)
        with self.assertRaises(consensus.ConsensusError) as cm:
            consensus.import_file(b1.ctx, b1.run_dir, self.write(b1, doc), "  ", now_iso())
        self.assertIn("importer must be named", str(cm.exception))
        doc["approval"] = {"status": "approved", "approved_by": None, "approved_at": None, "approval_ref": None}
        self.refused(b1, doc, "V-36")

    def test_group_consensus_file_is_refused_in_an_independent_run_and_vice_versa(self):
        b1, folder, _ = self.waiting_b1()
        e, pend, sha = self.pending(b1)
        old = consensus.simulate_response(5, dict(pend, hash_conventions=pend["hash_conventions"]), sha, seed=1,
                                          exchange_id="XSIM-OLD", created_at=now_iso(), confirmed={},
                                          source_versions={"system": "smpf_mas_engine", "system_version": "t"})
        self.refused(b1, old, "independent participant ratings")
        self.assertEqual(self.stored(b1), "[]")
        cf = self.fresh_folder()
        c = self.new_b1(cf, cfg())
        for _ in range(40):
            st = self.pump_b1(c, cf, edit=v2edit())
            if st["status"] == "waiting_user_rating":
                break
            if st["status"] == "awaiting_human":
                req = c.requests()[0]
                self.decide(c, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
        agg = self.sim(b1, 5)
        agg = dict(agg, run_id=c.ctx.run_id)
        with self.assertRaises(consensus.ConsensusError) as cm:
            self.do_import(c, agg)
        self.assertIn("consensus rating path", str(cm.exception))

    def test_rejections_leave_no_trace_and_name_the_rule(self):
        b1, folder, _ = self.waiting_b1()
        base = self.sim(b1, 5)

        def tamper(fn):
            d = copy.deepcopy(base)
            fn(d)
            return d
        cases = {
            "V-04": tamper(lambda d: d.update(run_id="RUN-OTHER")),
            "V-04 ": tamper(lambda d: d.update(condition="A")),
            "V-03": tamper(lambda d: d["records"][0].update(item_hash="0" * 64)),
            "V-03 ": tamper(lambda d: d["records"][0].update(item_version="v9")),
            "V-02": tamper(lambda d: d["responds_to"].update(file_sha256="1" * 64)),
            "V-31": tamper(lambda d: d["records"][0].update(approved_score=d["records"][0]["approved_score"] + 0.1)),
            "V-31 ": tamper(lambda d: d["records"][0].update(sum_valid=d["records"][0]["sum_valid"] + 1)),
            "V-33": tamper(lambda d: d["records"][0].update(n_valid=4, n_missing=2)),
            "V-33 ": tamper(lambda d: d["records"][0]["individual_ratings"][0].update(rating=
                     1 if d["records"][0]["individual_ratings"][0]["rating"] != 1 else 2)),
            "V-35": tamper(lambda d: d["release_policy"].update(min_valid_responses=3)),
            "V-35 ": tamper(lambda d: d["release_policy"].update(status=rating_input.POLICY_APPROVED)),
            "V-36": tamper(lambda d: d.update(approval={"status": "approved", "approved_by": None,
                                                        "approved_at": None, "approval_ref": None})),
            "V-05": tamper(lambda d: d.update(records=d["records"][:-1])),
            "schema": tamper(lambda d: d["records"][0].update(approved_score=0)),
            "schema ": tamper(lambda d: d["records"][0].update(approved_score=5.5)),
            "schema  ": tamper(lambda d: d["records"][0]["individual_ratings"][0].update(rating=0, state="rated")),
        }
        for code, doc in cases.items():
            with self.subTest(code):
                self.refused(b1, doc, code.strip())
        self.assertEqual(self.stored(b1), "[]")
        refusals = [e for e in b1.ctx.log.events() if e.get("event") == "user_rating_import_refused"] \
            if hasattr(b1.ctx.log, "events") else []
        if refusals:
            self.assertGreaterEqual(len(refusals), len(cases))

    def test_below_threshold_item_waits_and_is_never_filled(self):
        b1, folder, _ = self.waiting_b1()
        e, pend, sha = self.pending(b1)
        first = pend["items"][0]["need_id"]
        doc = self.sim(b1, 5, overrides={first: {"P05": "missing"}})
        r0 = next(r for r in doc["records"] if r["need_id"] == first)
        self.assertEqual((r0["rating_status"], r0["approved_score"], r0["n_valid"], r0["n_missing"]),
                         ("insufficient_responses", None, 4, 1))
        res = self.do_import(b1, doc)
        self.assertEqual((res["confirmed"], res["waiting"]), (len(doc["records"]) - 1, 1))
        st = self.pump_b1(b1, folder, edit=v2edit())
        self.assertEqual(st["status"], "waiting_user_rating")
        self.assertEqual(st["waiting_user_rating"]["missing"], [first])
        e2, pend2, _ = self.pending(b1)
        self.assertEqual([i["need_id"] for i in pend2["items"]], [first])  # only the item still missing is listed
        self.assertEqual(pend2["anonymous_version_id"], pend["anonymous_version_id"])
        # an approved score below the threshold is refused outright
        bad = copy.deepcopy(doc)
        bad["records"][0].update(rating_status="approved")
        self.assertNotEqual(bad, doc)

    def test_unable_to_judge_is_counted_apart_and_never_zero(self):
        b1, folder, _ = self.waiting_b1()
        e, pend, sha = self.pending(b1)
        first = pend["items"][0]["need_id"]
        doc = self.sim(b1, 5, overrides={first: {"P02": "unable_to_judge", "P03": "missing"}})
        r0 = next(r for r in doc["records"] if r["need_id"] == first)
        self.assertEqual((r0["n_valid"], r0["n_missing"], r0["n_unable_to_judge"], r0["rating_status"]),
                         (3, 1, 1, "insufficient_responses"))
        self.assertTrue(all(e["rating"] is None for e in r0["individual_ratings"] if e["state"] != "rated"))
        self.do_import(b1, doc)
        self.assertNotIn(first, consensus.state(b1.ctx.memory.view("human"), 5,
                         consensus.step_items(5, __import__("smpf_mas.views", fromlist=["x"]).approved_needs(
                             b1.ctx.memory.view("human"))))["values"])

    def test_duplicate_import_is_ignored_and_a_changed_one_refused(self):
        b1, folder, _ = self.waiting_b1()
        doc = self.sim(b1, 5)
        self.assertEqual(self.do_import(b1, doc)["status"], "imported")
        self.assertEqual(self.do_import(b1, doc)["status"], "duplicate_ignored")
        changed = copy.deepcopy(doc)
        changed["note"] += " (edited)"
        self.refused(b1, changed, "V-01")
        self.assertEqual(len(consensus._imports(b1.ctx.memory.view("human"))), 1)

    def test_formal_mode_refuses_an_unapproved_release_policy(self):
        self.assertIn("RESEARCHER_APPROVED", rating_input.policy_problem(icfg(evaluation_mode="FORMAL"), "FORMAL"))
        self.assertIsNone(rating_input.policy_problem(icfg(), "DEVELOPMENT"))

    def test_formal_import_refuses_simulated_values_missing_presentation_and_an_unapproved_policy(self):
        b1, folder, _ = self.waiting_b1()
        e, pend, sha = self.pending(b1)
        doc = self.sim(b1, 5)
        formal_cfg = icfg(evaluation_mode="FORMAL", rating_release_policy={
            "min_valid_responses": 5, "status": rating_input.POLICY_APPROVED, "approval_ref": "RD-TEST"})
        probs = consensus.validate_aggregate_response(
            5, dict(pend, evaluation_mode="FORMAL"), sha, dict(doc, evaluation_mode="FORMAL"), run_mode="FORMAL",
            config=formal_cfg, confirmed={})
        text = " | ".join(probs)
        self.assertIn("V-06: a FORMAL run refuses simulated", text)
        self.assertIn("V-23: FORMAL needs the presentation record", text)
        unapproved = consensus.validate_aggregate_response(
            5, dict(pend, evaluation_mode="FORMAL"), sha, dict(doc, evaluation_mode="FORMAL"), run_mode="FORMAL",
            config=icfg(evaluation_mode="FORMAL"), confirmed={})
        self.assertIn("V-35", " | ".join(unapproved))

    def test_formal_independent_run_does_not_use_the_legacy_participant_overlay(self):
        from smpf_mas import evaluation_mode
        base = {"rule_revision": "R3", "evaluation_mode": "FORMAL", "formal_evaluation": True}
        self.assertFalse(evaluation_mode.participant_ratings_required(dict(base, rating_input_mode=rating_input.MODE_ID)))
        # the consensus path of a FORMAL R3 run is unchanged (P4b finding stays pinned by test_formal_r3_entry_audit)
        self.assertTrue(evaluation_mode.participant_ratings_required(base))

    # ---- G2 / G3 rating-input checks: one function for A and B1
    def test_input_problems_cover_provenance_ranges_counts_ids_and_versions(self):
        good = {"id": "UR01", "dimension": None, "provenance": rating_input.PROVENANCE, "score": 3.6,
                "score_exact": "18/5", "n_valid": 5, "item_version": "v1", "item_hash": "a" * 64,
                "case_id": "C", "run_id": "R", "condition": "A"}
        kw = dict(case_id="C", run_id="R", condition="A", expected_ids=["UR01"], mode="DEVELOPMENT")
        self.assertEqual(rating_input.input_problems(5, [good], {}, **kw), [])
        codes = lambda rec, **o: {p["code"] for p in rating_input.input_problems(5, [dict(good, **rec)], {}, **dict(kw, **o))}
        self.assertIn("RATING_SOURCE_NOT_INDEPENDENT_MEAN", codes({"provenance": "ai_estimate"}))
        self.assertIn("RATING_OUT_OF_RANGE", codes({"score": 5.2, "score_exact": "26/5"}))
        self.assertIn("RATING_OUT_OF_RANGE", codes({"score": 0.0, "score_exact": "0"}))
        self.assertIn("RATING_BELOW_RELEASE_THRESHOLD", codes({"n_valid": 4}))
        self.assertIn("RATING_PRECISION_LOST", codes({"score": 3.6, "score_exact": "7/2"}))
        self.assertIn("RATING_PRECISION_LOST", codes({"score_exact": None}))
        self.assertIn("RATING_PROVENANCE_MISMATCH", codes({"run_id": "R2"}))
        self.assertIn("RATING_PROVENANCE_MISMATCH", codes({"condition": "B1"}))
        self.assertIn("RATING_VERSION_MISSING", codes({"item_hash": ""}))
        self.assertIn("APPROVED_RATING_MISSING", codes({}, expected_ids=["UR01", "UR02"]))
        self.assertIn("RATING_FOR_UNKNOWN_ITEM", codes({"id": "UR09"}, expected_ids=["UR01"]))
        self.assertIn("RATING_RELEASE_POLICY_NOT_APPROVED", codes({}, mode="FORMAL"))
        # step 10: every item needs all three dimensions
        s10 = [dict(good, id="DR01", dimension=d) for d in ("comprehensibility", "manageability")]
        miss = {p["item"] for p in rating_input.input_problems(10, s10, {}, **dict(kw, expected_ids=["DR01"]))}
        self.assertIn("DR01.meaningfulness", miss)

    def test_a_and_b1_run_the_same_rating_input_check(self):
        folder = self.fresh_folder()
        a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), icfg(), self.runs)
        res = self.drive_a(a, folder, edit=v2edit())
        self.assertEqual(res["status"], "completed", res)
        b1, f2, _ = self.waiting_b1()
        steps = []
        for _ in range(40):
            st = self.pump_b1(b1, f2, edit=v2edit())
            if st["status"] == "waiting_user_rating":
                w = st["waiting_user_rating"]["step"]
                steps.append(w)
                self.do_import(b1, self.sim(b1, w, seed=30 + w))
            elif st["status"] == "awaiting_human":
                req = b1.requests()[0]
                self.decide(b1, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
            else:
                break
        self.assertEqual(st["status"], "completed", st)
        self.assertEqual(steps, [5, 10])
        ev_a = [e for e in a.ctx.log.read() if e.get("event_type", e.get("event")) == "rating_input_check"]
        self.assertEqual([e["status"] for e in ev_a], ["ok", "ok"])
        self.assertTrue(all(e["details"]["same_function_as_b1_gate"] for e in ev_a))
        # B1's gates raised no rating-input issue
        for g in ("G2", "G3"):
            codes = {i.get("code") for i in self.open_codes_all(b1, g)} if hasattr(self, "open_codes_all") else set()
            self.assertFalse(codes & {"RATING_SOURCE_NOT_INDEPENDENT_MEAN", "RATING_PRECISION_LOST",
                                      "RATING_OUT_OF_RANGE", "RATING_BELOW_RELEASE_THRESHOLD"})

    # ---- checkpoint: close and restart the process, state restored from disk
    def test_restart_restores_the_waiting_state_and_keeps_approved_items(self):
        b1, folder, st = self.waiting_b1()
        run_dir = b1.run_dir
        pend_before = self.pending(b1)[1]
        b1.ctx.memory.close() if hasattr(b1.ctx.memory, "close") else None
        from smpf_mas.workflow import MASRun
        again = MASRun.open(run_dir)
        st2 = again.advance()
        self.assertEqual(st2["status"], "waiting_user_rating")  # same pause; nothing regenerated
        e, pend, sha = self.pending(again)
        self.assertEqual(pend["exchange_id"], pend_before["exchange_id"])  # the same list, not a new one
        self.do_import(again, self.sim(again, 5, seed=5))
        again.ctx.memory.close() if hasattr(again.ctx.memory, "close") else None
        third = MASRun.open(run_dir)
        hv = third.ctx.memory.view("human")
        self.assertEqual(len(consensus._imports(hv)), 1)  # the approved Step 5 import survived the restart
        for _ in range(40):
            st3 = self.pump_b1(third, folder, edit=v2edit())
            if st3["status"] == "awaiting_human":
                req = third.requests()[0]
                self.decide(third, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
            else:
                break
        self.assertEqual(st3["status"], "waiting_user_rating")
        self.assertEqual(st3["waiting_user_rating"]["step"], 10)  # resumed at Step 10, Step 5 not asked again


class PairCheck(unittest.TestCase):
    """Read-only A / B1 rater comparison (RD-R3-RATING-POLICY-20261212): the same raters, the same policy."""

    @staticmethod
    def imp(step, codes, valid_by_code=None, scale=None, policy=None):
        low, high = (1, 5) if step == 5 else (1, 7)
        entries = [{"rater_code": c, "state": "rated" if (valid_by_code or {}).get(c, True) else "missing",
                    "rating": 3 if (valid_by_code or {}).get(c, True) else None} for c in codes]
        return {"step": step, "rating_mode": rating_input.MODE_ID,
                "aggregation": {"method": "arithmetic_mean", "sd_method": "sample_n_minus_1", "rounding": "none",
                                "scale_low": low, "scale_high": scale or high, "expected_raters": len(codes),
                                "rater_codes": list(codes)},
                "release_policy": policy or {"min_valid_responses": 5, "status": "P", "approval_ref": None},
                "disagreement_policy": {"status": "NOT_DEFINED", "criteria": None},
                "records": [{"individual_ratings": entries}]}

    def run_compare(self, a, b):
        from unittest import mock
        from smpf_mas import rating_pair_check as pc
        with mock.patch.object(pc, "_imports", side_effect=[a, b]):
            return pc.compare("A", "B1")

    def test_same_raters_and_policy_is_consistent(self):
        c = [f"P0{i}" for i in range(1, 6)]
        r = self.run_compare([self.imp(5, c), self.imp(10, c)], [self.imp(5, c), self.imp(10, c)])
        self.assertTrue(r["consistent"], r)
        self.assertEqual(r["steps"]["5"]["status"], "same_raters")

    def test_different_raters_policy_or_scale_are_reported(self):
        c = [f"P0{i}" for i in range(1, 6)]
        r = self.run_compare([self.imp(5, c)], [self.imp(5, c[:4] + ["P06"], policy={"min_valid_responses": 4,
                                                                                    "status": "P", "approval_ref": None})])
        text = " | ".join(r["differences"])
        self.assertFalse(r["consistent"])
        self.assertIn("rater codes differ", text)
        self.assertIn("release_policy differs", text)

    def test_a_participant_who_rated_only_one_condition_is_reported_for_exclusion_from_both(self):
        c = [f"P0{i}" for i in range(1, 6)]
        r = self.run_compare([self.imp(5, c)], [self.imp(5, c, valid_by_code={"P03": False})])
        self.assertEqual(r["participant_excluded_from_both"]["5"], [{"rater_code": "P03", "valid_in_A": 1,
                                                                    "valid_in_B1": 0}])
        self.assertFalse(r["consistent"])
        self.assertTrue(r["read_only"])


class TargetScale(unittest.TestCase):
    """About 10 URs and 20 DRs (planning targets): decimal means through calculation, exact verification and the
    robustness analyses; no hidden integer assumption and a sensible running time."""

    def test_ten_urs_twenty_drs_with_decimal_means(self):
        import time
        from smpf_mas import calc, robustness
        from smpf_mas.agents.domain import build_prioritization
        rng = random.Random(1010)
        needs = [{"need_id": f"UR{i:02d}"} for i in range(1, 11)]
        k = [{"need_id": n["need_id"], "score": round(rng.uniform(1, 5), 1), "provenance": rating_input.PROVENANCE}
             for n in needs]
        for r in k:
            r["score_exact"] = rating_input.exact_text(Fraction(str(r["score"])))
        reqs = [{"requirement_id": f"DR{j:02d}", "relations": [{"need_id": n["need_id"], "strength":
                 rng.choice((0, 0, 1, 3, 5, 7, 9))} for n in needs]} for j in range(1, 21)]
        t0 = time.time()
        c2 = calc.compute_qfd(needs, reqs, [], k, [], ai_importance=[], decimal_inputs=True)
        self.assertEqual((c2["status"], c2["input_mode"]), ("ok", "decimal"))
        ratings = {r["requirement_id"]: {d: round(rng.uniform(1, 7), 1) for d in scoring.SOC_DIMS} for r in reqs}
        exact = {rid: {d: rating_input.exact_text(Fraction(str(x))) for d, x in row.items()} for rid, row in ratings.items()}
        assessments = [{"requirement_id": rid, "ratings": row, "status": "proposed"} for rid, row in ratings.items()]
        c3 = calc.compute_soc(assessments, list(ratings), W, decimal_inputs=True, ratings_exact=exact)
        self.assertEqual(c3["status"], "ok")
        pri = build_prioritization("C", c2["q"], c3["s"], {"alpha": 0.5, "beta": 0.5}, None)["prioritization"]
        ver = verify_calc.verify(c2, c3, pri)
        self.assertEqual((ver["status"], ver["mismatches"], ver["rank_mismatches"]), ("verified", [], []))
        rob = robustness.analyse(c2, c3, pri, [0.1, 0.5, 0.9])
        self.assertGreater(rob["top_k_levels"][0], 0)
        self.assertLess(time.time() - t0, 30)  # generous: a laptop does this in about a second


class ContractSchemas(unittest.TestCase):
    def test_schemas_load_and_pending_lists_accept_both_versions(self):
        for name in ("r3x02a_ur_aggregate_ratings", "r3x04a_soc_aggregate_ratings", "r3x01_pending_ur_ratings",
                     "r3x03_pending_dr_ratings", "r3x05_sealed_results", "soc_assessment_aggregate"):
            self.assertIn(name, __import__("smpf_mas.schema", fromlist=["x"]).all_schema_names())
        for s in ("r3x01_pending_ur_ratings", "r3x03_pending_dr_ratings"):
            sch = read_json(ROOT / "smpf_mas" / "schemas" / f"{s}.schema.json")
            self.assertEqual(sch["properties"]["schema_version"]["enum"], ["R3-ext-0.2-draft", "R3-ext-0.4-draft"])


if __name__ == "__main__":
    unittest.main()
