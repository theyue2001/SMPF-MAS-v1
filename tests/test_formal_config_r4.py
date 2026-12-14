"""R4 formal-config proposal with the registered rating policy (RD-R3-RATING-POLICY-20261212). Read-only checks:
nothing here signs, builds or starts anything."""
import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from smpf_mas.isolation import package as iso
from smpf_mas.util import read_json
from tools import r3_formal_config_check as chk

from tests.test_formal_packaging import FormalBase

ROOT = Path(__file__).resolve().parents[1]
PREP = ROOT / "docs" / "formal_prep_20261209"
R4 = ROOT / "docs" / "formal_prep_20261214" / "experiment_config_FORMAL_INPATIENT_SUPPORT_01_R4_READY_TO_SIGN.json"
READY = PREP / "ready_to_sign" / "experiment_config_FORMAL_INPATIENT_SUPPORT_01_READY_TO_SIGN.json"
SIGNED_R3 = PREP / "signed" / "experiment_config_FORMAL_INPATIENT_SUPPORT_01_SIGNED_20261209.json"
SIGNED_R4 = ROOT / "docs" / "formal_prep_20261214" / "signed" / "experiment_config_FORMAL_INPATIENT_SUPPORT_01_R4_SIGNED_20261214.json"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


class R4Proposal(unittest.TestCase):
    def test_proposal_passes_every_pre_signing_check(self):
        rep = chk.check(load(R4), base=load(READY))
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["differs_from_base"], ["config_id", "description", "rating_input_mode", "rating_release_policy"])

    def test_proposal_is_unsigned_and_unreleased(self):
        cfg = load(R4)
        self.assertFalse(cfg["frozen"])
        self.assertFalse(cfg["formal_evaluation"])
        self.assertEqual(cfg["evaluation_mode"], "DEVELOPMENT")
        self.assertEqual(cfg["technical_freeze"], {"decision_id": "", "approved_by": "", "approved_at": ""})
        self.assertFalse(chk.check(cfg)["currently_signed"])

    def test_registered_policy_values_are_exactly_the_registered_ones(self):
        self.assertEqual(load(R4)["rating_release_policy"], {
            "min_valid_responses": 5, "expected_raters": 5, "status": "RESEARCHER_APPROVED",
            "approval_ref": "RD-R3-RATING-POLICY-20261212", "disagreement_criteria": None})
        self.assertEqual(load(R4)["rating_input_mode"], "independent_mean_v1")

    def test_the_committed_r3_signed_config_has_no_rating_policy_and_is_refused_by_the_check(self):
        rep = chk.check(load(SIGNED_R3))
        self.assertTrue(rep["currently_signed"])
        self.assertFalse(rep["checks"]["registered_rating_policy"]["ok"])

    def test_signed_r4_differs_from_the_proposal_only_in_the_four_signing_keys(self):
        """RD-R3-FORMAL-START-R4-20261214: the transcribed signed copy changes nothing but the signing fields."""
        rep = chk.check(load(SIGNED_R4), base=load(R4))
        self.assertTrue(rep["ok"], rep)
        self.assertTrue(rep["currently_signed"])
        self.assertEqual(rep["differs_from_base"], ["evaluation_mode", "formal_evaluation", "frozen", "technical_freeze"])
        cfg = load(SIGNED_R4)
        self.assertEqual(cfg["technical_freeze"]["decision_id"], "RD-R3-FORMAL-START-R4-20261214")
        self.assertEqual(cfg["technical_freeze"]["approved_at"], "2026-12-14")
        self.assertEqual(cfg["rating_release_policy"], load(R4)["rating_release_policy"])
        self.assertEqual(cfg["config_id"], "SMPF-FORMAL_INPATIENT_SUPPORT_01-v2")

    def test_the_check_refuses_a_wrong_policy(self):
        base = load(R4)
        for name, mut in {
            "proposed_status": lambda c: c["rating_release_policy"].update(status="PROPOSED_PENDING_RESEARCHER_APPROVAL"),
            "other_decision_id": lambda c: c["rating_release_policy"].update(approval_ref="RD-SOMETHING-ELSE"),
            "no_approval_ref": lambda c: c["rating_release_policy"].update(approval_ref=None),
            "invented_disagreement_threshold": lambda c: c["rating_release_policy"].update(
                disagreement_criteria={"max_sd": 1.0}),
            "consensus_mode": lambda c: c.pop("rating_input_mode"),
        }.items():
            cfg = copy.deepcopy(base)
            mut(cfg)
            self.assertFalse(chk.check(cfg)["checks"]["registered_rating_policy"]["ok"], name)


REGISTERED_POLICY = {"min_valid_responses": 5, "expected_raters": 5, "status": "RESEARCHER_APPROVED",
                     "approval_ref": "RD-R3-RATING-POLICY-20261212", "disagreement_criteria": None}


class R4PackagedEngine(FormalBase):
    """SYNTHETIC fixture only (the same one as tests/test_formal_packaging.py). A FORMAL package built with a config that
    carries the independent-rating fields must ship an engine that understands them and must let a run be created
    inside it, for A and for B1. The first two live launches of earlier packages failed exactly at this kind of seam
    (RD-R3-PACKAGE-LAYOUT-FIX / RD-R3-CONFIG-SCHEMA-FIX), so this is checked before any live launch."""

    def in_package(self, root: Path, *args):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        cp = subprocess.run([sys.executable, "-B", "-m", "smpf_mas", *args], cwd=str(root), env=env,
                            capture_output=True, text=True, timeout=300)
        self.assertEqual(cp.returncode, 0, (cp.stderr or cp.stdout)[-1200:])
        return cp.stdout

    def test_r4_shaped_formal_package_builds_verifies_and_creates_a_run_for_a_and_b1(self):
        cfg_path = self.formal_cfg("formal_r4.json", rating_input_mode="independent_mean_v1",
                                   rating_release_policy=REGISTERED_POLICY)
        _, rec = self.build_formal(config_path=cfg_path)
        self.assertEqual(rec["status"], iso.STATUS_FORMAL)
        for cond in ("A", "B1"):
            root = Path(rec["packages"][cond]["project_root"])
            self.assertTrue((root / "smpf_mas" / "rating_input.py").is_file(), "the packaged engine lacks rating_input.py")
            ident = read_json(root / iso.PACKAGE_FILE)
            packaged_cfg = read_json(root / ident["engine_config"])
            self.assertEqual(packaged_cfg["rating_release_policy"], REGISTERED_POLICY)
            self.assertEqual(packaged_cfg["rating_input_mode"], "independent_mean_v1")
            self.assertTrue(json.loads(self.in_package(root, "isolation", "verify", "."))["ok"])
            pf = json.loads(self.in_package(root, "isolation", "preflight", "."))
            self.assertEqual([x for x in pf["checks"] if x["level"] == "block"], [], pf)
            case = next((root / "cases").glob("*.json"))
            self.in_package(root, "run", "--case", str(case.relative_to(root)), "--condition", cond,
                            "--config", ident["engine_config"], "--backend", "claude_code")
            runs = list((root / "runs").rglob("run.json"))
            self.assertEqual(len(runs), 1, runs)
            stored = read_json(runs[0])["config"]
            self.assertEqual(stored["evaluation_mode"], "FORMAL")
            self.assertEqual(stored["rating_input_mode"], "independent_mean_v1")
            self.assertEqual(stored["rating_release_policy"], REGISTERED_POLICY)
            self.assertTrue(iso.verify_package(root)["ok"], "creating the run changed the frozen package")


if __name__ == "__main__":
    unittest.main()
