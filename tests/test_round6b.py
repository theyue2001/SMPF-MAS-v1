"""Round 6B regression tests: reporting defects A-F (legacy vs strict counts, historical vs current gate state, mandatory-review
list, decision-source labels, identifiers, UR coverage statuses). Pure-function tests plus one export of a copy of the Round 5
sandbox (skipped when that sandbox is not on this machine)."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas.exports import identifiers as ident
from smpf_mas.exports import v01010 as v

ROOT = Path(__file__).resolve().parent.parent
R5 = ROOT / "runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
FRESH = ROOT / "pilot_testing/DEV2-FRESH-R6B-20261122/variants/B1/rep01/runs/DEV2_AC_INTERVIEW8/B1/RUN-20261122T114006-7637d7"


def _el(release="BLOCKED", states=("current",) * 4):
    gates = ["G1", "G2", "G3", "G4"]
    return {"historical_approval": [{"gate": g, "historical_passed": True, "approved_ref": f"approved/{g}@v1"} for g in gates],
            "current_validity": [{"gate": g, "state": s, "state_zh": s} for g, s in zip(gates, states)],
            "rules_v01010": {"release": {"state": release, "n_blocking": 7, "n_nonblocking": 12}}}


class TestB_HistoricalApprovalNeverOverridesBlocker(unittest.TestCase):
    def test_blocked_g2_and_provisional_downstream(self):
        r = {g["gate"]: g for g in v.effective_gate_states(_el("BLOCKED"))}
        self.assertEqual(r["G1"]["effective_kind"], "effective")
        self.assertEqual(r["G2"]["effective_kind"], "blocked")
        self.assertIn("歷史核准不覆蓋", r["G2"]["effective_zh"])
        self.assertEqual(r["G3"]["effective_kind"], "provisional")
        self.assertEqual(r["G4"]["effective_kind"], "provisional")
        for g in r.values():  # the historical record itself is preserved
            self.assertEqual(g["historical"], "歷史通過")

    def test_stale_wins_over_everything(self):
        r = {g["gate"]: g for g in v.effective_gate_states(_el("BLOCKED", ("current", "stale", "current", "invalid_dependency")))}
        self.assertEqual(r["G2"]["effective_kind"], "stale")
        self.assertEqual(r["G4"]["effective_kind"], "stale")

    def test_pass_release_keeps_effective(self):
        r = {g["gate"]: g for g in v.effective_gate_states(_el("PASS"))}
        self.assertTrue(all(g["effective_kind"] == "effective" for g in r.values()))

    def test_conditional(self):
        r = {g["gate"]: g for g in v.effective_gate_states(_el("CONDITIONAL"))}
        self.assertEqual(r["G2"]["effective_kind"], "conditional")

    def test_unpassed_gate_is_not_shown_as_effective(self):
        el = _el("BLOCKED")
        el["historical_approval"][3]["historical_passed"] = False
        self.assertEqual({g["gate"]: g for g in v.effective_gate_states(el)}["G4"]["effective_kind"], "none")


class TestC_MandatoryReviewList(unittest.TestCase):
    ROWS = [{"requirement_id": f"DR{n}", "source": "historical_tag", "state": "reviewed_simulated"} for n in ("05", "06")] + \
           [{"requirement_id": "DR16", "source": "historical_tag", "state": "analysis_proposed"},
            {"requirement_id": "DR10", "source": "dynamic_risk_screen", "state": "reviewed_simulated"},
            {"requirement_id": "DR17", "source": "dynamic_risk_screen", "state": "reviewed_simulated"}]

    def test_historical_plus_new_equals_current(self):
        s = v.mandatory_summary(self.ROWS)
        self.assertEqual((len(s["historical"]), len(s["new"]), s["total"]), (3, 2, 5))
        self.assertEqual(s["new"], ["DR10", "DR17"])
        self.assertEqual(s["reviewed_by_real_reviewer"], 0)
        self.assertEqual(s["reviewed_simulated"], 4)
        self.assertIn("非實際覆核", s["text"])

    def test_simulated_review_is_not_counted_as_a_real_review(self):
        rows = [dict(r, state="reviewed_formal") if r["requirement_id"] == "DR16" else r for r in self.ROWS]
        self.assertEqual(v.mandatory_summary(rows)["reviewed_by_real_reviewer"], 1)


class TestD_DecisionSourceLabels(unittest.TestCase):
    def test_categories(self):
        it = lambda *roles: {"lifecycle_state": "REVISION_APPLIED", "human_decisions": [{"reviewer_role": r} for r in roles]}
        self.assertEqual(v.decision_source_category(it("researcher")), "researcher")
        self.assertEqual(v.decision_source_category(it("simulated_development_reviewer")), "simulated")
        self.assertEqual(v.decision_source_category(it("researcher", "simulated_development_reviewer")), "researcher_and_simulated")
        self.assertEqual(v.decision_source_category(it()), "none")

    def test_counts_never_hide_a_simulated_decision(self):
        items = [{"lifecycle_state": "REVISION_APPLIED", "human_decisions": [{"reviewer_role": "researcher"}]},
                 {"lifecycle_state": "REVISION_APPLIED", "human_decisions": [{"reviewer_role": "simulated_development_reviewer"}]},
                 {"lifecycle_state": "OPEN", "human_decisions": []}]
        out = v.lifecycle_decision_sources(items)
        self.assertEqual(out["REVISION_APPLIED"], {"researcher": 1, "simulated": 1})
        self.assertEqual(out["OPEN"], {"none": 1})

    def test_source_text_has_no_blanket_researcher_approved_comment(self):
        src = (ROOT / "smpf_mas/exports/xlsx.py").read_text(encoding="utf-8")
        self.assertNotIn('Comment("UR 重要度 1–5（研究者核准紀錄）"', src)

    def test_legacy_label_is_not_the_current_header(self):
        src = (ROOT / "smpf_mas/exports/xlsx_v0109.py").read_text(encoding="utf-8")
        self.assertNotIn("五類：已驗證解決／", src)


class TestE_Identifiers(unittest.TestCase):
    def test_sandbox_branch_vs_fresh_execution(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ident.execution_kind(d)["kind"], ident.KIND_FRESH)
            with mock.patch.object(ident.sbx, "read", return_value={"parent_run_id": "RUN-P", "label": "SBX-1"}):
                k = ident.execution_kind(d)
            self.assertEqual(k["kind"], ident.KIND_SANDBOX)
            self.assertEqual(k["parent_run_id"], "RUN-P")
            self.assertIn("與母執行共用 run_id", k["kind_zh"])

    def test_a_malformed_sandbox_record_is_still_a_sandbox_never_a_fresh_run(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "sandbox.json").write_text("{not valid", encoding="utf-8")
            self.assertEqual(ident.execution_kind(d)["kind"], ident.KIND_SANDBOX)

    def test_export_sequence_counts_exports_not_checks(self):
        with tempfile.TemporaryDirectory() as d:
            lines = [{"event_type": t} for t in ("run_created", "export", "export_check", "export", "export_check")]
            (Path(d) / "execution_log.jsonl").write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
            self.assertEqual(ident.export_sequence(d), 2)
            self.assertEqual(ident.export_sequence(Path(d) / "nope"), 0)

    def test_rows_expose_every_required_identifier(self):
        ids = {"case_id": "C", "run_id": "R", "execution_label": "L", "execution_kind_zh": "新執行", "export_id": "E", "export_seq": 2,
               "revision_id": "V", "method_version": "M", "manual_label": "v0.10.10-dev", "engine_version": "0.12.1",
               "scoring_sha256": "c2edfc6af9082013" * 4, "mode_zh": "開發／試行測試（DEVELOPMENT）"}
        labels = [k for k, _ in ident.rows(ids)]
        for need in ("case_id", "run_id", "export_id", "revision_id", "方法版本", "手冊版本", "引擎版本", "計算模組 SHA-256", "評估模式"):
            self.assertIn(need, labels)
        self.assertIn("此執行第幾次匯出", labels)
        self.assertIn("c2edfc6af908…", ident.text(ids))


class TestF_CoverageStatuses(unittest.TestCase):
    APPROVED = [{"need_id": n, "status": s} for n, s in (("UR07", "partial"), ("UR14", "partial"), ("UR26", "partial"), ("UR01", "full"))]
    TRACKS = [{"need_id": "UR07", "requirement_coverage": "UNCERTAIN"}, {"need_id": "UR14", "requirement_coverage": "FULL"},
              {"need_id": "UR26", "requirement_coverage": "PARTIAL"}]
    VERDICTS = {"TRACK-UR07": [{"verdict": "agree"}], "TRACK-UR14": [{"verdict": "disagree"}], "TRACK-UR26": [{"verdict": "agree"}]}
    PER = {"UR07": {"recomputed": "partial", "claimed": "partial"}, "UR14": {"recomputed": "partial", "claimed": "partial"},
           "UR26": {"recomputed": "partial", "claimed": "partial"}, "UR01": {"recomputed": "full", "claimed": "full"}}

    def rows(self, disp=None):
        return {r["need_id"]: r for r in v.coverage_reconciliation(self.APPROVED, self.PER, self.TRACKS, self.VERDICTS, disp)}

    def test_four_sources_stay_separate_and_nothing_is_overwritten(self):
        r = self.rows()["UR14"]
        self.assertEqual((r["effective"], r["recomputed"], r["agent_track"], r["qc"]), ("PARTIAL", "PARTIAL", "FULL", ["disagree"]))

    def test_agreeing_sources_are_not_flagged(self):
        self.assertFalse(self.rows()["UR26"]["flags"])
        self.assertFalse(self.rows()["UR01"]["unresolved"])

    def test_genuine_disagreement_is_unresolved_until_a_disposition_is_recorded(self):
        self.assertTrue(self.rows()["UR14"]["unresolved"])
        self.assertTrue(self.rows()["UR07"]["unresolved"])
        self.assertFalse(self.rows({"UR14": "已核准限制"})["UR14"]["unresolved"])
        self.assertEqual(self.rows({"UR14": "已核准限制"})["UR14"]["effective"], "PARTIAL")

    def test_a_ur_without_a_track_proposal_is_not_invented(self):
        r = self.rows()["UR01"]
        self.assertIsNone(r["agent_track"])


@unittest.skipUnless(R5.exists(), "Round 5 sandbox not on this machine")
class TestExportOfRound5Copy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.run_dir = Path(cls.tmp) / "RUN-copy"
        shutil.copytree(R5, cls.run_dir)
        from smpf_mas import cli
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["export", str(cls.run_dir), "--draft", "--out", str(Path(cls.tmp) / "out")])
        cls.out = Path(cls.tmp) / "out"
        chk = sorted((cls.run_dir / "export_checks").glob("export_check_*.json"))[-1]
        cls.check = json.loads(chk.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_export_check_passes_including_round6b_checks(self):
        self.assertEqual(self.check["status"], "pass", self.check.get("failed"))
        names = {c["id"] for c in self.check.get("checks", [])} if "checks" in self.check else set()
        if names:
            for need in ("IDENTIFIERS_BOTH_FILES", "GATE_EFFECTIVE_NOT_OVERRIDDEN", "MANDATORY_LIST_SOURCES", "LEGACY_VERIFIED_LABEL", "COVERAGE_RECON_PRESENT"):
                self.assertIn(need, names)

    def test_excel_has_the_new_sheet_and_the_unresolved_disagreements(self):
        from openpyxl import load_workbook
        wb = load_workbook(self.out / "SMPF_Results_DRAFT.xlsx", read_only=True, data_only=True)
        self.assertIn("UR覆蓋狀態對照", wb.sheetnames)
        rows = [r for r in wb["UR覆蓋狀態對照"].iter_rows(min_row=4, values_only=True) if r[0]]
        unresolved = {r[0] for r in rows if r[-1] == "是"}
        self.assertEqual(unresolved, {"UR07", "UR13", "UR14", "UR27", "UR31"})
        wb.close()

    def test_pdf_shows_effective_gate_state_and_mandatory_sources(self):
        import pymupdf
        t = re.sub(r"\s+", "", "".join(p.get_text() for p in pymupdf.open(str(self.out / "SMPF_Quality_House_DRAFT.pdf"))))
        self.assertIn("BLOCKED：有7項阻擋議題", t)
        self.assertIn("歷史清單8項", t)
        self.assertIn("現行10項", t)
        self.assertIn("R12動態新增", t)
        self.assertIn("沙盒分支", t)


@unittest.skipUnless((FRESH / "run.json").exists(), "Round 6B fresh run is not on this machine")
class TestDiagnosticExportCarriesIdentifiers(unittest.TestCase):
    """Round 6B (E): the diagnostic export of a run stopped at a gate shows the same identifiers as the other exports."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.run_dir = Path(cls.tmp) / "RUN-copy"
        shutil.copytree(FRESH, cls.run_dir)
        from smpf_mas import cli
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["export", str(cls.run_dir), "--diagnostic", "--out", str(Path(cls.tmp) / "out")])
        cls.out = Path(cls.tmp) / "out"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_excel_description_has_all_identifiers(self):
        from openpyxl import load_workbook
        wb = load_workbook(self.out / "SMPF_Results_DIAGNOSTIC.xlsx", read_only=True, data_only=True)
        text = "\n".join(str(c) for r in wb["說明"].iter_rows(values_only=True) for c in r if c is not None)
        wb.close()
        for need in ("run_id", "export_id", "revision_id", "手冊版本", "方法版本", "引擎版本", "執行性質", "此執行第幾次匯出",
                     "計算模組 SHA-256", "評估模式"):
            self.assertIn(need, text)
        self.assertIn("新執行（獨立 run_id）", text)  # a copy of a fresh execution, not a sandbox branch

    def test_pdf_shows_the_same_identifier_line(self):
        import pymupdf
        t = re.sub(r"\s+", "", "".join(p.get_text() for p in pymupdf.open(str(self.out / "SMPF_Quality_House_DIAGNOSTIC.pdf"))))
        for need in ("手冊版本", "方法版本", "執行性質", "此執行第幾次匯出"):
            self.assertIn(need, t)


if __name__ == "__main__":
    unittest.main()
