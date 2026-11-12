"""Traceability checks of docs/SOC_PILOT_D3B_RESULTS_R42_20261112.md against the real D3-B record (read only).

Every number, rating and quote in the report must come from pilot/d3b (output.json, EVALUATION.json, ANALYSIS_R42.json,
PREREGISTRATION.json) or the packet; nothing here runs an LLM, writes a file or approves anything. Skipped when the
D3-B record is absent.

Run:  python -B -m unittest discover -s pilot/soc_d3b_r42_results/tests -t pilot/soc_d3b_r42_results
"""
import hashlib
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
D3B = os.path.join(PILOT, "d3b")
REPORT = os.path.join(ROOT, "docs", "SOC_PILOT_D3B_RESULTS_R42_20261112.md")
sys.path.insert(0, PKG)
import analysis_r42 as an  # noqa: E402

HAVE = all(os.path.exists(os.path.join(D3B, p)) for p in ("run1/output.json", "run1/task.json", "EVALUATION.json", "ANALYSIS_R42.json",
                                                         "PREREGISTRATION.json")) and os.path.exists(REPORT)
needs = unittest.skipUnless(HAVE, "the D3-B record or the report is absent")


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rt(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def section(text, start, end=None):
    i = text.index(start)
    j = text.index(end, i + len(start)) if end else len(text)
    return text[i:j]


def table_rows(block):
    return [[c.strip() for c in line.strip().strip("|").split("|")] for line in block.splitlines()
            if line.startswith("|") and not re.match(r"^\|[\s\-|]+\|$", line)][1:]


@needs
class TestReportTraceability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = rt(REPORT)
        cls.out = jl(os.path.join(D3B, "run1", "output.json"))
        cls.packet = jl(os.path.join(D3B, "run1", "task.json"))
        cls.ev = jl(os.path.join(D3B, "EVALUATION.json"))
        cls.an = jl(os.path.join(D3B, "ANALYSIS_R42.json"))
        cls.reg = jl(os.path.join(D3B, "PREREGISTRATION.json"))

    def test_the_verdict_and_the_eight_hard_criteria_match_the_evaluation(self):
        self.assertEqual(self.ev["verdict"], "PASS")
        self.assertEqual(self.ev["failed"], [])
        self.assertEqual(sorted(self.ev["result"]["hard"]), [f"AC-{i}" for i in range(1, 9)])
        self.assertTrue(all(v["pass"] for v in self.ev["result"]["hard"].values()))
        self.assertIn("**判定：PASS**", self.text)
        for i in range(1, 9):
            self.assertIn(f"| AC-{i} |", self.text)

    def test_the_report_states_what_was_not_done_and_that_pass_is_not_validation(self):
        head = self.text[:2500]
        for phrase in ("沒有宣稱 G3 通過", "沒有凍結規程", "沒有把任何暫定評分升為正式紀錄或核准", "沒有送出人工 SOC 評分", "沒有記錄權重",
                       "沒有裁定 DR09", "沒有執行 QC", "沒有動 live 的 C、D、E", "不是驗證、不是凍結，也不核准任何評分", "只執行一次"):
            self.assertIn(phrase, head, phrase)
        self.assertIn("G3 在現行已核准規則下是否仍被擋住：是", self.text)
        self.assertNotRegex(self.text, r"(?<!沒有)(?<!未)宣稱 G3 通過")

    def test_the_result_table_equals_the_output_cell_by_cell(self):
        rows = table_rows(section(self.text, "## 4. 結果", "## 5."))
        self.assertEqual(len(rows), 13)
        by = {a["requirement_id"]: a for a in self.out["assessments"]}
        for r in rows:
            a = by[r[0]]
            for col, dim in zip(r[1:4], ("comprehensibility", "manageability", "meaningfulness")):
                v = a["ratings"][dim]
                if v is None:
                    self.assertTrue(col.startswith("棄權"), (r[0], dim, col))
                else:
                    self.assertEqual(col, str(v), (r[0], dim))
            self.assertEqual(r[4], a["status"], r[0])

    def test_counts_equal_the_analysis(self):
        c = self.an["counts"]
        self.assertEqual((c["cells"], c["rated"], c["abstained"], c["assessable_by_protocol"], c["assessable_rated"], c["assessable_abstained"]),
                         (39, 24, 15, 28, 24, 4))
        self.assertEqual(c["by_category"]["mandatory_abstain"], {"cells": 11, "rated": 0, "abstained": 11})
        self.assertEqual(c["by_category"]["arguable"], {"cells": 5, "rated": 1, "abstained": 4})
        self.assertEqual(c["by_category"]["eligible"], {"cells": 12, "rated": 12, "abstained": 0})
        rows = {r[0]: r for r in table_rows(section(self.text, "## 5.", "## 6."))}
        self.assertEqual(rows["全部（13 DR × 3 構面）"][1:], ["39", "24", "15"])
        self.assertEqual(rows["**可評估**（協定允許提出候選）"][1:], ["**28**", "**24**", "**4**"])
        self.assertEqual(c["by_dim"], {"C": {"rated": 12, "abstained": 1}, "M": {"rated": 10, "abstained": 3}, "Me": {"rated": 2, "abstained": 11}})
        self.assertIn("可理解性 評分 12、棄權 1", self.text)
        self.assertIn("可管理性 評分 10、棄權 3", self.text)
        self.assertIn("意義感 評分 2、棄權 11", self.text)

    def test_the_justification_table_has_one_row_per_rated_cell_with_the_right_level_and_basis(self):
        rows = table_rows(section(self.text, "### 6.1", "### 6.2"))
        self.assertEqual(len(rows), 24)
        names = {"可理解性": "C", "可管理性": "M", "意義感": "Me"}
        got = {}
        for r in rows:
            dr, dim = r[0].split(" ")
            got[f"{dr}:{names[dim]}"] = (int(r[1]), r[2])
        cells = {c["cell"]: c for c in self.an["cells"] if c["rating"] is not None}
        self.assertEqual(set(got), set(cells))
        for cell, (lv, basis) in got.items():
            self.assertEqual((lv, basis), (cells[cell]["rating"], cells[cell]["basis"]), cell)
        from collections import Counter
        self.assertEqual(Counter(b for _, b in got.values()), {"T": 16, "N": 6, "U": 2})

    def test_every_quote_in_the_justification_table_is_in_the_packet(self):
        rows = table_rows(section(self.text, "### 6.1", "### 6.2"))
        corpus_by_dr = {r["requirement_id"]: an.corpus_of(self.packet, r["requirement_id"]) for r in self.packet["inputs"]["approved_requirements"]}
        n = 0
        for r in rows:
            dr = r[0].split(" ")[0]
            for col in (r[4], r[5]):
                spans = re.findall(r"「([^」]*(?:「[^」]*」[^」]*)*)」", col) + ([col] if col.startswith(("設置", "提供")) else [])
                for s in spans:
                    if len(an.norm(s)) < 4:
                        continue
                    parts = an.fragments(s)
                    ok = all(any(an.norm(p) in an.norm(t) for _, t in corpus_by_dr[dr]) for p in parts)
                    # the quoted evidence text of the two meaningfulness cells sits in the whole packet
                    ok = ok or all(any(an.norm(p) in an.norm(e["text"]) for e in self.packet["inputs"]["evidence"]) for p in parts)
                    self.assertTrue(ok, (r[0], s))
                    n += 1
        self.assertGreater(n, 25)

    def test_the_differences_from_the_previous_pilot_equal_the_analysis(self):
        v = self.an["vs_previous_c_pilot"]["counts"]
        self.assertEqual(v, {"same": 18, "rated_to_other_level": 7, "abstain_to_rated": 13, "rated_to_abstain": 1})
        self.assertIn("21 格不同、18 格相同", self.text)
        lower = {x["cell"]: (x["legacy"], x["d3b"]) for x in self.an["vs_previous_c_pilot"]["rated_to_other_level"]}
        names = {"DR01:M": "DR01 可管理性", "DR03:M": "DR03 可管理性", "DR04:M": "DR04 可管理性", "DR06:C": "DR06 可理解性",
                 "DR09:M": "DR09 可管理性", "DR11:Me": "DR11 意義感", "DR12:C": "DR12 可理解性"}
        self.assertEqual(set(lower), set(names))
        rows = {r[0]: r for r in table_rows(section(self.text, "## 8.", "## 9."))}
        for cell, (old, new) in lower.items():
            self.assertEqual(rows[names[cell]][1:3], [str(old), str(new)], cell)
            self.assertEqual(rows[names[cell]][3], f"{new - old:+d}".replace("-", "−"))
        self.assertEqual(rows["DR13 可管理性"][1:3], ["5", "棄權"])
        new = {x["cell"]: x["d3b"] for x in self.an["vs_previous_c_pilot"]["abstain_to_rated"]}
        self.assertEqual({c for c, v in new.items() if c.endswith(":C") and v == 3}, {f"DR{n}:C" for n in ("01", "02", "03", "04", "05", "09", "11")})
        self.assertEqual({c: v for c, v in new.items() if c == "DR10:C"}, {"DR10:C": 2})
        self.assertEqual({c for c, v in new.items() if c.endswith(":M") and v == 2}, {f"DR{n}:M" for n in ("06", "07", "08", "10", "12")})
        self.assertEqual(len(new), 13)
        self.assertEqual(rows["DR01、02、03、04、05、09、11 可理解性"][1:3], ["棄權", "3（各格）"])
        self.assertEqual(rows["DR10 可理解性"][1:3], ["棄權", "2"])
        self.assertEqual(rows["DR06、07、08、10、12 可管理性"][1:3], ["棄權", "2（各格）"])
        self.assertEqual([x["cell"] for x in self.an["vs_previous_c_pilot"]["rated_to_abstain"]], ["DR13:M"])

    def test_the_cross_case_table_equals_the_analysis(self):
        groups = {g["id"]: g for g in self.an["cross_case"]["groups"]}
        rows = table_rows(section(self.text, "## 9.", "## 10."))
        rows = [r for r in rows if re.match(r"^G\d ", r[0])]
        self.assertEqual(len(rows), 7)
        for r in rows:
            g = groups[r[0][:2]]
            self.assertEqual(r[5], str(g["within_run_spread"]["C_d3b"]), r[0])
            self.assertEqual(r[6], str(g["cross_run_range"]), r[0])
            self.assertEqual(g["within_run_spread"]["C_d3b"], 0)

    def test_the_output_hash_and_the_registration_hash_in_the_report_match_the_files(self):
        out_sha = hashlib.sha256(rb(os.path.join(D3B, "run1", "output.json"))).hexdigest()
        self.assertIn(out_sha, self.text)
        self.assertEqual(self.ev["context"]["output_sha256"], out_sha)
        self.assertIn(hashlib.sha256(rb(os.path.join(D3B, "PREREGISTRATION.json"))).hexdigest()[:12], self.text)
        self.assertIn(hashlib.sha256(rb(os.path.join(D3B, "run1", "task.json"))).hexdigest()[:12], self.text)
        self.assertIn(self.reg["items"]["final instruction notes file (D3B_revision_notes_v0.3.1.txt)"][:12], self.text)
        self.assertIn(self.reg["registered_at"].replace("+00:00", "Z"), self.text)

    def test_the_two_provisional_interpretations_and_the_quote_screen_are_reported_as_found(self):
        self.assertEqual(self.an["r2b_usage"], [])
        self.assertEqual(self.an["checker_summary"], {"warn": {"R-AUDIT": 15}})
        self.assertEqual(self.an["labelling"]["cells_missing_a_label"], [])
        q = self.an["quote_screen"]
        self.assertEqual((q["quoted_spans"], q["verbatim_in_packet"], q["of_which_shortened_with_an_ellipsis"], q["not_found_verbatim"]), (37, 37, 10, []))
        for phrase in ("沒有任何 e＝1 的格", "6 個 2 級格", "0 個警告", "37 段引文", "27 段逐字相符，10 段用「…」省略"):
            self.assertIn(phrase, self.text, phrase)
        self.assertEqual(len(self.an["r33_usage"]), 6)
        self.assertTrue(all(x["checklist_complete"] for x in self.an["r33_usage"]))

    def test_meaningfulness_blockers_and_g3_are_as_reported(self):
        m = self.an["meaningfulness"]
        self.assertEqual(m["me_rated"], ["DR08", "DR11"])
        self.assertEqual(len(m["me_abstained"]), 11)
        self.assertEqual(m["abstain_reasons"]["needs_resolution"], ["DR09"])
        self.assertEqual(len(m["abstain_reasons"]["no_goal_value"]), 10)
        self.assertIsNone(m["dr09_me"])
        self.assertEqual(m["drs_with_all_three_dimensions_rated"], ["DR08"])
        g = self.an["g3"]
        self.assertTrue(g["would_g3_be_blocked_under_existing_rules"])
        self.assertFalse(g["soc_weights_recorded"])
        self.assertEqual(g["n_drs_with_any_null_dimension"], 12)
        for phrase in ("SOC_WEIGHTS_NOT_APPROVED", "SOC_ABSTAIN", "12 個 DR 有 null 構面", "只有 DR08 三構面齊全"):
            self.assertIn(phrase, self.text, phrase)

    def test_the_researcher_decision_list_and_limits_are_present(self):
        rows = table_rows(section(self.text, "## 11.", "## 12."))
        self.assertEqual(len(rows), 8)
        for k in ("R-1", "R-2", "R-3", "R-4", "R-5", "R-6", "R-7", "R-8", "R-9"):
            self.assertIn(f"| {k} |", self.text)
        for phrase in ("不是對照實驗", "單次抽樣", "分析者編碼不是獨立編碼", "PASS 只代表指令與準則在這次執行被遵守"):
            self.assertIn(phrase, self.text, phrase)


if __name__ == "__main__":
    unittest.main()
