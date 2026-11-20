"""Phase 4 intake (C1): bundle assembly, manifest identity, traceability, CLI.
Synthetic data only. The built bundle goes straight to Stage 1 / G1 (v0.9)."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from smpf_mas.agents.backends import NullBackend
from smpf_mas.cases import load_bundle
from smpf_mas.intake.bundle import build_bundle, check_bundle_identity, load_normalizer
from smpf_mas.intake.cli import register
from smpf_mas.intake.common import read_json_file, write_json_file
from smpf_mas.intake.trace import trace_check
from smpf_mas.schema import get_schema, validate_named
from smpf_mas.util import ROOT
from smpf_mas.workflow import MASRun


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


class BundleCase(unittest.TestCase):
    def setUp(self):
        self.ws = fb.workspace()
        self.fx = self.ws / "fx"
        self.manifest_in = self.fx / "attachment_manifest_synthetic.json"
        self.idmap = fb.identity_map(self.ws / "secure")

    def tearDown(self):
        rm_tree(self.ws)

    def build(self, ws=None, **kw):
        ws = ws or self.ws
        fx = ws / "fx"
        args = dict(form_path=fx / "form_export_synthetic.csv", mapping_path=fb.MAPPING,
                    attachments_path=fx / "attachment_manifest_synthetic.json",
                    consent_path=fx / "consent_register_synthetic.csv", out_dir=ws / "out",
                    identity_map_path=fb.identity_map(ws / "secure"), case_id="SYN-FORM-01")
        args.update(kw)
        return build_bundle(**args)


class TestBundle(BundleCase):
    def test_bundle_validates_loads_and_goes_straight_to_stage1(self):
        res = self.build()
        bundle = read_json_file(res["bundle"])
        self.assertEqual(validate_named("standardized_research_bundle", bundle), [])
        manifest = read_json_file(res["manifest"])
        self.assertEqual(validate_named("intake_manifest", manifest), [])
        self.assertIsNone(manifest["pre_stage1_gate"])
        self.assertNotIn("quality_review", [k for k, v in bundle.items() if v])  # no sufficiency remnants
        case = load_bundle(Path(res["bundle"]))
        self.assertEqual(case.case_type, "synthetic")
        self.assertEqual(len(case.evidence), 11)
        self.assertTrue(all(e["status"] == "ready" and not e["pii_flags"] for e in case.evidence))
        self.assertEqual(case.input_hash, manifest["bundle"]["engine_input_hash"])
        self.assertEqual({c["context_id"] for c in case.contexts}, {"CTX01", "CTX02"})
        runs = Path(tempfile.mkdtemp(prefix="smpf_intake_runs_"))
        try:
            run = MASRun.create(case, "B1", NullBackend(), {}, runs)
            self.assertEqual(run.state()["phase"], "stage1")  # first phase is Stage 1, nothing before it
            run.advance()
            self.assertEqual(run.state()["phase"], "G1")
            run.close()
        finally:
            rm_tree(runs)

    def test_importance_kept_as_given_and_never_from_counts(self):
        bundle = read_json_file(self.build()["bundle"])
        recs = bundle["need_importance"]["records"]
        self.assertEqual([(r["need_id"], r["score"]) for r in recs], [("CL01", 5), ("CL02", 4)])
        self.assertTrue(all(r["need_id"].startswith("CL") for r in recs))  # clue IDs; no CL->UR mapping (OD-5)

    def test_manifest_and_bundle_identity_stable_across_workspaces(self):
        other = fb.workspace()
        try:
            a, b = self.build(), self.build(ws=other)
            self.assertEqual(a["bundle_sha256"], b["bundle_sha256"])
            self.assertEqual(a["manifest_sha256"], b["manifest_sha256"])
            self.assertEqual(Path(a["manifest"]).read_bytes(), Path(b["manifest"]).read_bytes())
            m = read_json_file(a["manifest"])
            self.assertEqual(m["bundle"]["sha256"], a["bundle_sha256"])
            self.assertNotIn(str(self.ws), Path(a["manifest"]).read_text(encoding="utf-8"))
            self.assertNotIn(str(self.ws).replace("\\", "\\\\"), Path(a["manifest"]).read_text(encoding="utf-8"))
            self.assertEqual(check_bundle_identity(a["bundle"], a["manifest"]), [])
        finally:
            rm_tree(other)

    def test_manifest_changes_when_an_input_changes(self):
        a = self.build(out_dir=self.ws / "o1")
        c = self.fx / "consent_register_synthetic.csv"
        c.write_text(c.read_text(encoding="utf-8").replace("P02,SRC-SUR01,restricted", "P02,SRC-SUR01,withdrawn"),
                     encoding="utf-8")
        b = self.build(out_dir=self.ws / "o2")
        self.assertNotEqual(a["manifest_sha256"], b["manifest_sha256"])
        self.assertEqual(a["bundle_sha256"], b["bundle_sha256"])  # same usable evidence

    def test_no_identity_or_fake_pii_in_any_output(self):
        res = self.build()
        out = "".join(Path(res[k]).read_text(encoding="utf-8") for k in ("bundle", "manifest", "report",
                                                                          "research_intake"))
        for term in fb.IDENTITY_TERMS + fb.FAKE_PII:
            self.assertNotIn(term, out)
        self.assertNotIn(str(self.idmap.parent), out)

    def test_bundle_identity_check_detects_edit(self):
        res = self.build()
        p = Path(res["bundle"])
        p.write_bytes(p.read_bytes().replace("CTX01".encode(), "CTX09".encode(), 1))
        self.assertEqual(check_bundle_identity(p, res["manifest"]), ["BUNDLE_HASH_MISMATCH"])


class TestTrace(BundleCase):
    def trace(self, res, **kw):
        kw.setdefault("attachments_path", self.manifest_in)
        return trace_check(res["bundle"], res["manifest"], **kw)

    def test_trace_ok(self):
        res = self.build()
        r = self.trace(res)
        self.assertTrue(r["ok"], r["broken"])
        self.assertEqual(r["evidence_checked"], 11)

    def test_modified_or_missing_source_file_detected(self):
        res = self.build()
        t = self.fx / "attachments" / "transcript_synthetic.txt"
        t.write_bytes(t.read_bytes() + "P01：事後補上的一行（合成）\n".encode("utf-8"))
        r = self.trace(res)
        self.assertFalse(r["ok"])
        self.assertEqual({(b["source_id"], b["code"]) for b in r["broken"]}, {("SRC-INT01", "SOURCE_HASH_MISMATCH")})
        self.assertEqual(len(r["broken"]), 4)
        (self.fx / "attachments" / "memo_synthetic.md").unlink()
        codes = {b["code"] for b in self.trace(res)["broken"] if b.get("source_id") == "SRC-MEMO01"}
        self.assertEqual(codes, {"SOURCE_FILE_MISSING"})

    def test_tampered_text_and_locators_detected(self):
        res = self.build()
        bundle = read_json_file(res["bundle"])
        bundle["original_evidence"][1]["text"] += "（竄改）"
        write_json_file(res["bundle"], bundle)
        codes = {b["code"] for b in self.trace(res)["broken"]}
        self.assertEqual(codes, {"BUNDLE_HASH_MISMATCH", "TEXT_HASH_MISMATCH"})
        # same edit applied consistently to bundle AND manifest: the source file still disagrees
        res2 = self.build(out_dir=self.ws / "o2")
        bundle, manifest = read_json_file(res2["bundle"]), read_json_file(res2["manifest"])
        bundle["original_evidence"][0]["source_locator"] = "SRC-INT01/line:7"
        manifest["evidence_index"][0]["source_locator"] = "SRC-INT01/line:7"
        manifest["bundle"]["sha256"] = write_json_file(res2["bundle"], bundle)
        write_json_file(res2["manifest"], manifest)
        self.assertEqual([b["code"] for b in self.trace(res2)["broken"]], ["SEGMENT_MISMATCH"])
        manifest["evidence_index"][0]["source_locator"] = bundle["original_evidence"][0]["source_locator"] = \
            "SRC-INT01/line:99"
        manifest["bundle"]["sha256"] = write_json_file(res2["bundle"], bundle)
        write_json_file(res2["manifest"], manifest)
        self.assertEqual([b["code"] for b in self.trace(res2)["broken"]], ["LOCATOR_UNRESOLVABLE"])

    def test_dropped_or_unknown_evidence_detected(self):
        res = self.build()
        manifest = read_json_file(res["manifest"])
        bundle = read_json_file(res["bundle"])
        dropped = bundle["original_evidence"].pop(0)
        bundle["original_evidence"].append(dict(dropped, evidence_id="E-SRC-INT01-0999"))
        bundle["original_evidence"].append(dict(dropped, evidence_id="E-NOPE-0001", source_id="SRC-NOPE"))
        manifest["bundle"]["sha256"] = write_json_file(res["bundle"], bundle)
        write_json_file(res["manifest"], manifest)
        codes = sorted(b["code"] for b in self.trace(res)["broken"])
        self.assertEqual(codes, ["EVIDENCE_MISSING_FROM_BUNDLE", "EVIDENCE_NOT_IN_MANIFEST", "SOURCE_ID_UNKNOWN"])

    def test_trace_through_read_only_vault(self):
        vault = self.ws / "vault"
        res = self.build(vault_dir=vault)
        r = trace_check(res["bundle"], res["manifest"], vault_dir=vault)
        self.assertTrue(r["ok"], r["broken"])
        self.assertTrue(all(s["hash_ok"] for s in r["sources"]))


class TestCLI(BundleCase):
    def parser(self):
        p = argparse.ArgumentParser(prog="smpf_mas")
        sub = p.add_subparsers(dest="cmd", required=True)
        register(sub)
        return p

    def run_cli(self, *argv):
        args = self.parser().parse_args([str(a) for a in argv])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = args.fn(args)
        return code, out.getvalue(), err.getvalue()

    def test_commands(self):
        fx, out = self.fx, self.ws / "cli_out"
        code, stdout, _ = self.run_cli("intake", "form", "--export", fx / "form_export_synthetic.csv",
                                       "--mapping", fb.MAPPING, "--out-dir", out / "form")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(stdout)["written"]), 2)
        code, stdout, _ = self.run_cli("intake", "attachments", "--attachments", self.manifest_in,
                                       "--form", fx / "form_export_synthetic.csv", "--mapping", fb.MAPPING,
                                       "--out", out / "registry.json")
        self.assertEqual(code, 0)
        reg = json.loads(stdout)
        self.assertEqual(len(reg["sources"]), 5)
        self.assertEqual(len(reg["form_attachment_refs_unresolved"]), 1)
        self.assertNotIn("attachments/", stdout)  # no local paths in the registry report
        code, stdout, _ = self.run_cli("intake", "build-bundle", "--form", fx / "form_export_synthetic.csv",
                                       "--mapping", fb.MAPPING, "--attachments", self.manifest_in,
                                       "--consent", fx / "consent_register_synthetic.csv", "--out", out / "b",
                                       "--identity-map", self.idmap, "--case-id", "SYN-FORM-01")
        self.assertEqual(code, 0)
        res = json.loads(stdout)
        code, stdout, _ = self.run_cli("intake", "trace-check", "--bundle", res["bundle"], "--manifest",
                                       res["manifest"], "--attachments", self.manifest_in)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(stdout)["ok"])
        Path(res["bundle"]).write_text("{}", encoding="utf-8")
        code, _, _ = self.run_cli("intake", "trace-check", "--bundle", res["bundle"], "--manifest", res["manifest"],
                                  "--attachments", self.manifest_in)
        self.assertEqual(code, 1)

    def test_refusals_exit_2_without_values(self):
        code, _, err = self.run_cli("intake", "build-bundle", "--form", self.fx / "form_export_synthetic.csv",
                                    "--mapping", fb.MAPPING, "--attachments", self.manifest_in,
                                    "--consent", self.fx / "consent_register_synthetic.csv",
                                    "--out", self.ws / "x", "--identity-map",
                                    ROOT / "data" / "restricted" / "identity_map.json", "--case-id", "SYN-FORM-01")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "PATH_INSIDE_PROJECT")
        code, _, err = self.run_cli("intake", "build-bundle", "--form", self.fx / "form_export_synthetic.csv",
                                    "--mapping", fb.MAPPING, "--attachments", self.manifest_in,
                                    "--consent", self.fx / "consent_register_synthetic.csv", "--out", self.ws / "x")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err)["error"], "SUBMISSION_NOT_SELECTED")


class TestStaticGuards(unittest.TestCase):
    PKG = ROOT / "smpf_mas" / "intake"

    def test_no_network_or_llm_in_intake_package(self):
        for p in self.PKG.glob("*.py"):
            src = p.read_text(encoding="utf-8")
            self.assertNotRegex(src, r"(?m)^\s*(import|from)\s+(urllib\.request|http\.client|requests|httpx|socket|"
                                     r"anthropic|ftplib|smtplib)\b", p.name)
            self.assertNotIn("ANTHROPIC_API_KEY", src, p.name)

    def test_normalizer_is_loaded_from_spec_not_copied(self):
        for p in self.PKG.glob("*.py"):
            self.assertNotIn("def normalize_six_sections", p.read_text(encoding="utf-8"), p.name)
        fn = load_normalizer()
        self.assertEqual(Path(fn.__code__.co_filename).resolve(),
                         (ROOT / "00_Data_Intake" / "normalize_intake.py").resolve())

    def test_intake_schemas_load_with_supported_keywords(self):
        names = [p.name[: -len(".schema.json")] for p in (ROOT / "smpf_mas" / "schemas").glob("intake_*.schema.json")]
        self.assertEqual(sorted(names), ["intake_attachment_manifest", "intake_consent_register",
                                         "intake_form_mapping", "intake_identity_map", "intake_manifest"])
        for n in names:
            self.assertIsInstance(get_schema(n), dict)

    def test_no_sufficiency_scoring_in_intake(self):
        for p in self.PKG.glob("*.py"):
            src = p.read_text(encoding="utf-8").lower()
            for word in ("sufficiency_score", "minimum_count", "supplement_request", "g0"):
                self.assertIsNone(re.search(rf"\b{word}\b", src), (p.name, word))


if __name__ == "__main__":
    unittest.main()
