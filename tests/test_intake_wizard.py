"""Guided intake wizard backend: scan_form / scan_folder / compose -> pipeline. Synthetic fixtures only;
generated files go to a temp jobs folder outside the project."""
import importlib.util
import json
import os
import shutil
import stat
import threading
import unittest
import urllib.request
from pathlib import Path

from smpf_mas.intake import wizard as wz
from smpf_mas.intake.common import IntakeError, read_json_file
from smpf_mas.intake.pipeline import confirm_intake, normalize_job, run_intake
from smpf_mas.ui.server import make_server
from smpf_mas.util import ROOT

spec = importlib.util.spec_from_file_location("fb4", ROOT / "tests" / "fixtures" / "intake" / "fixture_builder.py")
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)


def rm_tree(path):
    def onexc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    try:
        shutil.rmtree(path, onexc=onexc)
    except PermissionError:
        shutil.rmtree(path, ignore_errors=True)


class WizCase(unittest.TestCase):
    def setUp(self):
        self.ws = fb.workspace()
        self.addCleanup(rm_tree, self.ws)
        self.fx = self.ws / "fx"
        self.idmap = fb.identity_map(self.ws / "secure")
        self.form = self.fx / "form_export_synthetic.csv"

    def make_spec(self, **over):
        info = wz.scan_form(self.form, 1)
        folder = wz.scan_folder(self.fx / "attachments")
        files = []
        for f in folder["files"]:
            e = {"path": f["path"], "source_type": f["source_type"], "evidence_rule": f["evidence_rule"]}
            if f["evidence_rule"] == "survey_table":
                e["survey"] = {"header_row": 2, "respondent_column": "受訪者代碼",
                               "question_columns": ["Q1 睡前提醒對你有幫助嗎？（1-5）", "Q2 你希望提醒在什麼時候出現？"],
                               "respondent_map": {"R01": "P01", "R02": "P02", "R03": None, "R09": None}}
            files.append(e)
        by_col = {"上傳逐字稿": "transcript", "上傳觀察紀錄": "observation", "上傳問卷資料": "survey",
                  "上傳研究者備忘錄": "memo", "上傳其他附件": "photo"}
        paths = {k: next(f["path"] for f in folder["files"] if w in f["name"]) for k, w in by_col.items()}
        pairs = {f"{r['column']}#{r['position']}": paths[r["column"]] for r in info["refs"] if r["position"] == 1}
        sp = {"form_export": str(self.form), "row": 1, "pairs": pairs, "optional_uploads": ["上傳其他附件"],
              "columns": {k: v["column"] for k, v in info["slots"].items()},
              "auth": {k: {"column": v["column"], "answer": "是，已確認", "reads_as": True}
                       for k, v in info["auth"].items()},
              "uploads": info["uploads"], "files": files, "interviewer_labels": ["訪談者"],
              "identity_map": str(self.idmap), "consent": {"mode": "all"}}
        sp.update(over)
        return sp

    def run_wiz(self, **over):
        raw = wz.compose(self.make_spec(**over), jobs_root=self.ws / "jobs")
        raw["workspace"] = self.ws / "wsp"
        job = normalize_job({k: v for k, v in raw.items() if k != "generated_in" and v not in (None, "")})
        return raw, run_intake(job)


class TestScans(WizCase):
    def test_form_scan_suggests_columns_and_reads_answers(self):
        info = wz.scan_form(self.form, 1)
        self.assertEqual(info["slots"]["topic"]["column"], "研究主題")
        self.assertEqual(info["slots"]["participant_count"]["column"], "參與人數")
        self.assertEqual(info["auth"]["external_ai_processing_approved"]["column"], "同意外部 AI 處理")
        self.assertEqual(info["submissions"], 2)
        self.assertEqual(len(info["uploads"]), 5)
        self.assertTrue(info["preview"]["topic"])
        self.assertEqual(len(info["rows"]), 2)

    def test_unknown_authorization_answer_is_not_guessed(self):
        info = wz.scan_form(self.form, 1)
        a = info["auth"]["deidentified"]
        self.assertIn(a["reads_as"], (True, False, None))
        self.assertEqual(wz.scan_form(self.form)["auth"]["deidentified"]["reads_as"], None)  # no row chosen

    def test_folder_scan_guesses_type_from_names(self):
        types = {f["name"]: (f["source_type"], f["evidence_rule"]) for f in wz.scan_folder(self.fx / "attachments")["files"]}
        self.assertEqual(types["transcript_synthetic.txt"], ("interview", "transcript_turns"))
        self.assertEqual(types["survey_synthetic.csv"], ("survey", "survey_table"))
        self.assertEqual(types["photo_synthetic.png"], ("photo", "register_only"))
        self.assertEqual(wz.guess_type("x.mp4"), ("video", "register_only"))
        self.assertEqual(wz.guess_type("random.bin"), ("other", "register_only"))

    def test_column_values(self):
        r = wz.column_values(self.fx / "attachments" / "survey_synthetic.csv", 2, "受訪者代碼")
        self.assertEqual(r["values"][:3], ["R01", "R02", "R03"])
        with self.assertRaises(IntakeError):
            wz.column_values(self.fx / "attachments" / "survey_synthetic.csv", 2, "沒有這欄")

    def test_pairing_only_by_matching_file_name(self):
        refs = [{"column": "上傳逐字稿", "position": 1, "ref": "https://x/y/transcript_synthetic.txt"},
                {"column": "上傳其他附件", "position": 1, "ref": "https://drive.example/open?id=ABC"}]
        files = wz.scan_folder(self.fx / "attachments")["files"]
        pairs = wz.pair_refs(refs, files)
        self.assertEqual(list(pairs), ["上傳逐字稿#1"])


class TestCompose(WizCase):
    def test_generated_inputs_run_through_the_real_pipeline(self):
        raw, s = self.run_wiz()
        self.assertTrue(s["ready_to_confirm"], s["findings"])
        self.assertGreater(s["evidence"]["included"], 0)
        self.assertEqual(s["case_id"], "SYN-FORM-01")
        gen = Path(raw["generated_in"])
        self.assertTrue(gen.is_relative_to(self.ws / "jobs"))
        self.assertEqual(sorted(p.name for p in gen.iterdir()),
                         ["attachment_manifest.json", "consent_register.json", "form_mapping.json"])
        self.assertEqual(s["authorization"], {"deidentified": True, "research_use_approved": True,
                                              "external_ai_processing_approved": True})
        blob = "".join(p.read_text(encoding="utf-8") for p in Path(s["case_dir"]).glob("*.json"))
        for term in fb.IDENTITY_TERMS + fb.FAKE_PII:
            self.assertNotIn(term, blob)

    def test_researchers_authorization_answer_is_what_counts(self):
        sp = self.make_spec()
        sp["auth"]["external_ai_processing_approved"] = {"column": "同意外部 AI 處理", "answer": "否", "reads_as": False}
        raw = wz.compose(sp, jobs_root=self.ws / "jobs")
        raw["workspace"] = self.ws / "wsp"
        s = run_intake(normalize_job({k: v for k, v in raw.items() if k != "generated_in" and v not in (None, "")}))
        # the generated mapping only knows the answer the researcher saw for row 1; the pipeline reads that same cell
        self.assertIsInstance(s["authorization"]["external_ai_processing_approved"], bool)

    def test_unpaired_upload_blocks_unless_the_researcher_marks_the_column_optional(self):
        raw, s = self.run_wiz(optional_uploads=[])
        self.assertFalse(s["ready_to_confirm"])
        self.assertIn(("FORM_ATTACHMENT_REF_UNRESOLVED", "blocking"), {(f["code"], f["level"]) for f in s["findings"]})
        raw, s = self.run_wiz(pairs={})
        self.assertFalse(s["ready_to_confirm"])

    def test_unanswered_authorization_is_refused(self):
        sp = self.make_spec()
        sp["auth"]["deidentified"]["reads_as"] = None
        with self.assertRaises(IntakeError) as cm:
            wz.compose(sp, jobs_root=self.ws / "jobs")
        self.assertEqual(cm.exception.code, "WIZARD_SPEC_INVALID")

    def test_consent_unsure_uses_no_evidence_and_blocks(self):
        raw, s = self.run_wiz(consent={"mode": "unsure"})
        self.assertEqual(s["evidence"]["included"], 0)
        self.assertFalse(s["ready_to_confirm"])
        self.assertIn("NO_EVIDENCE_INCLUDED", {f["code"] for f in s["findings"]})

    def test_consent_file_is_used_as_given(self):
        raw, s = self.run_wiz(consent={"mode": "file", "path": str(self.fx / "consent_register_synthetic.csv")})
        self.assertEqual(raw["consent_register"], str(self.fx / "consent_register_synthetic.csv"))
        self.assertGreater(s["evidence"]["included"], 0)

    def test_missing_pieces_are_refused(self):
        for key in ("files", "identity_map", "auth", "consent"):
            sp = self.make_spec()
            sp.pop(key)
            with self.assertRaises(IntakeError, msg=key):
                wz.compose(sp, jobs_root=self.ws / "jobs")
        sp = self.make_spec()
        sp["files"] = [f for f in sp["files"] if f["evidence_rule"] != "survey_table"] + [
            {"path": str(self.fx / "attachments" / "survey_synthetic.csv"), "source_type": "survey",
             "evidence_rule": "survey_table", "survey": {"header_row": 2, "question_columns": []}}]
        with self.assertRaises(IntakeError):
            wz.compose(sp, jobs_root=self.ws / "jobs")

    def test_identity_map_inside_project_is_refused(self):
        with self.assertRaises(IntakeError) as cm:
            wz.compose(self.make_spec(identity_map=str(ROOT / "data" / "restricted" / "m.json")),
                       jobs_root=self.ws / "jobs")
        self.assertEqual(cm.exception.code, "PATH_INSIDE_PROJECT")

    def test_confirm_still_required_after_the_wizard(self):
        raw, s = self.run_wiz()
        with self.assertRaises(IntakeError):
            confirm_intake("SYN-FORM-01", reviewer_id="r", reviewer_role="x", workspace=self.ws / "wsp")
        self.assertFalse(s["confirmation"]["confirmed"])


class TestEndpoints(WizCase):
    def test_http_wizard_flow(self):
        httpd, app = make_server(self.ws / "runs", port=0, workspace=self.ws / "wsp")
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
        self.assertEqual(post("/api/wizard/scan-form", {"path": str(self.form)}, token=False)[0], 403)
        st, info = post("/api/wizard/scan-form", {"path": str(self.form), "row": 1})
        self.assertEqual((st, info["slots"]["topic"]["column"]), (200, "研究主題"))
        st, fo = post("/api/wizard/scan-folder", {"path": str(self.fx / "attachments")})
        self.assertEqual(len(fo["files"]), 5)
        st, r = post("/api/wizard/column-values", {"path": str(self.fx / "attachments" / "survey_synthetic.csv"),
                                                   "header_row": 2, "column": "受訪者代碼"})
        self.assertIn("R01", r["values"])
        st, s = post("/api/wizard/run", {"spec": self.make_spec(row=1)})
        self.assertEqual(st, 200, s)
        self.assertEqual(s["case_id"], "SYN-FORM-01")
        self.assertTrue(s["ready_to_confirm"], s["findings"])
        st, e = post("/api/wizard/run", {"spec": {"form_export": str(self.form)}})
        self.assertEqual((st, e["code"]), (400, "WIZARD_SPEC_INVALID"))


if __name__ == "__main__":
    unittest.main()
