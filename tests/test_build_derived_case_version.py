"""tools/build_derived_case_version.py: the final-mode builder of a derived case version (provenance option V-A).

SYNTHETIC FIXTURES ONLY: the fictional intake-tool output of tests/test_isolation_real_case.RealFixture (the synthetic
Google-form fixture re-labelled research_data). No real case file, no participant text is read.
"""
from __future__ import annotations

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

from smpf_mas.cases import load_bundle
from smpf_mas.isolation import real_case_approval as rca
from smpf_mas.util import ROOT, read_json

from tests import test_isolation_real_case as base

_spec = importlib.util.spec_from_file_location("smpf_build_derived", ROOT / "tools" / "build_derived_case_version.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

ORIG, NEW = base.ORIG_ID, "SYN-FORM-01_V9"
DEC = {"decision_id": "RD-SYN-DERIVE-1", "approved_by_role": "researcher", "approved_by": "fixture researcher",
       "approved_at": "2026-12-05T10:00:00+00:00"}
CRIT = [{"criterion_id": "CC01", "statement": "fixture criterion statement one", "source": "background_scope.main_tasks[0]",
         "registered_by": "fixture researcher (synthetic test)", "includes": ["i1"], "excludes": ["x1"], "usage_note": []},
        {"criterion_id": "CC02", "statement": "fixture criterion statement two", "source": "fixture",
         "registered_by": "fixture researcher (synthetic test)", "includes": [], "excludes": [], "usage_note": []}]
REG = {"decision_id": "RD-SYN-CRIT-1", "registered_by": "fixture researcher", "registered_at": "2026-12-05T10:05:00+00:00"}


class DerivedBuilder(base.RealFixture):
    """Reuses the fixture's confirmed intake-built original; every test works in its own temp copy."""

    def setUp(self):
        super().setUp()
        b = read_json(self.orig_case)
        self.text_key = next(k for k, v in b["background_scope"].items() if isinstance(v, str) and v.strip())
        self.ctx0 = b["contexts_behaviors"][0]
        self.ctx_key = next(k for k, v in self.ctx0.items() if k != "context_id" and isinstance(v, str))
        self.outdir = self.tmp / "out"

    def spec(self, **over):
        s = {"decision": dict(DEC),
             "field_changes": [{"path": f"background_scope.{self.text_key}", "value": "fixture corrected description"}],
             "core_need_criteria": [dict(c) for c in CRIT], "criteria_registration": dict(REG)}
        s.update(over)
        return s

    def go(self, spec, new_id=NEW, suffix="+derived-v9", out=None):
        return tool.run(ORIG, new_id, suffix, spec, self.intake, out or self.outdir)

    def refused(self, code, spec=None, **kw):
        with self.assertRaises(tool.Refused) as cm:
            self.go(self.spec() if spec is None else spec, **kw)
        self.assertTrue(str(cm.exception).startswith(code), str(cm.exception))
        self.assertFalse((self.outdir / f"{NEW}.bundle.json").exists(), "a refusal must write nothing")

    # ---------------------------------------------------------------- positive
    def test_built_file_is_verified_real_and_carries_the_approved_content_only(self):
        rep = self.go(self.spec(field_changes=[
            {"path": f"background_scope.{self.text_key}", "value": "fixture corrected description"},
            {"path": f"contexts_behaviors[context_id={self.ctx0['context_id']}].{self.ctx_key}", "value": "fixture ctx text"},
            {"path": "integrity_authorization.verified_by", "value": "fixture verifier", "create": True},
            {"path": "integrity_authorization.verified_at", "value": "2026-12-05", "create": True}]))
        self.assertEqual(rep["result"], "BUILT_AND_VERIFIED", rep)
        self.assertEqual(rep["derived_chain_problem_codes"], [])
        self.assertEqual(rep["failed_checks"], [])
        target = self.outdir / f"{NEW}.bundle.json"
        self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o600)
        self.assertEqual(rca.verify_derived_chain(target, self.intake), [])      # the release gate's own check
        d = read_json(target)
        self.assertEqual(d["case_id"], NEW)
        self.assertNotIn("intake_provenance", d)
        self.assertNotIn("synthetic", d["bundle_version"].lower())
        self.assertTrue(d["bundle_version"].endswith("+derived-v9"))
        self.assertEqual(d["derived_from"]["status"], "DERIVED_APPROVED:RD-SYN-DERIVE-1")
        self.assertEqual(rep["evidence_identity"]["texts_identical"], f"{rep['evidence_count']}/{rep['evidence_count']}")
        self.assertIn(f"contexts_behaviors[0].{self.ctx_key}", rep["changed_paths"])      # positional form recorded
        self.assertEqual(rep["engine"]["case_type_new"], "real")
        self.assertEqual(rep["engine"]["core_need_criteria_loaded"], 2)
        self.assertNotEqual(rep["engine"]["input_hash_new"], rep["engine"]["input_hash_original"])
        self.assertTrue(rep["engine"]["neutrality_control_input_hash_equals_original"])
        self.assertTrue(rep["authorization_flags"]["verified_by_nonblank"])
        self.assertTrue((self.outdir / f"{NEW}.derivation_report.json").is_file())
        self.assertEqual(sorted(p.name for p in self.outdir.iterdir()),
                         sorted([f"{NEW}.bundle.json", f"{NEW}.derivation_report.json"]), "no temp leftovers")
        # the engine loads it with the registered criteria and the identical 9 (or n) evidence items
        c = load_bundle(target, descriptor_registry=[])
        self.assertEqual([x["criterion_id"] for x in c.core_need_criteria], ["CC01", "CC02"])

    def test_an_empty_derivation_changes_nothing_the_engine_sees(self):
        rep = self.go({"decision": dict(DEC)})
        self.assertEqual(rep["result"], "BUILT_AND_VERIFIED", rep)
        self.assertEqual(rep["field_changes_applied"], 0)
        self.assertTrue(rep["engine"]["neutrality_control_input_hash_equals_original"])
        self.assertEqual(rep["engine"]["core_need_criteria_loaded"], 0)

    def test_output_and_stdout_contain_no_evidence_text(self):
        spec_path = self.tmp / "spec.json"
        spec_path.write_text(json.dumps(self.spec()), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = tool.main(["--original-id", ORIG, "--new-id", NEW, "--version-suffix", "+derived-v9",
                            "--spec", str(spec_path), "--intake-root", str(self.intake), "--out-dir", str(self.outdir)])
        self.assertEqual(rc, 0, buf.getvalue()[:300])
        rep_text = (self.outdir / f"{NEW}.derivation_report.json").read_text(encoding="utf-8")
        for t in (e["text"] for e in read_json(self.orig_case)["original_evidence"]):
            self.assertNotIn(t, buf.getvalue())
            self.assertNotIn(t, rep_text)

    def test_residual_marker_paths_are_reported_not_hidden(self):
        s = self.spec(field_changes=[{"path": f"background_scope.{self.text_key}", "value": "TEST ONLY wording kept"}])
        rep = self.go(s)
        self.assertIn(f"background_scope.{self.text_key}", rep["residual_marker_field_paths"])

    # ---------------------------------------------------------------- refusals (nothing is written)
    def test_ids_suffix_and_outputs(self):
        self.refused("NEW_ID_EQUALS_ORIGINAL", new_id=ORIG)
        self.refused("ID_INVALID", new_id="../escape")
        self.refused("SUFFIX_INVALID", suffix="+synthetic-v9")
        self.refused("SUFFIX_INVALID", suffix=" ")
        self.refused("OUT_DIR_IS_ORIGINAL_FOLDER", out=self.intake / ORIG)
        self.go(self.spec())
        with self.assertRaises(tool.Refused) as cm:
            self.go(self.spec())
        self.assertEqual(str(cm.exception), "OUTPUT_EXISTS_NO_OVERWRITE")

    def test_spec_must_be_the_researchers_and_complete(self):
        self.refused("SPEC_UNKNOWN_KEYS", spec={**self.spec(), "extra": 1})
        self.refused("SPEC_DECISION_ROLE_NOT_RESEARCHER", spec=self.spec(decision={**DEC, "approved_by_role": "simulated_researcher"}))
        for k in ("decision_id", "approved_by", "approved_at"):
            self.refused(f"SPEC_DECISION_BLANK:{k}", spec=self.spec(decision={**DEC, k: "  "}))
        self.refused("SPEC_FIELD_VALUE_BLANK_OR_PLACEHOLDER", spec=self.spec(field_changes=[
            {"path": f"background_scope.{self.text_key}", "value": "（請貼原文）"}]))
        self.refused("SPEC_CRITERION_NOT_REGISTERED", spec=self.spec(core_need_criteria=[{**CRIT[0], "registered_by": ""}]))
        self.refused("SPEC_CRITERION_PLACEHOLDER", spec=self.spec(core_need_criteria=[{**CRIT[0], "includes": ["【研究者依原文填寫】"]}]))
        self.refused("SPEC_CRITERION_DUPLICATE", spec=self.spec(core_need_criteria=[CRIT[0], CRIT[0]]))
        self.refused("SPEC_CRITERIA_REGISTRATION_BLANK", spec=self.spec(criteria_registration={**REG, "registered_by": ""}))
        self.refused("SPEC_REGISTRATION_WITHOUT_CRITERIA", spec=self.spec(core_need_criteria=[]))

    def test_protected_parts_cannot_be_targeted(self):
        for path, code in [("original_evidence[0].text", "PATH_FORBIDDEN_ROOT"), ("case_id", "PATH_FORBIDDEN_ROOT"),
                           ("bundle_version", "PATH_FORBIDDEN_ROOT"), ("derived_from.status", "PATH_FORBIDDEN_ROOT"),
                           ("intake_provenance.x", "PATH_FORBIDDEN_ROOT"),
                           ("integrity_authorization.data_authorized", "PATH_INTEGRITY_FIELD_NOT_ALLOWED"),
                           ("background_scope.core_need_criteria", "PATH_USE_CRITERIA_SECTION"),
                           ("background_scope.no_such_field", "PATH_LEAF_MISSING"),
                           ("no_such_section.x", "PATH_MISSING"),
                           ("contexts_behaviors[99].environment", "PATH_INDEX_RANGE"),
                           ("contexts_behaviors[context_id=NOPE].environment", "PATH_SELECTOR_NOT_UNIQUE"),
                           ("background_scope..x", "PATH_SYNTAX")]:
            with self.subTest(path=path):
                self.refused(code, spec={"decision": dict(DEC), "field_changes": [{"path": path, "value": "fixture v"}]})

    def test_an_unconfirmed_or_missing_original_is_refused(self):
        (self.intake / ORIG / f"{ORIG}.intake_confirmation.json").unlink()
        self.refused("ORIGINAL_FILES_MISSING")

    def test_a_tampered_original_fails_verification_and_writes_nothing(self):
        p = self.intake / ORIG / f"{ORIG}.intake_confirmation.json"
        rec = read_json(p)
        rec["reviewer_id"] = rec.get("reviewer_id", "x") + "-tampered"          # record hash no longer matches
        p.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        rec["tampered"] = 1
        p.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        rep = self.go(self.spec())
        self.assertEqual(rep["result"], "REFUSED_VERIFICATION")
        self.assertIn("DC_ORIGINAL_NOT_CONFIRMED", rep["derived_chain_problem_codes"])
        self.assertFalse((self.outdir / f"{NEW}.bundle.json").exists())
        left = [p.name for p in self.outdir.iterdir()] if self.outdir.exists() else []
        self.assertEqual(left, [], "no staged or temporary file may remain")

    def test_an_original_bundle_changed_after_confirmation_is_refused(self):
        b = read_json(self.orig_case)
        b["original_evidence"][0]["text"] += " (changed after confirmation)"
        self.orig_case.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
        rep = self.go(self.spec())
        self.assertEqual(rep["result"], "REFUSED_VERIFICATION")
        self.assertIn("DC_ORIGINAL_NOT_CONFIRMED", rep["derived_chain_problem_codes"])
        self.assertFalse((self.outdir / f"{NEW}.bundle.json").exists())
        self.assertEqual([p.name for p in self.outdir.iterdir()], [])


if __name__ == "__main__":
    unittest.main()
