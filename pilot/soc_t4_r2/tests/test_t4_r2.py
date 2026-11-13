"""Offline tests of the T4-R2 candidate machinery. Passing them shows program behaviour only, not methodological validity.
No LLM, no engine, no network, no writes outside a temporary directory."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, PKG)

import t4_r2 as T  # noqa: E402
import check_r2 as CR2  # noqa: E402


class InstructionTests(unittest.TestCase):
    def test_exactly_one_line_differs(self):
        d = T.instruction_diff()
        self.assertEqual(d["differing_line_numbers"], [19])
        self.assertTrue(d["line_r2_is_candidate_text"])
        self.assertEqual(d["lines"], d["lines_r2"])

    def test_meaningfulness_block_identical(self):
        self.assertTrue(T.instruction_diff()["meaningfulness_block_identical"])

    def test_candidate_text_is_deterministic(self):
        with open(T.INSTR_R2, "rb") as f:
            self.assertEqual(f.read().decode("utf-8"), T.build_instruction_text())

    def test_candidate_line_has_no_bracket_and_keeps_other_conditions(self):
        self.assertNotIn("]", T.NEW_LINE)
        for part in ("as 5", "non-duplicated user-evidence ID", "no open design decision", "(basis U)", "distinct item types", "a, b, c, f"):
            self.assertIn(part, T.NEW_LINE)

    def test_other_levels_not_touched(self):
        with open(T.INSTR_R2, encoding="utf-8") as f:
            txt = f.read()
        for line in ("- 2: none of a, b, c, f, e", "- 3: no a, b, c, f, but a standing bound e", "- 4: an explicit a, b, c or f that is not central",
                     "- 5: an explicit a, b, c or f that is central and verified.", "- 6: two or more user-operable mechanism types"):
            self.assertIn(line, txt)
        self.assertIn("Levels 1 and 7 are reserved", txt)


class CheckerAnnotationTests(unittest.TestCase):
    def test_drill_passes(self):
        r = T.drill()
        self.assertTrue(r["pass"], r["detail"])

    def test_annotations_never_change_fail_findings(self):
        for case, main, rating, basis in (("D", "f,f", 6, "U"), ("D", "a,f", 6, "U"), ("D", "f", 5, "T")):
            out = T.synthetic_dr12(main, rating, basis)
            cfg = T.T4.candidate_cfg(T.T4.base_packet())
            base = T.chk.check_output(out, case, adjs=T.chk.load_adjudications(), coding=T.chk.load_coding(case), cfg=cfg)
            wrapped = CR2.check_output_r2(out, case, adjs=T.chk.load_adjudications(), coding=T.chk.load_coding(case), cfg=cfg)
            self.assertEqual(CR2.original_findings(wrapped), base)
            self.assertEqual([f for f in wrapped if f["level"] == "fail"], [f for f in base if f["level"] == "fail"])

    def test_annotation_levels_are_not_fail(self):
        out = T.synthetic_dr12("f,f", 6, "U")
        for f in CR2.annotations(out):
            self.assertIn(f["level"], ("warn", "info"))

    def test_t4_dr12_is_flagged_but_still_fails(self):
        out = T.T4.jl(os.path.join(T.T4_DIR, "run1", "output.json"))
        cfg = T.T4.candidate_cfg(T.T4.base_packet())
        fl = CR2.check_output_r2(out, "D", adjs=T.chk.load_adjudications(), coding=T.chk.load_coding("D"), cfg=cfg)
        self.assertIn(("R-LADDER", "DR12"), [(f["rule"], f["dr"]) for f in fl if f["level"] == "fail"])
        self.assertIn(("R-C-L6-HINT", "DR12"), [(f["rule"], f["dr"]) for f in fl])


class LadderTests(unittest.TestCase):
    def test_scan(self):
        s = T.ladder_scan()
        self.assertEqual(s["levels_reachable"]["comprehensibility"], [2, 3, 4, 5, 6])
        self.assertEqual(s["levels_reachable"]["manageability"], [2, 3, 4, 5, 6])
        self.assertEqual(s["levels_reachable"]["meaningfulness"], [4, 5, 6])
        self.assertFalse(s["levels_1_or_7_reachable"])
        self.assertTrue(s["repeating_main_letters_never_changes_level"])

    def test_ladder_file_not_edited(self):
        self.assertEqual(T.T4.sha_file(os.path.join(T.ROOT, "pilot/soc_proto_v0.3.1_candidate/ladder_v031.py")), T.T4.jl(os.path.join(T.T4_DIR, "PREREGISTRATION.json"))["items"]["ladder_v031_py"])
        self.assertEqual(T.T4.sha_file(os.path.join(T.ROOT, "pilot/soc_proto_v0.3.1_candidate/check_v031.py")), T.T4.jl(os.path.join(T.T4_DIR, "PREREGISTRATION.json"))["items"]["check_v031_py"])


class ArtifactTests(unittest.TestCase):
    def test_criteria_match(self):
        self.assertEqual(T.jl(T.CRITERIA), json.loads(json.dumps(T.criteria_doc())))

    def test_criteria_keep_all_hard_checks_and_abstain_list(self):
        c = T.jl(T.CRITERIA)
        self.assertEqual(len(c["hard_checks"]), 8)
        self.assertEqual(c["mandatory_abstain_cells"], T.T4.jl(T.T4.CRITERIA)["mandatory_abstain_cells"])
        self.assertEqual(len(c["mandatory_abstain_cells"]), 7)
        self.assertEqual(c["status"]["executions_authorized"], 1)
        self.assertFalse(c["status"]["validated"] or c["status"]["frozen"] or c["status"]["applied_to_live_cases"])

    def test_review_matches_recomputation(self):
        self.assertEqual(T.jl(T.REVIEW), json.loads(json.dumps(T.candidate_review())))

    def test_review_states_not_adopted_and_limits(self):
        r = T.jl(T.REVIEW)
        self.assertFalse(r["justification"]["entailed_by_sop"])
        self.assertTrue(r["justification"]["consistent_with_sop"])
        self.assertIn("not formally adopted", r["classification"]["classification_of_candidate"])
        t4 = next(o for o in r["historical_consequences"]["outputs"] if o["output"] == "D_T4_output")
        self.assertEqual(t4["C_6_with_fewer_than_two_distinct_letters"], ["DR12"])
        for o in r["historical_consequences"]["outputs"]:
            self.assertTrue(o["findings_unchanged_by_wrapper"])

    def test_baseline_preserved(self):
        base = T.T4.jl(os.path.join(T.T4_DIR, "EVALUATION.json"))
        self.assertEqual(base["verdict"], "FAIL")
        self.assertEqual(base["failed"], ["H6"])
        self.assertEqual(T.T4.sha_file(os.path.join(T.T4_DIR, "run1", "output.json")), base["context"]["output_sha256"])

    def test_registered_paths_exist_except_future(self):
        for k, p in T.REGISTERED_CODE.items():
            self.assertTrue(os.path.isfile(os.path.join(T.ROOT, p)), k)

    def test_no_forbidden_modules_or_extract(self):
        for fn in ("t4_r2.py", "check_r2.py"):
            with open(os.path.join(PKG, fn), encoding="utf-8") as f:
                src = f.read()
            imports = " ".join(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", src, re.M))
            for bad in ("requests", "urllib", "socket", "subprocess", "anthropic", "smpf_mas", "http"):
                self.assertNotIn(bad, imports, fn)
            self.assertNotIn("extractall", src, fn)

    def test_prepare_refuses_when_dir_nonempty(self):
        if os.path.isdir(T.T2_DIR) and os.listdir(T.T2_DIR):
            msgs = []
            self.assertEqual(T.run_prepare(out=msgs.append), 2)
            self.assertIn("REFUSED", msgs[0])
        else:
            self.skipTest("pilot/t4_r2 does not exist yet (prepare not run)")

    def test_prepare_prerequisites_before_run(self):
        if os.path.isdir(T.T2_DIR) and os.listdir(T.T2_DIR):
            self.skipTest("prepare has run")
        base = T.T4.base_packet()
        notes = T.PD.notes_from_file(T.INSTR_R2)
        pk = T.PD.build_packet(base, notes, os.path.abspath(os.path.join(T.T2_DIR, "run1", "output.json")))
        rep = T.prerequisites_r2(base, notes, pk, T.T4.live_snapshots(T.T4.locate_live()), T.jl(T.CRITERIA))
        self.assertTrue(T.T4.all_pass(rep), {k: v for k, v in rep.items() if not v["pass"]})


if __name__ == "__main__":
    unittest.main()
