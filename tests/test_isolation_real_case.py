"""Restricted release of a REAL case into a development isolation package (RC-1 .. RC-10).

SYNTHETIC FIXTURES ONLY. The "real" cases here are fictional intake-tool output (the synthetic Google-form fixture,
re-labelled `research_data` so the engine reads it as `case_type == "real"`) and a derived version of it (option
V-A). No file of data/intake/TEST_G_INTERVIEW15 or DEV2_AC_INTERVIEW8, and no real participant text, is read.
Approval files live in a temporary git repository; the repository's own approval file is asserted EMPTY.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from smpf_mas import case_descriptors as cd
from smpf_mas.cases import load_bundle
from smpf_mas.intake.pipeline import confirm_intake, normalize_job, run_intake
from smpf_mas.isolation import guard
from smpf_mas.isolation import package as iso
from smpf_mas.isolation import real_case_approval as rca
from smpf_mas.util import ROOT, read_json

from tests.helpers import SYN, SYN_CONFIG

_spec = importlib.util.spec_from_file_location("smpf_rc_fixture_builder",
                                               ROOT / "tests" / "fixtures" / "intake" / "fixture_builder.py")
fb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fb)

DEV_CONFIG = ROOT / "configs" / "synthetic_r3_engineering_test_v3_ra1.json"   # evaluation_mode DEVELOPMENT
ORIG_ID = "SYN-FORM-01"
DER_ID = "SYN-FORM-01_V2"
QUOTE = "FIXTURE QUOTE: the researcher authorises this synthetic fixture for the isolation tests only."
NOW = datetime.now(timezone.utc)


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                   check=True, capture_output=True)


def _w(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _add_verified_by(case_dir: Path, case_id: str) -> None:
    """The intake tool's bundle carries the three flags but no `verified_by` (the researcher's older path wrote one).
    Add a fictional one BEFORE confirmation and re-seal the manifest's identity so the fixture stays a valid,
    confirmable intake output."""
    from smpf_mas.intake.common import canonical_sha256, sha256_file as _sha
    bp, mp = case_dir / f"{case_id}.bundle.json", case_dir / f"{case_id}.intake_manifest.json"
    b = read_json(bp)
    b["integrity_authorization"]["verified_by"] = "fixture: fictional verifier (synthetic test data)"
    _w(bp, b)
    m = read_json(mp)
    m["bundle"]["sha256"] = _sha(bp)
    m.pop("manifest_sha256", None)
    m["manifest_sha256"] = canonical_sha256(m)
    _w(mp, m)
    sp = case_dir / f"{case_id}.intake_summary.json"
    if sp.is_file():
        sm = read_json(sp)
        ident = sm.get("identity") or {}
        if ident.get("bundle_sha256"):
            ident["bundle_sha256"], ident["manifest_sha256"] = m["bundle"]["sha256"], m["manifest_sha256"]
            _w(sp, sm)


class RealFixture(unittest.TestCase):
    """A confirmed, intake-built, real-labelled bundle (fictional content) plus a derived version of it."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="smpf_rc_"))
        ws = fb.workspace()
        try:
            fx = ws / "fx"
            am = read_json(fx / "attachment_manifest_synthetic.json")
            am["data_classification"] = "research_data"          # -> bundle_version without "synthetic"
            _w(fx / "attachment_manifest_synthetic.json", am)
            idm = fb.identity_map(ws / "secure")
            job = normalize_job({"form_export": fx / "form_export_synthetic.csv", "mapping": fb.MAPPING,
                                 "attachment_manifest": fx / "attachment_manifest_synthetic.json",
                                 "consent_register": fx / "consent_register_synthetic.csv", "identity_map": idm,
                                 "case_id": ORIG_ID, "workspace": ws / "wsp"})
            s = run_intake(job)
            _add_verified_by(Path(s["case_dir"]), ORIG_ID)
            confirm_intake(ORIG_ID, reviewer_id="researcher-1", reviewer_role="lead researcher",
                           acknowledge_warnings=True, workspace=ws / "wsp",
                           explanations={"PARTICIPANT_COUNT_MISMATCH": "fixture"})
            cls.intake_root = cls.root / "intake"
            shutil.copytree(s["case_dir"], cls.intake_root / ORIG_ID)
        finally:
            shutil.rmtree(ws, ignore_errors=True)
        cls.orig = cls.intake_root / ORIG_ID / f"{ORIG_ID}.bundle.json"
        cls.sample_text = read_json(cls.orig)["original_evidence"][0]["text"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smpf_rc_t_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.intake = self.tmp / "intake"
        shutil.copytree(self.intake_root, self.intake)
        self.orig_case = self.intake / ORIG_ID / f"{ORIG_ID}.bundle.json"
        self.registry = _w(self.tmp / "registry.json", {"cases": [
            {"case_id": ORIG_ID, "kind": "authentic_course_interview_derived"},
            {"case_id": DER_ID, "kind": "authentic_course_interview_derived"}]})
        self.audit = self.tmp / "audit"
        self.out = self.tmp / "pk"
        self.apr = self.tmp / "apr"

    # ---- fixtures -------------------------------------------------------------------------------
    def derived(self, **mut) -> Path:
        b = read_json(self.orig_case)
        o_file = self.intake / ORIG_ID
        man, rec = read_json(o_file / f"{ORIG_ID}.intake_manifest.json"), \
            read_json(o_file / f"{ORIG_ID}.intake_confirmation.json")
        d = {"status": "DERIVED_FOR_APPROVAL", "original_case_id": ORIG_ID,
             "original_bundle_file_sha256": rca.sha256_file(self.orig_case),
             "original_manifest_self_sha256": man["manifest_sha256"],
             "original_manifest_file_sha256": rca.sha256_file(o_file / f"{ORIG_ID}.intake_manifest.json"),
             "original_confirmation_record_sha256": rec["record_sha256"],
             "original_confirmation_file_sha256": rca.sha256_file(o_file / f"{ORIG_ID}.intake_confirmation.json"),
             "evidence_array_canonical_sha256": rca.canonical_sha256(b["original_evidence"]),
             "evidence_count": len(b["original_evidence"]), "original_intake_provenance": b["intake_provenance"],
             "renamed_fields": {"intake_provenance": "derived_from.original_intake_provenance"},
             "descriptor_changes": [], "criteria_registration": None}
        b2 = copy.deepcopy(b)
        b2.pop("intake_provenance")
        b2["case_id"] = DER_ID
        b2["bundle_version"] = b["bundle_version"] + "+derived-v2"
        b2["derived_from"] = d
        for k, v in mut.items():
            if k == "derived_from":
                if v is None:
                    b2.pop("derived_from")
                else:
                    b2["derived_from"].update(v)
            elif v is None:
                b2.pop(k, None)
            else:
                b2[k] = v
        return _w(self.tmp / "derived" / f"{DER_ID}.bundle.json", b2)

    def approval(self, case_file: Path, **over) -> dict:
        bundle = read_json(case_file)
        case = load_bundle(case_file, descriptor_registry=[])
        if "derived_from" not in bundle and "intake_provenance" in bundle:
            man = read_json(case_file.with_name(f"{ORIG_ID}.intake_manifest.json"))
            rec = read_json(case_file.with_name(f"{ORIG_ID}.intake_confirmation.json"))
            prov = {"manifest_self_sha256": man["manifest_sha256"], "confirmation_record_sha256": rec["record_sha256"]}
        else:
            prov = {"derived_from_canonical_sha256": rca.canonical_sha256(bundle.get("derived_from"))}
        e = {"approval_id": "APR-FIX-1", "decision_id": "DEC-FIX-1", "case_id": case.case_id,
             "bundle_sha256": rca.sha256_file(case_file), "input_hash_expected": case.input_hash,
             "evidence_count": len(case.evidence), "provenance": prov,
             "scope": {"evaluation_mode": "DEVELOPMENT", "purpose": "development pilot", "conditions": ["A", "B1"],
                       "external_ai_processing": "claude_code_subagents_only", "not_formal": True},
             "approved_by": "Researcher Fixture", "approver_role": "researcher",
             "approved_at": (NOW - timedelta(days=1)).isoformat(timespec="seconds"),
             "authorization_quote": QUOTE, "authorization_quote_sha256": rca.sha256_bytes(QUOTE.encode()),
             "answers_ref": {"record_id": "ANS-FIX-1", "path": "answers/q.json",
                             "sha256": rca.sha256_file(self._answers())},
             "retention_notes": "fixture", "revoked": False}
        e.update(over)
        return e

    def _answers(self) -> Path:
        p = self.tmp / "_answers_src.json"
        if not p.exists():
            _w(p, {"answers": "fixture"})
        return p

    def approvals_file(self, entries: list, commit: bool = True, extra: dict | None = None) -> Path:
        if self.apr.exists():
            shutil.rmtree(self.apr)
        self.apr.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=self.apr, check=True)
        (self.apr / "answers").mkdir()
        shutil.copyfile(self._answers(), self.apr / "answers" / "q.json")
        p = _w(self.apr / "approvals.json", {"schema": rca.SCHEMA, "approvals": entries, **(extra or {})})
        if commit:
            _git(self.apr, "add", "approvals.json", "answers/q.json")
            _git(self.apr, "commit", "-q", "-m", "approvals")
        return p

    def kw(self, apr: Path, **over):
        k = dict(out_root=self.out, config_path=DEV_CONFIG, audit_base=self.audit, build_id="ISO-RC-1",
                 approvals_path=apr, dev_registry_path=self.registry, intake_root=self.intake)
        k.update(over)
        return k

    def refused(self, code: str, case_file: Path, apr: Path, **over):
        with self.assertRaises(iso.PackageError) as cm:
            iso.build(case_file, **self.kw(apr, **over))
        msg = str(cm.exception)
        self.assertIn(f"[{code}]", msg)
        self.assertIn("synthetic fixtures only", msg)
        self.assertFalse(self.out.exists(), "a refused build must not create the build folder")
        self.assertEqual(sorted(self.audit.glob("ISO-*")), [], "a refused build must not create an audit directory")
        log = self.audit / rca.REFUSAL_LOG
        lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(lines[-1]["code"], code)
        self.assertEqual(guard.verify_log(str(log)), [])
        self.assertNotIn(self.sample_text, msg)
        self.assertNotIn(self.sample_text, log.read_text(encoding="utf-8"))
        return msg


class Positive(RealFixture):
    def build_ok(self, case_file=None, entries=None, **over):
        case_file = case_file or self.orig_case
        apr = self.approvals_file(entries if entries is not None else [self.approval(case_file)])
        return apr, iso.build(case_file, **self.kw(apr, **over))

    def test_p1_valid_approval_builds_a_and_b1_with_identical_approval_records(self):
        apr, rec = self.build_ok()
        a, b = (Path(rec["packages"][c]["project_root"]) for c in ("A", "B1"))
        fa, fb_ = a / rca.PACKAGE_APPROVAL_REL, b / rca.PACKAGE_APPROVAL_REL
        self.assertEqual(fa.read_bytes(), fb_.read_bytes())
        ra = rec["real_case_approval"]
        self.assertEqual(ra["approval_id"], "APR-FIX-1")
        self.assertEqual(ra["approver_role"], "researcher")
        self.assertNotIn("_record_bytes", ra)
        self.assertEqual(ra["approval_record_sha256"], rca.sha256_file(fa))
        for c in ("A", "B1"):
            root = Path(rec["packages"][c]["project_root"])
            self.assertEqual(read_json(root / iso.PACKAGE_FILE)["real_case_approval"], ra)
            events = [json.loads(x) for x in (Path(rec["packages"][c]["audit_root"]) / "isolation_events.jsonl")
                      .read_text(encoding="utf-8").splitlines()]
            self.assertEqual([e["kind"] for e in events], ["real_case_package_authorized"])
            self.assertEqual(events[0]["approval_id"], "APR-FIX-1")
            self.assertEqual(events[0]["authorization_quote_sha256"], rca.sha256_bytes(QUOTE.encode()))
            self.assertEqual(events[0]["packages"], {"A": rec["packages"]["A"]["package_id"],
                                                     "B1": rec["packages"]["B1"]["package_id"]})
            self.assertEqual(guard.verify_log(str(Path(rec["packages"][c]["audit_root"]) / "isolation_events.jsonl")), [])
            self.assertTrue(iso.verify_package(root)["ok"])
        pair = iso.verify_pair(a, b)
        self.assertNotEqual(pair["status"], "REFUSED", [c for c in pair["checks"] if c["result"] == "refuse"])
        stored = read_json(self.out / "ISO-RC-1" / "BUILD_RECORD.json")
        self.assertEqual(stored["real_case_approval"], ra)
        self.assertNotIn(QUOTE, json.dumps(stored))        # the verbatim quote stays in the approval record only

    def test_p2_a_derived_version_passes_the_chain_and_is_released(self):
        d = self.derived()
        self.assertEqual(rca.verify_derived_chain(d, self.intake), [])
        _, rec = self.build_ok(d)
        self.assertEqual(rec["case"]["case_id"], DER_ID)
        self.assertEqual(rec["case"]["case_type"], "real")

    def test_p3_the_package_claude_md_tells_the_truth_about_the_case(self):
        _, rec = self.build_ok()
        for c in ("A", "B1"):
            txt = (Path(rec["packages"][c]["project_root"]) / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("restricted development real-case package", txt)
            self.assertIn("APR-FIX-1", txt)
            self.assertNotIn("synthetic case only", txt)
            self.assertIn("not a formal run package", txt)

    def test_p4_preflight_of_a_released_package_has_no_block(self):
        _, rec = self.build_ok()
        home = self.tmp / "home"
        home.mkdir()
        for c in ("A", "B1"):
            pf = iso.preflight(rec["packages"][c]["project_root"], home=home, managed=())
            self.assertTrue(pf["ok"], [x for x in pf["checks"] if x["level"] == "block"])
            byname = {x["check"]: x for x in pf["checks"]}
            self.assertEqual(byname["real_case_approval"]["level"], "ok")
            self.assertEqual(byname["real_case_egress_deny"]["level"], "ok")
            self.assertEqual(byname["real_case_strict_mcp"]["level"], "ok")


class Refusals(RealFixture):
    def test_n1_no_approval_or_an_empty_list(self):
        msg = self.refused("RC_NO_VALID_APPROVAL", self.orig_case, self.approvals_file([]))
        self.assertIn("empty", msg)
        self.refused("RC_NO_VALID_APPROVAL", self.orig_case, self.tmp / "no-such-file.json")
        bad = self.tmp / "apr_bad.json"
        bad.write_text("{not json", encoding="utf-8")
        self.refused("RC_NO_VALID_APPROVAL", self.orig_case, bad)

    def test_n2_case_file_bytes_differ_from_the_approved_ones(self):
        d = self.derived()
        apr = self.approvals_file([self.approval(d)])
        d.write_text(d.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assertIn("bundle_sha256", self.refused("RC_NO_VALID_APPROVAL", d, apr))

    def test_n3_expected_input_hash_differs(self):
        apr = self.approvals_file([self.approval(self.orig_case, input_hash_expected="0" * 64)])
        self.assertIn("input_hash_expected", self.refused("RC_NO_VALID_APPROVAL", self.orig_case, apr))

    def test_n4_evidence_count_differs(self):
        apr = self.approvals_file([self.approval(self.orig_case, evidence_count=391)])
        self.assertIn("evidence_count", self.refused("RC_NO_VALID_APPROVAL", self.orig_case, apr))

    def test_n5_expired_and_revoked(self):
        past = (NOW - timedelta(hours=1)).isoformat(timespec="seconds")
        self.assertIn("expired", self.refused("RC_NO_VALID_APPROVAL", self.orig_case, self.approvals_file(
            [self.approval(self.orig_case, expires_at=past)])))
        self.assertIn("revoked", self.refused("RC_NO_VALID_APPROVAL", self.orig_case, self.approvals_file(
            [self.approval(self.orig_case, revoked=True, revoked_by="R", revoked_at=past)])))

    def test_n6_only_the_researcher_role_signs(self):
        for role in ("simulated_researcher", "simulated_reviewer", "simulated_anything", "", "  ",
                     "synthetic_test_reviewer", "Researcher", None):
            with self.subTest(role=role):
                self.assertIn("approver_role", self.refused("RC_NO_VALID_APPROVAL", self.orig_case,
                                                            self.approvals_file(
                                                                [self.approval(self.orig_case, approver_role=role)])))
                shutil.rmtree(self.audit, ignore_errors=True)

    def test_n7_the_verbatim_quote_is_present_and_hash_bound(self):
        for over in ({"authorization_quote": ""}, {"authorization_quote": "x" * 5},
                     {"authorization_quote_sha256": "1" * 64}):
            with self.subTest(over=sorted(over)):
                self.refused("RC_NO_VALID_APPROVAL", self.orig_case,
                             self.approvals_file([self.approval(self.orig_case, **over)]))
                shutil.rmtree(self.audit, ignore_errors=True)

    def test_n7b_scope_and_answers_reference(self):
        base = self.approval(self.orig_case)
        for name, over in (("not_formal", {"scope": {**base["scope"], "not_formal": False}}),
                           ("mode", {"scope": {**base["scope"], "evaluation_mode": "FORMAL"}}),
                           ("conditions", {"scope": {**base["scope"], "conditions": ["A"]}}),
                           ("answers_hash", {"answers_ref": {**base["answers_ref"], "sha256": "2" * 64}}),
                           ("answers_path", {"answers_ref": {**base["answers_ref"], "path": "../x.json"}})):
            with self.subTest(name):
                self.refused("RC_NO_VALID_APPROVAL", self.orig_case, self.approvals_file([self.approval(self.orig_case, **over)]))
                shutil.rmtree(self.audit, ignore_errors=True)

    def test_n8_only_a_development_config_and_never_formal(self):
        apr = self.approvals_file([self.approval(self.orig_case)])
        cfg = read_json(DEV_CONFIG)
        self.refused("RC_NOT_DEVELOPMENT", self.orig_case, apr, config_path=_w(self.tmp / "c_formal.json",
                                                                              {**cfg, "evaluation_mode": "FORMAL"}))
        shutil.rmtree(self.audit)
        self.refused("RC_NOT_DEVELOPMENT", self.orig_case, apr, config_path=_w(self.tmp / "c_fe.json",
                                                                              {**cfg, "formal_evaluation": {"x": 1}}))
        shutil.rmtree(self.audit)
        self.refused("RC_NOT_DEVELOPMENT", self.orig_case, apr, config_path=None)
        shutil.rmtree(self.audit)
        shutil.rmtree(self.audit, ignore_errors=True)
        # RD-R3-FORMAL-PACKAGING-20261209: --formal is no longer refused outright for a real case; with a DEVELOPMENT
        # config and a DEVELOPMENT approval it is refused by the formal gate (see tests/test_formal_packaging.py)
        self.refused("RC_NOT_FORMAL_CONFIG", self.orig_case, apr, formal=True)

    def test_n9_only_registered_development_cases_of_a_real_kind(self):
        apr = self.approvals_file([self.approval(self.orig_case)])
        _w(self.registry, {"cases": []})
        self.refused("RC_NOT_REGISTERED_DEV_CASE", self.orig_case, apr)
        shutil.rmtree(self.audit)
        _w(self.registry, {"cases": [{"case_id": ORIG_ID, "kind": "synthetic_engineering"}]})
        self.refused("RC_NOT_REGISTERED_DEV_CASE", self.orig_case, apr)

    def test_n10_an_intake_bundle_needs_its_confirmation(self):
        apr = self.approvals_file([self.approval(self.orig_case)])
        rec = self.orig_case.with_name(f"{ORIG_ID}.intake_confirmation.json")
        r = read_json(rec)
        r["confirmed_by"] = "someone else"        # record_sha256 no longer matches the body
        _w(rec, r)
        self.assertIn("CONFIRMATION_RECORD_ALTERED", self.refused("RC_PROVENANCE_CHAIN", self.orig_case, apr))
        shutil.rmtree(self.audit)
        rec.unlink()
        self.assertIn("NO_CONFIRMATION_RECORD", self.refused("RC_PROVENANCE_CHAIN", self.orig_case, apr))

    def test_n11_the_derived_chain_is_checked_link_by_link(self):
        cases = {
            "no_derived_from": (lambda: self.derived(derived_from=None), "neither intake_provenance"),
            "draft": (lambda: self.derived(derived_from={"status": "DRAFT_NOT_REGISTERED"}), "DC_STATUS_DRAFT"),
            "bad_hash": (lambda: self.derived(derived_from={"original_manifest_self_sha256": "3" * 64}),
                         "DC_SOURCE_HASH_MISMATCH:original_manifest_self_sha256"),
            "bad_evidence_claim": (lambda: self.derived(derived_from={"evidence_array_canonical_sha256": "4" * 64}),
                                   "DC_EVIDENCE_HASH_MISMATCH"),
            "bad_id": (lambda: self.derived(derived_from={"original_case_id": "../x"}), "DC_ORIGINAL_ID_INVALID"),
            "other_source": (lambda: self.derived(derived_from={"original_case_id": "FORGED-01"}), "DC_SOURCE_MISSING"),
            "intake_provenance_kept": (lambda: self.derived(intake_provenance={"x": 1}), "DC_HAS_INTAKE_PROVENANCE"),
        }
        for name, (make, expect) in cases.items():
            with self.subTest(name):
                d = make()
                apr = self.approvals_file([self.approval(d)])
                self.assertIn(expect, self.refused("RC_PROVENANCE_CHAIN", d, apr))
                shutil.rmtree(self.audit, ignore_errors=True)

    def test_n11b_a_changed_evidence_item_and_a_tampered_original(self):
        d = self.derived()
        b = read_json(d)
        b["original_evidence"][0]["text"] = b["original_evidence"][0]["text"] + " (edited)"
        _w(d, b)
        probs = rca.verify_derived_chain(d, self.intake)
        self.assertIn("DC_EVIDENCE_HASH_MISMATCH", probs)
        self.assertIn("DC_EVIDENCE_ITEM_DIFF", probs)
        self.assertIn("DC_EVIDENCE_HASH_MISMATCH", self.refused("RC_PROVENANCE_CHAIN", d, self.approvals_file(
            [self.approval(d)])))
        shutil.rmtree(self.audit)
        d2 = self.derived()                       # an original whose confirmation is broken
        rec = self.orig_case.with_name(f"{ORIG_ID}.intake_confirmation.json")
        r = read_json(rec)
        r["blocking_findings"] = 1
        _w(rec, r)
        self.assertTrue(any(p.startswith("DC_SOURCE_HASH_MISMATCH") or p.startswith("DC_ORIGINAL_NOT_CONFIRMED")
                            for p in rca.verify_derived_chain(d2, self.intake)))
        self.assertIn("DC_ORIGINAL_NOT_CONFIRMED", rca.verify_derived_chain(d2, self.intake))

    def test_n11c_a_derived_version_changes_nothing_but_what_it_declares(self):
        d = self.derived()
        b = read_json(d)
        b["background_scope"]["topic"] = "changed topic"
        _w(d, b)
        self.assertIn("DC_CONTENT_DIFF:1", rca.verify_derived_chain(d, self.intake))
        b["derived_from"]["descriptor_changes"] = [{"path": "background_scope.topic"}]
        _w(d, b)
        self.assertEqual(rca.verify_derived_chain(d, self.intake), [])

    def test_n12_a_descriptor_overlay_that_the_package_would_not_carry(self):
        d = self.derived()
        sha = rca.sha256_file(d)
        reg = _w(self.tmp / "overlay.json", {"corrections": [
            {"correction_id": "FIX-CORR-1", "decision_id": "DEC-FIX", "case_id": DER_ID, "bundle_sha256": sha,
             "set": {"title": "corrected title (fixture)"}}]})
        with mock.patch.object(cd, "REGISTRY_PATH", reg):
            from smpf_mas.cases import load_case
            with_overlay = load_case(d).input_hash
            self.assertNotEqual(with_overlay, load_bundle(d, descriptor_registry=[]).input_hash)
            apr = self.approvals_file([self.approval(d, input_hash_expected=with_overlay)])
            self.assertIn("embed the correction", self.refused("RC_DESCRIPTOR_OVERLAY_MISSING", d, apr))

    def test_n13_the_approval_must_be_committed_history(self):
        e = self.approval(self.orig_case)
        self.assertIn("untracked", self.refused("RC_APPROVAL_NOT_COMMITTED", self.orig_case,
                                                self.approvals_file([e], commit=False)))
        shutil.rmtree(self.audit)
        apr = self.approvals_file([e])
        _w(apr, {"schema": rca.SCHEMA, "approvals": [{**e, "retention_notes": "edited after the commit"}]})
        self.assertIn("not clean", self.refused("RC_APPROVAL_NOT_COMMITTED", self.orig_case, apr))

    def test_n14_labels_cannot_hide_a_real_case(self):
        d = self.derived(bundle_version="v0.9+synthetic-test-only")        # derived and registered real, labelled synthetic
        apr = self.approvals_file([self.approval(d)])
        self.assertIn("synthetic", self.refused("RC_BUNDLE_VERSION_MISLABEL", d, apr))
        shutil.rmtree(self.audit)
        b = read_json(self.orig_case)                                       # registered real, labelled synthetic, no derived_from
        b["bundle_version"] = "v0.9+synthetic-test-only"
        b["case_id"] = ORIG_ID
        p = _w(self.tmp / "relabelled" / f"{ORIG_ID}.bundle.json", b)
        self.refused("RC_BUNDLE_VERSION_MISLABEL", p, self.approvals_file([]))
        shutil.rmtree(self.audit)
        b = read_json(self.orig_case)                                       # real-labelled, no provenance at all
        b.pop("intake_provenance")
        b["case_id"] = DER_ID
        p = _w(self.tmp / "noprov" / f"{DER_ID}.bundle.json", b)
        self.assertIn("neither intake_provenance nor derived_from",
                      self.refused("RC_PROVENANCE_CHAIN", p, self.approvals_file([self.approval(p)])))

    def test_n14b_only_the_deidentified_flag_is_still_required(self):
        # 2026-12-12: research-use authorization, third-party AI usage and verified_by are researcher-managed outside
        # the system and are no longer verified (RC-7 keeps the de-identification flag only).
        for k, v in (("deidentified", False),):
            with self.subTest(k):
                b = read_json(self.derived())
                b["integrity_authorization"][k] = v
                p = _w(self.tmp / f"flags_{k}" / f"{DER_ID}.bundle.json", b)
                self.refused("RC_AUTH_FLAGS", p, self.approvals_file([self.approval(p)]))
                shutil.rmtree(self.audit, ignore_errors=True)

    def test_n17_refusals_are_logged_append_only_and_hold_no_evidence_text(self):
        apr = self.approvals_file([])
        self.refused("RC_NO_VALID_APPROVAL", self.orig_case, apr)
        log = self.audit / rca.REFUSAL_LOG
        first = log.read_text(encoding="utf-8").splitlines()
        self.refused("RC_NO_VALID_APPROVAL", self.orig_case, apr)
        again = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(again[:len(first)], first)                         # append-only
        self.assertEqual(len(again), len(first) + 1)
        rec = json.loads(again[-1])
        self.assertEqual({"seq", "ts", "kind", "case_id", "code", "check", "detail", "prev_hash", "hash"}, set(rec))
        self.assertEqual(rec["kind"], "real_case_package_refused")
        bad = json.loads(again[0])
        bad["code"] = "tampered"
        log.write_text("\n".join([json.dumps(bad)] + again[1:]) + "\n", encoding="utf-8")
        self.assertTrue(guard.verify_log(str(log)))                          # the chain notices an edit


class AfterTheBuild(RealFixture):
    def built(self):
        apr = self.approvals_file([self.approval(self.orig_case)])
        rec = iso.build(self.orig_case, **self.kw(apr))
        return apr, rec, {c: Path(rec["packages"][c]["project_root"]) for c in ("A", "B1")}

    @staticmethod
    def retouch(root: Path, mutate):
        s = read_json(root / iso.SETTINGS_FILE)
        mutate(s)
        iso._write_json(root / iso.SETTINGS_FILE, s)
        man = read_json(root / iso.MANIFEST_FILE)
        iso.write_manifest(root, {k: v["role"] for k, v in man["files"].items()}, man["package_id"])

    def pf(self, root, **kw):
        home = kw.pop("home", None) or (self.tmp / "home")
        home.mkdir(exist_ok=True)
        return {c["check"]: c for c in iso.preflight(root, home=home, managed=(), **kw)["checks"]}

    def test_n15_egress_denies_strict_mcp_and_equal_deny_lists(self):
        apr, rec, r = self.built()
        for dropped in rca.EGRESS_DENY:
            self.retouch(r["A"], lambda s, d=dropped: s["permissions"]["deny"].remove(d))
            self.assertEqual(self.pf(r["A"])["real_case_egress_deny"]["level"], "block", dropped)
            pair = iso.verify_pair(r["A"], r["B1"])
            self.assertEqual(pair["status"], "REFUSED")
            self.assertEqual([c for c in pair["checks"] if c["check"].startswith("real_case_egress_deny")
                              and c["result"] == "refuse"] != [], True)
            self.retouch(r["A"], lambda s, d=dropped: s["permissions"]["deny"].append(d))
        self.assertEqual(self.pf(r["A"])["real_case_egress_deny"]["level"], "ok")
        # the egress sets of A and B1 must be equal even when both still hold the three denies
        self.retouch(r["B1"], lambda s: s["permissions"]["deny"].append("WebFetch(extra)"))
        self.assertNotEqual(iso.verify_pair(r["A"], r["B1"])["status"], "REFUSED")
        with mock.patch.object(iso, "launch_command", lambda root, argv, claude="claude": (["claude"], {})):
            self.assertEqual(self.pf(r["A"])["real_case_strict_mcp"]["level"], "block")
        self.retouch(r["A"], lambda s: s["permissions"]["deny"].__setitem__(
            slice(None), [x for x in s["permissions"]["deny"] if not x.startswith("Read(/")]))
        self.assertEqual(self.pf(r["A"])["real_case_read_denied"]["level"], "block")

    def test_n15b_configured_mcp_servers_block_a_real_case_package_and_only_warn_for_synthetic(self):
        apr, rec, r = self.built()
        home = self.tmp / "home2"
        home.mkdir()
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {"x": {}}}), encoding="utf-8")
        self.assertEqual(self.pf(r["A"], home=home)["mcp_servers"]["level"], "block")
        syn = iso.build(SYN[0], out_root=self.tmp / "pks", config_path=SYN_CONFIG, audit_base=self.tmp / "auds",
                        build_id="ISO-RC-SYN")
        self.assertEqual(self.pf(syn["packages"]["A"]["project_root"], home=home)["mcp_servers"]["level"], "warn")

    def test_n15c_package_and_audit_folders_must_be_owner_only(self):
        apr, rec, r = self.built()
        os.chmod(r["A"].parent, 0o755)
        v = iso.verify_package(r["A"])
        self.assertFalse(v["ok"])
        self.assertTrue(any("owner-only" in p for p in v["problems"]))
        os.chmod(r["A"].parent, 0o700)
        self.assertTrue(iso.verify_package(r["A"])["ok"])

    def test_n16_revoking_after_the_build_blocks_the_launch_and_a_changed_record_fails_the_pair(self):
        apr, rec, r = self.built()
        self.assertEqual(self.pf(r["A"])["real_case_approval"]["level"], "ok")
        e = read_json(apr)["approvals"][0]
        _w(apr, {"schema": rca.SCHEMA, "approvals": [{**e, "revoked": True}]})
        _git(self.apr, "add", "approvals.json")
        _git(self.apr, "commit", "-q", "-m", "revoke")
        for c in ("A", "B1"):
            chk = self.pf(r[c])["real_case_approval"]
            self.assertEqual(chk["level"], "block")
            self.assertIn("revoked", chk["detail"])
            self.assertFalse(iso.preflight(r[c], home=self.tmp / "home", managed=())["ok"])
        pair = iso.verify_pair(r["A"], r["B1"])
        self.assertEqual(pair["status"], "REFUSED")
        # a packaged record edited in place
        _w(apr, {"schema": rca.SCHEMA, "approvals": [e]})
        _git(self.apr, "add", "approvals.json")
        _git(self.apr, "commit", "-q", "-m", "restore")
        self.assertEqual(self.pf(r["A"])["real_case_approval"]["level"], "ok")
        f = r["A"] / rca.PACKAGE_APPROVAL_REL
        f.write_text(f.read_text(encoding="utf-8").replace("APR-FIX-1", "APR-FIX-9"), encoding="utf-8")
        self.assertFalse(iso.verify_package(r["A"])["ok"])
        self.assertEqual(iso.verify_pair(r["A"], r["B1"])["status"], "REFUSED")
        self.assertFalse(iso.preflight(r["A"], home=self.tmp / "home", managed=())["ok"])
        self.assertEqual(self.pf(r["B1"])["real_case_approval"]["level"], "ok")
        # the approval file named at the build is gone: revocation cannot be checked -> block
        os.remove(apr)
        self.assertEqual(self.pf(r["B1"])["real_case_approval"]["level"], "block")


class Regression(unittest.TestCase):
    def test_r_repository_approval_file_holds_no_development_real_case_and_only_researcher_entries(self):
        # It shipped empty; since 2026-12-09 the researcher has added ONE FORMAL entry for the formal case
        # (RD-R3-FORMAL-PACKAGING-20261209). It must still hold no approval for a development real case and every
        # entry must be a researcher's.
        p = ROOT / "configs" / "isolation" / "restricted_real_case_approvals.v1.json"
        self.assertTrue(p.is_file())
        data = read_json(p)
        self.assertEqual(data["schema"], rca.SCHEMA)
        self.assertEqual(rca.load_approvals(), data["approvals"])
        for a in data["approvals"]:
            self.assertEqual(a.get("approver_role"), "researcher")
            if a.get("approval_id") == "APR-DEV-AC-20261215-01":
                # 0.33.0: the ONE researcher-instructed DEVELOPMENT release (RD-R3-DEV3-AC-RA2-20261215): a single
                # condition (A), explicitly not formal, for the AI smart air-conditioner development case only.
                self.assertEqual(a["case_id"], "DEV3_AC_INTERVIEW8_ZIPR2")
                self.assertEqual(a["scope"]["evaluation_mode"], "DEVELOPMENT")
                self.assertIs(a["scope"]["not_formal"], True)
                self.assertEqual(a["scope"]["conditions"], ["A"])
                continue
            if a.get("approval_id") == "APR-DEV-AC-20261215-02":
                # 0.37.0 preparation: the researcher-instructed DEVELOPMENT release of the SAME case for condition B1
                # only (RD-R3-DEV3-AC-B1-20261215): explicitly not formal; same bundle / input hash as the A entry.
                a1 = [x for x in data["approvals"] if x.get("approval_id") == "APR-DEV-AC-20261215-01"][0]
                self.assertEqual(a["case_id"], "DEV3_AC_INTERVIEW8_ZIPR2")
                self.assertEqual(a["scope"]["evaluation_mode"], "DEVELOPMENT")
                self.assertIs(a["scope"]["not_formal"], True)
                self.assertEqual(a["scope"]["conditions"], ["B1"])
                self.assertEqual((a["bundle_sha256"], a["input_hash_expected"]),
                                 (a1["bundle_sha256"], a1["input_hash_expected"]))
                continue
            self.assertEqual((a.get("scope") or {}).get("evaluation_mode"), "FORMAL")
            self.assertNotIn(a.get("case_id"), ("TEST_G_INTERVIEW15", "TEST_G_INTERVIEW15_V2", "DEV2_AC_INTERVIEW8"))
        raw = p.read_text(encoding="utf-8")
        for needle in ("TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8"):
            self.assertNotIn(needle, raw)

    def test_r_a_real_case_without_any_approval_is_still_refused_as_before(self):
        from types import SimpleNamespace
        tmp = Path(tempfile.mkdtemp(prefix="smpf_rc_r_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with mock.patch("smpf_mas.cases.load_case", return_value=SimpleNamespace(
                case_type="real", case_id="REAL_CASE", input_hash="0" * 64)), \
                self.assertRaisesRegex(iso.PackageError, "synthetic fixtures only"):
            iso.build(SYN[0], out_root=tmp / "pk", audit_base=tmp / "audit", build_id="ISO-RC-REAL")
        self.assertFalse((tmp / "pk" / "ISO-RC-REAL").exists())
        # the repository approval file holds no entry for this case (it now holds the researcher's FORMAL entry for
        # the formal case only)
        self.assertEqual([a for a in rca.load_approvals() if a.get("case_id") == "REAL_CASE"], [])

    def test_r_a_synthetic_case_builds_exactly_as_before(self):
        tmp = Path(tempfile.mkdtemp(prefix="smpf_rc_s_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        rec = iso.build(SYN[0], out_root=tmp / "pk", config_path=SYN_CONFIG, audit_base=tmp / "audit",
                        build_id="ISO-RC-SYN")
        self.assertNotIn("real_case_approval", rec)
        for c in ("A", "B1"):
            root = Path(rec["packages"][c]["project_root"])
            self.assertNotIn("real_case_approval", read_json(root / iso.PACKAGE_FILE))
            self.assertFalse((root / rca.PACKAGE_APPROVAL_REL).exists())
            txt = (root / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("synthetic case only, not a formal run package", txt)
            self.assertNotIn("restricted development real-case package", txt)
            self.assertTrue(iso.verify_package(root)["ok"])
            self.assertFalse(Path(rec["packages"][c]["audit_root"]).joinpath("isolation_events.jsonl").exists())
        self.assertFalse((tmp / "audit" / rca.REFUSAL_LOG).exists())
        names = {c["check"] for c in iso.verify_pair(rec["packages"]["A"]["project_root"],
                                                      rec["packages"]["B1"]["project_root"])["checks"]}
        self.assertFalse({n for n in names if n.startswith("real_case")})

    def test_r_the_old_claude_md_text_for_a_synthetic_case_is_unchanged(self):
        txt = iso._claude_md_section("A", "PKG-1", ["smpf-single-llm"], "cases/c", "configs/x.json")
        self.assertIn("Package `PKG-1` · condition **A** · status `DEVELOPMENT_PACKAGE_NOT_FROZEN` — isolation "
                      "acceptance only (T01/T02/T15/T16),\nsynthetic case only, not a formal run package. Everything "
                      "above this line is the researcher's template, verbatim.", txt)


if __name__ == "__main__":
    unittest.main()
