"""FORMAL release of a REAL case into the isolation packages (RD-R3-FORMAL-PACKAGING-20261209).

SYNTHETIC FIXTURES ONLY (the fictional intake-tool output of tests/test_isolation_real_case.py, re-labelled as research
data so the engine reads it as `case_type == "real"`). The repository approval file is not touched by these tests: nothing
here releases anything.

The FORMAL variant of the restricted real-case gate must:
  * refuse every formal build of a synthetic case and every formal build without a valid FORMAL approval entry,
  * accept a build only with a complete signed FORMAL config, a case that is not a development case, a FORMAL approval
    entry (never-used-in-development statement, sealed-baseline hash, researcher role) in committed history,
  * keep the DEVELOPMENT path and the FORMAL path apart (a FORMAL entry never releases a development build and vice
    versa) and
  * keep every other check (flags and verified_by, input hash, clean git tree, provenance) as before.
"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from smpf_mas import rules_r3
from smpf_mas.isolation import package as iso
from smpf_mas.isolation import real_case_approval as rca
from smpf_mas.util import ROOT, read_json

from tests.test_isolation_real_case import DEV_CONFIG, QUOTE, RealFixture, _w

CASE_ID = "SYN-FORMAL-CONV"
BASELINE_SHA = "e" * 64
SOURCE_SHA = "a" * 64


class FormalBase(RealFixture):
    def setUp(self):
        super().setUp()
        # a formal case is NOT in the development-case registry
        _w(self.registry, {"cases": []})

    # ---- fixtures -------------------------------------------------------------------------------
    def conv_case(self, *, verified_by: bool = True, **mut) -> Path:
        """A locally converted bundle: no intake_provenance and no derived_from (as an interview summary converted by
        a script would be)."""
        b = read_json(self.orig_case)
        b.pop("intake_provenance", None)
        b["case_id"] = CASE_ID
        if not verified_by:
            b["integrity_authorization"].pop("verified_by", None)
        for k, v in mut.items():
            b[k] = v
        return _w(self.tmp / "conv" / f"{CASE_ID}.bundle.json", b)

    def formal_cfg(self, name="formal.json", **over) -> Path:
        cfg = read_json(DEV_CONFIG)
        cfg.update(evaluation_mode="FORMAL", formal_evaluation=True, frozen=True, synthetic_test_only=False,
                   technical_freeze={"decision_id": "TF-FIX", "approved_by": "Researcher Fixture",
                                     "approved_at": "2026-12-09"})
        cfg["soc_weights_approval"] = dict(cfg["soc_weights_approval"], approved_by_role="researcher",
                                           provenance="preregistered", parameter_status="formal")
        cfg["ranking_policy_registration"] = dict(cfg["ranking_policy_registration"], registered_by_role="researcher")
        for k, v in over.items():
            if v is None:
                cfg.pop(k, None)
            else:
                cfg[k] = v
        return _w(self.tmp / name, cfg)

    def formal_entry(self, case_file: Path, **over) -> dict:
        e = self.approval(case_file, approval_id="APR-FORMAL-1", decision_id="DEC-FORMAL-1")
        e["scope"] = {"evaluation_mode": "FORMAL", "purpose": "formal experiment", "conditions": ["A", "B1"],
                      "external_ai_processing": "claude_code_subagents_only", "not_formal": False,
                      "never_used_in_development": True}
        e["provenance"] = {"kind": "researcher_confirmed_conversion", "source_file_sha256": SOURCE_SHA}
        e["baseline_seal_sha256"] = BASELINE_SHA
        e.update(over)
        return e

    def fkw(self, apr: Path, **over):
        k = self.kw(apr, config_path=self.formal_cfg(), formal=True, build_id="ISO-FORMAL-1")
        k.update(over)
        return k

    def build_formal(self, case_file=None, entries=None, **over):
        case_file = case_file or self.conv_case()
        apr = self.approvals_file(entries if entries is not None else [self.formal_entry(case_file)])
        return apr, iso.build(case_file, **self.fkw(apr, **over))


class FormalPositive(FormalBase):
    def test_f0_the_fixture_config_is_a_valid_formal_config(self):
        self.assertEqual(rules_r3.config_problems(read_json(self.formal_cfg())), [])

    def test_f1_a_valid_formal_release_builds_a_and_b1(self):
        apr, rec = self.build_formal()
        self.assertEqual(rec["status"], iso.STATUS_FORMAL)
        ra = rec["real_case_approval"]
        self.assertTrue(ra["formal"])
        self.assertEqual(ra["baseline_seal_sha256"], BASELINE_SHA)
        self.assertEqual(ra["scope"]["evaluation_mode"], "FORMAL")
        roots = {c: Path(rec["packages"][c]["project_root"]) for c in ("A", "B1")}
        self.assertEqual((roots["A"] / rca.PACKAGE_APPROVAL_REL).read_bytes(),
                         (roots["B1"] / rca.PACKAGE_APPROVAL_REL).read_bytes())
        for c, root in roots.items():
            ident = read_json(root / iso.PACKAGE_FILE)
            self.assertEqual(ident["status"], iso.STATUS_FORMAL)
            self.assertIs(ident["formal_evaluation"], True)
            self.assertEqual(ident["condition_id"], c)
            self.assertTrue(iso.verify_package(root)["ok"])
            self.assertIn(iso.STATUS_FORMAL, (root / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertNotIn(QUOTE, json.dumps(ident))
        pair = iso.verify_pair(roots["A"], roots["B1"])
        self.assertNotEqual(pair["status"], "REFUSED", [c for c in pair["checks"] if c["result"] == "refuse"])
        fs = [c for c in pair["checks"] if c["check"] == "formal_status"][0]
        self.assertIn("sign-off", fs["detail"])
        # the packaged engine config is the signed FORMAL config, byte for byte
        for root in roots.values():
            cfg = read_json(root / read_json(root / iso.PACKAGE_FILE)["engine_config"])
            self.assertEqual(cfg["evaluation_mode"], "FORMAL")
            self.assertTrue(cfg["technical_freeze"]["decision_id"])

    def test_f2_a_development_build_of_the_same_kind_is_unchanged(self):
        # the DEVELOPMENT path still needs a registered development case, a DEVELOPMENT config and entry
        case = self.orig_case
        _w(self.registry, {"cases": [{"case_id": "SYN-FORM-01", "kind": "authentic_course_interview_derived"}]})
        apr = self.approvals_file([self.approval(case)])
        rec = iso.build(case, **self.kw(apr))
        self.assertEqual(rec["status"], iso.STATUS_DEV)
        for c in ("A", "B1"):
            self.assertIs(read_json(Path(rec["packages"][c]["project_root"]) / iso.PACKAGE_FILE)["formal_evaluation"],
                          False)


class FormalPackagedEngine(FormalBase):
    """The packaged engine must work from INSIDE the package. The first live launch of a formal package failed in
    `start_claude.sh`: the packaged `preflight` read configs/isolation/package_layout.v1.json, which the package did not
    contain (every earlier check ran the repository's engine against the package folder, so the file was always there).
    This test runs `verify` and `preflight` with the PACKAGED engine, cwd = the package root."""

    def run_in_package(self, root: Path, cmd: str):
        import os
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        cp = subprocess.run([sys.executable, "-B", "-m", "smpf_mas", "isolation", cmd, "."], cwd=str(root), env=env,
                            capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, cp.stderr[-800:])
        return json.loads(cp.stdout)

    def test_p1_the_layout_file_ships_in_every_package(self):
        self.assertIn("configs/isolation/package_layout.v1.json", iso.layout()["common_engine"])

    def test_p2_verify_and_preflight_work_inside_a_formal_package(self):
        _, rec = self.build_formal()
        for c in ("A", "B1"):
            root = Path(rec["packages"][c]["project_root"])
            self.assertTrue((root / "configs" / "isolation" / "package_layout.v1.json").is_file())
            v = self.run_in_package(root, "verify")
            self.assertTrue(v["ok"], v)
            pf = self.run_in_package(root, "preflight")
            self.assertEqual([x for x in pf["checks"] if x["level"] == "block"], [], pf)
            # running the packaged engine left nothing behind: the manifest still verifies
            self.assertTrue(iso.verify_package(root)["ok"])

    def test_p3_the_signed_formal_config_is_accepted_by_the_run_schema(self):
        """The second live launch failed at `run`: the experiment-config schema (additionalProperties false) did not list
        technical_freeze, which every FORMAL config must carry. Packaging and `verify` never validated the config
        against the run schema."""
        from smpf_mas import workflow
        cfg = read_json(self.formal_cfg())
        self.assertTrue(cfg["technical_freeze"]["decision_id"])
        workflow.validate_config(cfg)          # raised 'unexpected property technical_freeze' before the fix
        signed = ROOT / "docs" / "formal_prep_20261209" / "signed" / "experiment_config_FORMAL_INPATIENT_SUPPORT_01_SIGNED_20261209.json"
        if signed.is_file():
            workflow.validate_config(read_json(signed))

    def test_p4_a_run_can_be_created_inside_a_formal_package(self):
        """`run` with the packaged engine, from inside the package, with the package's own case and signed config."""
        import os
        import subprocess
        import sys
        _, rec = self.build_formal()
        root = Path(rec["packages"]["A"]["project_root"])
        ident = read_json(root / iso.PACKAGE_FILE)
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        case = next((root / "cases").glob("*.json"))
        cp = subprocess.run([sys.executable, "-B", "-m", "smpf_mas", "run", "--case", str(case.relative_to(root)),
                             "--condition", "A", "--config", ident["engine_config"], "--backend", "claude_code"],
                            cwd=str(root), env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, (cp.stderr or cp.stdout)[-1200:])


class FormalRefusals(FormalBase):
    def refuse_formal(self, code, case_file=None, entries=None, **over):
        case_file = case_file or self.conv_case()
        apr = self.approvals_file(entries if entries is not None else [self.formal_entry(case_file)])
        return self.refused(code, case_file, apr, **{**dict(config_path=self.formal_cfg(), formal=True,
                                                            build_id="ISO-FORMAL-1"), **over})

    def test_n1_the_shipped_approval_file_is_empty_so_every_formal_build_is_refused(self):
        # (the repository file now holds the researcher's own FORMAL entry; this test uses its own empty file)
        case = self.conv_case()
        apr = self.approvals_file([])
        self.refused("RC_NO_VALID_APPROVAL", case, apr, config_path=self.formal_cfg(), formal=True)

    def test_n2_a_synthetic_case_is_never_built_as_a_formal_package(self):
        from tests.helpers import SYN
        with self.assertRaisesRegex(iso.PackageError, "never built as a formal package"):
            iso.build(SYN, **self.kw(self.approvals_file([]), config_path=self.formal_cfg(), formal=True))

    def test_n3_the_config_must_be_a_complete_signed_formal_config(self):
        for name, over in (("mode", {"evaluation_mode": "DEVELOPMENT"}),
                           ("formal_evaluation", {"formal_evaluation": False}),
                           ("frozen", {"frozen": False}),
                           ("synthetic", {"synthetic_test_only": True}),
                           ("technical_freeze", {"technical_freeze": None}),
                           ("empty_freeze", {"technical_freeze": {"decision_id": "", "approved_by": ""}}),
                           ("soc_role", {"soc_weights_approval": dict(read_json(DEV_CONFIG)["soc_weights_approval"])})):
            with self.subTest(name):
                shutil.rmtree(self.audit, ignore_errors=True)
                self.refuse_formal("RC_NOT_FORMAL_CONFIG", config_path=self.formal_cfg(f"c_{name}.json", **over))
        shutil.rmtree(self.audit, ignore_errors=True)
        self.refuse_formal("RC_NOT_FORMAL_CONFIG", config_path=None)

    def test_n4_a_formal_case_must_not_be_a_development_case(self):
        case = self.conv_case()
        _w(self.registry, {"cases": [{"case_id": CASE_ID, "kind": "authentic_course_interview_derived"}]})
        self.refuse_formal("RC_FORMAL_CASE_IN_DEV_REGISTRY", case)

    def test_n5_the_formal_entry_needs_its_own_statements(self):
        case = self.conv_case()
        base = self.formal_entry(case)
        for name, over in (("not_formal", {"scope": {**base["scope"], "not_formal": True}}),
                           ("mode", {"scope": {**base["scope"], "evaluation_mode": "DEVELOPMENT"}}),
                           ("never_used", {"scope": {**base["scope"], "never_used_in_development": False}}),
                           ("baseline_missing", {"baseline_seal_sha256": None}),
                           ("baseline_bad", {"baseline_seal_sha256": "xyz"}),
                           ("role", {"approver_role": "simulated_researcher"}),
                           ("revoked", {"revoked": True})):
            with self.subTest(name):
                shutil.rmtree(self.audit, ignore_errors=True)
                self.refuse_formal("RC_NO_VALID_APPROVAL", case, entries=[self.formal_entry(case, **over)])

    def test_n6_a_converted_bundle_needs_the_approvals_source_provenance(self):
        case = self.conv_case()
        for name, prov in (("no_kind", {"source_file_sha256": SOURCE_SHA}),
                           ("wrong_kind", {"kind": "intake", "source_file_sha256": SOURCE_SHA}),
                           ("no_hash", {"kind": "researcher_confirmed_conversion"}),
                           ("bad_hash", {"kind": "researcher_confirmed_conversion", "source_file_sha256": "zz"})):
            with self.subTest(name):
                shutil.rmtree(self.audit, ignore_errors=True)
                self.refuse_formal("RC_PROVENANCE_CHAIN", case, entries=[self.formal_entry(case, provenance=prov)])

    def test_n7_verified_by_is_no_longer_required(self):
        # 2026-12-12: authorization / ethics verification is researcher-managed outside the system
        case = self.conv_case(verified_by=False)
        _, rec = self.build_formal(case)
        self.assertEqual(rec["status"], iso.STATUS_FORMAL)

    def test_n8_the_bundle_must_match_the_approved_hash_and_the_tree_must_be_clean(self):
        case = self.conv_case()
        entry = self.formal_entry(case)
        apr = self.approvals_file([entry])
        b = read_json(case)
        b["background_scope"]["note"] = "changed after approval"
        _w(case, b)
        self.refused("RC_NO_VALID_APPROVAL", case, apr, config_path=self.formal_cfg(), formal=True)
        shutil.rmtree(self.audit, ignore_errors=True)
        case2 = self.conv_case()
        apr2 = self.approvals_file([self.formal_entry(case2)], commit=False)
        self.refused("RC_APPROVAL_NOT_COMMITTED", case2, apr2, config_path=self.formal_cfg(), formal=True)

    def test_n9_a_development_entry_never_releases_a_formal_build_and_a_formal_entry_never_a_development_one(self):
        case = self.conv_case()
        dev_entry = self.approval(case)
        dev_entry["provenance"] = {"kind": "researcher_confirmed_conversion", "source_file_sha256": SOURCE_SHA}
        self.refuse_formal("RC_NO_VALID_APPROVAL", case, entries=[dev_entry])
        shutil.rmtree(self.audit, ignore_errors=True)
        # a development build with the FORMAL entry: refused (the case is not a development case, and the entry's scope)
        apr = self.approvals_file([self.formal_entry(case)])
        with self.assertRaises(iso.PackageError):
            iso.build(case, **self.kw(apr, build_id="ISO-DEV-X"))
        self.assertFalse(self.out.exists())

    def test_n10_a_formal_release_can_be_revoked_after_the_build(self):
        apr, rec = self.build_formal()
        entry = read_json(apr)["approvals"][0]
        entry["revoked"] = True
        _w(apr, {"schema": rca.SCHEMA, "approvals": [entry]})
        root = Path(rec["packages"]["A"]["project_root"])
        probs = rca.live_problems(read_json(root / iso.PACKAGE_FILE)["real_case_approval"], root)
        self.assertTrue(any("revoked" in p or "changed" in p for p in probs), probs)


if __name__ == "__main__":
    import unittest
    unittest.main()
