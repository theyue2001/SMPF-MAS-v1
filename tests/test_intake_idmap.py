"""Identity-map builder (intake make-identity-map), local who-is-who lookup and UI endpoints.
Synthetic names only; every map is written to a temp dir outside the project."""
import contextlib
import csv
import importlib.util
import io
import json
import os
import shutil
import stat
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from smpf_mas import cli as main_cli
from smpf_mas.intake import idmap_builder as ib
from smpf_mas.intake.common import IntakeError
from smpf_mas.intake.deidentify import IdentityMap
from smpf_mas.intake.pipeline import normalize_job, run_intake
from smpf_mas.ui.server import make_server
from smpf_mas.util import ROOT

spec = importlib.util.spec_from_file_location("fb3", ROOT / "tests" / "fixtures" / "intake" / "fixture_builder.py")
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


class IdmapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smpf_idmap_"))
        self.addCleanup(rm_tree, self.tmp)
        self.src = self.tmp / "survey.csv"
        self.write_csv(self.src, [["姓名", "暱稱", "學號", "代號", "Q1"],
                                  ["王小明", "小明", "B11234567", "", "4"],
                                  ["陳小美", "", "", "", "5"],
                                  ["", "", "", "", ""],
                                  ["", "x", "", "", "2"]])
        self.out = self.tmp / "secure" / "identity_map.json"

    @staticmethod
    def write_csv(path, rows):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)

    def build(self, **kw):
        args = dict(source=self.src, name_column="姓名", out=self.out, alias_columns=["暱稱"],
                    student_id_column="學號")
        args.update(kw)
        return ib.build_identity_map(**args)


class TestBuilder(IdmapCase):
    def test_builds_sequential_ids_and_returns_no_names(self):
        res = self.build()
        self.assertEqual(res["participant_ids"], ["P01", "P02"])
        self.assertEqual((res["participants"], res["skipped_blank_rows"]), (2, 1))
        blob = json.dumps(res, ensure_ascii=False)
        for term in ("王小明", "小明", "陳小美", "B11234567"):
            self.assertNotIn(term, blob)
        im = IdentityMap.load(self.out)                      # the real loader accepts it
        self.assertEqual(im.participant_ids, ["P01", "P02"])
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["entries"][0], {"participant_id": "P01", "names": ["王小明"], "aliases": ["小明"],
                                              "student_ids": ["B11234567"]})

    def test_existing_id_column_and_header_row(self):
        self.write_csv(self.src, [["說明列"], ["姓名", "代號"], ["王小明", "S-1"], ["陳小美", "S-2"]])
        res = self.build(header_row=2, alias_columns=[], student_id_column=None, id_column="代號")
        self.assertEqual(res["participant_ids"], ["S-1", "S-2"])

    def test_refusals(self):
        with self.assertRaises(IntakeError) as cm:
            ib.build_identity_map(self.src, "姓名", ROOT / "data" / "restricted" / "idmap.json")
        self.assertEqual(cm.exception.code, "PATH_INSIDE_PROJECT")
        self.write_csv(self.src, [["姓名"], ["王小明"], ["王小明"]])
        with self.assertRaises(IntakeError) as cm:
            self.build(alias_columns=[], student_id_column=None)
        self.assertEqual(cm.exception.code, "IDMAP_DUPLICATE_NAME")
        self.assertNotIn("王小明", cm.exception.detail)
        self.write_csv(self.src, [["姓名"], ["王"]])
        with self.assertRaises(IntakeError) as cm:
            self.build(alias_columns=[], student_id_column=None)
        self.assertEqual(cm.exception.code, "IDMAP_NAME_TOO_SHORT")
        with self.assertRaises(IntakeError) as cm:
            self.build(name_column="不存在", alias_columns=[], student_id_column=None)
        self.assertEqual(cm.exception.code, "IDMAP_COLUMN_NOT_FOUND")
        self.assertFalse(self.out.exists())

    def test_never_overwrites_a_different_map(self):
        self.build()
        before = self.out.read_bytes()
        self.build()                                          # identical content: fine, no change
        self.assertEqual(self.out.read_bytes(), before)
        self.write_csv(self.src, [["姓名"], ["李大華"]])
        with self.assertRaises(IntakeError) as cm:
            self.build(alias_columns=[], student_id_column=None)
        self.assertEqual(cm.exception.code, "IDMAP_OUTPUT_EXISTS")
        self.assertEqual(self.out.read_bytes(), before)

    def test_default_output_is_outside_the_project(self):
        out = ib.default_output(self.src)
        self.assertTrue(out.is_relative_to(Path.home()))
        self.assertFalse(out.resolve().is_relative_to(ROOT.resolve()))

    def test_lookup_returns_names_and_aliases_but_not_student_ids(self):
        self.build()
        who = ib.lookup(self.out)
        self.assertEqual(who, {"P01": ["王小明", "小明"], "P02": ["陳小美"]})
        with self.assertRaises(IntakeError):
            ib.lookup(ROOT / "data" / "restricted" / "idmap.json")

    def test_cli_prints_no_names(self):
        parser = main_cli.build_parser()
        args = parser.parse_args(["intake", "make-identity-map", "--source", str(self.src), "--name-column", "姓名",
                                  "--alias-column", "暱稱", "--out", str(self.out)])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = args.fn(args)
        self.assertEqual(code, 0)
        self.assertNotIn("王小明", buf.getvalue())
        self.assertEqual(json.loads(buf.getvalue())["participant_ids"], ["P01", "P02"])

    def test_generated_map_deidentifies_a_full_intake_run(self):
        ws = fb.workspace()
        self.addCleanup(rm_tree, ws)
        self.write_csv(self.src, [["姓名", "暱稱", "學號"], ["王小明", "小明", "B11234567"], ["陳小美", "", ""]])
        self.build(alias_columns=["暱稱"], student_id_column="學號")
        fx = ws / "fx"
        job = normalize_job({"form_export": fx / "form_export_synthetic.csv", "mapping": fb.MAPPING,
                             "attachment_manifest": fx / "attachment_manifest_synthetic.json",
                             "consent_register": fx / "consent_register_synthetic.csv", "identity_map": self.out,
                             "case_id": "SYN-FORM-01", "workspace": ws / "wsp"})
        s = run_intake(job)
        self.assertTrue(s["ready_to_confirm"], s["findings"])
        blob = "".join(p.read_text(encoding="utf-8") for p in Path(s["case_dir"]).glob("*.json"))
        for term in ("王小明", "小明", "陳小美", "B11234567"):
            self.assertNotIn(term, blob)


class TestEndpoints(IdmapCase):
    def test_http_headers_build_lookup_and_token(self):
        httpd, app = make_server(self.tmp / "runs", port=0, workspace=self.tmp / "wsp")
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
        self.assertEqual(post("/api/identity/lookup", {"path": str(self.out)}, token=False)[0], 403)
        st, r = post("/api/identity/headers", {"path": str(self.src)})
        self.assertEqual(st, 200)
        self.assertEqual(r["headers"], ["姓名", "暱稱", "學號", "代號", "Q1"])
        st, r = post("/api/identity/build", {"source": str(self.src), "name_column": "姓名", "alias_columns": ["暱稱"],
                                             "student_id_column": "", "id_column": "", "out": str(self.out)})
        self.assertEqual((st, r["participant_ids"]), (200, ["P01", "P02"]))
        self.assertNotIn("王小明", json.dumps(r, ensure_ascii=False))
        st, r = post("/api/identity/lookup", {"path": str(self.out)})
        self.assertEqual(r["who"]["P01"], ["王小明", "小明"])
        st, r = post("/api/identity/build", {"source": str(self.src), "name_column": "姓名",
                                             "out": str(ROOT / "data" / "x.json")})
        self.assertEqual((st, r["code"]), (400, "PATH_INSIDE_PROJECT"))


if __name__ == "__main__":
    unittest.main()
