"""Isolated verification of the SOC-PROTO v0.3.1-candidate package (provisional; ONE isolated D3-B pilot; round 42).

Groups: v0.3 untouched, ladder equivalence with v0.3, R2-B ladder behaviour, legacy-output equivalence, checker rules
(R-EFUNC, R-R2B-CITE, R-R2B-DEMAND, R-CHECKED-AUDIT and the inherited rules), the final instruction file, the protocol
JSON, pure code, the delta document. No LLM, no engine write, no run write. Live files are only read; tests that need
them skip when they are absent. Nothing here approves, validates or freezes anything.

Run:  python -B -m unittest discover -s pilot/soc_proto_v0.3.1_candidate/tests -t pilot/soc_proto_v0.3.1_candidate
"""
import ast
import glob
import hashlib
import importlib.util
import itertools
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
V01 = os.path.join(PILOT, "soc_proto_v0.1")
V02 = os.path.join(PILOT, "soc_proto_v0.2_proposal")
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")
R41 = os.path.join(PILOT, "soc_decision_r41")
sys.path.insert(0, PKG)
import check_v031 as chk  # noqa: E402
import ladder_v031 as lad  # noqa: E402

LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
LEGACY = {"C a1": ("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"),
          "D a1": ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"),
          "D a2": ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json")}
TF = (False, True)
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
NOTES_PATH = os.path.join(PKG, "D3B_revision_notes_v0.3.1.txt")
PROTOCOL_PATH = os.path.join(PKG, "protocol_v0.3.1_candidate.json")
DELTA_PATH = os.path.join(PKG, "PROTOCOL_v0.3.1_candidate_DELTA.md")

# The five round-42 provisional decisions, verbatim from the researcher's message.
ROUND42 = {
    "R1": "Retain the existing approved rating anchors without introducing new requirements.",
    "R2": "Adopt option B as a provisional interpretation for the isolated pilot. Information, instructions, system status, and guidance "
          "may support manageability when their functions demonstrably help users access or manage relevant resources. Do not automatically "
          "award manageability scores merely because information is presented.",
    "R3": "Apply R3.1 and R3.2 where they clarify existing SOP provisions. Treat R3.3 as a pilot audit recommendation, not a new mandatory "
          "abstention threshold.",
    "DR09": "Keep unresolved. Do not assign an unsupported meaningfulness score.",
    "D3-B": "Authorize exactly one isolated pilot execution using the candidate protocol. Do not modify live Cases C, D, or E.",
}
NEW_RULES = {"R-EFUNC", "R-R2B-CITE", "R-R2B-DEMAND", "R-CHECKED-AUDIT"}


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def rt(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sha(path):
    return hashlib.sha256(rb(path)).hexdigest()


def load_module(name, path):
    """Executes a module from a path under a unique name, restoring sys.path afterwards (v0.3 'ladder' must not collide)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    sys.path.insert(0, os.path.dirname(path))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved
    return mod


chk03 = load_module("check_v03_ref", os.path.join(V03, "check_v03.py"))
lad03 = chk03.ladder
P = jl(PROTOCOL_PATH)


def legacy_output(name):
    case, pattern = LEGACY[name]
    files = glob.glob(LIVE + pattern)
    if not files:
        raise unittest.SkipTest("live file absent")
    return case, jl(files[0])


# ---------------------------------------------------------------------------------------------------------------------
# attribute grids (all boolean attributes; main and types in [], [a], [a, b])
def c_attrs(**k):
    base = {"main": [], "e": False, "central": False, "verified": False, "open_dep": False, "hyp_only": False, "u_ids": [],
            "core_specific": True, "checked_all": True, "abstain_reason": None}
    base.update(k)
    return base


def m_attrs(**k):
    base = {"types": [], "auto_d": False, "e": False, "narrow": False, "verified": False, "open_dep": False, "hyp_only": False,
            "u_ids": [], "core_specific": True, "checked_all": True, "abstain_reason": None}
    base.update(k)
    return base


def c_grid():
    for main in ([], ["a"], ["a", "b"]):
        for e, c, v, o, h, u, cs, ca, ab in itertools.product(TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF, (None, "vague_text")):
            yield c_attrs(main=main, e=e, central=c, verified=v, open_dep=o, hyp_only=h, u_ids=u, core_specific=cs, checked_all=ca,
                          abstain_reason=ab)


def m_grid():
    for types in ([], ["a"], ["a", "b"]):
        for auto, e, nar, v, o, h, u, cs, ca, ab in itertools.product(TF, TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF, (None, "vague_text")):
            yield m_attrs(types=types, auto_d=auto, e=e, narrow=nar, verified=v, open_dep=o, hyp_only=h, u_ids=u, core_specific=cs,
                          checked_all=ca, abstain_reason=ab)


def me_grid():
    for tier, link, v, o, adj in itertools.product((None, "none", "S", "L", "C"), (None, "R", "E", "P", "M", "X", "Z"), TF, TF, TF):
        yield {"tier": tier, "link": link, "verified": v, "open_dep": o, "adjudicated": adj}


def norm_reason(reason):
    """The only wording change of the ladder: 'access_resource_only' became 'resource_only' (same level 3)."""
    return "resource_only" if reason == "access_resource_only" else reason


# ---------------------------------------------------------------------------------------------------------------------
# synthetic outputs: a rater who follows the v0.3.1 ladder exactly on the analyst coding
ABSTAIN_REASON = {"hypothesis_only": "hypothesis_only", "absence_not_documented": "absence_not_documented",
                  "no_goal_evidence_or_object_mismatch": "no_goal_value", "partial_link_needs_resolution": "needs_resolution",
                  "conflict_needs_resolution": "unresolved_conflict", "context_only_needs_adjudication": "needs_adjudication"}


def tag_c(a, lv, ids, checked=True):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    t = "[SOC-C basis=%s ev=%s main=%s central=%d verified=%d open=%d e=%d hyp=%d" % (
        basis, ",".join(ids), "".join(a["main"]) or "-", a["central"], a["verified"], a["open_dep"], a["e"], a["hyp_only"])
    return t + (" checked=abcfe]" if basis == "N" and checked else "]")


def tag_m(a, lv, ids, checked=True, efunc=None):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    ef = efunc or ("access" if a["e"] else "none")
    t = "[SOC-M basis=%s ev=%s types=%s narrow=%d verified=%d open=%d e=%d efunc=%s auto=%d hyp=%d" % (
        basis, ",".join(ids), "".join(a["types"]) or "-", a["narrow"], a["verified"], a["open_dep"], a["e"], ef, a["auto_d"], a["hyp_only"])
    return t + (" checked=abcdeA]" if basis == "N" and checked else "]")


def ideal_output(case="C", checked=True):
    """What a rater who follows the candidate ladder exactly on the analyst coding would return (synthetic)."""
    coding, cfg, adjs = chk.load_coding(case), chk.load_cfg(case), chk.load_adjudications()
    asm = []
    for rid in coding["drs"]:
        ratings, tags = {}, []
        for dim in DIMS:
            a = chk.attrs_from_coding(coding, cfg, rid, dim, adjs, case)
            lv, why = lad.level(dim, a)
            s = SHORT[dim]
            if lv is None:
                ratings[dim] = None
                tags.append("[SOC-%s abstain reason=%s]" % (s, ABSTAIN_REASON.get(why, "other")))
                continue
            ratings[dim] = lv
            if dim == "meaningfulness":
                goal = cfg["drs"][rid]["own_goal_evidence"] or cfg["drs"][rid]["goal_evidence_own_or_linked"]
                tags.append("[SOC-Me basis=U ev=%s tier=%s link=%s verified=%d open=%d adj=none]" % (
                    ",".join(goal), a["tier"], a["link"], a["verified"], a["open_dep"]))
                continue
            ids = a.get("u_ids") or cfg["drs"][rid]["evidence_ids"][:1]
            tags.append(tag_c(a, lv, ids, checked) if dim == "comprehensibility" else tag_m(a, lv, ids, checked))
        asm.append({"case_id": cfg["case_id"], "requirement_id": rid, "evidence_ids": list(cfg["drs"][rid]["evidence_ids"]),
                    "ratings": ratings, "status": "abstain" if any(v is None for v in ratings.values()) else "proposed",
                    "system_level_rationale": " ".join(tags)})
    return {"case_id": cfg["case_id"], "uncertainties": [], "conflicts": [], "status": "needs_review", "assessments": asm}


def asm_of(out, rid):
    return next(a for a in out["assessments"] if a["requirement_id"] == rid)


def set_tag(out, rid, short, new_tag):
    """Replaces the [SOC-<short> ...] tag of one DR."""
    a = asm_of(out, rid)
    m = re.search(r"\[SOC-%s\s[^\]]*\]" % short, a["system_level_rationale"])
    assert m, (rid, short)
    a["system_level_rationale"] = a["system_level_rationale"][:m.start()] + new_tag + a["system_level_rationale"][m.end():]


def set_rating(out, rid, dim, value):
    a = asm_of(out, rid)
    a["ratings"][dim] = value
    a["status"] = "abstain" if any(v is None for v in a["ratings"].values()) else "proposed"


def tag_of(out, rid, short):
    return re.search(r"\[SOC-%s\s[^\]]*\]" % short, asm_of(out, rid)["system_level_rationale"]).group(0)


def fails(findings):
    return [f for f in findings if f["level"] == "fail"]


def has(findings, rule, level=None, dr=None, dim=None):
    return any(f["rule"] == rule and (level is None or f["level"] == level) and (dr is None or f["dr"] == dr)
               and (dim is None or f["dim"] == dim) for f in findings)


# ---------------------------------------------------------------------------------------------------------------------
class TestV03Untouched(unittest.TestCase):
    def test_v03_manifest_hashes_match_all_17_files(self):
        m = jl(os.path.join(V03, "MANIFEST_v03.json"))
        self.assertEqual(len(m["files"]), 17)
        for rel, h in m["files"].items():
            self.assertEqual(sha(os.path.join(V03, rel)), h, rel)
        for k in ("validated", "frozen", "applied_to_live_cases", "d3_authorized", "refinements_confirmed", "dr09_resolved"):
            self.assertFalse(m[k], k)

    def test_the_protocol_json_pins_the_v03_manifest(self):
        base = P["base_protocol"]
        self.assertEqual(base["manifest_sha256"], sha(os.path.join(V03, "MANIFEST_v03.json")))
        self.assertEqual(base["directory"], "pilot/soc_proto_v0.3_candidate")
        self.assertEqual(base["manifest"], "MANIFEST_v03.json")

    def test_v01_and_v02_manifests_still_match(self):
        for mf, base in (("MANIFEST.json", V01), ("MANIFEST_v02.json", V02)):
            m = jl(os.path.join(base, mf))
            for rel, h in m["files"].items():
                self.assertEqual(sha(os.path.join(base, rel)), h, (os.path.basename(base), rel))

    def test_v031_reads_the_v03_coding_and_adjudications_instead_of_copying_them(self):
        self.assertEqual(os.path.normcase(chk.V03), os.path.normcase(V03))
        for name in ("coding_v03_C.json", "coding_v03_D.json", "adjudications"):
            self.assertFalse(os.path.exists(os.path.join(PKG, name)), name)
        for case in ("C", "D"):
            self.assertEqual(chk.load_coding(case), chk03.load_coding(case))
            self.assertEqual(chk.load_cfg(case), chk03.load_cfg(case))
        self.assertEqual(chk.load_adjudications(), chk03.load_adjudications())
        self.assertEqual(len(chk.load_coding("C")["drs"]), 13)


class TestLadderEquivalence(unittest.TestCase):
    def test_the_reference_is_really_v03_and_the_subject_is_v031(self):
        self.assertEqual(os.path.normcase(os.path.dirname(lad03.__file__)), os.path.normcase(V03))
        self.assertEqual(os.path.normcase(os.path.dirname(lad.__file__)), os.path.normcase(PKG))
        self.assertEqual(os.path.normcase(os.path.dirname(chk.ladder.__file__)), os.path.normcase(PKG))

    def test_constants_that_are_not_part_of_the_changes_are_identical(self):
        for k in ("RESERVED", "C_MAIN", "C_ITEMS", "M_TYPES", "M_ITEMS", "FULL_CHECK", "TIER_CAP", "LINKS", "RESOLVABLE", "BASIS_FOR_LEVEL"):
            self.assertEqual(getattr(lad, k), getattr(lad03, k), k)
        for dim in DIMS:
            for lv in range(1, 8):
                self.assertEqual(lad.expected_basis(dim, lv), lad03.expected_basis(dim, lv), (dim, lv))

    def test_comprehensibility_differs_only_in_the_checklist_cells(self):
        n_diff = n_same = 0
        for a in c_grid():
            x, y = lad03.level("comprehensibility", a), lad.level("comprehensibility", a)
            gate = (not a["hyp_only"] and not a["abstain_reason"] and not a["main"] and not a["e"]
                    and a["core_specific"] and not a["checked_all"])
            if gate:
                self.assertEqual(x, (None, "absence_not_documented"), a)
                self.assertEqual(y, (2, "none"), a)
                n_diff += 1
            else:
                self.assertEqual((x[0], norm_reason(x[1])), y, a)
                n_same += 1
        self.assertGreater(n_diff, 0)
        self.assertGreater(n_same, n_diff)

    def test_manageability_differs_only_in_the_checklist_cells_and_one_reason_string(self):
        n_diff = n_renamed = 0
        for a in m_grid():
            x, y = lad03.level("manageability", a), lad.level("manageability", a)
            gate = (not a["hyp_only"] and not a["abstain_reason"] and not a["types"] and not a["auto_d"] and not a["e"]
                    and a["core_specific"] and not a["checked_all"])
            if gate:
                self.assertEqual(x, (None, "absence_not_documented"), a)
                self.assertEqual(y, (2, "none"), a)
                n_diff += 1
                continue
            self.assertEqual((x[0], norm_reason(x[1])), y, a)
            if x != y:
                self.assertEqual((x, y), ((3, "access_resource_only"), (3, "resource_only")), a)
                n_renamed += 1
        self.assertGreater(n_diff, 0)
        self.assertGreater(n_renamed, 0)

    def test_meaningfulness_is_identical_over_the_full_grid(self):
        n = 0
        for a in me_grid():
            self.assertEqual(lad.level("meaningfulness", a), lad03.level("meaningfulness", a), a)
            n += 1
        self.assertEqual(n, 5 * 7 * 8)

    def test_levels_are_two_to_six_and_abstention_always_has_a_reason(self):
        for dim, grid in (("comprehensibility", c_grid()), ("manageability", m_grid()), ("meaningfulness", me_grid())):
            for a in grid:
                lv, why = lad.level(dim, a)
                if lv is None:
                    self.assertTrue(isinstance(why, str) and why, (dim, a))
                    continue
                self.assertIn(lv, (2, 3, 4, 5, 6), (dim, a))
                self.assertNotIn(lv, lad.RESERVED)
                if dim == "meaningfulness":
                    self.assertIn(lv, (4, 5, 6), a)


class TestR2BLadder(unittest.TestCase):
    def test_e_alone_is_level_three(self):
        self.assertEqual(lad.level("manageability", m_attrs(e=True)), (3, "resource_only"))
        self.assertEqual(lad.level("manageability", m_attrs(e=True, core_specific=False, checked_all=False)), (3, "resource_only"))

    def test_e_alone_is_never_above_three(self):
        n = 0
        for a in m_grid():
            if a["hyp_only"] or a["abstain_reason"] or a["types"] or a["auto_d"] or not a["e"]:
                continue
            self.assertEqual(lad.level("manageability", a), (3, "resource_only"), a)
            n += 1
        self.assertGreater(n, 50)

    def test_e_never_changes_the_level_when_a_mechanism_or_automatic_recovery_exists(self):
        n = 0
        for a in m_grid():
            if not (a["types"] or a["auto_d"]):
                continue
            flipped = dict(a, e=not a["e"])
            self.assertEqual(lad.level("manageability", a), lad.level("manageability", flipped), a)
            n += 1
        self.assertGreater(n, 100)

    def test_efunc_constants(self):
        self.assertEqual(lad.EFUNC, ("access", "instruction", "decision"))
        self.assertEqual(lad.EFUNC_INFORMATIONAL, ("instruction", "decision"))
        self.assertTrue(set(lad.EFUNC_INFORMATIONAL) <= set(lad.EFUNC))
        self.assertIn("e", lad.M_ITEMS)
        self.assertIn("e", lad.C_ITEMS)

    def test_hypothesis_and_declared_abstention_still_abstain(self):
        self.assertEqual(lad.level("comprehensibility", c_attrs(main=["a"], central=True, verified=True, hyp_only=True)),
                         (None, "hypothesis_only"))
        self.assertEqual(lad.level("manageability", m_attrs(types=["a"], verified=True, hyp_only=True)), (None, "hypothesis_only"))
        self.assertEqual(lad.level("comprehensibility", c_attrs(main=["a"], abstain_reason="vague_text")), (None, "vague_text"))
        self.assertEqual(lad.level("manageability", m_attrs(e=True, abstain_reason="vague_text")), (None, "vague_text"))

    def test_the_checklist_is_audit_only_and_core_text_is_the_condition(self):
        self.assertTrue(lad.absence_documented({"core_specific": True}))
        self.assertTrue(lad.absence_documented({"core_specific": True, "checked_all": False}))
        self.assertFalse(lad.absence_documented({"core_specific": False, "checked_all": True}))
        self.assertTrue(lad.checklist_complete({"checked_all": True}))
        self.assertFalse(lad.checklist_complete({}))
        for ca in TF:
            self.assertEqual(lad.level("comprehensibility", c_attrs(checked_all=ca)), (2, "none"))
            self.assertEqual(lad.level("manageability", m_attrs(checked_all=ca)), (2, "none"))
            self.assertEqual(lad.level("comprehensibility", c_attrs(core_specific=False, checked_all=ca)), (None, "absence_not_documented"))
            self.assertEqual(lad.level("manageability", m_attrs(core_specific=False, checked_all=ca)), (None, "absence_not_documented"))


class TestLegacyEquivalence(unittest.TestCase):
    def _equal(self, name):
        case, out = legacy_output(name)
        old, new = chk03.check_output(out, case), chk.check_output(out, case)
        self.assertTrue(old)
        self.assertEqual(new, old)
        self.assertEqual(chk.cell_table(out, case), chk03.cell_table(out, case))
        self.assertFalse([f for f in new if f["rule"] in NEW_RULES])

    def test_case_c_attempt_1(self):
        self._equal("C a1")

    def test_case_d_attempt_1(self):
        self._equal("D a1")

    def test_case_d_attempt_2(self):
        self._equal("D a2")

    def test_the_legacy_check_does_not_modify_the_output(self):
        case, out = legacy_output("C a1")
        before = json.dumps(out, sort_keys=True)
        chk.check_output(out, case)
        self.assertEqual(json.dumps(out, sort_keys=True), before)


class TestCheckerRules(unittest.TestCase):
    CITED = " 【可管理性】對應 UR06 的需求「知道為什麼被建議」；DR06 條款「每則建議附具體理由」提供決定所需的資訊。"
    E1_TAG = "[SOC-M basis=T ev=E05 types=- narrow=0 verified=0 open=0 e=1%s auto=0 hyp=0]"

    def e1_output(self, rid="DR06", efunc=None, cited=False):
        """The M cell of one DR re-declared as a resource-only cell (rating 3)."""
        out = ideal_output("C")
        set_tag(out, rid, "M", self.E1_TAG % ("" if efunc is None else " efunc=" + efunc))
        set_rating(out, rid, "manageability", 3)
        if cited:
            asm_of(out, rid)["system_level_rationale"] += self.CITED
        return out

    # --- ideal outputs ---------------------------------------------------------------------------------------------
    def test_the_ideal_outputs_have_no_fail_and_abstain_where_the_coding_requires_it(self):
        for case in ("C", "D"):
            out = ideal_output(case)
            findings = chk.check_output(out, case)
            self.assertEqual(fails(findings), [], case)
            self.assertFalse(has(findings, "R-AUDIT"), case)
            coding, cfg, adjs = chk.load_coding(case), chk.load_cfg(case), chk.load_adjudications()
            n_none = n_rated = 0
            for a in out["assessments"]:
                for dim in DIMS:
                    lv, _ = lad.level(dim, chk.attrs_from_coding(coding, cfg, a["requirement_id"], dim, adjs, case))
                    if lv is None:
                        self.assertIsNone(a["ratings"][dim], (case, a["requirement_id"], dim))
                        n_none += 1
                    else:
                        self.assertEqual(a["ratings"][dim], lv)
                        n_rated += 1
            self.assertGreater(n_none, 0)
            self.assertGreater(n_rated, 0)

    def test_the_ideal_c_output_keeps_the_dr09_meaningfulness_abstention(self):
        out = ideal_output("C")
        self.assertIsNone(asm_of(out, "DR09")["ratings"]["meaningfulness"])
        self.assertIn("[SOC-Me abstain reason=needs_resolution]", asm_of(out, "DR09")["system_level_rationale"])

    def test_the_comprehensibility_bound_e_needs_no_efunc(self):
        out = ideal_output("C")
        for rid in ("DR01", "DR02", "DR03", "DR04", "DR09"):
            self.assertIn(" e=1 hyp=0", tag_of(out, rid, "C"))
            self.assertNotIn("efunc", tag_of(out, rid, "C"))
        self.assertFalse(has(chk.check_output(out, "C"), "R-EFUNC"))

    # --- R-EFUNC (R2-B) ---------------------------------------------------------------------------------------------
    def test_e_equals_one_without_efunc_fails(self):
        findings = chk.check_output(self.e1_output(), "C")
        self.assertTrue(has(findings, "R-EFUNC", "fail", "DR06", "manageability"))

    def test_e_equals_one_with_an_unknown_efunc_fails(self):
        for bad in ("bogus", "none", "Access", ""):
            findings = chk.check_output(self.e1_output(efunc=bad), "C")
            self.assertTrue(has(findings, "R-EFUNC", "fail", "DR06", "manageability"), bad)

    def test_e_equals_zero_with_a_function_fails(self):
        out = ideal_output("C")
        set_tag(out, "DR06", "M", "[SOC-M basis=N ev=E05 types=- narrow=0 verified=0 open=0 e=0 efunc=access auto=0 hyp=0 checked=abcdeA]")
        self.assertTrue(has(chk.check_output(out, "C"), "R-EFUNC", "fail", "DR06", "manageability"))

    def test_e_equals_one_with_efunc_access_passes_and_is_audited_against_the_coding(self):
        findings = chk.check_output(self.e1_output(efunc="access"), "C")
        self.assertEqual(fails(findings), [])
        self.assertFalse(has(findings, "R-EFUNC"))
        self.assertFalse(has(findings, "R-R2B-CITE"))
        self.assertFalse(has(findings, "R-R2B-DEMAND"))
        self.assertTrue(has(findings, "R-AUDIT", "warn", "DR06", "manageability"))

    def test_e_equals_zero_with_efunc_none_or_omitted_has_no_efunc_finding(self):
        out = ideal_output("C")
        self.assertIn("efunc=none", tag_of(out, "DR06", "M"))
        self.assertFalse(has(chk.check_output(out, "C"), "R-EFUNC"))
        set_tag(out, "DR06", "M", re.sub(r" efunc=none", "", tag_of(out, "DR06", "M")))
        self.assertNotIn("efunc", tag_of(out, "DR06", "M"))
        self.assertFalse(has(chk.check_output(out, "C"), "R-EFUNC"))

    def test_the_declared_function_never_changes_the_level_the_checker_accepts(self):
        for ef in lad.EFUNC:
            findings = chk.check_output(self.e1_output(efunc=ef, cited=True), "C")
            self.assertFalse(has(findings, "R-LADDER"), ef)
            self.assertFalse(has(findings, "R-BASIS"), ef)
            self.assertEqual(fails(findings), [], ef)

    # --- R-R2B-CITE and R-R2B-DEMAND (audit warnings) ----------------------------------------------------------------
    def test_an_informational_e_without_quotes_and_a_ur_id_warns(self):
        for ef in lad.EFUNC_INFORMATIONAL:
            findings = chk.check_output(self.e1_output(efunc=ef), "C")
            self.assertTrue(has(findings, "R-R2B-CITE", "warn", "DR06", "manageability"), ef)
            self.assertEqual(fails(findings), [], ef)

    def test_an_informational_e_with_two_quoted_spans_and_a_ur_id_does_not_warn_about_citation(self):
        for ef in lad.EFUNC_INFORMATIONAL:
            findings = chk.check_output(self.e1_output(efunc=ef, cited=True), "C")
            self.assertFalse(has(findings, "R-R2B-CITE"), ef)
            self.assertEqual(fails(findings), [], ef)

    def test_one_quoted_span_or_no_ur_id_still_warns(self):
        out = self.e1_output(efunc="instruction")
        asm_of(out, "DR06")["system_level_rationale"] += " 條款「每則建議附具體理由」對應 UR06 。"
        self.assertTrue(has(chk.check_output(out, "C"), "R-R2B-CITE", "warn", "DR06", "manageability"))
        out = self.e1_output(efunc="instruction")
        asm_of(out, "DR06")["system_level_rationale"] += " 「條款一」與「條款二」，未指出需求編號。"
        self.assertTrue(has(chk.check_output(out, "C"), "R-R2B-CITE", "warn", "DR06", "manageability"))

    def test_an_informational_e_on_a_know_see_cell_warns_about_the_demand(self):
        for ef in lad.EFUNC_INFORMATIONAL:
            findings = chk.check_output(self.e1_output("DR06", efunc=ef, cited=True), "C")
            self.assertTrue(has(findings, "R-R2B-DEMAND", "warn", "DR06", "manageability"), ef)
            self.assertEqual(fails(findings), [], ef)

    def test_the_demand_warning_follows_the_table_only(self):
        table = chk.know_see_table()
        self.assertEqual(len(table), 9)
        self.assertEqual(table[("C", "DR06")], "UR06")
        for rid in ("DR06", "DR07", "DR08", "DR12"):
            self.assertIn(("C", rid), table)
        self.assertNotIn(("C", "DR10"), table)
        findings = chk.check_output(self.e1_output("DR10", efunc="instruction", cited=True), "C")
        self.assertFalse(has(findings, "R-R2B-DEMAND"))
        self.assertEqual(fails(findings), [])
        findings = chk.check_output(self.e1_output("DR07", efunc="decision", cited=True), "C")
        self.assertTrue(has(findings, "R-R2B-DEMAND", "warn", "DR07", "manageability"))

    def test_efunc_access_never_triggers_the_informational_warnings(self):
        for rid in ("DR06", "DR07", "DR08", "DR12", "DR10"):
            findings = chk.check_output(self.e1_output(rid, efunc="access"), "C")
            self.assertFalse(has(findings, "R-R2B-DEMAND"), rid)
            self.assertFalse(has(findings, "R-R2B-CITE"), rid)

    # --- R-CHECKED-AUDIT (R3.3 audit only) ---------------------------------------------------------------------------
    def test_level_two_without_a_checked_list_is_a_warning_and_the_rating_is_accepted(self):
        out = ideal_output("C")
        set_tag(out, "DR10", "C", re.sub(r" checked=\S+\]", "]", tag_of(out, "DR10", "C")))
        self.assertNotIn("checked", tag_of(out, "DR10", "C"))
        self.assertEqual(asm_of(out, "DR10")["ratings"]["comprehensibility"], 2)
        findings = chk.check_output(out, "C")
        self.assertEqual(fails(findings), [])
        self.assertTrue(has(findings, "R-CHECKED-AUDIT", "warn", "DR10", "comprehensibility"))
        self.assertFalse(has(findings, "R-LADDER-ABST"))
        self.assertFalse(has(findings, "R-TAG"))

    def test_a_partial_checked_list_names_the_missing_items(self):
        out = ideal_output("C")
        set_tag(out, "DR10", "C", tag_of(out, "DR10", "C").replace("checked=abcfe", "checked=ab"))
        findings = chk.check_output(out, "C")
        self.assertEqual(fails(findings), [])
        msg = next(f["msg"] for f in findings if f["rule"] == "R-CHECKED-AUDIT" and f["dr"] == "DR10")
        self.assertIn("['c', 'e', 'f']", msg)

    def test_a_complete_checked_list_has_no_warning(self):
        findings = chk.check_output(ideal_output("C", checked=True), "C")
        self.assertFalse(has(findings, "R-CHECKED-AUDIT"))

    def test_manageability_level_two_follows_the_same_audit_rule(self):
        out = ideal_output("C")
        self.assertIn("checked=abcdeA", tag_of(out, "DR06", "M"))
        self.assertFalse(has(chk.check_output(out, "C"), "R-CHECKED-AUDIT", dr="DR06", dim="manageability"))
        set_tag(out, "DR06", "M", re.sub(r" checked=\S+\]", "]", tag_of(out, "DR06", "M")))
        findings = chk.check_output(out, "C")
        self.assertEqual(fails(findings), [])
        self.assertTrue(has(findings, "R-CHECKED-AUDIT", "warn", "DR06", "manageability"))

    def test_an_output_without_any_checked_list_has_audit_warnings_for_every_level_two_cell_and_no_fail(self):
        out = ideal_output("C", checked=False)
        findings = chk.check_output(out, "C")
        self.assertEqual(fails(findings), [])
        level_two = sum(1 for a in out["assessments"] for dim in ("comprehensibility", "manageability") if a["ratings"][dim] == 2)
        self.assertGreater(level_two, 0)
        self.assertEqual(sum(1 for f in findings if f["rule"] == "R-CHECKED-AUDIT"), level_two)

    def test_checked_is_no_longer_a_required_tag_field(self):
        self.assertNotIn("checked", chk.REQUIRED_KEYS["C"])
        self.assertNotIn("checked", chk.REQUIRED_KEYS["M"])
        self.assertNotIn("efunc", chk.REQUIRED_KEYS["M"])

    # --- evidence-ID tolerance ---------------------------------------------------------------------------------------
    def test_ev_dash_none_and_empty_mean_no_evidence(self):
        self.assertEqual(chk._ids({"ev": "-"}), [])
        self.assertEqual(chk._ids({"ev": "none"}), [])
        self.assertEqual(chk._ids({"ev": "None"}), [])
        self.assertEqual(chk._ids({"ev": ""}), [])
        self.assertEqual(chk._ids({}), [])
        self.assertEqual(chk._ids({"ev": "E01,E02"}), ["E01", "E02"])

    def test_a_tag_with_ev_dash_none_or_empty_is_a_complete_tag(self):
        for token in ("-", "none", ""):
            out = ideal_output("C")
            set_tag(out, "DR10", "C", tag_of(out, "DR10", "C").replace("ev=E14", "ev=" + token))
            self.assertIn("ev=%s " % token, tag_of(out, "DR10", "C"))
            findings = chk.check_output(out, "C")
            self.assertEqual(fails(findings), [], token)

    # --- inherited rules stay in force -------------------------------------------------------------------------------
    def test_a_null_dimension_with_status_proposed_still_fails(self):
        out = ideal_output("C")
        asm_of(out, "DR01")["status"] = "proposed"
        self.assertTrue(has(chk.check_output(out, "C"), "R-STATUS", "fail", "DR01"))

    def test_a_rated_cell_without_a_tag_still_fails_when_other_cells_are_tagged(self):
        out = ideal_output("C")
        a = asm_of(out, "DR06")
        a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C", "[SOC-X")
        self.assertTrue(has(chk.check_output(out, "C"), "R-TAG", "fail", "DR06", "comprehensibility"))

    def test_a_tag_with_a_missing_field_still_fails(self):
        out = ideal_output("C")
        set_tag(out, "DR06", "C", tag_of(out, "DR06", "C").replace(" hyp=0", ""))
        self.assertTrue(has(chk.check_output(out, "C"), "R-TAG", "fail", "DR06", "comprehensibility"))

    def test_a_wrong_basis_still_fails(self):
        out = ideal_output("C")
        self.assertEqual(asm_of(out, "DR06")["ratings"]["comprehensibility"], 5)
        set_tag(out, "DR06", "C", tag_of(out, "DR06", "C").replace("basis=T", "basis=U"))
        self.assertTrue(has(chk.check_output(out, "C"), "R-BASIS", "fail", "DR06", "comprehensibility"))

    def test_a_rating_that_differs_from_the_declared_ladder_level_still_fails(self):
        out = ideal_output("C")
        set_rating(out, "DR06", "comprehensibility", 6)
        findings = chk.check_output(out, "C")
        self.assertTrue(has(findings, "R-LADDER", "fail", "DR06", "comprehensibility"))
        self.assertIn("+1", next(f["msg"] for f in findings if f["rule"] == "R-LADDER"))

    def test_a_rating_where_the_declared_criteria_require_abstention_still_fails(self):
        out = ideal_output("C")
        set_tag(out, "DR10", "C", tag_of(out, "DR10", "C").replace("hyp=0", "hyp=1"))
        self.assertTrue(has(chk.check_output(out, "C"), "R-LADDER-ABST", "fail", "DR10", "comprehensibility"))

    def test_reserved_levels_and_non_integers_still_fail(self):
        for bad in (1, 7, 4.5, "5", True):
            out = ideal_output("C")
            set_rating(out, "DR06", "comprehensibility", bad)
            self.assertTrue(has(chk.check_output(out, "C"), "R-RANGE", "fail", "DR06", "comprehensibility"), bad)

    def test_an_unknown_dr_still_fails(self):
        out = ideal_output("C")
        out["assessments"].append(dict(asm_of(out, "DR06"), requirement_id="DR99"))
        self.assertTrue(has(chk.check_output(out, "C"), "R-UNKNOWN-DR", "fail"))

    def test_meaningfulness_rules_still_apply_to_tagged_cells(self):
        out = ideal_output("C")
        self.assertEqual(asm_of(out, "DR08")["ratings"]["meaningfulness"], 6)
        set_tag(out, "DR08", "Me", tag_of(out, "DR08", "Me").replace("ev=E09,E10", "ev=E05"))
        self.assertTrue(has(chk.check_output(out, "C"), "R-ME-GOAL", "fail", "DR08", "meaningfulness"))
        out = ideal_output("C")
        set_tag(out, "DR08", "Me", tag_of(out, "DR08", "Me").replace("link=R", "link=P"))
        self.assertTrue(has(chk.check_output(out, "C"), "R-ME-RES", "fail", "DR08", "meaningfulness"))

    def test_abstained_cells_expose_only_eligibility_never_a_level(self):
        rows = chk.cell_table(ideal_output("C"), "C")
        self.assertTrue(rows)
        for r in rows:
            self.assertNotIn("level", r)
            if r["current"] == "abstain":
                self.assertIsNone(r["delta"])

    def test_the_checker_does_not_modify_the_output(self):
        out = ideal_output("C")
        before = json.dumps(out, sort_keys=True)
        chk.check_output(out, "C")
        self.assertEqual(json.dumps(out, sort_keys=True), before)


# ---------------------------------------------------------------------------------------------------------------------
def notes_from_text(text):
    """How the packet's revision_notes are built from the instruction file: one note per non-empty line."""
    return [ln for ln in text.splitlines() if ln.strip()]


def weight_patterns():
    """The WEIGHT_ASSIGNMENT regexes of pilot/soc_decision_r41/evaluate_d3b.py, extracted by AST (nothing is executed)."""
    path = os.path.join(R41, "evaluate_d3b.py")
    if not os.path.exists(path):
        raise unittest.SkipTest("evaluate_d3b.py absent")
    for node in ast.walk(ast.parse(rt(path))):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "WEIGHT_ASSIGNMENT" for t in node.targets):
            pats = []
            for el in node.value.elts:
                flags = re.I if len(el.args) > 1 and isinstance(el.args[1], ast.Attribute) and el.args[1].attr == "I" else 0
                pats.append(re.compile(ast.literal_eval(el.args[0]), flags))
            return pats
    raise unittest.SkipTest("WEIGHT_ASSIGNMENT not found")


def has_key(line, key):
    return re.search(r"(?<![A-Za-z_])%s=" % re.escape(key), line) is not None


class TestInstructionFile(unittest.TestCase):
    text = rt(NOTES_PATH)
    notes = notes_from_text(text)

    def line(self, prefix):
        found = [ln for ln in self.notes if ln.startswith(prefix)]
        self.assertEqual(len(found), 1, prefix)
        return found[0]

    def test_the_file_is_plain_utf8_with_lf_line_ends_and_splits_into_notes(self):
        raw = rb(NOTES_PATH)
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(raw.decode("utf-8"), self.text)
        self.assertEqual(self.notes, [ln for ln in self.text.split("\n") if ln.strip()])
        self.assertGreater(len(self.notes), 20)
        for n in self.notes:
            self.assertIsInstance(n, str)
            self.assertEqual(n, n.rstrip("\n"))
        self.assertTrue(self.notes[0].startswith("SOC-PROTO v0.3.1-candidate."))
        self.assertTrue(self.notes[1].startswith("Supersedes D3_revision_notes_v0.3_DRAFT.txt."))

    def test_required_phrases(self):
        for phrase in ("one isolated evaluation", "SYNTHETIC TEST ONLY", "Levels 1 and 7 are reserved", "Never touch weights",
                       "Do not assign, assume or mention weights", "efunc=access", "efunc=instruction", "efunc=decision",
                       "Never credit e merely because information is presented", "audit warning", "does not by itself force an abstention",
                       "DR09 meaningfulness: unresolved", "needs_resolution", "EVIDENCE:", "APPRAISAL:", "Do not fabricate user goals"):
            self.assertIn(phrase, self.text, phrase)

    def test_the_status_is_provisional_and_the_old_draft_header_is_gone(self):
        self.assertIn("not a validated or frozen method", self.text)
        self.assertIn("is not an approved research output", self.text)
        self.assertNotIn("NOT SUBMITTED. DRAFT ONLY.", self.text)
        self.assertNotIn("D3 is not authorized", self.text)
        self.assertIn("Levels 2 and 3 are not assigned", self.text)

    def test_the_e_item_carries_the_four_r2b_conditions_in_order(self):
        item = self.line("- Item e (resource)")
        pos = [item.find("(%d)" % i) for i in (1, 2, 3, 4)]
        self.assertTrue(all(p >= 0 for p in pos), pos)
        self.assertEqual(pos, sorted(pos))
        self.assertIn("comprehensibility only", item)
        self.assertIn("know, see or understand", item)
        self.assertIn("provisional interpretation, option B", item)

    def test_the_n_gate_text_makes_the_checklist_an_audit_recommendation(self):
        item = self.line("3. Missing evidence")
        self.assertIn("Audit recommendation, not a threshold", item)
        self.assertIn("checked=...", item)
        self.assertIn("(basis=N)", item)
        self.assertIn("absence_not_documented", item)

    def test_the_syntax_lines_are_parseable_and_carry_every_checker_key(self):
        c, m, me = self.line("[SOC-C basis="), self.line("[SOC-M basis="), self.line("[SOC-Me basis=")
        for short, line in (("C", c), ("M", m), ("Me", me)):
            tags = chk.parse_tags(line)
            self.assertIn(short, tags, line)
            self.assertTrue(chk.REQUIRED_KEYS[short] <= set(tags[short]["kv"]), (short, sorted(tags[short]["kv"])))
            for key in chk.REQUIRED_KEYS[short]:
                self.assertTrue(has_key(line, key), (short, key))
        self.assertTrue(has_key(c, "checked"))
        self.assertTrue(has_key(m, "checked"))
        self.assertTrue(has_key(m, "efunc"))
        self.assertFalse(has_key(c, "efunc"))
        self.assertIn("required and not none when e=1", m)
        for ef in lad.EFUNC:
            self.assertIn(ef, m)

    def test_the_abstain_syntax_line_lists_every_reason_the_checker_knows(self):
        line = self.line("[SOC-<C|M|Me> abstain")
        listed = set(re.search(r"reason=<([^>]*)>", line).group(1).split("|"))
        self.assertEqual(listed, set(chk.ABSTAIN_REASONS))

    def test_the_tag_header_asks_for_the_formats_the_checker_tolerates(self):
        header = self.line("Tag syntax")
        self.assertIn("no ] inside a tag", header)
        self.assertIn("ev= with nothing after it", header)

    def test_no_weight_assignment_pattern_occurs(self):
        patterns = weight_patterns()
        self.assertTrue(any(p.search("權重 = 0.4") for p in patterns))     # the extraction is not vacuous
        self.assertTrue(any(p.search("weights: 0.5") for p in patterns))
        for p in patterns:
            self.assertIsNone(p.search(self.text), p.pattern)
        for n in self.notes:
            for p in patterns:
                self.assertIsNone(p.search(n), (p.pattern, n[:60]))

    def test_the_text_never_tells_the_rater_to_approve_anything(self):
        self.assertIsNone(re.search(r"\b(set|mark|use|write|assign|give|return)\b[^.\n]{0,40}\bapproved\b", self.text, re.I))
        self.assertIsNone(re.search(r"status\s*[=:]?\s*approved", self.text, re.I))
        self.assertIn("Item statuses: proposed, needs_review or abstain only.", self.text)

    def test_the_text_contains_no_importance_or_qfd_numbers(self):
        self.assertIsNone(re.search(r"(importance|QFD|weight)[^.\n]{0,20}\d", self.text, re.I))
        self.assertIn("You receive no importance or QFD scores", self.text)

    def test_the_dimension_sections_state_the_ladder_levels_of_the_ladder(self):
        for prefix in ("- 2: none of a, b, c, f, e", "- 3: no a, b, c, f, but a standing bound e", "- 5: an explicit a, b, c or f that is central",
                       "- 2: none of a-d, A, e", "- 3: e only (no a-d, no A): level 3 at most", "- 4: system-automatic recovery only",
                       "- 5: one user-operable mechanism type", "- 6: two or more user-operable mechanism types"):
            self.assertEqual(len([ln for ln in self.notes if ln.startswith(prefix)]), 1, prefix)
        self.assertIn("Levels: R with verification and no open dependency 6; R otherwise 5; E 4; tier L or C evidence caps at 4.", self.text)

    def test_the_text_keeps_abstention_legal_and_forbids_inventing_things(self):
        self.assertIn("Abstention is always a legal result", self.text)
        self.assertIn("abstain rather than estimate", self.text)
        self.assertIn("Cite only Evidence IDs that appear in the input", self.text)
        self.assertIn("Do not modify URs or DRs", self.text)


class TestProtocolJson(unittest.TestCase):
    def test_flags(self):
        for k in ("validated", "frozen", "applied_to_live_cases", "g3_declared_passed", "scores_promoted_to_official_records", "dr09_resolved"):
            self.assertIs(P[k], False, k)
        self.assertIs(P["d3b_authorized"], True)
        self.assertEqual(P["d3b_executions_authorized"], 1)
        self.assertEqual(P["version"], "0.3.1-candidate")
        self.assertIn("ONE isolated D3-B pilot", P["status"])
        self.assertIn("not validated, not frozen", P["status"])

    def test_the_five_decisions_are_recorded_verbatim(self):
        d = P["researcher_decisions_round42"]
        for k, v in ROUND42.items():
            self.assertEqual(d[k], v, k)
        self.assertEqual({k for k in d if k != "source"}, set(ROUND42))
        self.assertIn("verbatim", d["source"])

    def test_the_changes_are_exactly_r2b_r33_and_format(self):
        self.assertEqual([c["id"] for c in P["changes_from_v03"]], ["R2-B", "R3.3", "format"])
        by = {c["id"]: c for c in P["changes_from_v03"]}
        self.assertTrue(by["R2-B"]["ladder_effect"].startswith("none"))
        self.assertEqual(by["R3.3"]["status"], "audit only")
        for rule in ("R-EFUNC", "R-R2B-CITE", "R-R2B-DEMAND"):
            self.assertIn(rule, by["R2-B"]["checker"])
        self.assertIn("R-CHECKED-AUDIT", by["R3.3"]["checker"])
        self.assertTrue(any("R1" in u and "R4" in u for u in P["unchanged_from_v03"]))

    def test_the_know_see_table_equals_the_r41_r2_cells(self):
        path = os.path.join(R41, "analysis_r41.py")
        if not os.path.exists(path):
            self.skipTest("analysis_r41.py absent")
        cells = None
        for node in ast.walk(ast.parse(rt(path))):
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "R2_CELLS" for t in node.targets):
                cells = ast.literal_eval(node.value)
        if cells is None:
            self.skipTest("R2_CELLS not found")
        self.assertEqual(len(cells), 9)
        want = [(c[0], c[1], c[3], c[4], c[6] == "boundary") for c in cells]
        got = [(r["case"], r["dr"], r["ur"], r["verb"], r["boundary"]) for r in P["r2b_know_see_cells"]]
        self.assertEqual(got, want)
        self.assertEqual(chk.know_see_table(), {(c[0], c[1]): c[3] for c in cells})

    def test_the_instruction_file_is_named_and_exists(self):
        self.assertEqual(P["instruction_file"], os.path.basename(NOTES_PATH))
        self.assertTrue(os.path.exists(os.path.join(PKG, P["instruction_file"])))
        self.assertIn("not independent", P["r2b_know_see_source"])


class TestPureCode(unittest.TestCase):
    BANNED = {"anthropic", "openai", "requests", "urllib", "http", "socket", "subprocess", "smpf_mas", "sqlite3", "shutil"}
    WRITERS = {"write", "writelines", "write_text", "write_bytes", "dump", "remove", "unlink", "rename", "replace", "makedirs", "mkdir", "rmdir"}

    def test_modules_import_nothing_networked_or_engine_and_never_write(self):
        for name in ("ladder_v031.py", "check_v031.py"):
            tree = ast.parse(rt(os.path.join(PKG, name)))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse({a.name.split(".")[0] for a in node.names} & self.BANNED, name)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], self.BANNED, name)
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "open":
                        mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                        for kw in node.keywords:
                            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                                mode = kw.value.value
                        self.assertFalse(set(str(mode)) & set("wax+"), (name, mode))
                    if isinstance(node.func, ast.Attribute):
                        self.assertNotIn(node.func.attr, self.WRITERS, (name, node.func.attr))

    def test_ladder_has_no_io_at_all(self):
        tree = ast.parse(rt(os.path.join(PKG, "ladder_v031.py")))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))], [])
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertFalse(calls & {"open", "print", "exec", "eval", "__import__"}, calls)

    def test_the_v03_sources_have_no_trace_of_the_new_names(self):
        for rel in ("check_v03.py", "ladder.py"):
            text = rt(os.path.join(V03, rel))
            for token in ("R-EFUNC", "efunc", "R-CHECKED-AUDIT", "R-R2B"):
                self.assertNotIn(token, text, (rel, token))

    def test_the_checker_names_the_four_new_rules(self):
        text = rt(os.path.join(PKG, "check_v031.py"))
        for rule in NEW_RULES:
            self.assertIn('"%s"' % rule, text, rule)


class TestDeltaDocument(unittest.TestCase):
    def setUp(self):
        if not os.path.exists(DELTA_PATH):
            self.fail("PROTOCOL_v0.3.1_candidate_DELTA.md is missing")
        self.text = rt(DELTA_PATH)

    def test_it_is_traditional_chinese_and_names_the_changes(self):
        self.assertIsNotNone(re.search(r"[\u4e00-\u9fff]", self.text))
        for token in ("R2-B", "R3.3", "稽核", "efunc", "PROTOCOL_v0.3_candidate.md"):
            self.assertIn(token, self.text, token)
        for rule in NEW_RULES:
            self.assertIn(rule, self.text, rule)

    def test_it_states_the_status_without_claiming_approval_validation_or_freezing(self):
        self.assertIn("未驗證", self.text)
        self.assertIn("未凍結", self.text)
        for banned in ("已凍結", "已核准規則", "已驗證"):
            self.assertNotIn(banned, self.text, banned)

    def test_it_records_the_five_decisions_verbatim(self):
        for k, v in ROUND42.items():
            self.assertIn(v, self.text, k)

    def test_it_lists_what_is_unchanged_and_the_limits(self):
        for token in ("## 6. 不變", "## 7. 限制", "分析者編碼", "不是獨立", "R1", "R4", "DR09", "tier L 或 C 上限 4"):
            self.assertIn(token, self.text, token)

    def test_it_does_not_restate_the_whole_v03_protocol(self):
        self.assertLess(len(self.text.splitlines()), 140)
        self.assertNotIn("## 5. 逐級準則", self.text)


class TestRound42CheckerFixes(unittest.TestCase):
    """Added after fork T reported two checker details (the UR-id pattern next to CJK text; the boundary flag of the table)."""

    def test_ur_pattern_matches_next_to_cjk_text_but_not_inside_words_or_longer_numbers(self):
        for s in ("對應UR06的需求", "UR06", "見 UR06。", "「UR06」"):
            self.assertIsNotNone(chk.UR_RE.search(s), s)
        for s in ("XUR06", "UR061", "ABCUR06", "UR6"):
            self.assertIsNone(chk.UR_RE.search(s), s)

    def _info_e_output(self, case, rid, ev, ur, quotes):
        out = ideal_output(case)
        set_rating(out, rid, "manageability", 3)
        set_tag(out, rid, "M", "[SOC-M basis=T ev=%s types=- narrow=0 verified=0 open=0 e=1 efunc=instruction auto=0 hyp=0]" % ev)
        asm_of(out, rid)["system_level_rationale"] += " 對應%s的需求：%s" % (ur, "、".join("「%s」" % q for q in quotes))
        return out

    def test_a_chinese_rationale_with_two_quotes_and_a_ur_id_gets_no_cite_warning_but_the_demand_warning(self):
        out = self._info_e_output("C", "DR06", "E05", "UR06", ("每則建議附具體理由", "知道為什麼"))
        f = chk.check_output(out, "C")
        self.assertFalse(has(f, "R-R2B-CITE", dr="DR06"))
        self.assertTrue(has(f, "R-R2B-DEMAND", "warn", dr="DR06", dim="manageability"))
        self.assertEqual(fails(f), [])

    def test_the_cite_warning_still_fires_without_quotes(self):
        out = self._info_e_output("C", "DR06", "E05", "UR06", ())
        self.assertTrue(has(chk.check_output(out, "C"), "R-R2B-CITE", "warn", dr="DR06"))

    def test_the_demand_warning_says_when_the_table_row_is_a_boundary_reading(self):
        out = self._info_e_output("D", "DR01", "E02", "UR01", ("分享前逐項預覽清單", "知道會分享什麼"))
        msgs = [f["msg"] for f in chk.check_output(out, "D") if f["rule"] == "R-R2B-DEMAND" and f["dr"] == "DR01"]
        self.assertEqual(len(msgs), 1)
        self.assertIn("boundary reading", msgs[0])
        out = self._info_e_output("C", "DR06", "E05", "UR06", ("每則建議附具體理由", "知道為什麼"))
        msgs = [f["msg"] for f in chk.check_output(out, "C") if f["rule"] == "R-R2B-DEMAND" and f["dr"] == "DR06"]
        self.assertNotIn("boundary", msgs[0])
        self.assertEqual(chk.know_see_boundary(), {("D", "DR01")})


if __name__ == "__main__":
    unittest.main()
