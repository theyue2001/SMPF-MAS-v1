"""Phase 4 intake (C1): attachment registry, consent, de-identification and
deterministic extraction. Synthetic data only; identity maps live in temp dirs."""
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import stat
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas.intake.attachments import build_registry, load_attachment_manifest, resolve_refs, vault_copy
from smpf_mas.intake.bundle import build_bundle
from smpf_mas.intake.common import IntakeError, read_json_file
from smpf_mas.intake.consent import ConsentRegister
from smpf_mas.intake.deidentify import IdentityMap, Redactor
from smpf_mas.intake.extract import segment_source
from smpf_mas.intake.formats import detect_format, reextract
from smpf_mas.util import ROOT


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "smpf_intake_fixture_builder", ROOT / "tests" / "fixtures" / "intake" / "fixture_builder.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fb = _load_builder()


def rm_tree(path):
    def onexc(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onexc=onexc)


class IntakeCase(unittest.TestCase):
    def setUp(self):
        self.ws = fb.workspace()
        self.fx = self.ws / "fx"
        self.manifest = self.fx / "attachment_manifest_synthetic.json"
        self.idmap = fb.identity_map(self.ws / "secure")

    def tearDown(self):
        rm_tree(self.ws)

    def build(self, **kw):
        args = dict(form_path=self.fx / "form_export_synthetic.csv", mapping_path=fb.MAPPING,
                    attachments_path=self.manifest, consent_path=self.fx / "consent_register_synthetic.csv",
                    out_dir=self.ws / "out", identity_map_path=self.idmap, case_id="SYN-FORM-01")
        args.update(kw)
        res = build_bundle(**args)
        return res, read_json_file(res["bundle"]), read_json_file(res["manifest"]), read_json_file(res["report"])

    def outputs_text(self, res) -> str:
        return "".join(Path(res[k]).read_text(encoding="utf-8") for k in ("bundle", "manifest", "report",
                                                                          "research_intake"))


class TestRegistry(IntakeCase):
    def test_formats_by_magic_bytes_and_extension(self):
        d = self.ws / "formats"
        d.mkdir()
        (d / "notes.txt").write_text("P01：合成測試", encoding="utf-8")
        fb.docx(d / "t.docx", ["P01：合成測試段落"])
        fb.text_pdf(d / "t.pdf", [["P01: synthetic line"]])
        fb.scanned_pdf(d / "scan.pdf")
        fb.xlsx_copy(self.fx / "attachments" / "survey_synthetic.csv", d / "s.xlsx")
        (d / "photo.png").write_bytes(fb.png_bytes())
        (d / "photo_renamed.txt").write_bytes(fb.png_bytes())
        (d / "big5.txt").write_bytes("合成測試".encode("big5"))
        (d / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 32)
        (d / "audio.mp3").write_bytes(b"ID3\x03\x00" + b"\x00" * 32)
        (d / "blob.bin").write_bytes(b"\x00\x01\x02\x03" * 10)
        (d / "legacy.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        expect = {"notes.txt": ("txt", True, []), "t.docx": ("docx", True, []), "t.pdf": ("pdf", True, []),
                  "s.xlsx": ("xlsx", True, []), "scan.pdf": ("pdf", False, ["PDF_NO_TEXT_LAYER"]),
                  "photo.png": ("png", False, ["FORMAT_NOT_SUPPORTED"]),
                  "photo_renamed.txt": ("png", False, ["FORMAT_NOT_SUPPORTED"]),
                  "big5.txt": ("text_unknown_encoding", False, ["TEXT_ENCODING_NOT_UTF8"]),
                  "clip.mp4": ("mp4", False, ["FORMAT_NOT_SUPPORTED"]),
                  "audio.mp3": ("mp3", False, ["FORMAT_NOT_SUPPORTED"]),
                  "blob.bin": ("unknown_binary", False, ["FORMAT_UNKNOWN"]),
                  "legacy.doc": ("ole2_legacy_office", False, ["FORMAT_NOT_SUPPORTED"])}
        for name, (fmt, readable, codes) in expect.items():
            with self.subTest(name=name):
                info = detect_format(d / name)
                self.assertEqual((info.format, info.readable, info.reason_codes), (fmt, readable, codes))
        (d / "fake.pdf").write_text("P01：not a pdf", encoding="utf-8")
        self.assertEqual(detect_format(d / "fake.pdf").reason_codes, ["EXTENSION_NOT_SUPPORTED"])
        shutil.copy(d / "t.docx", d / "t_as.pdf")
        self.assertEqual(detect_format(d / "t_as.pdf").reason_codes, ["FORMAT_EXTENSION_MISMATCH"])

    def test_registry_hashes_and_originals_untouched(self):
        files = sorted((self.fx / "attachments").iterdir())
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}
        reg = build_registry(load_attachment_manifest(self.manifest))
        for r in reg:
            self.assertEqual(r.sha256, hashlib.sha256(r.path.read_bytes()).hexdigest())
            self.assertEqual(r.size_bytes, r.path.stat().st_size)
        photo = next(r for r in reg if r.source_id == "SRC-PHOTO01")
        self.assertFalse(photo.readable)
        self.build(vault_dir=self.ws / "vault")
        after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}
        self.assertEqual(before, after)
        for v in (self.ws / "vault").iterdir():
            self.assertFalse(os.access(v, os.W_OK), v.name)  # read-only copy
            self.assertIn(hashlib.sha256(v.read_bytes()).hexdigest(), {r.sha256 for r in reg})

    def test_vault_inside_project_refused(self):
        reg = build_registry(load_attachment_manifest(self.manifest))
        target = ROOT / "runs" / "intake_vault_must_not_exist"
        with self.assertRaises(IntakeError) as cm:
            vault_copy(reg, target)
        self.assertEqual(cm.exception.code, "PATH_INSIDE_PROJECT")
        self.assertFalse(target.exists())

    def test_drive_urls_are_resolved_locally_and_never_fetched(self):
        def no_network(*_a, **_k):
            raise AssertionError("network access attempted")
        with mock.patch.object(socket.socket, "connect", no_network), \
                mock.patch.object(socket, "create_connection", no_network), \
                mock.patch.object(socket, "getaddrinfo", no_network):
            res, bundle, manifest, _ = self.build()
        unresolved = manifest["exclusions"]["form_attachment_refs"]
        self.assertEqual([(u["column"], u["position"], u["reason_codes"]) for u in unresolved],
                         [("上傳其他附件", 2, ["FORM_ATTACHMENT_NOT_IN_MANIFEST"])])
        self.assertNotIn("drive.google.com", self.outputs_text(res))
        # Drive file id matching works for /file/d/<id>/view links too
        m = load_attachment_manifest(self.manifest)
        hit = resolve_refs([{"column": "c", "position": 1,
                             "ref": "https://drive.google.com/open?id=SYNFAKE-OBSERVATION-002"}], m)
        self.assertEqual(list(hit["matched"]), [1])

    def test_source_ids_from_manifest_else_deterministic_order(self):
        m = fb.read_manifest(self.manifest)
        for a in m["attachments"][1:4]:
            del a["source_id"]
        m["attachments"][4]["source_id"] = "SRC002"  # explicit IDs are never reused
        fb.write_manifest(self.manifest, m)
        ids = [r.source_id for r in build_registry(load_attachment_manifest(self.manifest))]
        self.assertEqual(ids, ["SRC-INT01", "SRC001", "SRC003", "SRC004", "SRC002"])
        self.assertEqual(ids, [r.source_id for r in build_registry(load_attachment_manifest(self.manifest))])

    def test_csv_attachment_manifest(self):
        p = self.fx / "attachments.csv"
        p.write_text(
            "case_id,data_classification,ref,local_path,source_id,source_type,evidence_rule,participant_ids,"
            "context_id,speaker_map,respondent_column,respondent_map,header_row,exclude_columns\n"
            "SYN-FORM-01,synthetic_test_only,https://drive.google.com/open?id=SYNFAKE-TRANSCRIPT-001,"
            "attachments/transcript_synthetic.txt,SRC-INT01,interview,transcript_turns,P01;P02;P03,CTX01,"
            "P01=P01;P02=P02;P03=P03;訪談者=,,,,\n"
            "SYN-FORM-01,synthetic_test_only,https://drive.google.com/open?id=SYNFAKE-SURVEY-003,"
            "attachments/survey_synthetic.csv,SRC-SUR01,survey,survey_table,,CTX02,,受訪者代碼,"
            "R01=P01;R02=P02;R03=P03;R09=,2,時間戳記\n", encoding="utf-8")
        m = load_attachment_manifest(p)
        self.assertEqual(m.entries[0]["speaker_map"], {"P01": "P01", "P02": "P02", "P03": "P03", "訪談者": None})
        self.assertEqual(m.entries[1]["survey"]["header_row"], 2)
        _, bundle, _, _ = self.build(attachments_path=p)
        self.assertEqual({e["source_id"] for e in bundle["original_evidence"]}, {"SRC-INT01", "SRC-SUR01"})

    def test_manifest_local_path_url_refused(self):
        m = fb.read_manifest(self.manifest)
        m["attachments"][0]["local_path"] = "https://drive.google.com/open?id=SYNFAKE-TRANSCRIPT-001"
        fb.write_manifest(self.manifest, m)
        with self.assertRaises(IntakeError) as cm:
            load_attachment_manifest(self.manifest)
        self.assertEqual(cm.exception.code, "LOCAL_PATH_IS_URL")


class TestConsent(IntakeCase):
    def register(self, entries):
        p = self.ws / "consent.json"
        p.write_text(json.dumps({"register_type": "smpf_consent_register", "entries": entries}), encoding="utf-8")
        return ConsentRegister.load(p)

    def test_most_restrictive_applicable_status(self):
        reg = self.register([
            {"source_id": "S1", "status": "approved_for_processing"},
            {"participant_id": "P1", "status": "withdrawn"},
            {"participant_id": "P2", "source_id": "S1", "status": "restricted"},
            {"source_id": "S2", "status": "restricted"},
            {"participant_id": "P3", "status": "approved_for_processing"},
            {"source_id": "S3", "status": "unverified"},
        ])
        self.assertEqual(reg.status_for("S1", "P1"), "withdrawn")          # participant withdrawal wins
        self.assertEqual(reg.status_for("S1", "P2"), "restricted")
        self.assertEqual(reg.status_for("S1", "P4"), "approved_for_processing")
        self.assertEqual(reg.status_for("S1", None), "approved_for_processing")
        self.assertEqual(reg.status_for("S2", "P3"), "restricted")          # source restriction wins
        self.assertEqual(reg.status_for("S9", "P3"), "approved_for_processing")
        self.assertEqual(reg.status_for("S3", "P3"), "unverified")
        self.assertEqual(reg.status_for("S9", None), "unverified")          # nothing applies
        self.assertEqual(reg.source_status("S1"), "approved_for_processing")
        self.assertEqual(reg.source_status("S9"), "unverified")

    def test_entry_needs_an_id_and_status_must_be_known(self):
        for entries in ([{"status": "approved_for_processing"}], [{"source_id": "S1", "status": "ok"}]):
            with self.assertRaises(IntakeError):
                self.register(entries)

    def test_exclusion_report_lists_ids_and_codes_only(self):
        res, bundle, manifest, report = self.build()
        ex = {e["evidence_id"]: e for e in manifest["exclusions"]["evidence"]}
        self.assertEqual(ex["E-SRC-INT01-0005"]["reason_codes"], ["CONSENT_WITHDRAWN"])
        self.assertEqual(ex["E-SRC-SUR01-0003"]["reason_codes"], ["CONSENT_RESTRICTED"])
        self.assertEqual(ex["E-SRC-SUR01-0005"]["reason_codes"], ["CONSENT_WITHDRAWN"])
        for e in manifest["exclusions"]["evidence"]:
            self.assertLessEqual(set(e), {"evidence_id", "source_id", "participant_id", "reason_codes",
                                          "pii_flag_types"})
        out = self.outputs_text(res)
        for excluded_text in ("我已經不想參加這個研究了", "我想自己設定", "這位說話者沒有在附件清單中宣告",
                              "沒有對照的受訪者代碼", "測試列"):
            self.assertNotIn(excluded_text, out)
        self.assertFalse({e["evidence_id"] for e in bundle["original_evidence"]} & set(ex))

    def test_withdrawn_source_is_not_read(self):
        p = self.fx / "consent_register_synthetic.csv"
        p.write_text(p.read_text(encoding="utf-8") + ",SRC-MEMO01,withdrawn,synthetic_test_fixture\n",
                     encoding="utf-8")
        with mock.patch("smpf_mas.intake.bundle.segment_source", wraps=segment_source) as seg:
            _, bundle, manifest, _ = self.build()
        self.assertNotIn("SRC-MEMO01", [c.args[0].source_id for c in seg.call_args_list])
        self.assertIn({"source_id": "SRC-MEMO01", "reason_codes": ["CONSENT_WITHDRAWN"]},
                      manifest["exclusions"]["sources"])
        src = next(s for s in bundle["methods_sources"]["sources"] if s["source_id"] == "SRC-MEMO01")
        self.assertEqual(src["consent_status"], "restricted")  # bundle enum has no 'withdrawn'


class TestDeidentification(IntakeCase):
    def test_identity_map_inside_project_refused(self):
        for p in (ROOT / "data" / "restricted" / "identity_map.json", ROOT / "tests" / "identity_map.json"):
            with self.subTest(path=str(p)):
                with self.assertRaises(IntakeError) as cm:
                    IdentityMap.load(p)
                self.assertEqual(cm.exception.code, "PATH_INSIDE_PROJECT")
        with self.assertRaises(IntakeError) as cm:
            self.build(identity_map_path=ROOT / "data" / "restricted" / "identity_map.json")
        self.assertEqual(cm.exception.code, "PATH_INSIDE_PROJECT")

    def test_identity_map_errors_never_echo_values(self):
        p = self.ws / "secure" / "bad.json"
        p.write_text(json.dumps({"map_type": "smpf_identity_map", "entries": [
            {"participant_id": "P01", "names": ["林合成"]}, {"participant_id": "P02", "aliases": ["林合成"]}]},
            ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(IntakeError) as cm:
            IdentityMap.load(p)
        self.assertNotIn("林合成", str(cm.exception))
        p.write_text(json.dumps({"map_type": "smpf_identity_map", "entries": [{"participant_id": "P01", "names": [7]}]}),
                     encoding="utf-8")
        with self.assertRaises(IntakeError) as cm:
            IdentityMap.load(p)
        self.assertNotIn("7", str(cm.exception).split("at", 1)[1].replace("[0]", ""))

    def test_identity_map_csv_form(self):
        p = self.ws / "secure" / "ids.csv"
        p.write_text("participant_id,kind,value\nP01,name,王小明\nP01,alias,小明\nP02,name,陳小美\n", encoding="utf-8")
        idm = IdentityMap.load(p)
        self.assertEqual(idm.lookup("陳小美"), "P02")
        self.assertEqual(idm.participant_ids, ["P01", "P02"])

    def test_redaction_placeholders_and_counts(self):
        idm = IdentityMap.load(self.idmap)
        r = Redactor(idm, r"(?<![A-Za-z0-9])[A-Za-z][0-9]{8}(?![0-9])")
        text, counts = r.redact("我叫王小明（小明），學號 B11234567、同學 B10999888，電話 0912-345-678、"
                                "(02) 2345-6789，信箱 test@example.com，證號 A123456789，網址 https://example.com/x")
        self.assertEqual(text, "我叫[NAME:P01]（[NAME:P01]），學號 [STUDENT_ID:P01]、同學 [STUDENT_ID]，電話 [PHONE]、"
                               "[PHONE]，信箱 [EMAIL]，證號 [NATIONAL_ID]，網址 [URL]")
        self.assertEqual(dict(counts), {"NAME": 2, "STUDENT_ID": 2, "PHONE": 2, "EMAIL": 1, "NATIONAL_ID": 1,
                                        "URL": 1})

    def test_residual_identifier_blocks_the_item_and_log_has_no_values(self):
        res, bundle, manifest, report = self.build()
        ex = {e["evidence_id"]: e for e in manifest["exclusions"]["evidence"]}
        self.assertEqual(ex["E-SRC-INT01-0004"]["reason_codes"], ["RESIDUAL_PII_NEEDS_REVIEW"])
        self.assertEqual(ex["E-SRC-INT01-0004"]["pii_flag_types"], ["long_digit_sequence"])
        self.assertNotIn("98765432100", self.outputs_text(res))
        for entry in report["redaction_log"]["evidence"] + report["redaction_log"]["form_fields"]:
            self.assertLessEqual(set(entry), {"evidence_id", "source_locator", "locator", "counts"})
        out = self.outputs_text(res)
        for term in fb.IDENTITY_TERMS + fb.FAKE_PII:
            self.assertNotIn(term, out)

    def test_tool_never_sets_authorization_flags(self):
        p = self.fx / "form_export_synthetic.csv"
        rows = fb.csv_rows(p)
        for col in ("資料已去識別化", "同意研究使用", "同意外部 AI 處理"):
            rows[1][rows[0].index(col)] = "否"
        import csv
        with open(p, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows(rows)
        res, bundle, manifest, report = self.build()  # redaction still runs
        self.assertTrue(report["redaction_log"]["evidence"])
        self.assertEqual(bundle["integrity_authorization"], {"deidentified": False, "research_use_approved": False,
                                                             "external_ai_processing_approved": False})
        self.assertFalse(manifest["authorization"]["set_by_intake_tool"])
        self.assertIn("CASE_NOT_AUTHORIZED_FOR_ANALYSIS", res["issues"])

    def test_manifest_authorization_combines_restrictively(self):
        m = fb.read_manifest(self.manifest)
        m["authorization"] = {"deidentified": True, "research_use_approved": True,
                              "external_ai_processing_approved": False, "confirmed_by_role": "synthetic PI role",
                              "confirmed_at": "2026-11-09"}
        fb.write_manifest(self.manifest, m)
        res, bundle, manifest, _ = self.build()
        self.assertFalse(bundle["integrity_authorization"]["external_ai_processing_approved"])
        self.assertEqual(manifest["authorization"]["origin"], "form+attachment_manifest")
        self.assertIn("AUTHORIZATION_SOURCES_DISAGREE", res["issues"])

    def test_research_data_requires_identity_map_without_exception(self):
        # OD-23 (approved 2026-11-09): no --without-identity-map escape for research data
        m = fb.read_manifest(self.manifest)
        m["data_classification"] = "research_data"
        fb.write_manifest(self.manifest, m)
        with self.assertRaises(IntakeError) as cm:
            self.build(identity_map_path=None)
        self.assertEqual(cm.exception.code, "IDENTITY_MAP_REQUIRED")
        with self.assertRaises(TypeError):  # the escape parameter no longer exists
            self.build(identity_map_path=None, without_identity_map=True)
        res, bundle, manifest, _ = self.build()
        self.assertEqual(manifest["bundle"]["case_type"], "real")
        self.assertNotIn("synthetic", bundle["bundle_version"])
        self.assertNotIn("IDENTITY_MAP_NOT_PROVIDED", res["issues"])

    def test_research_data_needs_explicit_question_columns_and_known_contexts(self):
        """OD-23: in research data, a survey without listed question columns and a source whose
        context ID is not in the form are held for review (not processed); synthetic data keeps
        the earlier behaviour (all non-excluded columns; context mismatch only warned)."""
        def stops(manifest):
            return {s["source_id"]: s["reason_codes"] for s in manifest["exclusions"]["sources"]}

        m = fb.read_manifest(self.manifest)
        for a in m["attachments"]:
            if a["source_id"] == "SRC-OBS01":
                a["context_id"] = "CTX99"
        fb.write_manifest(self.manifest, m)
        res, bundle, manifest, _ = self.build()                       # synthetic: warn, still processed
        self.assertIn("CONTEXT_ID_NOT_IN_FORM", res["issues"])
        self.assertNotIn("SRC-OBS01", stops(manifest))
        self.assertTrue(any(e["source_id"] == "SRC-SUR01" for e in bundle["original_evidence"]))

        m["data_classification"] = "research_data"
        fb.write_manifest(self.manifest, m)
        res, bundle, manifest, _ = self.build(out_dir=self.ws / "out_research")
        self.assertEqual(stops(manifest).get("SRC-OBS01"), ["CONTEXT_ID_NOT_IN_FORM"])
        self.assertEqual(stops(manifest).get("SRC-SUR01"), ["SURVEY_QUESTION_COLUMNS_REQUIRED"])
        used = {e["source_id"] for e in bundle["original_evidence"]}
        self.assertFalse({"SRC-OBS01", "SRC-SUR01"} & used)

        for a in m["attachments"]:
            if a["source_id"] == "SRC-SUR01":
                a["survey"]["question_columns"] = ["Q2 你希望提醒在什麼時候出現？"]
        fb.write_manifest(self.manifest, m)
        res, bundle, manifest, _ = self.build(out_dir=self.ws / "out_research2")
        self.assertNotIn("SRC-SUR01", stops(manifest))
        self.assertTrue(any(e["source_id"] == "SRC-SUR01" for e in bundle["original_evidence"]))


class TestExtraction(IntakeCase):
    def test_segmentation_by_declared_type_with_locators(self):
        _, bundle, manifest, _ = self.build()
        ev = {e["evidence_id"]: e for e in bundle["original_evidence"]}
        self.assertEqual({k: (v["evidence_type"], v["participant_id"], v["source_locator"]) for k, v in ev.items()
                          if v["source_id"] == "SRC-INT01"},
                         {"E-SRC-INT01-0001": ("quote", "P01", "SRC-INT01/line:5-6"),
                          "E-SRC-INT01-0002": ("quote", "P02", "SRC-INT01/line:8"),
                          "E-SRC-INT01-0003": ("quote", "P02", "SRC-INT01/line:9"),   # real-name label via identity map
                          "E-SRC-INT01-0006": ("quote", "P02", "SRC-INT01/line:13")})
        self.assertFalse(any(e["text"].startswith(("P01", "P02")) for e in ev.values()))  # labels stripped
        obs = [v for v in ev.values() if v["source_id"] == "SRC-OBS01"]
        self.assertEqual([(o["evidence_type"], o["source_locator"]) for o in obs],
                         [("observation", "SRC-OBS01/line:3"), ("observation", "SRC-OBS01/line:5-6"),
                          ("observation", "SRC-OBS01/line:10")])  # markdown headings are structure, not evidence
        sur = [v for v in ev.values() if v["source_id"] == "SRC-SUR01"]
        self.assertEqual([s["source_locator"] for s in sur], ["SRC-SUR01/sheet:1/row:3/col:3",
                                                              "SRC-SUR01/sheet:1/row:3/col:4"])
        self.assertTrue(sur[0]["text"].startswith("問題：Q1 睡前提醒對你有幫助嗎？（1-5）\n回答：4"))
        memo = [v for v in ev.values() if v["source_id"] == "SRC-MEMO01"]
        self.assertEqual({(m["evidence_type"], m["participant_id"]) for m in memo}, {("researcher_inference", None)})
        reviews = {(r["source_locator"], tuple(r["reason_codes"])) for r in manifest["needs_review_segments"]}
        self.assertEqual(reviews, {("SRC-INT01/line:12", ("SPEAKER_LABEL_NOT_DECLARED",)),
                                   ("SRC-SUR01/sheet:1/row:6", ("RESPONDENT_NOT_MAPPED",))})
        self.assertEqual([p["participant_id"] for p in bundle["users_samples"]["participants"]], ["P01", "P02"])
        self.assertEqual({e["context_id"] for e in ev.values()}, {"CTX01", "CTX02", None})

    def test_undeclared_or_incompatible_rule_is_not_extracted(self):
        (self.fx / "attachments" / "extra.txt").write_text("P01：合成測試額外附件", encoding="utf-8")
        fb.add_attachment(self.manifest, {"ref": "extra.txt", "local_path": "attachments/extra.txt",
                                          "source_id": "SRC-X1", "source_type": "other"})
        fb.add_attachment(self.manifest, {"ref": "extra2.txt", "local_path": "attachments/extra.txt",
                                          "source_id": "SRC-X2", "source_type": "survey",
                                          "evidence_rule": "survey_table"})
        _, bundle, manifest, _ = self.build()
        stops = {s["source_id"]: s["reason_codes"] for s in manifest["exclusions"]["sources"]}
        self.assertEqual(stops["SRC-X1"], ["EVIDENCE_RULE_NOT_DECLARED"])
        self.assertEqual(stops["SRC-X2"], ["RULE_FORMAT_INCOMPATIBLE"])
        src = {s["source_id"]: s for s in manifest["sources"]}
        self.assertEqual(src["SRC-X1"]["processing_status"], "unsupported_or_needs_review")
        self.assertFalse(any(e["source_id"].startswith("SRC-X") for e in bundle["original_evidence"]))

    def test_docx_pdf_and_xlsx_extraction(self):
        a = self.fx / "attachments"
        fb.docx(a / "interview.docx", ["合成測試逐字稿（虛構）", "訪談者：請說明。", "P01：我想要自己設定提醒。",
                                       "", "P02：我也是。"])
        fb.text_pdf(a / "observation.pdf", [["Synthetic observation one.", "", "", "Second note on page one."],
                                            ["Page two observation."]])
        fb.scanned_pdf(a / "scan.pdf")
        fb.xlsx_copy(a / "survey_synthetic.csv", a / "survey.xlsx", sheet_title="回應")
        for e in ({"ref": "interview.docx", "local_path": "attachments/interview.docx", "source_id": "SRC-D1",
                   "source_type": "interview", "evidence_rule": "transcript_turns", "context_id": "CTX01",
                   "speaker_map": {"P01": "P01", "P02": "P02", "訪談者": None}},
                  {"ref": "observation.pdf", "local_path": "attachments/observation.pdf", "source_id": "SRC-P1",
                   "source_type": "observation", "evidence_rule": "observation_paragraphs", "participant_ids": ["P01"]},
                  {"ref": "scan.pdf", "local_path": "attachments/scan.pdf", "source_id": "SRC-P2",
                   "source_type": "observation", "evidence_rule": "observation_paragraphs"},
                  {"ref": "survey.xlsx", "local_path": "attachments/survey.xlsx", "source_id": "SRC-XL1",
                   "source_type": "survey", "evidence_rule": "survey_table",
                   "survey": {"header_row": 2, "respondent_column": "受訪者代碼", "respondent_map": {"R01": "P01"},
                              "question_columns": ["Q2 你希望提醒在什麼時候出現？"]}}):
            fb.add_attachment(self.manifest, e)
        consent = self.fx / "consent_register_synthetic.csv"
        consent.write_text(consent.read_text(encoding="utf-8") + "".join(
            f",{s},approved_for_processing,synthetic_test_fixture\n" for s in ("SRC-D1", "SRC-P1", "SRC-P2", "SRC-XL1")),
            encoding="utf-8")
        _, bundle, manifest, _ = self.build()
        ev = [e for e in bundle["original_evidence"] if e["source_id"] in ("SRC-D1", "SRC-P1", "SRC-XL1")]
        self.assertEqual([(e["source_locator"], e["participant_id"]) for e in ev if e["source_id"] == "SRC-D1"],
                         [("SRC-D1/para:3", "P01"), ("SRC-D1/para:5", "P02")])
        pdf = [e for e in ev if e["source_id"] == "SRC-P1"]
        self.assertEqual(len(pdf), 3)
        self.assertTrue(all(e["source_locator"].startswith("SRC-P1/page:") for e in pdf))
        self.assertTrue(pdf[-1]["source_locator"].startswith("SRC-P1/page:2/block:1/line:1"))
        self.assertEqual([e["source_locator"] for e in ev if e["source_id"] == "SRC-XL1"],
                         ["SRC-XL1/sheet:1/row:3/col:4"])
        stops = {s["source_id"]: s["reason_codes"] for s in manifest["exclusions"]["sources"]}
        self.assertEqual(stops["SRC-P2"], ["PDF_NO_TEXT_LAYER"])
        self.assertIn("pymupdf", manifest["extractor_libraries"])

    def test_ids_hashes_and_reextraction_are_deterministic(self):
        reg = build_registry(load_attachment_manifest(self.manifest))
        idm = IdentityMap.load(self.idmap)
        for rec in reg:
            if not rec.readable:
                continue
            a, b = segment_source(rec, idm), segment_source(rec, idm)
            self.assertEqual([vars(c) for c in a.candidates], [vars(c) for c in b.candidates])
            for c in a.candidates:
                self.assertEqual(reextract(rec.path, rec.format, c.source_locator,
                                           {"header_row": rec.survey.get("header_row", 1)}), c.raw)
        _, b1, m1, _ = self.build(out_dir=self.ws / "o1")
        _, b2, m2, _ = self.build(out_dir=self.ws / "o2")
        self.assertEqual([e["evidence_id"] for e in b1["original_evidence"]],
                         [e["evidence_id"] for e in b2["original_evidence"]])
        self.assertEqual(m1["evidence_index"], m2["evidence_index"])


if __name__ == "__main__":
    unittest.main()
