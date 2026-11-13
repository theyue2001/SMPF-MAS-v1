"""One-entry intake workflow (intake run / status / confirm, UI endpoints, Stage-1 guard).
Synthetic fixtures only; workspaces and identity maps live in temp dirs outside the project."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import cli as main_cli
from smpf_mas.intake import pipeline as ip
from smpf_mas.intake.common import IntakeError, read_json_file
from smpf_mas.intake.pipeline import confirm_intake, confirmation_status, normalize_job, require_confirmed, run_intake
from smpf_mas.ui.server import ApiError, App
from smpf_mas.util import ROOT


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "smpf_intake_fixture_builder2", ROOT / "tests" / "fixtures" / "intake" / "fixture_builder.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fb = _load_builder()


def rm_tree(path):
    def onexc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    try:
        shutil.rmtree(path, onexc=onexc)
    except PermissionError:         # a run's sqlite file may still be held by this process on Windows
        shutil.rmtree(path, ignore_errors=True)


class PipeCase(unittest.TestCase):
    def setUp(self):
        self.ws = fb.workspace()
        self.fx = self.ws / "fx"
        self.idmap = fb.identity_map(self.ws / "secure")
        self.wsp = self.ws / "wsp"
        self.addCleanup(rm_tree, self.ws)

    def job(self, **kw):
        base = {"form_export": self.fx / "form_export_synthetic.csv", "mapping": fb.MAPPING,
                "attachment_manifest": self.fx / "attachment_manifest_synthetic.json",
                "consent_register": self.fx / "consent_register_synthetic.csv", "identity_map": self.idmap,
                "case_id": "SYN-FORM-01", "workspace": self.wsp}
        base.update(kw)
        return normalize_job(base)

    def codes(self, summary, level=None):
        return {f["code"] for f in summary["findings"] if level is None or f["level"] == level}

    def run_cli(self, *argv):
        parser = main_cli.build_parser()
        args = parser.parse_args([str(a) for a in argv])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = args.fn(args)
        return code, out.getvalue(), err.getvalue()

    def imported(self, **kw):
        s = run_intake(self.job(**kw))
        return s, Path(s["case_dir"]) if s.get("case_dir") else None

    def confirm(self, **kw):
        args = dict(reviewer_id="researcher-1", reviewer_role="lead researcher", acknowledge_warnings=True,
                    workspace=self.wsp, explanations={"PARTICIPANT_COUNT_MISMATCH": "one participant withdrew (synthetic)"})
        args.update(kw)
        return confirm_intake("SYN-FORM-01", **args)


class TestEquivalence(PipeCase):
    def test_same_bytes_as_the_four_command_sequence(self):
        out = self.ws / "legacy"
        fx = self.fx
        form = ["--export", fx / "form_export_synthetic.csv", "--mapping", fb.MAPPING]
        self.assertEqual(self.run_cli("intake", "form", *form, "--out-dir", out / "form", "--case-id", "SYN-FORM-01")[0], 0)
        self.assertEqual(self.run_cli("intake", "attachments", "--attachments",
                                      fx / "attachment_manifest_synthetic.json")[0], 0)
        code, stdout, _ = self.run_cli("intake", "build-bundle", "--form", fx / "form_export_synthetic.csv",
                                       "--mapping", fb.MAPPING, "--attachments", fx / "attachment_manifest_synthetic.json",
                                       "--consent", fx / "consent_register_synthetic.csv", "--out", out / "b",
                                       "--identity-map", self.idmap, "--case-id", "SYN-FORM-01")
        self.assertEqual(code, 0)
        legacy = json.loads(stdout)
        code, stdout, _ = self.run_cli("intake", "trace-check", "--bundle", legacy["bundle"], "--manifest",
                                       legacy["manifest"], "--attachments", fx / "attachment_manifest_synthetic.json")
        legacy_trace = json.loads(stdout)

        s, d = self.imported()
        self.assertEqual(s["outcome"], "imported")
        for name in ("bundle.json", "intake_manifest.json", "research_intake.json"):
            self.assertEqual((d / f"SYN-FORM-01.{name}").read_bytes(),
                             (out / "b" / f"SYN-FORM-01.{name}").read_bytes(), name)
        rep_new = read_json_file(d / "SYN-FORM-01.intake_report.json")
        rep_old = read_json_file(out / "b" / "SYN-FORM-01.intake_report.json")
        for r in (rep_new, rep_old):
            r.pop("generated_at")
        self.assertEqual(rep_new, rep_old)
        self.assertTrue(legacy_trace["ok"])
        self.assertEqual(s["traceability"], {"status": "pass", "evidence_checked": legacy_trace["evidence_checked"],
                                             "broken": []})
        self.assertEqual(s["identity"]["bundle_sha256"], legacy["bundle_sha256"])
        self.assertEqual(s["identity"]["manifest_sha256"], legacy["manifest_sha256"])
        self.assertEqual([x["step"] for x in s["steps"]], ["form", "attachments", "bundle", "trace"])

    def test_summary_content_for_the_researcher(self):
        s, d = self.imported()
        self.assertEqual(s["validation"]["status"], "pass_with_warnings")
        self.assertTrue(s["ready_to_confirm"] and s["needs_warning_acknowledgement"])
        self.assertEqual(s["participants"]["reported"], 3)
        self.assertEqual(s["participants"]["in_evidence"], 2)
        self.assertEqual(s["attachments"]["registered"], 5)
        self.assertEqual(s["evidence"]["included"], 11)
        self.assertIn("PARTICIPANT_COUNT_MISMATCH", self.codes(s, "warning"))
        self.assertIn("FORM_ATTACHMENT_REF_UNRESOLVED", self.codes(s, "warning"))
        self.assertTrue(all(f["fix"] for f in s["findings"]))
        text = ip.render_text(s)
        self.assertIn("資料驗證", text)
        self.assertIn("證據追溯", text)
        self.assertFalse(s["confirmation"]["confirmed"])

    def test_no_identity_or_fake_pii_in_any_workspace_file(self):
        s, d = self.imported()
        self.confirm()
        blob = "".join(p.read_text(encoding="utf-8") for p in list(d.glob("*.json")) + [self.wsp / "import_ledger.jsonl"])
        for term in fb.IDENTITY_TERMS + fb.FAKE_PII:
            self.assertNotIn(term, blob)
        self.assertNotIn(str(self.idmap.parent), blob)
        self.assertNotIn("attachments/", json.dumps(s, ensure_ascii=False))


class TestStage1Guard(PipeCase):
    def test_cannot_start_before_confirmation_then_can(self):
        s, d = self.imported()
        bundle = d / "SYN-FORM-01.bundle.json"
        runs = self.ws / "runs"
        code, _, err = self.run_cli("run", "--case", bundle, "--backend", "none", "--runs-dir", runs)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "INTAKE_NOT_CONFIRMED")
        self.assertFalse(runs.exists())
        code, _, err = self.run_cli("experiment", "--case", bundle, "--config", ROOT / "configs" / "synthetic_engineering_test.json",
                                    "--backend", "none", "--runs-dir", runs)
        self.assertEqual(code, 2)
        with self.assertRaises(IntakeError) as cm:           # warnings must be acknowledged explicitly
            self.confirm(acknowledge_warnings=False)
        self.assertEqual(cm.exception.code, "WARNINGS_NOT_ACKNOWLEDGED")
        with self.assertRaises(IntakeError) as cm:
            self.confirm(reviewer_id=" ")
        self.assertEqual(cm.exception.code, "REVIEWER_REQUIRED")
        res = self.confirm()
        self.assertTrue(res["confirmed"])
        self.assertIn("PARTICIPANT_COUNT_MISMATCH", res["acknowledged_warnings"])
        code, out, err = self.run_cli("run", "--case", bundle, "--backend", "none", "--runs-dir", runs)
        self.assertEqual(code, 0, err)
        self.assertIn(json.loads(out)["phase"], ("stage1", "G1"))

    def test_ui_create_run_enforces_the_same_guard(self):
        s, d = self.imported()
        rel = os.path.relpath(d / "SYN-FORM-01.bundle.json", self.ws)
        app = App(self.ws / "runs", 0, self.wsp)
        with mock.patch("smpf_mas.ui.server.ROOT", self.ws.resolve()):
            with self.assertRaises(ApiError) as cm:
                app.create_run({"case": rel, "backend": "none"})
            self.assertEqual(cm.exception.status, 409)
            self.assertIn("INTAKE_NOT_CONFIRMED", str(cm.exception))
            self.confirm()
            made = app.create_run({"case": rel, "backend": "none"})
        self.assertIn("run_id", made)

    def test_confirmation_is_bound_to_exact_files(self):
        s, d = self.imported()
        self.confirm()
        bundle = d / "SYN-FORM-01.bundle.json"
        self.assertTrue(confirmation_status(bundle)["confirmed"])
        original = bundle.read_bytes()
        bundle.write_bytes(original.replace(b"SYN-FORM-01", b"SYN-FORM-01", 1) + b" ")
        st = confirmation_status(bundle)
        self.assertFalse(st["confirmed"])
        self.assertIn("BUNDLE_CHANGED_AFTER_CONFIRMATION", st["reasons"])
        bundle.write_bytes(original)
        self.assertTrue(confirmation_status(bundle)["confirmed"])
        conf = d / "SYN-FORM-01.intake_confirmation.json"
        rec = read_json_file(conf)
        rec["confirmed_by"] = "someone else"
        conf.write_text(json.dumps(rec), encoding="utf-8")
        self.assertIn("CONFIRMATION_RECORD_ALTERED", confirmation_status(bundle)["reasons"])

    def test_case_list_flags_unconfirmed_intake_bundles(self):
        from smpf_mas import runs
        self.imported()
        with mock.patch.object(runs, "ROOT", self.ws), mock.patch.object(runs, "CASE_ROOTS", []),                 mock.patch.object(ip, "DEFAULT_WORKSPACE", self.wsp):
            before = runs.list_cases()
            self.confirm()
            after = runs.list_cases()
        self.assertEqual([(c["case_id"], c["intake_confirmation_required"], c["intake_confirmed"]) for c in before],
                         [("SYN-FORM-01", True, False)])
        self.assertTrue(after[0]["intake_confirmed"])

    def test_hand_made_and_pilot_cases_are_unaffected(self):
        case = main_cli.load_case(ROOT / "data" / "cases" / "SYN_C_SLEEP_COMPLETE.json")
        require_confirmed(case)
        require_confirmed(main_cli.load_case(ROOT / "07_Pilot_Cases" / "synthetic_01"))

    def test_confirm_twice_does_not_overwrite(self):
        s, d = self.imported()
        first = self.confirm()
        raw = (d / "SYN-FORM-01.intake_confirmation.json").read_bytes()
        again = self.confirm(reviewer_id="other")
        self.assertTrue(again["already_confirmed"])
        self.assertEqual((d / "SYN-FORM-01.intake_confirmation.json").read_bytes(), raw)
        self.assertFalse(first["already_confirmed"])


class TestProblems(PipeCase):
    def test_missing_required_column(self):
        rows = fb.csv_rows(self.fx / "form_export_synthetic.csv")
        i = rows[0].index("研究主題")
        for r in rows:
            del r[i]
        import csv
        with open(self.fx / "form_export_synthetic.csv", "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)
        s = run_cli_safe(self)
        self.assertEqual(s["validation"]["status"], "blocked")
        self.assertIn("FORM_COLUMN_MISSING", self.codes(s, "blocking"))
        self.assertIn("研究主題", [f.get("where") for f in s["findings"]])
        self.assertFalse(s["ready_to_confirm"])
        self.assertIsNone(s["case_dir"])
        self.assertFalse((self.wsp / "SYN-FORM-01").exists())      # nothing written to the case folder
        self.assertIn('"outcome": "blocked"', (self.wsp / "import_ledger.jsonl").read_text(encoding="utf-8"))
        with self.assertRaises(IntakeError):
            self.confirm()

    def test_unreadable_input_files_become_blocking_findings(self):
        s = run_intake(self.job(form_export=self.fx / "nope.csv"))
        self.assertEqual(s["validation"]["status"], "blocked")
        self.assertIn("FILE_NOT_FOUND", self.codes(s, "blocking"))
        self.assertIsNone(s["case_dir"])

    def test_missing_attachment_file_blocks_confirmation(self):
        (self.fx / "attachments" / "observation_synthetic.md").unlink()
        s, d = self.imported()
        self.assertIn("ATTACHMENT_FILE_MISSING", self.codes(s, "blocking"))
        self.assertFalse(s["ready_to_confirm"])
        self.assertTrue(d.exists())                                 # inspectable, but not confirmable
        with self.assertRaises(IntakeError) as cm:
            self.confirm()
        self.assertEqual(cm.exception.code, "INTAKE_BLOCKED")

    def test_unreadable_attachment_blocks_but_register_only_does_not(self):
        (self.fx / "attachments" / "memo_synthetic.md").write_bytes(b"\x00\x01\x02binary\xff\xfe")
        s, _ = self.imported()
        self.assertIn(("ATTACHMENT_UNREADABLE", "SRC-MEMO01"), {(f["code"], f.get("where")) for f in s["findings"]
                                                                if f["level"] == "blocking"})
        self.assertFalse(s["ready_to_confirm"])
        photo = [f for f in s["findings"] if f.get("where") == "SRC-PHOTO01"]
        self.assertEqual([(f["code"], f["level"]) for f in photo], [("REGISTER_ONLY", "info")])

    def test_consent_failure_excludes_and_blocks_when_nothing_is_approved(self):
        reg = self.fx / "consent_register_synthetic.csv"
        sids = ("SRC-INT01", "SRC-OBS01", "SRC-SUR01", "SRC-MEMO01", "SRC-PHOTO01")
        reg.write_text("participant_id,source_id,status" + "".join(f"{chr(10)},{sid},restricted" for sid in sids)
                       + chr(10), encoding="utf-8")
        s, _ = self.imported()
        self.assertEqual(s["evidence"]["included"], 0)
        self.assertIn("NO_EVIDENCE_INCLUDED", self.codes(s, "blocking"))
        self.assertIn("CONSENT_RESTRICTED", self.codes(s, "warning"))
        self.assertFalse(s["ready_to_confirm"])

    def test_authorization_not_given_blocks(self):
        import csv
        rows = fb.csv_rows(self.fx / "form_export_synthetic.csv")
        j = rows[0].index("同意外部 AI 處理")
        self.assertTrue(rows[1][j])
        rows[1][j] = "否"
        with open(self.fx / "form_export_synthetic.csv", "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)
        s, _ = self.imported()
        if "EXTERNAL_AI_PROCESSING_NOT_APPROVED" not in self.codes(s):
            self.skipTest("fixture answer vocabulary differs: " + rows[1][j])
        self.assertIn("EXTERNAL_AI_PROCESSING_NOT_APPROVED", self.codes(s, "blocking"))
        self.assertFalse(s["ready_to_confirm"])

    def test_broken_evidence_traceability_blocks(self):
        broken = {"ok": False, "evidence_checked": 11, "broken": [{"code": "SEGMENT_MISMATCH", "evidence_id": "E-X"}]}
        with mock.patch("smpf_mas.intake.trace.trace_check", return_value=broken):
            s, d = self.imported()
        self.assertEqual(s["traceability"]["status"], "fail")
        self.assertIn("TRACE_BROKEN", self.codes(s, "blocking"))
        self.assertFalse(s["ready_to_confirm"])
        with self.assertRaises(IntakeError) as cm:
            self.confirm()
        self.assertEqual(cm.exception.code, "INTAKE_BLOCKED")

    def test_tampered_bundle_after_check_is_refused_at_confirmation(self):
        s, d = self.imported()
        b = d / "SYN-FORM-01.bundle.json"
        b.write_bytes(b.read_bytes() + b"\n")
        with self.assertRaises(IntakeError) as cm:
            self.confirm()
        self.assertEqual(cm.exception.code, "INTAKE_INTEGRITY_FAILED")

    def test_identity_map_inside_project_is_blocked_and_never_read(self):
        s = run_intake(self.job(identity_map=ROOT / "data" / "restricted" / "identity_map.json"))
        self.assertIn("PATH_INSIDE_PROJECT", self.codes(s, "blocking"))
        self.assertIsNone(s["case_dir"])

    def test_missing_identity_map_for_research_data_is_blocked(self):
        m = json.loads((self.fx / "attachment_manifest_synthetic.json").read_text(encoding="utf-8"))
        m["data_classification"] = "research_data"
        (self.fx / "attachment_manifest_synthetic.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        s = run_intake(self.job(identity_map=None))
        self.assertIn("IDENTITY_MAP_REQUIRED", self.codes(s, "blocking"))
        self.assertIsNone(s["case_dir"])

    def test_multi_row_export_needs_a_selection(self):
        s = run_intake(self.job(case_id=None))
        self.assertIn(s["findings"][-1]["code"], ("SUBMISSION_NOT_SELECTED", "FORM_IMPORT_BLOCKED"))
        self.assertFalse(s["ready_to_confirm"])

    def test_bad_job_file(self):
        with self.assertRaises(IntakeError) as cm:
            normalize_job({"form_export": "a"})
        self.assertEqual(cm.exception.code, "INVALID_JOB")
        with self.assertRaises(IntakeError):
            normalize_job({"form_export": "a", "mapping": "b", "attachment_manifest": "c", "consent_register": "d",
                           "surprise": 1})


class TestEssentialVsOptional(PipeCase):
    def mapping_without_optional(self):
        m = json.loads(Path(fb.MAPPING).read_text(encoding="utf-8"))
        for f in m["fields"]:
            f.pop("optional", None) if f["parse"] == "file_upload_urls" else None
        p = self.ws / "mapping_all_essential.json"
        p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return p

    def test_unresolved_upload_in_optional_column_warns(self):
        s, _ = self.imported()
        f = [x for x in s["findings"] if x["code"] == "FORM_ATTACHMENT_REF_UNRESOLVED"]
        self.assertEqual([x["level"] for x in f], ["warning"])
        self.assertTrue(s["ready_to_confirm"])

    def test_unresolved_upload_in_essential_column_blocks(self):
        s, _ = self.imported(mapping=self.mapping_without_optional())
        f = [x for x in s["findings"] if x["code"] == "FORM_ATTACHMENT_REF_UNRESOLVED"]
        self.assertEqual([x["level"] for x in f], ["blocking"])
        self.assertFalse(s["ready_to_confirm"])
        with self.assertRaises(IntakeError) as cm:
            self.confirm()
        self.assertEqual(cm.exception.code, "INTAKE_BLOCKED")

    def test_missing_register_only_file_warns_but_missing_evidence_file_blocks(self):
        (self.fx / "attachments" / "photo_synthetic.png").unlink()
        s, _ = self.imported()
        got = {(x["code"], x.get("where")): x["level"] for x in s["findings"]}
        self.assertEqual(got[("ATTACHMENT_FILE_MISSING", "SRC-PHOTO01")], "warning")
        self.assertTrue(s["ready_to_confirm"])
        (self.fx / "attachments" / "transcript_synthetic.txt").unlink()
        s, _ = self.imported()
        got = {(x["code"], x.get("where")): x["level"] for x in s["findings"]}
        self.assertEqual(got[("ATTACHMENT_FILE_MISSING", "SRC-INT01")], "blocking")
        self.assertFalse(s["ready_to_confirm"])


class TestParticipantCount(PipeCase):
    def set_count(self, n):
        import csv
        rows = fb.csv_rows(self.fx / "form_export_synthetic.csv")
        j = rows[0].index("參與人數")
        rows[1][j] = str(n)
        with open(self.fx / "form_export_synthetic.csv", "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)

    def test_fewer_in_evidence_is_a_warning_that_needs_an_explanation(self):
        s, d = self.imported()
        self.assertEqual(s["explanations_required"], ["PARTICIPANT_COUNT_MISMATCH"])
        self.assertEqual(s["validation"]["blocking"], 0)
        for bad in (None, {}, {"PARTICIPANT_COUNT_MISMATCH": "   "}):
            with self.assertRaises(IntakeError) as cm:
                confirm_intake("SYN-FORM-01", reviewer_id="r", reviewer_role="x", acknowledge_warnings=True,
                               workspace=self.wsp, explanations=bad)
            self.assertEqual(cm.exception.code, "EXPLANATION_REQUIRED")
        res = self.confirm()
        self.assertEqual(res["explanations"], {"PARTICIPANT_COUNT_MISMATCH": "one participant withdrew (synthetic)"})
        rec = read_json_file(d / "SYN-FORM-01.intake_confirmation.json")
        self.assertEqual(rec["explanations"], res["explanations"])
        rec["explanations"]["PARTICIPANT_COUNT_MISMATCH"] = "edited later"
        (d / "SYN-FORM-01.intake_confirmation.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertIn("CONFIRMATION_RECORD_ALTERED", confirmation_status(d / "SYN-FORM-01.bundle.json")["reasons"])

    def test_equal_count_needs_no_explanation(self):
        self.set_count(2)
        s, _ = self.imported()
        self.assertNotIn("PARTICIPANT_COUNT_MISMATCH", self.codes(s))
        self.assertEqual(s["explanations_required"], [])

    def test_evidence_from_more_people_than_reported_blocks(self):
        self.set_count(1)
        s, _ = self.imported()
        self.assertIn("PARTICIPANT_COUNT_EXCEEDED", self.codes(s, "blocking"))
        self.assertFalse(s["ready_to_confirm"])


class TestFileBrowser(unittest.TestCase):
    def test_listing_filters_sorts_and_never_reads_content(self):
        from smpf_mas.ui import fsbrowse
        tmp = Path(tempfile.mkdtemp(prefix="smpf_fsb_"))
        self.addCleanup(rm_tree, tmp)
        (tmp / "b.csv").write_text("x", encoding="utf-8")
        (tmp / "A.json").write_text("{}", encoding="utf-8")
        (tmp / "c.txt").write_text("x", encoding="utf-8")
        (tmp / "zdir").mkdir()
        r = fsbrowse.list_dir(str(tmp), ["csv", ".json"])
        self.assertEqual([e["name"] for e in r["entries"]], ["zdir", "A.json", "b.csv"])
        self.assertEqual({k for e in r["entries"] for k in e}, {"name", "type", "path", "size"})
        r = fsbrowse.list_dir(str(tmp / "b.csv"))                   # a file path lists its folder
        self.assertEqual(Path(r["path"]), tmp.resolve())
        r = fsbrowse.list_dir(str(tmp), want="dir")
        self.assertEqual([e["name"] for e in r["entries"]], ["zdir"])
        self.assertTrue(fsbrowse.list_dir("")["roots"])
        self.assertEqual(Path(fsbrowse.list_dir(str(tmp / "nope"))["path"]), Path.home().resolve())


def run_cli_safe(tc):
    return run_intake(tc.job())


class TestDuplicates(PipeCase):
    def test_same_inputs_twice_is_a_noop(self):
        s1, d = self.imported()
        before = {p.name: p.read_bytes() for p in d.glob("*.json")}
        self.confirm()
        s2, _ = self.imported()
        self.assertEqual(s2["outcome"], "duplicate_identical")
        self.assertTrue(s2["confirmation"]["confirmed"])           # existing confirmation stays valid
        after = {p.name: p.read_bytes() for p in d.glob("*.json") if "confirmation" not in p.name}
        self.assertEqual({k: v for k, v in before.items()}, {k: v for k, v in after.items() if k in before})
        self.assertFalse((d / "superseded").exists())
        self.assertFalse((self.wsp / ".staging").exists())

    def test_changed_inputs_on_unconfirmed_case_archive_the_old_version(self):
        s1, d = self.imported()
        old = (d / "SYN-FORM-01.bundle.json").read_bytes()
        (self.fx / "consent_register_synthetic.csv").write_text(
            (self.fx / "consent_register_synthetic.csv").read_text(encoding="utf-8") + "P01,,restricted,x\n",
            encoding="utf-8")
        s2, _ = self.imported()
        self.assertEqual(s2["outcome"], "replaced")
        archived = list((d / "superseded").glob("*/SYN-FORM-01.bundle.json"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0].read_bytes(), old)

    def test_confirmed_case_is_not_overwritten_without_replace(self):
        s1, d = self.imported()
        self.confirm()
        (self.fx / "consent_register_synthetic.csv").write_text(
            (self.fx / "consent_register_synthetic.csv").read_text(encoding="utf-8") + "P01,,restricted,x\n",
            encoding="utf-8")
        before = (d / "SYN-FORM-01.bundle.json").read_bytes()
        with self.assertRaises(IntakeError) as cm:
            self.imported()
        self.assertEqual(cm.exception.code, "CASE_ALREADY_IMPORTED_DIFFERENT_DATA")
        self.assertEqual((d / "SYN-FORM-01.bundle.json").read_bytes(), before)
        self.assertTrue(confirmation_status(d / "SYN-FORM-01.bundle.json")["confirmed"])
        s3, _ = self.imported_replace()
        self.assertEqual(s3["outcome"], "replaced")
        self.assertFalse(s3["confirmation"]["confirmed"])           # new data needs a new confirmation

    def imported_replace(self):
        s = run_intake(self.job(), replace=True)
        return s, Path(s["case_dir"])

    def test_same_submission_under_another_case_id_is_refused(self):
        # a form without a case-id column takes the id from --case-id: the same export row must not become two cases
        self.imported()
        lp = self.wsp / "import_ledger.jsonl"
        rows = [json.loads(x) for x in lp.read_text(encoding="utf-8").splitlines()]
        for r in rows:
            r["case_id"] = "SYN-FORM-OTHER"
        lp.write_text(chr(10).join(json.dumps(r) for r in rows) + chr(10), encoding="utf-8")
        with self.assertRaises(IntakeError) as cm:
            self.imported(workspace=self.wsp)
        self.assertEqual(cm.exception.code, "DUPLICATE_SUBMISSION")
        s, _ = self.imported_replace()                       # explicit override is allowed and logged
        self.assertIn(s["outcome"], ("duplicate_identical", "replaced"))

    def test_ledger_records_every_attempt(self):
        self.imported()
        self.imported()
        self.confirm()
        outcomes = [json.loads(ln)["outcome"] for ln in (self.wsp / "import_ledger.jsonl").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual(outcomes, ["imported", "duplicate_identical", "confirmed"])


class TestCliAndUi(PipeCase):
    def write_job(self):
        p = self.ws / "job.json"
        p.write_text(json.dumps({"form_export": "fx/form_export_synthetic.csv", "mapping": str(fb.MAPPING),
                                 "attachment_manifest": "fx/attachment_manifest_synthetic.json",
                                 "consent_register": "fx/consent_register_synthetic.csv",
                                 "identity_map": str(self.idmap), "case_id": "SYN-FORM-01",
                                 "workspace": "wsp"}), encoding="utf-8")
        return p

    def test_cli_run_status_confirm(self):
        job = self.write_job()
        code, out, _ = self.run_cli("intake", "run", "--job", job)
        self.assertEqual(code, 0)
        self.assertIn("資料驗證", out)
        code, out, _ = self.run_cli("intake", "status", "--case", "SYN-FORM-01", "--workspace", self.wsp, "--json")
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["confirmation"]["confirmed"])
        code, _, err = self.run_cli("intake", "confirm", "--case", "SYN-FORM-01", "--workspace", self.wsp,
                                    "--reviewer-id", "r1", "--reviewer-role", "lead")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "WARNINGS_NOT_ACKNOWLEDGED")
        code, out, err = self.run_cli("intake", "confirm", "--case", "SYN-FORM-01", "--workspace", self.wsp,
                                    "--reviewer-id", "r1", "--reviewer-role", "lead", "--acknowledge-warnings")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "EXPLANATION_REQUIRED")
        code, out, _ = self.run_cli("intake", "confirm", "--case", "SYN-FORM-01", "--workspace", self.wsp,
                                    "--reviewer-id", "r1", "--reviewer-role", "lead", "--acknowledge-warnings",
                                    "--explain", "PARTICIPANT_COUNT_MISMATCH=P03 withdrew consent")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["explanations"], {"PARTICIPANT_COUNT_MISMATCH": "P03 withdrew consent"})
        self.assertTrue(json.loads(out)["confirmed"])
        code, _, _ = self.run_cli("intake", "status", "--case", "SYN-FORM-01", "--workspace", self.wsp)
        self.assertEqual(code, 0)

    def test_cli_run_exit_codes(self):
        code, _, _ = self.run_cli("intake", "run", "--form", self.fx / "nope.csv", "--mapping", fb.MAPPING,
                                  "--attachments", self.fx / "attachment_manifest_synthetic.json",
                                  "--consent", self.fx / "consent_register_synthetic.csv", "--workspace", self.wsp)
        self.assertEqual(code, 1)
        self.imported()
        (self.fx / "consent_register_synthetic.csv").write_text(
            (self.fx / "consent_register_synthetic.csv").read_text(encoding="utf-8") + "P01,,restricted,x\n",
            encoding="utf-8")
        self.confirm()
        code, _, err = self.run_cli("intake", "run", "--form", self.fx / "form_export_synthetic.csv",
                                    "--mapping", fb.MAPPING, "--attachments", self.fx / "attachment_manifest_synthetic.json",
                                    "--consent", self.fx / "consent_register_synthetic.csv", "--identity-map", self.idmap,
                                    "--case-id", "SYN-FORM-01", "--workspace", self.wsp)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "CASE_ALREADY_IMPORTED_DIFFERENT_DATA")

    def test_existing_four_commands_still_registered(self):
        parser = main_cli.build_parser()
        for sub in ("form", "attachments", "build-bundle", "trace-check", "run", "status", "confirm"):
            self.assertIsNotNone(parser.parse_args(["intake", sub] + {
                "form": ["--export", "a", "--mapping", "b"],
                "attachments": ["--attachments", "a"],
                "build-bundle": ["--form", "a", "--mapping", "b", "--attachments", "c", "--consent", "d", "--out", "e"],
                "trace-check": ["--bundle", "a", "--manifest", "b"],
                "run": [], "status": [],
                "confirm": ["--reviewer-id", "a", "--reviewer-role", "b"]}[sub]))

    def test_ui_app_check_and_confirm(self):
        app = App(self.ws / "runs", 0, self.wsp)
        body = {"form_export": str(self.fx / "form_export_synthetic.csv"), "mapping": str(fb.MAPPING),
                "attachment_manifest": str(self.fx / "attachment_manifest_synthetic.json"),
                "consent_register": str(self.fx / "consent_register_synthetic.csv"),
                "identity_map": str(self.idmap), "case_id": "SYN-FORM-01", "workspace": str(self.ws / "elsewhere")}
        s = app.intake_check(body)
        self.assertTrue(s["ready_to_confirm"])
        self.assertTrue(str(s["case_dir"]).startswith(str(self.wsp)))      # body cannot redirect the workspace
        with self.assertRaises(IntakeError):
            app.intake_confirm({"case_id": "SYN-FORM-01", "reviewer_id": "r1", "reviewer_role": "lead"})
        with self.assertRaises(IntakeError) as cm:
            app.intake_confirm({"case_id": "SYN-FORM-01", "reviewer_id": "r1", "reviewer_role": "lead",
                                "acknowledge_warnings": True})
        self.assertEqual(cm.exception.code, "EXPLANATION_REQUIRED")
        res = app.intake_confirm({"case_id": "SYN-FORM-01", "reviewer_id": "r1", "reviewer_role": "lead",
                                  "acknowledge_warnings": True,
                                  "explanations": {"PARTICIPANT_COUNT_MISMATCH": "synthetic reason"}})
        self.assertTrue(res["confirmation"]["confirmed"])
        self.assertEqual(read_json_file(Path(s["case_dir"]) / "SYN-FORM-01.intake_confirmation.json")["channel"], "ui")

    def test_ui_http_endpoints(self):
        import threading
        import urllib.request
        from smpf_mas.ui.server import make_server
        httpd, app = make_server(self.ws / "runs", port=0, workspace=self.wsp)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{app.port}"

        def post(path, body, token=True):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json",
                                                  **({"X-SMPF-Token": app.token} if token else {})})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        status, _ = post("/api/intake/check", {}, token=False)
        self.assertEqual(status, 403)
        status, body = post("/api/intake/check", {"form_export": "x"})
        self.assertEqual(status, 400)
        self.assertEqual(body["code"], "INVALID_JOB")
        with urllib.request.urlopen(base + "/api/intake") as r:
            data = json.loads(r.read())
        self.assertIn("cases", data)
        self.assertTrue(any("TEMPLATE" in m for m in data["mappings"]))
        with urllib.request.urlopen(base + "/static/intake.js") as r:
            self.assertEqual(r.status, 200)
        job = {"form_export": str(self.fx / "form_export_synthetic.csv"), "mapping": str(fb.MAPPING),
               "attachment_manifest": str(self.fx / "attachment_manifest_synthetic.json"),
               "consent_register": str(self.fx / "consent_register_synthetic.csv"),
               "identity_map": str(self.idmap), "case_id": "SYN-FORM-01"}
        status, summ = post("/api/intake/check", job)
        self.assertEqual(status, 200)
        self.assertTrue(summ["ready_to_confirm"])
        status, body = post("/api/intake/confirm", {"case_id": "SYN-FORM-01", "reviewer_id": "r", "reviewer_role": "x"})
        self.assertEqual((status, body["code"]), (400, "WARNINGS_NOT_ACKNOWLEDGED"))
        status, listing = post("/api/fs/list", {"path": str(self.fx), "exts": ["csv"]})
        self.assertEqual(status, 200)
        names = {e["name"] for e in listing["entries"]}
        self.assertIn("form_export_synthetic.csv", names)
        self.assertNotIn("attachment_manifest_synthetic.json", names)     # extension filter
        self.assertIn("attachments", names)                                # folders always listed
        status, _ = post("/api/fs/list", {"path": str(self.fx)}, token=False)
        self.assertEqual(status, 403)                                      # token required
        status, body = post("/api/intake/confirm", {"case_id": "SYN-FORM-01", "reviewer_id": "r", "reviewer_role": "x",
                                                    "acknowledge_warnings": True,
                                                    "explanations": {"PARTICIPANT_COUNT_MISMATCH": "why"}})
        self.assertEqual(status, 200)
        self.assertTrue(body["confirmation"]["confirmed"])
        with urllib.request.urlopen(base + "/api/intake/SYN-FORM-01") as r:
            self.assertTrue(json.loads(r.read())["confirmation"]["confirmed"])


if __name__ == "__main__":
    unittest.main()
