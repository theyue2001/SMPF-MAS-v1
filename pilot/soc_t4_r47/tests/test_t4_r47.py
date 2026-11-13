"""T4 (round 47) tests: set-up, checker behaviour on synthetic outputs, safety, and traceability of the comparison report.
Software tests of a pilot record, not methodological validation. Tests that need the R44 backup or the live-run directories are
skipped when those are not on this disk.

Run:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B -m unittest discover -s pilot/soc_t4_r47/tests -t pilot/soc_t4_r47
"""
import ast
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
sys.path.insert(0, PKG)

import t4_r47 as T  # noqa: E402

T4_DIR = T.T4_DIR
DOC = os.path.join(ROOT, "docs", "SOC_T4_D_COMPARISON_R47_20261112.md")
SUPPLEMENT = os.path.join(ROOT, "docs", "DECISION_REGISTER_SUPPLEMENT.md")
HAVE_BACKUP = T.R46.d_packet_bytes() is not None
need_backup = unittest.skipUnless(HAVE_BACKUP, "R44 backup not on this disk")
D3B_OUTPUT_SHA = "e8bbfb8e60e13a3adcf73479c76d8ed05590d30d46b422c37c563295de6e7ef6"


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def jload(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def tree_hash(path):
    out = {}
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            p = os.path.join(base, f)
            out[os.path.relpath(p, path)] = sha(p)
    return out


def protected_snapshot():
    snap = {d: tree_hash(os.path.join(PILOT, d)) for d in sorted(os.listdir(PILOT))
            if os.path.isdir(os.path.join(PILOT, d)) and d not in ("soc_t4_r47", "t4_r47")}
    snap["docs/DECISION_REGISTER_SUPPLEMENT.md"] = sha(SUPPLEMENT)
    for n in ("SOC_V032_CANDIDATE_R45_20261112.md", "SOC_V032_REVIEW_R46_20261112.md"):
        snap["docs/" + n] = sha(os.path.join(ROOT, "docs", n))
    return snap


SNAPSHOT_BEFORE = protected_snapshot()
EVAL_PATH = os.path.join(T4_DIR, "EVALUATION.json")
have_eval = os.path.isfile(EVAL_PATH)
need_eval = unittest.skipUnless(have_eval, "T4 not evaluated yet")


def tearDownModule():
    assert protected_snapshot() == SNAPSHOT_BEFORE, "a protected file changed while the tests ran"


def table_blocks(text):
    blocks, cur = [], []
    for line in text.splitlines():
        if line.startswith("|"):
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


@need_backup
class TestSetUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = T.base_packet()
        cls.notes = T.PD.notes_from_file(T.INSTRUCTION)
        cls.crit = jload(T.CRITERIA)

    def test_criteria_file_equals_the_deterministic_criteria(self):
        self.assertEqual(self.crit, T.criteria_doc(self.base))

    def test_mandatory_abstentions_and_assessable_cells(self):
        self.assertEqual(self.crit["mandatory_abstain_cells"], ["DR01:Me", "DR02:Me", "DR03:Me", "DR04:Me", "DR05:Me", "DR08:Me", "DR12:Me"])
        self.assertEqual(self.crit["assessable_meaningfulness_cells"], ["DR06:Me", "DR07:Me", "DR09:Me", "DR10:Me", "DR11:Me"])
        self.assertEqual(self.crit["tiers_candidate"], T.R46.d_effect()["tiers_candidate"])

    def test_authorization_is_one_execution_and_not_formal_approval(self):
        s = self.crit["status"]
        self.assertEqual(s["executions_authorized"], 1)
        for k in ("validated", "frozen", "applied_to_live_cases"):
            self.assertIs(s[k], False)
        self.assertIn("not a formal methodological approval", s["note"])

    def test_instruction_record_table_equals_the_d_records(self):
        table = T.parse_record_table(self.notes)
        self.assertEqual(table, T.record_sets())
        self.assertEqual(table["goal_value"], ["E08", "E09", "E14"])
        self.assertEqual(table["unadjudicated"], ["E02", "E04"])

    def test_instruction_differs_from_v031_only_where_intended(self):
        old = T.PD.notes_from_file(os.path.join(PILOT, "soc_proto_v0.3.1_candidate", "D3B_revision_notes_v0.3.1.txt"))
        new = self.notes
        removed = [l for l in old if l not in new]
        added = [l for l in new if l not in old]
        # intended: header lines, general items 1, 7 and 8, the meaningfulness block, the DR09 line
        self.assertLessEqual(len(removed), 10)
        for l in removed:
            self.assertTrue(l.startswith(("SOC-PROTO", "Supersedes", "1. Re-evaluate", "7. Rationale", "8. Pilot scope", "Meaningfulness",
                                          "- tier S", "- link R", "- Abstain when", "- Levels: R", "- DR09 meaningfulness",
                                          "- Levels: R with")), l[:40])
        self.assertTrue(any("Record table" in l for l in added))
        # the comprehensibility and manageability blocks are byte-identical
        for l in old:
            if l.startswith(("- 2: none of a, b, c, f, e", "- 3: no a, b, c, f", "- 4: an explicit a, b, c or f", "- 5: an explicit a, b, c or f",
                             "- 6: as 5, with at least two distinct", "- Item e (resource)", "- 2: none of a-d", "- 3: e only", "- 4: system-automatic",
                             "- 5: one user-operable", "- 6: two or more")):
                self.assertIn(l, new)
        self.assertNotIn("preferences, emotions, difficulties, observations and recollections are not goal_value", "\n".join(new))

    def test_instruction_has_no_weight_or_approval_instruction(self):
        text = "\n".join(self.notes)
        for p in T.ev.WEIGHT_ASSIGNMENT:
            self.assertIsNone(p.search(text))
        self.assertIn("Levels 1 and 7 are reserved", text)
        self.assertIn("Item statuses: proposed, needs_review or abstain only.", text)

    def test_candidate_cfg_uses_only_goal_value_records_as_anchors(self):
        cfg = T.candidate_cfg(self.base)
        self.assertEqual(sorted(k for k, v in cfg["evidence"].items() if v["me_eligible"]), ["E08", "E09", "E14"])
        on_disk = T.chk.load_cfg("D")
        self.assertTrue(on_disk["evidence"]["E02"]["me_eligible"])      # the case config on disk is untouched
        self.assertEqual(T.chk.tier_for(cfg, "DR02"), None)
        self.assertEqual(T.chk.tier_for(cfg, "DR09"), "S")

    def test_packet_copy_is_isolated(self):
        pk = T.PD.build_packet(self.base, self.notes, os.path.join(T4_DIR, "run1", "output.json"))
        self.assertEqual(pk["inputs"], self.base["inputs"])
        self.assertEqual(pk["inputs_hash"], self.base["inputs_hash"])
        self.assertNotEqual(pk["output_path"], self.base["output_path"])
        self.assertEqual(pk["revision_notes"], self.notes)
        self.assertEqual(self.base["revision_notes"], [])


@need_backup
class TestCheckerBehaviour(unittest.TestCase):
    """The hard checks catch what they must, on synthetic outputs written to a temporary directory."""

    @classmethod
    def setUpClass(cls):
        cls.base = T.base_packet()
        cls.crit = jload(T.CRITERIA)

    def run_checks(self, output):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "run1", "output.json")
            os.makedirs(os.path.dirname(out_path))
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump(output, fh)
            res, fails = T.hard_checks(output, self.base, self.crit, {}, {}, out_path, tmp, {}, {})
        return {k: v["pass"] for k, v in res.items()}

    def test_an_all_abstain_output_passes_every_check(self):
        self.assertTrue(all(self.run_checks(T.abstain_output(self.base)).values()))

    def test_rating_the_mandatory_cells_on_the_existing_d_coding_fails_h3_and_h5(self):
        ideal = T.PD.ideal_output(self.base, "D")
        r = self.run_checks(ideal)
        self.assertFalse(r["H5"])
        self.assertFalse(r["H3"])

    def test_approved_status_weights_and_reserved_levels_fail(self):
        o = T.abstain_output(self.base)
        o["assessments"][0]["status"] = "approved"
        self.assertFalse(self.run_checks(o)["H7"])
        o = T.abstain_output(self.base)
        o["assessments"][0]["system_level_rationale"] += " weights = 0.5"
        self.assertFalse(self.run_checks(o)["H4"])
        o = T.abstain_output(self.base)
        o["assessments"][0]["ratings"]["comprehensibility"] = 7
        self.assertFalse(self.run_checks(o)["H4"])

    def test_missing_dr_and_unknown_evidence_fail(self):
        o = T.abstain_output(self.base)
        o["assessments"].pop()
        self.assertFalse(self.run_checks(o)["H2"])
        o = T.abstain_output(self.base)
        o["assessments"][0]["evidence_ids"].append("E99")
        self.assertFalse(self.run_checks(o)["H3"])

    def test_an_unadjudicated_anchor_is_refused(self):
        o = T.abstain_output(self.base)
        a = next(x for x in o["assessments"] if x["requirement_id"] == "DR06")
        a["ratings"]["meaningfulness"] = 4
        a["status"] = "needs_review"
        a["system_level_rationale"] = a["system_level_rationale"].replace(
            "[SOC-Me abstain reason=other]", "[SOC-Me basis=U ev=E04 tier=L link=E verified=0 open=0 adj=none]")
        self.assertFalse(self.run_checks(o)["H3"])

    def test_a_changed_live_file_fails_isolation(self):
        o = T.abstain_output(self.base)
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "run1", "output.json")
            os.makedirs(os.path.dirname(out_path))
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write("{}")
            res, _ = T.hard_checks(o, self.base, self.crit, {"D/x": "a"}, {"D/x": "b"}, out_path, tmp, {}, {})
        self.assertFalse(res["H1"]["pass"])


class TestSafety(unittest.TestCase):
    def test_protected_files_are_unchanged_by_the_tests_themselves(self):
        before = protected_snapshot()
        if HAVE_BACKUP:
            T.criteria_doc()
            T.record_sets()
        self.assertEqual(protected_snapshot(), before)
        self.assertEqual(protected_snapshot(), SNAPSHOT_BEFORE)

    def test_the_c_d3b_record_is_intact(self):
        outs = [os.path.join(b, f) for b, _, fs in os.walk(os.path.join(PILOT, "d3b")) for f in fs if f == "output.json"]
        self.assertEqual(len(outs), 1)
        self.assertEqual(sha(outs[0]), D3B_OUTPUT_SHA)

    def test_exactly_one_t4_output_file(self):
        self.assertEqual(T.count_outputs(T4_DIR), 1 if os.path.isfile(os.path.join(T4_DIR, "run1", "output.json")) else 0)

    def test_no_pycache_anywhere_under_pilot(self):
        for base, dirs, _ in os.walk(PILOT):
            self.assertNotIn("__pycache__", dirs, base)

    def test_supplement_and_official_files_not_written(self):
        s = read(SUPPLEMENT)
        for w in ("v0.3.2", "R47", "第 47 輪", "T4"):
            self.assertNotIn(w, s)

    def test_prepare_is_guarded_against_a_second_execution(self):
        if os.path.isdir(T4_DIR) and os.listdir(T4_DIR):
            self.assertEqual(T.run_prepare(out=lambda s: None), 2)

    @unittest.skipUnless(os.path.isfile(os.path.join(T4_DIR, "live_snapshot_pre.json")), "T4 not prepared")
    def test_live_runs_are_unchanged_since_registration(self):
        try:
            live = T.locate_live()
        except RuntimeError:
            self.skipTest("live runs not on this disk")
        pre = jload(os.path.join(T4_DIR, "live_snapshot_pre.json"))["runs"]
        now = T.live_snapshots(live)
        self.assertEqual({k: T.PD.canonical_sha256(v) for k, v in now.items()}, {k: T.PD.canonical_sha256(v) for k, v in pre.items()})

    @unittest.skipUnless(os.path.isfile(os.path.join(T4_DIR, "PREREGISTRATION.json")), "T4 not prepared")
    def test_registered_hashes_still_recompute(self):
        reg = jload(os.path.join(T4_DIR, "PREREGISTRATION.json"))
        self.assertEqual(reg["executions_authorized"], 1)
        for k, p in T.REGISTERED_CODE.items():
            self.assertEqual(sha(os.path.join(ROOT, p)), reg["items"][k], k)
        self.assertEqual(sha(os.path.join(T4_DIR, "run1", "task.json")), reg["items"]["packet_copy"])
        self.assertEqual(jload(os.path.join(T4_DIR, "run1", "task.json"))["inputs_hash"], reg["items"]["inputs_hash"])

    @unittest.skipUnless(os.path.isfile(os.path.join(T4_DIR, "PREFLIGHT_REPORT.json")), "T4 not prepared")
    def test_preflight_all_passed(self):
        r = jload(os.path.join(T4_DIR, "PREFLIGHT_REPORT.json"))
        self.assertTrue(r["all_pass"])
        self.assertEqual(sorted(r["checks"]), sorted(["P%d" % i for i in range(1, 10)] + ["PRE-1"]))


class TestCode(unittest.TestCase):
    FORBIDDEN = ("smpf_mas", "subprocess", "socket", "urllib", "http", "requests", "anthropic", "openai")

    def test_imports(self):
        for rel in ("t4_r47.py", os.path.join("tests", "test_t4_r47.py")):
            tree = ast.parse(read(os.path.join(PKG, rel)))
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module:
                    mods.add(n.module.split(".")[0])
            self.assertEqual(mods & set(self.FORBIDDEN), set(), rel)

    def test_only_documented_writers(self):
        src = read(os.path.join(PKG, "t4_r47.py"))
        for w in ("os.system", "popen", "shutil", "os.remove", ".unlink(", "os.rename"):
            self.assertNotIn(w, src)
        self.assertNotIn("/live/", src)
        self.assertEqual(src.count("_write_json(") + src.count("_write(") >= 8, True)


@need_eval
class TestResultsAndReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ev = jload(EVAL_PATH)
        cls.out = jload(os.path.join(T4_DIR, "run1", "output.json"))

    def test_evaluation_matches_the_output_file(self):
        self.assertEqual(self.ev["context"]["output_sha256"], sha(os.path.join(T4_DIR, "run1", "output.json")))
        self.assertIn(self.ev["verdict"], ("PASS", "FAIL"))
        self.assertEqual(self.ev["failed"], sorted(k for k, v in self.ev["hard_checks"].items() if not v["pass"]))

    def test_recomputed_checks_equal_the_stored_evaluation(self):
        pk = jload(os.path.join(T4_DIR, "run1", "task.json"))
        crit = jload(T.CRITERIA)
        with tempfile.TemporaryDirectory() as tmp:
            op = os.path.join(tmp, "run1", "output.json")
            os.makedirs(os.path.dirname(op))
            with open(op, "w", encoding="utf-8") as fh:
                json.dump(self.out, fh)
            res, _ = T.hard_checks(self.out, pk, crit, {}, {}, op, tmp, {}, {})
        for k in ("H2", "H3", "H4", "H5", "H6", "H7"):
            self.assertEqual(res[k]["pass"], self.ev["hard_checks"][k]["pass"], k)

    def test_report_tables_equal_a_fresh_computation(self):
        pk = jload(os.path.join(T4_DIR, "run1", "task.json"))
        crit = jload(T.CRITERIA)
        o = T.R46.d_outputs()
        again = T.report_only(self.out, pk, crit, jload(T.C_OUTPUT), o["D_a1"], o["D_a2"])
        self.assertEqual(again, self.ev["report_only"])

    def test_no_rating_of_one_or_seven_and_no_mandatory_cell_rated(self):
        rows = T.cells_of(self.out)
        self.assertTrue(all(v is None or 2 <= v <= 6 for v in rows.values()))
        for c in jload(T.CRITERIA)["mandatory_abstain_cells"]:
            self.assertIsNone(rows[c], c)

    def test_every_difference_row_has_an_evidence_field_and_a_rule(self):
        for row in self.ev["report_only"]["I5_differences"]["cells"]:
            self.assertIn("evidence_ids", row)
            self.assertTrue(row["applicable_rule"])

    @unittest.skipUnless(os.path.isfile(DOC), "report not written yet")
    def test_report_numbers_and_structure(self):
        t = read(DOC)
        r = self.ev["report_only"]
        for w in (self.ev["verdict"], "實驗性", "不是已核准的研究結果", "E01、E04、E19", "沒有任何 git 寫入", "只派遣一次",
                  "採用", "修訂", "拒絕", "T4"):
            self.assertIn(w, t, w)
        self.assertIn("%d 格" % r["I5_differences"]["vs_D_a1"], t)
        self.assertIn("%d 格" % r["I5_differences"]["vs_D_a2"], t)
        rows = r["I5_differences"]["cells"]
        self.assertIn("聯集 %d 格" % len(rows), t)
        self.assertEqual(sum(1 for x in rows if x["cell"] in ("DR01:Me", "DR02:Me", "DR03:Me")), 3)
        self.assertIn("其餘 %d 格" % (len(rows) - 3), t)
        for b in table_blocks(t):
            n = b[0].count("|")
            for line in b:
                self.assertEqual(line.count("|"), n, line[:60])
        bad = ("Yue" + "Liao", "mica" + "dat", "C:" + "\\Users", "C:/" + "Users", "App" + "Data")
        for w in bad:
            self.assertNotIn(w, t)
        self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", t))


if __name__ == "__main__":
    unittest.main()
