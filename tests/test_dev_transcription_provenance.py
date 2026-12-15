"""0.33.0: a DEVELOPMENT-only provenance kind for a case the development side transcribed from the researcher's
designated source (RD-R3-DEV3-AC-RA2-20261215), and `isolation build --conditions A`.

SYNTHETIC FIXTURES ONLY (the fictional bundle of tests/test_isolation_real_case.py, re-labelled as research data).

The kind is accepted for a DEVELOPMENT build only. A FORMAL build, a missing / malformed source hash, a wrong kind, an
unregistered case, a changed case file or an approval whose scope does not cover the requested conditions are all
refused exactly as before.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from smpf_mas.isolation import package as iso
from smpf_mas.isolation import real_case_approval as rca
from smpf_mas.util import read_json

from tests.test_formal_packaging import CASE_ID, FormalBase
from tests.test_isolation_real_case import _w

ZIP_SHA = "b" * 64


class DevTranscription(FormalBase):
    def setUp(self):
        super().setUp()
        # a development case IS in the development-case registry
        _w(self.registry, {"cases": [{"case_id": CASE_ID, "kind": "interview_derived_intake"}]})

    def entry(self, case_file: Path, conditions=("A",), **prov_over) -> dict:
        e = self.approval(case_file)
        e["provenance"] = {"kind": rca.DEV_TRANSCRIPTION_KIND, "source_zip_sha256": ZIP_SHA, **prov_over}
        e["scope"] = dict(e["scope"], conditions=list(conditions))
        return e

    def test_t1_a_development_build_of_one_condition_is_released(self):
        case = self.conv_case()
        apr = self.approvals_file([self.entry(case)])
        rec = iso.build(case, **self.kw(apr), conditions=("A",))
        self.assertEqual(rec["status"], iso.STATUS_DEV)
        self.assertEqual(sorted(rec["packages"]), ["A"])
        root = Path(rec["packages"]["A"]["project_root"])
        self.assertIs(read_json(root / iso.PACKAGE_FILE)["formal_evaluation"], False)
        self.assertTrue(iso.verify_package(root)["ok"])

    def test_t2_the_kind_never_releases_a_formal_build(self):
        case = self.conv_case()
        e = self.entry(case, conditions=("A", "B1"))
        e["scope"] = dict(e["scope"], evaluation_mode="FORMAL", not_formal=False, never_used_in_development=True)
        e["baseline_seal_sha256"] = "e" * 64
        apr = self.approvals_file([e])
        shutil.rmtree(self.audit, ignore_errors=True)
        with self.assertRaises(iso.PackageError):
            iso.build(case, **self.fkw(apr))
        self.assertFalse(self.out.exists())

    def test_t3_a_wrong_kind_or_a_bad_source_hash_is_refused(self):
        case = self.conv_case()
        for name, prov in (("no_hash", {"kind": rca.DEV_TRANSCRIPTION_KIND}),
                           ("bad_hash", {"kind": rca.DEV_TRANSCRIPTION_KIND, "source_zip_sha256": "zz"}),
                           ("other_kind", {"kind": "intake", "source_zip_sha256": ZIP_SHA})):
            with self.subTest(name):
                shutil.rmtree(self.audit, ignore_errors=True)
                e = self.entry(case)
                e["provenance"] = prov
                apr = self.approvals_file([e])
                self.refused("RC_PROVENANCE_CHAIN", case, apr, conditions=("A",))

    def test_t4_the_scope_must_cover_the_requested_conditions(self):
        case = self.conv_case()
        apr = self.approvals_file([self.entry(case, conditions=("A",))])
        msg = self.refused("RC_NO_VALID_APPROVAL", case, apr)      # the default build asks for A and B1
        self.assertIn("does not cover", msg)

    def test_t5_the_approval_stays_bound_to_the_case_file_and_the_registry(self):
        case = self.conv_case()
        apr = self.approvals_file([self.entry(case)])
        b = read_json(case)
        b["background_scope"]["note"] = "changed after approval"
        _w(case, b)
        self.refused("RC_NO_VALID_APPROVAL", case, apr, conditions=("A",))
        shutil.rmtree(self.audit, ignore_errors=True)
        case2 = self.conv_case()
        apr2 = self.approvals_file([self.entry(case2)])
        _w(self.registry, {"cases": []})
        self.refused("RC_NOT_REGISTERED_DEV_CASE", case2, apr2, conditions=("A",))

    def test_t6_the_cli_builds_the_pair_by_default_and_one_condition_on_request(self):
        from smpf_mas import cli
        parser = cli.build_parser()
        base = ["isolation", "build", "--case", "x.json"]
        self.assertEqual(parser.parse_args(base).conditions, "A,B1")
        self.assertEqual(parser.parse_args(base + ["--conditions", "A"]).conditions, "A")


if __name__ == "__main__":
    import unittest
    unittest.main()
