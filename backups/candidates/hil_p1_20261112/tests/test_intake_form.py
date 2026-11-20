"""Phase 4 intake (C1): Google Form export -> research_intake. Synthetic data only."""
import csv
import importlib.util
import json
import os
import shutil
import stat
import unittest

from smpf_mas.intake.attachments import load_attachment_manifest
from smpf_mas.intake.common import IntakeError, read_json_file
from smpf_mas.intake.consent import ConsentRegister
from smpf_mas.intake.form import import_form, load_mapping, read_form_export
from smpf_mas.schema import validate_named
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


class FormCase(unittest.TestCase):
    def setUp(self):
        self.ws = fb.workspace()
        self.fx = self.ws / "fx"
        self.mapping = load_mapping(fb.MAPPING)

    def tearDown(self):
        rm_tree(self.ws)

    def imp(self, path=None, mapping=None):
        m = mapping or self.mapping
        return import_form(read_form_export(path or self.fx / "form_export_synthetic.csv", m.sheet), m)

    def edit_csv(self, edit, name="edited.csv"):
        rows = fb.csv_rows(self.fx / "form_export_synthetic.csv")
        edit(rows)
        p = self.ws / name
        with open(p, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows(rows)
        return p

    def write_mapping(self, edit):
        raw = read_json_file(fb.MAPPING)
        edit(raw)
        p = self.ws / "mapping.json"
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        return p


class TestFormImport(FormCase):
    def test_csv_maps_exact_headers_into_valid_research_intake(self):
        report, subs = self.imp()
        self.assertEqual(len(subs), 2)
        s = subs[0]
        self.assertEqual(s.blocking, [])
        it = s.intake
        self.assertEqual(validate_named("research_intake", it), [])
        self.assertEqual(it["case_id"], "SYN-FORM-01")
        self.assertEqual(len(it["research_background"]["research_questions"]), 2)
        self.assertEqual(it["target_users"]["participant_count"], 3)
        self.assertEqual([m["method_type"] for m in it["research_methods"]], ["interview", "survey"])
        self.assertNotIn("period", it["research_methods"][1])  # blank answer stays absent
        self.assertEqual([c["context_id"] for c in it["use_contexts"]], ["CTX01", "CTX02"])
        self.assertEqual(it["preliminary_findings"]["needs_status"], "provided")
        clues = it["preliminary_findings"]["need_clues"]
        self.assertEqual([c["clue_id"] for c in clues], ["CL01", "CL02", "CL03"])
        self.assertTrue(all(c["evidence_ids"] == [] for c in clues))  # never invented
        self.assertTrue(all(it["authorization"][k] for k in
                            ("deidentified", "research_use_approved", "external_ai_processing_approved")))
        self.assertEqual(it["attachments"], [])  # resolved later through the attachment manifest
        self.assertEqual(len(s.attachment_refs), 6)

    def test_importance_records_imported_exactly_as_given(self):
        _, subs = self.imp()
        recs = subs[0].intake["preliminary_findings"]["need_importance_records"]
        proto = subs[0].intake["preliminary_findings"]["importance_assessment_protocol"]
        self.assertEqual(recs, [{"need_id": "CL01", "score": 5, "source_or_protocol": proto},
                                {"need_id": "CL02", "score": 4, "source_or_protocol": proto}])
        # "4.5" is not an integer as given: reported, not rounded or clamped
        self.assertIn({"code": "RECORD_VALUE_NOT_INTEGER", "target": "preliminary_findings.need_importance_records",
                       "record": 3, "field": "score"}, subs[0].issues)

    def test_bom_and_xlsx_exports_give_the_same_intake(self):
        _, base = self.imp()
        bom = fb.bom_copy(self.fx / "form_export_synthetic.csv", self.ws / "bom.csv")
        xlsx = fb.xlsx_copy(self.fx / "form_export_synthetic.csv", self.ws / "form.xlsx")
        for path, fmt in ((bom, "csv"), (xlsx, "xlsx")):
            with self.subTest(fmt=fmt, path=path.name):
                report, subs = self.imp(path)
                self.assertEqual(report["form_export"]["format"], fmt)
                self.assertEqual([s.intake for s in subs], [s.intake for s in base])

    def test_unmapped_columns_are_listed_and_never_imported(self):
        report, subs = self.imp()
        headers = {c["header"] for c in report["unmapped_columns"]}
        self.assertEqual(headers, {"時間戳記", "電子郵件地址", "其他備註"})
        dumped = json.dumps([s.intake for s in subs], ensure_ascii=False)
        self.assertNotIn("someone@example.org", dumped)   # e-mail column is unmapped
        self.assertNotIn("test@example.com", dumped)      # also redacted inside a mapped text answer
        self.assertIn("[EMAIL]", subs[0].intake["research_background"]["purpose"])

    def test_renamed_header_is_not_guessed(self):
        path = self.edit_csv(lambda rows: rows[0].__setitem__(rows[0].index("研究主題"), "研究主題（必填）"))
        report, subs = self.imp(path)
        self.assertIn("MAPPED_COLUMN_MISSING", report["blocking"])
        self.assertIn({"column": "研究主題", "target": "research_background.topic", "optional": False},
                      report["missing_columns"])
        self.assertIn("研究主題（必填）", {c["header"] for c in report["unmapped_columns"]})
        self.assertEqual(subs[0].intake["research_background"]["topic"], "")
        self.assertIn("MAPPED_COLUMN_MISSING", subs[0].blocking)

    def test_missing_optional_column_does_not_block(self):
        p = self.write_mapping(lambda m: m["fields"].append(
            {"column": "情境1 反應（每行一項）", "target": "use_contexts[0].reactions", "parse": "lines",
             "optional": True}))
        report, subs = self.imp(mapping=load_mapping(p))
        self.assertEqual(report["blocking"], [])
        self.assertTrue(report["missing_columns"][0]["optional"])
        self.assertEqual(subs[0].blocking, [])

    def test_unknown_and_not_yet_organized_states_stay_as_given(self):
        _, subs = self.imp()
        s = subs[1]
        self.assertEqual(s.blocking, [])
        it = s.intake
        self.assertEqual(it["preliminary_findings"]["needs_status"], "not_yet_organized")
        self.assertIsNone(it["target_users"]["participant_count"])
        self.assertEqual(it["research_background"]["purpose"], "不確定")  # free text kept verbatim
        self.assertEqual(it["preliminary_findings"]["need_clues"], [])
        self.assertEqual(it["preliminary_findings"]["need_importance_records"], [])
        self.assertEqual({u["target"] for u in s.unknown_as_given},
                         {"target_users.participant_count", "preliminary_findings.need_clues",
                          "preliminary_findings.need_importance_records"})
        self.assertFalse(any(it["authorization"][k] for k in
                             ("deidentified", "research_use_approved", "external_ai_processing_approved")))
        self.assertEqual(it["use_contexts"], [])  # no context answered -> none created

    def test_unmapped_answer_value_is_reported_and_not_guessed(self):
        def edit(rows):
            rows[1][rows[0].index("資料已去識別化")] = "應該有吧"
        _, subs = self.imp(self.edit_csv(edit))
        self.assertIn({"code": "VALUE_NOT_MAPPED", "target": "authorization.deidentified", "column": "資料已去識別化"},
                      subs[0].issues)
        self.assertFalse(subs[0].intake["authorization"]["deidentified"])

    def test_duplicate_header_blocks_unless_occurrence_is_declared(self):
        def edit(rows):
            i = rows[0].index("其他備註")
            rows[0][i] = "研究主題"
        path = self.edit_csv(edit)
        report, subs = self.imp(path)
        self.assertIn("DUPLICATE_HEADER", report["blocking"])
        p = self.write_mapping(lambda m: next(f for f in m["fields"] if f["column"] == "研究主題")
                               .__setitem__("occurrence", 1))
        report, subs = self.imp(path, load_mapping(p))
        self.assertEqual(report["blocking"], [])
        self.assertTrue(subs[0].intake["research_background"]["topic"].startswith("合成測試"))

    def test_file_upload_urls_become_hashed_references_only(self):
        report, subs = self.imp()
        dumped = json.dumps(report, ensure_ascii=False) + json.dumps(subs[0].intake, ensure_ascii=False)
        self.assertNotIn("drive.google.com", dumped)
        self.assertNotIn("SYNFAKE", dumped)
        refs = report["submissions"][0]["attachment_refs"]
        self.assertEqual({r["ref_kind"] for r in refs}, {"google_drive_url"})
        self.assertEqual([r["position"] for r in refs if r["column"] == "上傳其他附件"], [1, 2])

    def test_form_field_with_residual_identifier_is_withheld(self):
        def edit(rows):
            rows[1][rows[0].index("研究主題")] = "合成測試 會員編號 98765432100"
        _, subs = self.imp(self.edit_csv(edit))
        self.assertEqual(subs[0].intake["research_background"]["topic"], "")
        self.assertIn({"code": "FORM_FIELD_WITHHELD_RESIDUAL_PII", "target": "research_background.topic"},
                      subs[0].issues)
        self.assertNotIn("98765432100", json.dumps(subs[0].report(), ensure_ascii=False))

    def test_case_id_required(self):
        p = self.write_mapping(lambda m: m.__setitem__("fields", [f for f in m["fields"] if f["target"] != "case_id"]))
        m = load_mapping(p)
        _, subs = import_form(read_form_export(self.fx / "form_export_synthetic.csv"), m)
        self.assertIn("CASE_ID_MISSING", subs[0].blocking)
        _, subs = import_form(read_form_export(self.fx / "form_export_synthetic.csv"), m, assign_case_id="SYN-X")
        self.assertEqual(subs[0].case_id, "SYN-X")


class TestMappingConfig(FormCase):
    def test_template_and_examples_load(self):
        for p in (fb.TEMPLATE, fb.MAPPING):
            self.assertTrue(load_mapping(p).sha256)
        load_attachment_manifest(ROOT / "configs" / "intake" / "attachment_manifest.TEMPLATE.json")
        ConsentRegister.load(ROOT / "configs" / "intake" / "consent_register.TEMPLATE.csv")

    def test_mapping_hash_ignores_formatting(self):
        raw = read_json_file(fb.MAPPING)
        p = self.ws / "compact.json"
        p.write_text(json.dumps(raw, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self.assertEqual(load_mapping(p).sha256, self.mapping.sha256)

    def test_bad_targets_and_constants_are_refused(self):
        cases = {
            "MAPPING_TARGET_UNKNOWN": lambda m: m["fields"].append(
                {"column": "X", "target": "research_background.nonexistent", "parse": "text"}),
            "MAPPING_PARSE_INCOMPATIBLE": lambda m: m["fields"].append(
                {"column": "X", "target": "target_users.experience", "parse": "lines"}),
            "MAPPING_CONFIG_INVALID": lambda m: m["constants"].append(
                {"target": "authorization.deidentified", "value": True}),  # authorization is never a constant
        }
        for code, edit in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(IntakeError) as cm:
                    load_mapping(self.write_mapping(edit))
                self.assertEqual(cm.exception.code, code)


if __name__ == "__main__":
    unittest.main()
