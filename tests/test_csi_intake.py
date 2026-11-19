"""Engine 0.8.0 CSI-0.1 P0-1 (RD-CSI-20261118): the Google Form submission is the single entry point; research
attachments are optional. Synthetic fixtures only; workspaces live in temp dirs outside the project."""
import csv
import io
import json
import unittest
from pathlib import Path

from smpf_mas.intake.common import read_json_file
from smpf_mas.intake.pipeline import normalize_job, run_intake

from tests.test_intake_pipeline import PipeCase, fb


class TestFormOnly(PipeCase):
    def form_only(self, **kw):
        base = {"form_export": self.fx / "form_export_synthetic.csv", "mapping": fb.MAPPING,
                "identity_map": self.idmap, "case_id": "SYN-FORM-01", "workspace": self.wsp}
        base.update(kw)
        return normalize_job(base)

    def _form_without_uploads(self) -> Path:
        """The synthetic form with every file-upload cell left blank (a submission that names no attachment)."""
        src = self.fx / "form_export_synthetic.csv"
        rows = list(csv.reader(io.StringIO(src.read_text(encoding="utf-8-sig"))))
        cols = [i for i, h in enumerate(rows[0]) if h.strip().startswith("上傳")]
        for r in rows[1:]:
            for i in cols:
                r[i] = ""
        out = self.fx / "form_export_no_uploads.csv"
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        out.write_text(buf.getvalue(), encoding="utf-8")
        return out

    def test_form_alone_is_imported_with_no_invented_evidence(self):
        s = run_intake(self.form_only(form_export=self._form_without_uploads(), data_classification="synthetic_test_only"))
        codes = {f["code"] for f in s["findings"]}
        self.assertIn("FORM_ONLY_NO_ATTACHMENTS", codes)
        self.assertEqual(s["validation"]["blocking"], 0, s["findings"])
        self.assertTrue(s["ready_to_confirm"])
        self.assertIn("NO_EVIDENCE_INCLUDED", {f["code"] for f in s["findings"] if f["level"] == "warning"})
        self.assertTrue(s.get("case_dir"), s["validation"])
        bundle = read_json_file(Path(s["case_dir"]) / "SYN-FORM-01.bundle.json")
        self.assertEqual(bundle["original_evidence"], [])                 # nothing is invented without attachments
        self.assertEqual(bundle["methods_sources"]["sources"], [])
        self.assertTrue(bundle["background_scope"]["topic"])               # the form's own content is kept

    def test_without_attachments_the_job_must_state_the_data_classification(self):
        s = run_intake(self.form_only())
        self.assertIn("DATA_CLASSIFICATION_REQUIRED", {f["code"] for f in s["findings"]})
        self.assertFalse(s.get("case_dir"))


if __name__ == "__main__":
    unittest.main()
