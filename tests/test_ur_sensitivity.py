"""0.6.2 UR-subset sensitivity (RD-ULC-20261118 P1, protocol draft v2 section 8): read-only, deterministic, calls
the pinned calculator only."""
import contextlib
import io
import json
import unittest
from pathlib import Path

from smpf_mas import cli, sandbox, ur_sensitivity as us

from tests.pilot_helpers import V0107Flow

NEEDS = [{"need_id": f"UR{i}", "evidence_ids": [f"E{i}a", f"E{i}b"]} for i in range(1, 6)]
REL = {  # DR -> {UR: strength}
    "DR1": {"UR1": 9, "UR2": 3, "UR3": 0, "UR4": 0, "UR5": 1},
    "DR2": {"UR1": 0, "UR2": 9, "UR3": 5, "UR4": 1, "UR5": 0},
    "DR3": {"UR1": 1, "UR2": 0, "UR3": 3, "UR4": 9, "UR5": 7},
    "DR4": {"UR1": 3, "UR2": 3, "UR3": 3, "UR4": 0, "UR5": 9},
}
K = {"UR1": 5, "UR2": 3, "UR3": 4, "UR4": 2, "UR5": 1}


def inputs():
    return {"needs": NEEDS,
            "requirements": [{"requirement_id": d, "relations": [{"need_id": u, "strength": s} for u, s in r.items()]}
                             for d, r in REL.items()],
            "input_importance": [{"need_id": u, "score": k} for u, k in K.items()],
            "human_importance": [], "ai_importance": [], "excluded_requirement_ids": [],
            "soc_s": {"DR1": 0.2, "DR2": 0.9, "DR3": 0.5, "DR4": 0.7},
            "integration_weights": {"alpha": 0.5, "beta": 0.5}}


class TestPure(unittest.TestCase):
    def test_09_full_set_equals_the_pinned_calculator_with_zero_difference(self):
        from smpf_mas import calc, scoring
        inp = inputs()
        full = us.compute(inp)
        direct = calc.compute_qfd(NEEDS, inp["requirements"], inp["input_importance"], [], [], ai_importance=[])
        self.assertEqual((full["h"], full["q"]), (direct["h"], direct["q"]))  # exactly equal, not approximately
        rows = scoring.integrate(direct["q"], inp["soc_s"], inp["integration_weights"])
        self.assertEqual(full["rows"], rows)
        diff = us.matches_formal(inp, {"h": direct["h"], "q": direct["q"]}, rows)
        self.assertEqual((diff["h_max_abs_diff"], diff["q_max_abs_diff"], diff["rows_max_abs_diff"]), (0, 0, 0))

    def test_10_deterministic_and_does_not_mutate_its_input(self):
        inp = inputs()
        snapshot = json.dumps(inp, sort_keys=True)
        a = us.analyse(inp, {"drop_ur5": ["UR5"], "drop_ur1_ur2": ["UR1", "UR2"]})
        b = us.analyse(inp, {"drop_ur5": ["UR5"], "drop_ur1_ur2": ["UR1", "UR2"]})
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(json.dumps(inp, sort_keys=True), snapshot)
        self.assertEqual(sorted(a["leave_one_out"]), [n["need_id"] for n in NEEDS])
        for name, r in a["scenarios"].items():
            self.assertEqual(r["status"], "ok", name)
            self.assertEqual(set(r["comparison"]["rankings"]), {"qfd_only", "multiplicative", "weighted_additive"})

    def test_11_metrics(self):
        same = {"A": 1, "B": 2, "C": 3, "D": 4}
        rev = {"A": 4, "B": 3, "C": 2, "D": 1}
        self.assertEqual(us.kendall_tau_b(same, same), 1.0)
        self.assertEqual(us.kendall_tau_b(same, rev), -1.0)
        self.assertIsNone(us.kendall_tau_b({"A": 1, "B": 1}, {"A": 1, "B": 2}))  # undefined, not 0
        full = {"rows": [{"requirement_id": k, "qfd_only_rank": v, "multiplicative_rank": v, "weighted_additive_rank": v}
                         for k, v in same.items()], "status": "ok"}
        swap = {"rows": [{"requirement_id": k, "qfd_only_rank": same[k], "multiplicative_rank": rev[k],
                          "weighted_additive_rank": same[k]} for k in same], "status": "ok"}
        c = us.compare(full, swap)["rankings"]
        self.assertEqual((c["qfd_only"]["tau_b"], c["multiplicative"]["tau_b"]), (1.0, -1.0))
        self.assertEqual(c["multiplicative"]["max_rank_shift"], 3)
        self.assertEqual(c["multiplicative"]["top_n_overlap"], 1.0)  # four DRs, top-5 = all
        self.assertEqual(us.threshold_scan(24), [{"threshold": 15, "forced_dispositions": 9},
                                                 {"threshold": 20, "forced_dispositions": 4},
                                                 {"threshold": 25, "forced_dispositions": 0},
                                                 {"threshold": "unlimited", "forced_dispositions": 0}])
        self.assertEqual(us.threshold_scan(3)[0]["forced_dispositions"], 0)

    def test_12_removing_everything_or_an_unknown_ur_is_an_explicit_result_never_a_zero(self):
        inp = inputs()
        self.assertEqual(us.compute(inp, [n["need_id"] for n in NEEDS])["status"], "no_urs")
        with self.assertRaises(us.SensitivityError):
            us.compute(inp, ["UR99"])
        # all remaining URs give the same h -> Min-Max undefined: reported, not filled
        flat = inputs()
        flat["needs"] = NEEDS[:1]
        flat["requirements"] = [{"requirement_id": d, "relations": [{"need_id": "UR1", "strength": 5}]}
                                for d in ("DR1", "DR2")]
        flat["soc_s"] = {"DR1": 0.5, "DR2": 0.5}
        self.assertEqual(us.compute(flat)["status"], "minmax_undefined")
        with self.assertRaises(us.SensitivityError):
            us.analyse(flat)

    def test_13_evidence_chain_loss_is_descriptive(self):
        loss = us.evidence_chain_loss(inputs(), ["UR4", "UR5"])
        self.assertEqual(loss["DR3"]["dropped_urs"], ["UR4", "UR5"])
        self.assertEqual(loss["DR3"]["evidence_lost"], ["E4a", "E4b", "E5a", "E5b"])
        self.assertEqual(loss["DR3"]["urs_left"], ["UR1", "UR3"])
        self.assertNotIn("DR1", {k for k, v in loss.items() if not v["dropped_urs"]})
        self.assertEqual(us.evidence_chain_loss(inputs(), []), {})


class TestOnARun(V0107Flow):
    def test_14_on_a_completed_run_the_full_set_matches_the_run_and_nothing_is_written(self):
        case, run, _ = self.complete_run()
        mem = run.ctx.memory
        stored_calc = mem.get("human", case.case_id, "stage2/qfd_calc")
        stored_rows = mem.get("human", case.case_id, "stage4/prioritization")["requirements"]
        run_dir = run.run_dir
        run.close()
        before = sandbox.tree_hashes(run_dir)
        inp = us.load_inputs(run_dir)
        self.assertEqual(sandbox.tree_hashes(run_dir), before)  # the run was not touched, not even by opening it
        diff = us.matches_formal(inp, stored_calc, stored_rows)
        self.assertEqual((diff["status"], diff["h_max_abs_diff"], diff["q_max_abs_diff"], diff["rows_max_abs_diff"]),
                         ("ok", 0, 0, 0))
        self.assertEqual(us.compute(inp)["rows"], stored_rows)
        report = us.analyse(inp, {"drop_ur3": ["UR03"]})
        self.assertEqual((report["n_urs"], report["n_drs"]), (3, 3))
        self.assertIn("drop_ur3", report["scenarios"])
        self.assertEqual(sandbox.tree_hashes(run_dir), before)

    def test_15_cli_refuses_an_output_path_inside_the_run(self):
        case, run, _ = self.complete_run()
        run_dir = run.run_dir
        run.close()
        with self.assertRaises(SystemExit):
            cli.main(["ur-sensitivity", str(run_dir), "--out", str(run_dir / "x.json")])
        out = self.tmp / "sens.json"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(["ur-sensitivity", str(run_dir), "--scenario", "drop=UR03", "--out", str(out)]), 0)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["n_urs"], 3)

    def test_16_a_run_without_approved_g1_to_g3_is_refused(self):
        case, run, _ = self.to_g1(21)  # blocked at G1: no G2/G3 approval yet
        d = run.run_dir
        run.close()
        with self.assertRaises(SystemExit):
            cli.main(["ur-sensitivity", str(d)])


if __name__ == "__main__":
    unittest.main()
