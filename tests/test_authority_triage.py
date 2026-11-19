"""T1: authority triage (smpf_mas/authority.py + configs/decision_authority.v1.json). Pure labelling, no LLM."""
import ast
import copy
import json
import re
import unittest
from pathlib import Path

from smpf_mas import authority, csi, rules_v0107
from smpf_mas.agents import backends

ROOT = Path(__file__).resolve().parent.parent
CODE_RX = re.compile(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$")
# modules that raise gate-report issue codes (quality.py makes the issues; the others supply codes to it)
ISSUE_SOURCES = ["smpf_mas/agents/quality.py", "smpf_mas/workflow.py", "smpf_mas/g2_targeted.py",
                 "smpf_mas/adjudication.py", "smpf_mas/g2_adjudication.py"]
# codes built from a variable in quality._status_issues / the semantic-QC wrapper
STATUS_KINDS = ["NEED", "REQUIREMENT", "SOC"]


def _tree(rel):
    return ast.parse((ROOT / rel).read_text(encoding="utf-8"))


def source_codes() -> set[str]:
    out = set()
    for rel in ISSUE_SOURCES:
        for n in ast.walk(_tree(rel)):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and CODE_RX.match(n.value):
                out.add(n.value)
    for k in STATUS_KINDS:
        out |= {f"{k}_ABSTAIN", f"{k}_NEEDS_REVIEW"}
    out |= {f"SEMANTIC_QC_{c}" for c in backends.SEMANTIC_QC_CODES}
    out |= set(rules_v0107.ISSUE_CODES)  # 0.6.0: codes of the handbook v0.10.7 checks (declared list)
    out |= set(csi.ISSUE_CODES)  # 0.8.0: codes of the CSI-0.1 checks (declared list)
    return out


def literal_code_severity_pairs() -> set[tuple[str, str]]:
    """(code, severity) of every make_issue(gate, "CODE", "severity", ...) call with two literals."""
    pairs = set()
    for n in ast.walk(_tree("smpf_mas/agents/quality.py")):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "make_issue" and len(n.args) >= 3 \
                and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in n.args[1:3]):
            pairs.add((n.args[1].value, n.args[2].value))
    return pairs


def issue(code, severity="escalate", **kw):
    return dict({"issue_id": "i1", "code": code, "severity": severity, "subject": "DR01", "waivable": False,
                 "requires_input": None, "resolution": "open", "evidence_ids": ["E01"], "message": "m"}, **kw)


class TestCoverage(unittest.TestCase):
    def test_every_engine_code_has_an_explicit_rule(self):
        known = authority.known_codes()
        missing = sorted(source_codes() - known)
        self.assertEqual(missing, [], f"codes raised by the engine but absent from the table: {missing}")

    def test_every_literal_code_severity_pair_matches_an_explicit_rule(self):
        pairs = literal_code_severity_pairs()
        self.assertGreater(len(pairs), 60)
        bad = sorted(p for p in pairs if authority.triage(issue(*p))["rule_id"] in ("DEFAULT-L3", "INFO-GENERIC"))
        self.assertEqual(bad, [], f"code/severity pairs that fall to the default: {bad}")

    def test_scan_sees_the_known_dynamic_codes(self):
        s = source_codes()
        for c in ("SOC_ABSTAIN", "NEED_NEEDS_REVIEW", "SEMANTIC_QC_NOT_PERFORMED", "SEMANTIC_QC_OTHER",
                  "UNADJUDICATED_DR_REMOVED", "SECONDARY_TAGS_UNSTABLE"):
            self.assertIn(c, s)


class TestRules(unittest.TestCase):
    def test_unknown_code_is_l3(self):
        for sev in ("return", "escalate", "blocked", "abstain"):
            r = authority.triage(issue("A_CODE_THAT_DOES_NOT_EXIST", sev))
            self.assertEqual((r["level"], r["rule_id"]), ("L3", "DEFAULT-L3"))

    def test_info_is_not_graded(self):
        self.assertIsNone(authority.triage(issue("EVIDENCE_EXCLUDED", "info"))["level"])
        self.assertIsNone(authority.triage(issue("SOMETHING_NEW", "info"))["level"])      # unknown but info
        self.assertEqual(authority.triage(issue("SOMETHING_NEW", "info"))["rule_id"], "INFO-GENERIC")

    def test_severity_decides_for_schema_invalid(self):
        self.assertEqual(authority.triage(issue("SCHEMA_INVALID", "return"))["level"], "L1")
        self.assertEqual(authority.triage(issue("SCHEMA_INVALID", "blocked"))["level"], "L3")

    def test_known_assignments(self):
        expect = {
            ("DUPLICATE_ID", "return"): "L1", ("SEMANTIC_QC_NOT_PERFORMED", "escalate"): "L1", ("CALC_STALE", "blocked"): "L1",
            ("AGENT_SELF_APPROVAL", "return"): "L1", ("UNADJUDICATED_DR_REMOVED", "return"): "L1",
            ("NEED_NEEDS_REVIEW", "escalate"): "L2", ("AGENT_REPORTED_CONFLICT", "escalate"): "L2",
            ("SEMANTIC_QC_VAGUE_REQUIREMENT", "escalate"): "L2", ("ROOF_NEEDS_REVIEW", "escalate"): "L2",
            ("SOC_ABSTAIN", "escalate"): "L3", ("SOC_WEIGHTS_NOT_APPROVED", "blocked"): "L3",
            ("IMPORTANCE_MISSING", "blocked"): "L3", ("METHOD_SELECTION_REQUIRED", "escalate"): "L3",
            ("SEMANTIC_QC_OTHER", "escalate"): "L3", ("SOC_CANDIDATE_APPROVAL", "escalate"): "L3",
        }
        for (code, sev), lvl in expect.items():
            self.assertEqual(authority.triage(issue(code, sev))["level"], lvl, code)

    def test_semantic_not_performed_and_other_semantic_findings_differ(self):
        self.assertEqual(authority.triage(issue("SEMANTIC_QC_NOT_PERFORMED"))["level"], "L1")
        self.assertEqual(authority.triage(issue("SEMANTIC_QC_COMPOUND_NEED"))["level"], "L2")

    def test_code_with_a_severity_it_never_has_is_not_silently_l1(self):
        # DUPLICATE_ID is L1 only at severity 'return'; at any other severity it goes up
        self.assertEqual(authority.triage(issue("DUPLICATE_ID", "blocked"))["level"], "L3")
        self.assertEqual(authority.triage(issue("SEMANTIC_QC_NOT_PERFORMED", "blocked"))["level"], "L3")

    def test_output_shape(self):
        r = authority.triage(issue("NEED_NEEDS_REVIEW"))
        self.assertEqual(set(r), {"level", "rule_id", "basis"})
        self.assertTrue(r["basis"])


class TestPurity(unittest.TestCase):
    def test_does_not_mutate_input(self):
        for code, sev in sorted(literal_code_severity_pairs())[:80]:
            i = issue(code, sev)
            before = copy.deepcopy(i)
            authority.triage(i)
            self.assertEqual(i, before)
        batch = [issue("DUPLICATE_ID", "return", issue_id="a"), issue("SOC_ABSTAIN", issue_id="b")]
        before = copy.deepcopy(batch)
        authority.triage_all(batch)
        self.assertEqual(batch, before)

    def test_deterministic(self):
        i = issue("ROOF_NEEDS_REVIEW")
        self.assertEqual(authority.triage(i), authority.triage(copy.deepcopy(i)))
        self.assertEqual(authority.triage_all([i]), authority.triage_all([i]))

    def test_table_copy_cannot_poison_the_cache(self):
        t = authority.load_table()
        t["rules"].clear()
        self.assertTrue(authority.load_table()["rules"])

    def test_triage_all_keeps_ids_and_order(self):
        batch = [issue("DUPLICATE_ID", "return", issue_id="a"), issue("SOC_ABSTAIN", issue_id="b"),
                 issue("EVIDENCE_EXCLUDED", "info", issue_id="c")]
        out = authority.triage_all(batch)
        self.assertEqual([o["issue_id"] for o in out], ["a", "b", "c"])
        self.assertEqual([o["level"] for o in out], ["L1", "L3", None])

    def test_does_not_import_agents_or_network(self):
        src = (ROOT / "smpf_mas/authority.py").read_text(encoding="utf-8")
        for bad in ("anthropic", "openai", "requests", "urllib.request", "http.client", "subprocess", "agents"):
            self.assertNotIn(f"import {bad}", src)
            self.assertNotIn(f"from {bad}", src)


class TestL1Boundary(unittest.TestCase):
    """(e) no L1 rule touches relation values, strengths, scores, weights, k_i, classification or DR/UR text."""
    FORBIDDEN_IN_L1 = ("WEIGHT", "IMPORTANCE_MISSING", "SOC_ABSTAIN", "SOC_RATING", "SOC_CANDIDATE", "SOC_NEEDS", "CLASSIFICATION",
                       "RELATION_NOT_EVALUATED", "NEEDS_REVIEW", "ALPHA_BETA", "METHOD", "MINMAX", "RELATION_DOUBT",
                       "SEMANTIC_QC_")

    def setUp(self):
        self.table = authority.load_table()
        self.l1 = [r for r in self.table["rules"] if r["level"] == "L1"]

    def test_l1_rules_declare_no_modification_and_an_allowed_action(self):
        self.assertTrue(self.l1)
        for r in self.l1:
            self.assertEqual(r["modifies"], [], r["rule_id"])
            self.assertIn(r["scope"], self.table["l1_allowed_scopes"], r["rule_id"])
            self.assertIn(r["auto_action"], self.table["l1_allowed_auto_actions"], r["rule_id"])

    def test_no_l1_code_names_a_research_value(self):
        for r in self.l1:
            for c in r["codes"]:
                if c == "SEMANTIC_QC_NOT_PERFORMED":      # the only L1 semantic-QC code: re-run of the same QC, no finding
                    self.assertEqual(r["auto_action"], "rerun_same_qc")
                    continue
                for bad in self.FORBIDDEN_IN_L1:
                    self.assertNotIn(bad, c, f"{r['rule_id']}: {c}")

    def test_no_semantic_finding_is_l1(self):
        for r in self.table["rules"]:
            for c in r["codes"]:
                if c.startswith("SEMANTIC_QC_") and c != "SEMANTIC_QC_NOT_PERFORMED":
                    self.assertNotEqual(r["level"], "L1", c)

    def test_l1_rules_are_limited_to_non_escalated_severities_per_code(self):
        for r in self.l1:
            self.assertTrue(r["severity"])
            self.assertTrue(set(r["severity"]) <= {"return", "escalate", "blocked"})

    def test_l3_researcher_items_are_never_l1_or_l2(self):
        for code, sev in (("SOC_ABSTAIN", "escalate"), ("SOC_RATING_MISSING", "escalate"), ("SOC_WEIGHTS_NOT_APPROVED", "blocked"),
                          ("SOC_EXCLUDED_REQUIRES_G2_REVISION", "escalate"), ("ALPHA_BETA_NOT_APPROVED", "blocked"),
                          ("METHOD_SELECTION_REQUIRED", "escalate"), ("FINAL_SELECTION_MISSING", "blocked"),
                          ("SYSTEM_SELECTED_METHOD", "blocked"), ("MINMAX_UNDEFINED", "escalate"),
                          ("RELATION_NOT_EVALUATED", "escalate"), ("IMPORTANCE_MISSING", "blocked"),
                          ("UR_REMOVAL_MISMATCH", "blocked"), ("REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL", "escalate"),
                          ("SOC_APPROVAL_POLICY_NOT_APPROVED", "blocked"), ("MANDATORY_REVIEW_ACK", "escalate"),
                          ("EVIDENCE_NOT_FOUND", "blocked"), ("EVIDENCE_NOT_AUTHORIZED", "blocked"),
                          ("UPSTREAM_CHANGED_AFTER_GATE", "blocked"), ("INTEGRITY_MISMATCH", "blocked")):
            self.assertEqual(authority.triage(issue(code, sev))["level"], "L3", code)


class TestTableValidation(unittest.TestCase):
    def _bad(self, mutate):
        t = authority.load_table()
        mutate(t)
        with self.assertRaises(authority.AuthorityTableError):
            authority._validate(t)

    def test_rejects_a_non_l3_default(self):
        self._bad(lambda t: t["default"].update(level="L1"))

    def test_rejects_l1_that_modifies_content(self):
        def m(t):
            next(r for r in t["rules"] if r["level"] == "L1")["modifies"] = ["relation_strength"]
        self._bad(m)

    def test_rejects_l1_with_unlisted_scope(self):
        def m(t):
            next(r for r in t["rules"] if r["level"] == "L1")["scope"] = "relation_values"
        self._bad(m)

    def test_rejects_duplicate_rule_ids(self):
        def m(t):
            t["rules"][1]["rule_id"] = t["rules"][0]["rule_id"]
        self._bad(m)

    def test_rejects_ungraded_rule_with_non_info_severity(self):
        def m(t):
            next(r for r in t["rules"] if r["level"] is None)["severity"] = ["escalate"]
        self._bad(m)

    def test_no_code_is_listed_in_two_rules_with_overlapping_severity(self):
        seen = {}
        for r in authority.load_table()["rules"]:
            for c in r["codes"]:
                for s in r.get("severity") or ["*"]:
                    key = (c, s)
                    self.assertNotIn(key, seen, f"{key} in {seen.get(key)} and {r['rule_id']}")
                    seen[key] = r["rule_id"]

    def test_table_file_is_valid_json_with_version(self):
        t = json.loads((ROOT / "configs/decision_authority.v1.json").read_text(encoding="utf-8"))
        self.assertEqual(t["version"], "decision_authority.v1")


if __name__ == "__main__":
    unittest.main()
