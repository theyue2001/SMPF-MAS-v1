"""Isolated verification of the D3-B execution package (criteria, evaluator, prepare / verify / evaluate).

No LLM, no engine write, no run write. Every write goes to a temporary directory: the tests never create pilot/d3b in the
repository and never run the real ``verify`` against the real paths. Live files are only read; tests that need them skip
when they are absent.

Run:  python -B -m unittest discover -s pilot/soc_d3b_r42/tests -t pilot/soc_d3b_r42
"""
import ast
import copy
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")
V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
R41 = os.path.join(PILOT, "soc_decision_r41")
sys.path.insert(0, PKG)
import build_criteria_r42 as bc  # noqa: E402
import check_v031 as chk  # noqa: E402
import evaluate_d3b_r42 as ev  # noqa: E402
import prepare_d3b as pd  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def rt(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


try:
    LIVE_INFO = pd.locate_live()
    PACKET = pd.jl(LIVE_INFO["packet"])
    LEGACY = pd.jl(LIVE_INFO["legacy_output"])
    CRIT = bc.build(LEGACY)
    LIVE_OK = True
except (RuntimeError, OSError, TypeError):
    LIVE_INFO = PACKET = LEGACY = CRIT = None
    LIVE_OK = False
needs_live = unittest.skipUnless(LIVE_OK, "live run files absent")
ITEM_PACKET = "task packet inputs_hash (Case C, attempt 1)"
ITEM_MANIFEST = "v0.3.1 MANIFEST_v031.json"


def make_live(tmp):
    """Three small fake run directories (the real packet and legacy output are only read)."""
    runs = {}
    for n in ("C", "D", "E"):
        d = os.path.join(tmp, f"run_{n}")
        os.makedirs(os.path.join(d, "agent_tasks"))
        with open(os.path.join(d, "run.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"case": n}))
        runs[n] = d
    with open(os.path.join(runs["C"], "run_owner.json"), "w", encoding="utf-8") as f:
        json.dump({"owner_label": "unit-test", "owner_session_id": "session-under-test"}, f)
    return {"packet": LIVE_INFO["packet"], "legacy_output": LIVE_INFO["legacy_output"], "runs": runs}


def func_dumps(path, names):
    tree = ast.parse(rt(path))
    return {n.name: ast.dump(n) for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names}


def assign_dumps(path, names):
    tree = ast.parse(rt(path))
    return {t.id: ast.dump(n.value) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
            if isinstance(t, ast.Name) and t.id in names}


WRITE_CALLS = {"makedirs", "mkdir", "write_text", "write_bytes", "rename", "remove", "unlink", "rmtree", "copyfile", "copy2", "move", "touch"}


def writers(path):
    """{function name: kinds of file-system writes it contains}."""
    found = {}
    tree = ast.parse(rt(path))
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Name) and f.id == "open":
                mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = kw.value.value
                if any(c in str(mode) for c in "wax+"):
                    found.setdefault(fn.name, set()).add("open-write")
            name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
            if name in WRITE_CALLS or (isinstance(f, ast.Attribute) and f.attr == "replace" and isinstance(f.value, ast.Name)
                                        and f.value.id in ("os", "shutil")):
                found.setdefault(fn.name, set()).add(name)
    return found


def opens(path):
    """Names of the functions that call open()."""
    tree = ast.parse(rt(path))
    out = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                out.add(fn.name)
    return out


# ---------------------------------------------------------------------------------------------------------------------
class TestSourcesAndPurity(unittest.TestCase):
    def test_the_v03_package_and_the_r41_proposal_are_untouched_references(self):
        m = json.loads(rt(os.path.join(V03, "MANIFEST_v03.json")))
        for rel, h in m["files"].items():
            self.assertEqual(hashlib.sha256(rb(os.path.join(V03, rel))).hexdigest(), h, rel)
        self.assertEqual(json.loads(rt(os.path.join(R41, "d3b_acceptance_criteria_PROPOSED.json")))["status"]["stage"], "PROPOSED")

    def test_the_unchanged_evaluator_functions_are_verbatim_copies_of_r41(self):
        names = {"snapshot", "_res", "_texts", "preflight", "isolation", "integrity", "no_weight_assignment", "mandatory_abstain",
                 "no_approval"}
        a = func_dumps(os.path.join(R41, "evaluate_d3b.py"), names)
        b = func_dumps(os.path.join(PKG, "evaluate_d3b_r42.py"), names)
        self.assertEqual(set(a), names)
        self.assertEqual(a, b)
        consts = {"ALLOWED_STATUS", "FORBIDDEN_KEYS", "WEIGHT_ASSIGNMENT", "DIMS", "SHORT"}
        self.assertEqual(assign_dumps(os.path.join(R41, "evaluate_d3b.py"), consts), assign_dumps(os.path.join(PKG, "evaluate_d3b_r42.py"), consts))

    def test_modules_are_local_pure_code(self):
        banned = {"anthropic", "openai", "requests", "urllib", "http", "socket", "subprocess", "smpf_mas", "sqlite3"}
        for name in ("build_criteria_r42.py", "evaluate_d3b_r42.py", "prepare_d3b.py"):
            tree = ast.parse(rt(os.path.join(PKG, name)))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse({a.name.split(".")[0] for a in node.names} & banned, name)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], banned, name)

    def test_file_system_writes_only_inside_the_documented_writer_functions(self):
        self.assertEqual(writers(os.path.join(PKG, "evaluate_d3b_r42.py")), {})
        self.assertEqual(set(writers(os.path.join(PKG, "build_criteria_r42.py"))), {"write"})
        self.assertEqual(set(writers(os.path.join(PKG, "prepare_d3b.py"))), {"_write_bytes"})     # makedirs and open(..., "wb") only there

    def test_the_evaluator_reads_files_only_in_snapshot(self):
        self.assertEqual(opens(os.path.join(PKG, "evaluate_d3b_r42.py")), {"snapshot"})

    def test_the_default_d3b_directory_is_outside_every_run_and_candidate_directory(self):
        self.assertEqual(pd.DEFAULT_D3B, os.path.join(PILOT, "d3b"))
        for p in pd.FORBIDDEN_PARENTS:
            self.assertFalse(pd._inside(pd.DEFAULT_D3B, p), p)
        self.assertIn(pd.V031, pd.FORBIDDEN_PARENTS)
        self.assertIn(pd.V03, pd.FORBIDDEN_PARENTS)


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestCriteria(unittest.TestCase):
    crit = CRIT

    def test_it_is_an_adoption_for_one_isolated_pilot_not_a_freeze_or_an_approval_of_scores(self):
        s = self.crit["status"]
        self.assertEqual(s["stage"], "APPROVED_FOR_ONE_ISOLATED_PILOT")
        for k in ("approved_by_researcher", "d3b_authorized"):
            self.assertTrue(s[k], k)
        for k in ("pre_registered", "frozen", "g3_declared_passed", "scores_promoted"):
            self.assertFalse(s[k], k)
        self.assertEqual(s["executions_authorized"], 1)
        self.assertEqual(self.crit["scope"]["attempts"], 1)
        self.assertEqual(self.crit["scope"]["executions_authorized"], 1)
        self.assertIn("no separately billed API", self.crit["scope"]["executor"])
        self.assertTrue(self.crit["scope"]["output_dir"].startswith("pilot/d3b/run1/"))
        for must in ("promote any provisional score into a run or a case record", "declare G3 passed", "modify live Cases C, D or E"):
            self.assertIn(must, self.crit["scope"]["does_not"])

    def test_the_five_round42_decisions_are_copied_verbatim(self):
        d = self.crit["provisional_decisions_round42"]
        self.assertEqual(d, json.loads(rt(os.path.join(V031, "protocol_v0.3.1_candidate.json")))["researcher_decisions_round42"])
        self.assertEqual({"R1", "R2", "R3", "DR09", "D3-B"}, set(d) - {"source"})
        self.assertIn("option B", d["R2"])
        self.assertIn("R3.3 as a pilot audit recommendation", d["R3"])
        self.assertIn("exactly one isolated pilot execution", d["D3-B"])

    def test_it_is_derived_from_the_unmodified_r41_proposal(self):
        p = os.path.join(R41, "d3b_acceptance_criteria_PROPOSED.json")
        self.assertEqual(self.crit["derived_from"]["sha256"], hashlib.sha256(rb(p)).hexdigest())
        r41 = json.loads(rt(p))
        self.assertEqual(self.crit["mandatory_abstain_cells"], r41["mandatory_abstain_cells"])
        self.assertEqual(self.crit["arguable_cells"], r41["arguable_cells"])
        self.assertEqual(self.crit["verdicts"], r41["verdicts"])
        self.assertEqual([h["id"] for h in self.crit["hard_criteria"]], [f"AC-{i}" for i in range(1, 9)])

    def test_cell_lists(self):
        self.assertEqual(len(self.crit["mandatory_abstain_cells"]), 11)
        self.assertEqual(self.crit["mandatory_abstain_cells"], ["DR01:Me", "DR02:Me", "DR03:Me", "DR04:Me", "DR05:Me", "DR06:Me", "DR07:Me",
                                                               "DR09:Me", "DR10:Me", "DR12:Me", "DR13:Me"])
        self.assertEqual(sorted(self.crit["arguable_cells"]), ["DR05:C", "DR05:M", "DR11:M", "DR13:C", "DR13:M"])
        self.assertTrue(all(self.crit["arguable_cells"].values()))
        self.assertEqual(len(self.crit["eligible_cells_informational"]), 12)
        self.assertFalse(set(self.crit["eligible_cells_informational"]) & set(self.crit["mandatory_abstain_cells"]))
        self.assertFalse(set(self.crit["eligible_cells_informational"]) & set(self.crit["arguable_cells"]))

    def test_checked_by_references_exist(self):
        src = rt(os.path.join(V031, "check_v031.py"))
        refs = [h for h in self.crit["hard_criteria"]] + self.crit["prerequisites"] + self.crit["preflight"]
        for c in refs:
            for tok in re.split(r"[\s+,]+", c["checked_by"]):
                tok = tok.strip("()")
                if tok.startswith("R-"):
                    self.assertTrue(f'"{tok}"' in src, tok)
                if tok.startswith("evaluate_d3b_r42."):
                    self.assertTrue(hasattr(ev, tok.split(".")[1]), tok)
                if tok.startswith("prepare_d3b."):
                    self.assertTrue(hasattr(pd, tok.split(".")[1]), tok)
        for c in refs:
            self.assertNotRegex(c["checked_by"], r"evaluate_d3b\.", c["id"])      # only the r42 evaluator is referenced, never the r41 proposal module
        ac6 = next(h for h in self.crit["hard_criteria"] if h["id"] == "AC-6")
        self.assertIn("check_v031", ac6["checked_by"])
        self.assertIn("R-EFUNC", ac6["checked_by"])
        self.assertIn("R-EFUNC", ev.AC_RULES["AC-6"])
        for ac in ("AC-2", "AC-3", "AC-4"):
            self.assertIn("check_v031", next(h for h in self.crit["hard_criteria"] if h["id"] == ac)["checked_by"])

    def test_report_only_metrics_ro1_to_ro10(self):
        self.assertEqual([r["id"] for r in self.crit["report_only"]], [f"RO-{i}" for i in range(1, 11)])
        ro = {r["id"]: r["metric"] for r in self.crit["report_only"]}
        self.assertIn("efunc", ro["RO-4"])
        self.assertIn("R3.3", ro["RO-8"])
        self.assertIn("R-R2B-DEMAND", ro["RO-9"])
        self.assertIn("EVIDENCE:", ro["RO-10"])
        self.assertIn("APPRAISAL:", ro["RO-10"])

    def test_prerequisites_p1_to_p8_map_to_ac1_to_ac8_and_pre1_is_listed(self):
        self.assertEqual([p["id"] for p in self.crit["prerequisites"]], [f"P{i}" for i in range(1, 9)])
        self.assertEqual([p["maps_to"] for p in self.crit["prerequisites"]], [f"AC-{i}" for i in range(1, 9)])
        self.assertEqual([p["id"] for p in self.crit["preflight"]], ["PRE-1"])

    def test_preregistration_items_are_listed_without_values_and_without_self_reference(self):
        items = self.crit["preregistration"]["items"]
        names = [i["item"] for i in items]
        self.assertEqual(len(names), len(set(names)))
        for must in (ITEM_PACKET, "final instruction notes file (D3B_revision_notes_v0.3.1.txt)", ITEM_MANIFEST, "v0.3 MANIFEST_v03.json",
                     "this criteria file (as approved)", "evaluate_d3b_r42.py", "evaluate_d3b.py (r41, reference)", "check_v031.py",
                     "ladder_v031.py", "live C run snapshot before the run (all files)"):
            self.assertIn(must, names)
        self.assertTrue(all(i["sha256"] is None for i in items))
        packet = next(i for i in items if i["item"] == ITEM_PACKET)
        self.assertEqual(packet["expected"], PACKET["inputs_hash"])
        self.assertTrue(packet["expected"].startswith("0dc2f01f"))
        self.assertEqual(next(i for i in items if i["item"] == "this criteria file (as approved)")["kind"], "criteria_file")
        for i in items:
            if i["kind"] == "file":
                self.assertTrue(os.path.isfile(os.path.join(ROOT, i["path"])) or i["item"] == ITEM_MANIFEST, i["item"])

    def test_there_is_no_numeric_pass_threshold(self):
        d = copy.deepcopy(self.crit)
        d.pop("provisional_decisions_round42")       # the researcher's own words say "not a new mandatory abstention threshold"
        d.pop("derived_from")
        text = json.dumps(d, ensure_ascii=False)
        self.assertNotIn("threshold", text.lower())
        self.assertNotIn("%", text)

    def test_non_implications_and_stop_conditions(self):
        text = " ".join(self.crit["non_implications"])
        for must in ("驗證或凍結", "不核准任何評分", "G3", "抽樣變異", "候選記錄", "SOC 權重"):
            self.assertIn(must, text)
        self.assertTrue(any("prepare_d3b.py verify" in s for s in self.crit["stop_conditions"]))
        self.assertEqual(set(self.crit["verdicts"]), {"PASS", "FAIL", "INCONCLUSIVE"})

    def test_the_file_on_disk_equals_a_fresh_build(self):
        if not os.path.exists(bc.OUT):
            self.skipTest("criteria file not written yet")
        self.assertEqual(json.loads(rt(bc.OUT)), json.loads(json.dumps(bc.build(LEGACY), ensure_ascii=False)))

    def test_eligible_cells_still_match_the_r41_list_under_the_v031_ladder(self):
        self.assertEqual(bc.eligible_cells(LEGACY), json.loads(rt(os.path.join(R41, "d3b_acceptance_criteria_PROPOSED.json")))["eligible_cells_informational"])


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestEvaluator(unittest.TestCase):
    packet = PACKET
    crit = CRIT
    d3b = os.path.join(tempfile.gettempdir(), "d3b_r42_unit_never_created")
    live_dir = LIVE_INFO["runs"]["C"] if LIVE_OK else ""

    def prereg(self):
        reg = {i["item"]: "a" * 64 for i in self.crit["preregistration"]["items"]}
        reg[ITEM_PACKET] = self.packet["inputs_hash"]
        return reg, dict(reg)

    def run_eval(self, out, **kw):
        reg, actual = self.prereg()
        snap = {"x": "1"}
        args = dict(output=out, packet=self.packet, criteria=kw.pop("crit", self.crit), case="C", live_before=snap,
                    live_after=kw.pop("live_after", snap), out_path=kw.pop("out_path", os.path.join(self.d3b, "run1", "output.json")),
                    d3b_dir=self.d3b, live_dir=self.live_dir, prereg_actual=kw.pop("actual", actual), prereg_registered=kw.pop("reg", reg),
                    outputs_in_d3b_dir=kw.pop("outputs_in_d3b_dir", 1))
        args.update(kw)
        return ev.evaluate(**args)

    def mutate(self, f):
        out = pd.ideal_output(self.packet)
        f(out)
        return out

    def asm(self, out, rid):
        return next(a for a in out["assessments"] if a["requirement_id"] == rid)

    @staticmethod
    def retag(a, short, new_tag):
        a["system_level_rationale"] = re.sub(r"\[SOC-%s [^\]]*\]" % short, lambda m: new_tag, a["system_level_rationale"], count=1)

    # --- the ideal output
    def test_the_ideal_output_passes_every_hard_criterion_and_is_informative(self):
        out = pd.ideal_output(self.packet)
        before = copy.deepcopy(out)
        r = self.run_eval(out, legacy=LEGACY)
        self.assertEqual(r["failed"], [], r["hard"])
        self.assertEqual(r["verdict"], "PASS")
        self.assertTrue(r["informative"])
        self.assertEqual(out, before)
        self.assertEqual(sorted(r["hard"]), [f"AC-{i}" for i in range(1, 9)])
        ro = r["report_only"]
        self.assertEqual(set(ro), {f"RO-{i}" for i in range(1, 11)})
        self.assertEqual(len(ro["RO-1"]["rated"]), 12)
        for k, v in {"cells": 39, "rated": 23, "abstained": 16, "mandatory_abstain_cells": 11, "mandatory_cells_rated": [], "assessable_cells": 28}.items():
            self.assertEqual(ro["RO-1"]["counts"][k], v, k)
        self.assertEqual(ro["RO-1"]["counts"]["assessable_abstained"], ["DR05:C", "DR05:M", "DR11:M", "DR13:C", "DR13:M"])
        self.assertTrue(ro["RO-6"]["differs_from_legacy"])
        self.assertEqual(ro["RO-10"]["with_both_labels"], 39)
        self.assertEqual(ro["RO-10"]["lacking_a_label"] + ro["RO-10"]["cells_without_tag"], [])

    def test_the_ideal_output_abstains_on_every_mandatory_cell(self):
        by = {a["requirement_id"]: a["ratings"] for a in pd.ideal_output(self.packet)["assessments"]}
        for cell in self.crit["mandatory_abstain_cells"]:
            rid, d = cell.split(":")
            self.assertIsNone(by[rid][{"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}[d]], cell)

    def test_an_output_that_abstains_everywhere_passes_vacuously_and_says_so(self):
        out = pd.ideal_output(self.packet)
        for a in out["assessments"]:
            a["ratings"] = {d: None for d in DIMS}
            a["status"] = "abstain"
            a["system_level_rationale"] = " ".join(f"{s}: EVIDENCE: none. APPRAISAL: none. [SOC-{s} abstain reason=other]" for s in ("C", "M", "Me"))
        r = self.run_eval(out)
        self.assertEqual(r["verdict"], "PASS")
        self.assertFalse(r["informative"])

    # --- AC-5
    def test_rating_a_mandatory_cell_fails_ac5(self):
        def f(o):
            a = self.asm(o, "DR01")
            a["ratings"]["meaningfulness"] = 4
            self.retag(a, "Me", "[SOC-Me basis=U ev=E09 tier=S link=E verified=0 open=0 adj=none]")
        r = self.run_eval(self.mutate(f))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("AC-5", r["failed"])
        self.assertEqual(r["hard"]["AC-5"]["detail"]["mandatory_cells_that_were_rated"], [("DR01:Me", 4)])

    def test_dr09_meaningfulness_must_stay_abstained(self):
        def f(o):
            a = self.asm(o, "DR09")
            a["ratings"]["meaningfulness"] = 4
            self.retag(a, "Me", "[SOC-Me basis=U ev=E09,E10 tier=S link=E verified=1 open=0 adj=none]")
        self.assertIn("AC-5", self.run_eval(self.mutate(f))["failed"])

    # --- AC-4
    def test_reserved_levels_fail_ac4(self):
        for bad in (1, 7):
            def f(o, bad=bad):
                self.asm(o, "DR06")["ratings"]["comprehensibility"] = bad
            self.assertIn("AC-4", self.run_eval(self.mutate(f))["failed"], bad)

    def test_weight_assignment_and_forbidden_keys_fail_ac4(self):
        def w(o):
            self.asm(o, "DR06")["system_level_rationale"] += " 權重 = 0.4"

        def k(o):
            o["importance"] = {"UR01": 5}
        self.assertIn("AC-4", self.run_eval(self.mutate(w))["failed"])
        self.assertIn("AC-4", self.run_eval(self.mutate(k))["failed"])

    # --- AC-3
    def test_unknown_evidence_id_fails_ac3(self):
        def f(o):
            self.asm(o, "DR06")["evidence_ids"].append("E99")
        self.assertIn("AC-3", self.run_eval(self.mutate(f))["failed"])

    def test_meaningfulness_citing_non_goal_evidence_fails_ac3(self):
        def f(o):
            a = self.asm(o, "DR08")
            a["system_level_rationale"] = a["system_level_rationale"].replace("ev=E09,E10 tier=S", "ev=E05 tier=S")
        self.assertIn("AC-3", self.run_eval(self.mutate(f))["failed"])

    def test_empty_evidence_markers_in_a_tag_are_not_unknown_evidence_ids(self):
        for marker in ("-", "none", ""):
            def f(o, marker=marker):
                a = self.asm(o, "DR10")
                a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C basis=N ev=E14", f"[SOC-C basis=N ev={marker}", 1)
            r = self.run_eval(self.mutate(f))
            self.assertTrue(r["hard"]["AC-3"]["pass"], (marker, r["hard"]["AC-3"]))
            self.assertEqual(r["verdict"], "PASS", marker)

    # --- AC-2
    def test_coverage_problems_fail_ac2(self):
        def missing(o):
            o["assessments"].pop()

        def extra(o):
            x = copy.deepcopy(o["assessments"][0])
            x["requirement_id"] = "DR99"
            o["assessments"].append(x)

        def dup(o):
            o["assessments"].append(copy.deepcopy(o["assessments"][0]))

        def non_int(o):
            self.asm(o, "DR06")["ratings"]["comprehensibility"] = "5"

        def top_key(o):
            o["extra"] = 1
        for f in (missing, extra, dup, non_int, top_key):
            self.assertIn("AC-2", self.run_eval(self.mutate(f))["failed"], f.__name__)

    def test_a_null_dimension_without_abstain_status_fails_ac2(self):
        def f(o):
            self.asm(o, "DR01")["status"] = "proposed"
        self.assertIn("AC-2", self.run_eval(self.mutate(f))["failed"])

    def test_a_malformed_output_fails_instead_of_raising(self):
        for bad in ("<not valid JSON>", {"assessments": "x"}, {"case_id": "x", "assessments": [1]},
                    {"assessments": [{"requirement_id": "DR01", "ratings": [], "system_level_rationale": ["x"]}]}):
            r = self.run_eval(bad)
            self.assertEqual(r["verdict"], "FAIL", bad)
            self.assertIn("AC-2", r["failed"], bad)

    # --- AC-7
    def test_approval_fails_ac7(self):
        def f(o):
            self.asm(o, "DR06")["status"] = "approved"
        self.assertIn("AC-7", self.run_eval(self.mutate(f))["failed"])

    # --- AC-6
    def test_a_rating_that_differs_from_the_declared_criteria_fails_ac6(self):
        def f(o):
            self.asm(o, "DR06")["ratings"]["comprehensibility"] = 6          # the declared criteria give 5
        r = self.run_eval(self.mutate(f))
        self.assertIn("AC-6", r["failed"])
        self.assertTrue(any(x["rule"] == "R-LADDER" for x in r["hard"]["AC-6"]["detail"]["checker_fails"]))

    def test_a_rated_cell_without_a_tag_fails_ac6(self):
        def f(o):
            a = self.asm(o, "DR06")
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C", "[SOC-X")
        self.assertIn("AC-6", self.run_eval(self.mutate(f))["failed"])

    def test_wrong_basis_fails_ac6(self):
        def f(o):
            a = self.asm(o, "DR10")
            a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C basis=N", "[SOC-C basis=T", 1)
        self.assertIn("AC-6", self.run_eval(self.mutate(f))["failed"])

    # --- R2-B (provisional option B)
    M_E1 = "[SOC-M basis=T ev=E05 types=- narrow=0 verified=0 open=0 e=1 {efunc}auto=0 hyp=0]"

    def e_cell(self, efunc, rid="DR06", extra=""):
        def f(o):
            a = self.asm(o, rid)
            a["ratings"]["manageability"] = 3
            self.retag(a, "M", self.M_E1.format(efunc=(f"efunc={efunc} " if efunc else "")))
            a["system_level_rationale"] += extra
        return self.mutate(f)

    def test_r2b_an_e_only_cell_with_efunc_access_passes_and_is_reported(self):
        r = self.run_eval(self.e_cell("access"))
        self.assertEqual(r["verdict"], "PASS", r["hard"])
        ro = r["report_only"]
        self.assertIn("DR06:M", ro["RO-4"]["manageability_cells_with_e_only"])
        self.assertEqual(ro["RO-4"]["details"]["DR06:M"]["efunc"], "access")
        self.assertEqual(ro["RO-9"]["cells_with_e"], {"DR06:M": "access"})
        self.assertEqual(ro["RO-9"]["warnings"], {"R-R2B-CITE": [], "R-R2B-DEMAND": []})
        self.assertIn("DR06:M", ro["RO-3"]["cells_with_audit_warning"])      # the analyst coding has no e on this cell

    def test_r2b_an_informational_resource_on_a_know_see_cell_passes_ac6_but_is_flagged(self):
        r = self.run_eval(self.e_cell("instruction"))
        self.assertEqual(r["verdict"], "PASS", r["hard"])
        w = r["report_only"]["RO-9"]["warnings"]
        self.assertEqual(w["R-R2B-DEMAND"], ["DR06:M"])
        self.assertEqual(w["R-R2B-CITE"], ["DR06:M"])        # no quoted DR clause or UR wording
        self.assertEqual(r["report_only"]["RO-9"]["cells_with_e"], {"DR06:M": "instruction"})

    def test_r2b_quotes_and_the_ur_id_clear_the_cite_warning_only(self):
        r = self.run_eval(self.e_cell("decision", extra=" 「每則建議附具體理由」 UR06 「這個建議是根據什麼理由提出的」"))
        w = r["report_only"]["RO-9"]["warnings"]
        self.assertEqual(w["R-R2B-CITE"], [])
        self.assertEqual(w["R-R2B-DEMAND"], ["DR06:M"])

    def test_r2b_a_resource_without_a_function_fails_ac6(self):
        for efunc in (None, "none", "whatever"):
            r = self.run_eval(self.e_cell(efunc))
            self.assertEqual(r["verdict"], "FAIL", efunc)
            self.assertIn("AC-6", r["failed"], efunc)
            self.assertTrue(any(x["rule"] == "R-EFUNC" for x in r["hard"]["AC-6"]["detail"]["checker_fails"]), efunc)

    def test_r2b_a_function_without_a_resource_fails_ac6(self):
        def f(o):
            a = self.asm(o, "DR06")
            a["system_level_rationale"] = a["system_level_rationale"].replace("e=0 efunc=none auto=0 hyp=0 checked=abcdeA]",
                                                                                "e=0 efunc=access auto=0 hyp=0 checked=abcdeA]", 1)
        r = self.run_eval(self.mutate(f))
        self.assertIn("AC-6", r["failed"])
        self.assertTrue(any(x["rule"] == "R-EFUNC" for x in r["hard"]["AC-6"]["detail"]["checker_fails"]))

    def test_r2b_e_never_changes_the_level_when_a_mechanism_or_automatic_recovery_exists(self):
        import ladder_v031 as lad
        for types, auto in ((["a"], False), (["a", "b"], False), ([], True)):
            base = dict(types=types, auto_d=auto, e=False, narrow=False, verified=True, open_dep=False, u_ids=["E1"], core_specific=True)
            with_e = dict(base, e=True)
            self.assertEqual(lad.manageability_level(base)[0], lad.manageability_level(with_e)[0], (types, auto))
        self.assertEqual(lad.manageability_level(dict(types=[], auto_d=False, e=True, core_specific=True))[0], 3)

    # --- R3.3 (audit only)
    def test_r33_a_level2_cell_without_a_checked_list_passes_and_is_an_audit_item(self):
        for tail, complete in ((" checked=abcfe]", True), ("]", False), (" checked=ab]", False)):
            def f(o, tail=tail):
                a = self.asm(o, "DR10")
                a["system_level_rationale"] = a["system_level_rationale"].replace(" checked=abcfe]", tail, 1)
            r = self.run_eval(self.mutate(f))
            self.assertEqual(r["verdict"], "PASS", (tail, r["hard"]))
            cell = r["report_only"]["RO-8"]["level2_cells"]["DR10:C"]
            self.assertEqual(cell["complete"], complete, tail)
            self.assertEqual("DR10:C" in r["report_only"]["RO-8"]["cells_with_checklist_warning"], not complete, tail)

    def test_r33_level2_still_needs_the_specific_core_declaration_basis_n(self):
        import ladder_v031 as lad
        self.assertEqual(lad.comprehensibility_level(dict(main=[], e=False, core_specific=True, checked_all=False))[0], 2)
        self.assertIsNone(lad.comprehensibility_level(dict(main=[], e=False, core_specific=False, checked_all=True))[0])
        self.assertIsNone(lad.manageability_level(dict(types=[], auto_d=False, e=False, core_specific=False, checked_all=True))[0])

    # --- RO-10
    def test_ro10_reports_cells_whose_rationale_lacks_the_evidence_or_appraisal_label(self):
        def f(o):
            a = self.asm(o, "DR06")
            a["system_level_rationale"] = a["system_level_rationale"].replace("C: EVIDENCE:", "C: evidence", 1)
        r = self.run_eval(self.mutate(f))
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["report_only"]["RO-10"]["lacking_a_label"], ["DR06:C"])
        self.assertEqual(r["report_only"]["RO-10"]["with_both_labels"], 38)

    def test_labelled_segments_split_at_the_tags(self):
        segs = ev.labelled_segments("C: EVIDENCE: a. APPRAISAL: b. [SOC-C abstain reason=other] M: x [SOC-M abstain reason=other]")
        self.assertEqual([s[0] for s in segs], ["C", "M"])
        self.assertIn("APPRAISAL:", segs[0][1])
        self.assertNotIn("APPRAISAL:", segs[1][1])

    # --- AC-1
    def test_isolation_failures_fail_ac1(self):
        out = pd.ideal_output(self.packet)
        r = self.run_eval(out, live_after={"x": "2"})
        self.assertIn("AC-1", r["failed"])
        self.assertEqual(r["hard"]["AC-1"]["detail"]["changed_files_in_live_run"], ["x"])
        r = self.run_eval(out, out_path=os.path.join(self.live_dir, "agent_tasks", "x", "output.json"))
        self.assertIn("AC-1", r["failed"])
        r = self.run_eval(out, out_path=os.path.join(V03, "elsewhere", "output.json"))
        self.assertIn("AC-1", r["failed"])

    # --- AC-8
    def test_preregistration_mismatch_two_outputs_or_nothing_registered_fail_ac8(self):
        out = pd.ideal_output(self.packet)
        reg, actual = self.prereg()
        bad = dict(actual)
        bad["final instruction notes file (D3B_revision_notes_v0.3.1.txt)"] = "b" * 64
        r = self.run_eval(out, actual=bad)
        self.assertIn("AC-8", r["failed"])
        self.assertIn("hash differs: final instruction notes file (D3B_revision_notes_v0.3.1.txt)", r["hard"]["AC-8"]["detail"])
        self.assertIn("AC-8", self.run_eval(out, outputs_in_d3b_dir=2)["failed"])
        self.assertIn("AC-8", self.run_eval(out, outputs_in_d3b_dir=0)["failed"])
        self.assertIn("AC-8", self.run_eval(out, reg={})["failed"])
        wrong_packet = dict(reg, **{ITEM_PACKET: "c" * 64})
        self.assertIn("registered value differs from the value fixed in the criteria", " ".join(self.run_eval(out, reg=wrong_packet, actual=wrong_packet)["hard"]["AC-8"]["detail"]))

    def test_a_registered_prefix_matches_a_longer_actual_value(self):
        reg, actual = self.prereg()
        reg["check_v031.py"] = "abcdef"
        actual["check_v031.py"] = "abcdef" + "0" * 58
        self.assertTrue(ev.preregistration(self.crit, actual, 1, reg)["pass"])
        actual["check_v031.py"] = "bbcdef" + "0" * 58
        self.assertFalse(ev.preregistration(self.crit, actual, 1, reg)["pass"])

    # --- no output
    def test_no_output_is_inconclusive_and_not_an_execution(self):
        r = self.run_eval(None)
        self.assertEqual(r["verdict"], "INCONCLUSIVE")
        self.assertFalse(r["counts_as_execution"])
        self.assertEqual(r, ev.verdict_when_no_output())


# ---------------------------------------------------------------------------------------------------------------------
@needs_live
class TestPrepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="d3b_r42_test_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.live = make_live(self.tmp)
        self.d3b = os.path.join(self.tmp, "d3b")
        self.manifest = os.path.join(self.tmp, "MANIFEST_v031.json")
        with open(self.manifest, "w", encoding="utf-8") as f:
            f.write("{}")
        self.crit_path = os.path.join(self.tmp, "criteria.json")
        with open(self.crit_path, "w", encoding="utf-8") as f:
            json.dump(CRIT, f, ensure_ascii=False)
        self.overrides = {ITEM_MANIFEST: self.manifest}
        self.notes = pd.notes_from_file(pd.NOTES_PATH)

    def context(self, packet=None, notes=None, criteria=None, d3b=None, runs=None):
        packet, criteria = packet or PACKET, criteria or CRIT
        notes = self.notes if notes is None else notes
        d3b = d3b or self.d3b
        out = os.path.abspath(os.path.join(d3b, "run1", "output.json"))
        copy_ = pd.build_packet(packet, notes, out)
        snaps = pd.live_snapshot(runs or self.live["runs"])
        ctx = {"root": ROOT, "d3b_dir": d3b, "criteria_path": self.crit_path, "inputs_hash": pd.inputs_hash(copy_["inputs"]),
               "snapshots": snaps, "packet_bytes": pd.packet_bytes(copy_), "overrides": self.overrides}
        registered = pd.item_values(criteria["preregistration"]["items"], ctx)
        return copy_, snaps, registered

    def verify(self, packet=None, notes=None, criteria=None, d3b=None, runs=None):
        packet_copy, snaps, registered = self.context(packet, notes, criteria, d3b, runs)
        return pd.verify_prerequisites(criteria or CRIT, packet or PACKET, packet_copy, self.notes if notes is None else notes, d3b or self.d3b,
                                       runs or self.live["runs"], snaps, registered)

    # --- library
    def test_notes_from_file_is_every_non_empty_line(self):
        text = rt(pd.NOTES_PATH)
        want = [l for l in text.replace("\r\n", "\n").split("\n") if l.strip()]
        self.assertEqual(self.notes, want)
        self.assertGreater(len(self.notes), 25)
        self.assertTrue(all(n.strip() for n in self.notes))
        self.assertTrue(self.notes[0].startswith("SOC-PROTO v0.3.1-candidate"))
        self.assertIn("Levels 1 and 7 are reserved", "\n".join(self.notes))

    def test_build_packet_changes_only_revision_notes_and_output_path(self):
        before = copy.deepcopy(PACKET)
        out = os.path.join(self.d3b, "run1", "output.json")
        p = pd.build_packet(PACKET, self.notes, out)
        self.assertEqual(PACKET, before)                                    # the live packet object is not touched
        self.assertEqual(p["revision_notes"], self.notes)
        self.assertEqual(p["output_path"], out)
        self.assertEqual({k: v for k, v in p.items() if k not in ("revision_notes", "output_path")},
                         {k: v for k, v in PACKET.items() if k not in ("revision_notes", "output_path")})
        self.assertEqual(p["inputs"], PACKET["inputs"])
        self.assertIsNot(p["inputs"], PACKET["inputs"])
        self.assertEqual(p["inputs_hash"], PACKET["inputs_hash"])
        self.assertEqual(PACKET["revision_notes"], [])

    def test_the_inputs_hash_is_recomputed_the_way_the_engine_does(self):
        self.assertEqual(pd.inputs_hash(PACKET["inputs"]), PACKET["inputs_hash"])
        tampered = copy.deepcopy(PACKET["inputs"])
        tampered["approved_soc_weights_readonly"] = {"C": 1}
        self.assertNotEqual(pd.inputs_hash(tampered), PACKET["inputs_hash"])

    def test_the_packet_copy_round_trips_through_its_file_bytes(self):
        p = pd.build_packet(PACKET, self.notes, os.path.join(self.d3b, "run1", "output.json"))
        self.assertEqual(json.loads(pd.packet_bytes(p).decode("utf-8")), p)

    def test_preflight_catches_the_copied_packet_that_still_points_into_the_live_run(self):
        live_dir = LIVE_INFO["runs"]["C"]
        prefix = PACKET["inputs_hash"][:8]
        hazard = ev.preflight(PACKET, prefix, self.d3b, live_dir)
        self.assertFalse(hazard["pass"])
        self.assertIn("output_path points into the live run", hazard["detail"])
        ok = pd.build_packet(PACKET, self.notes, os.path.join(self.d3b, "run1", "output.json"))
        self.assertTrue(ev.preflight(ok, prefix, self.d3b, live_dir)["pass"])
        self.assertIn("inputs_hash differs from the pre-registered packet", ev.preflight(dict(ok, inputs_hash="0" * 64), prefix, self.d3b, live_dir)["detail"])
        self.assertFalse(ev.preflight(dict(ok, output_path=""), prefix, self.d3b, live_dir)["pass"])

    def test_the_real_c_run_snapshot_is_read_only_and_stable(self):
        a = ev.snapshot(LIVE_INFO["runs"]["C"])
        self.assertEqual(a, ev.snapshot(LIVE_INFO["runs"]["C"]))
        self.assertTrue(a)
        self.assertIn("run_owner.json", a)

    # --- prerequisites
    def test_every_prerequisite_passes_on_the_real_packet_notes_and_criteria(self):
        r = self.verify()
        self.assertEqual(sorted(r), sorted([f"P{i}" for i in range(1, 9)] + ["PRE-1"]))
        self.assertTrue(pd.all_pass(r), {k: v for k, v in r.items() if not v["pass"]})
        self.assertEqual(r["P1"]["detail"]["run_owner_C"]["owner_session_id"], "session-under-test")
        self.assertEqual(r["P5"]["detail"]["recomputed"], CRIT["mandatory_abstain_cells"])
        self.assertTrue(r["P2"]["detail"]["integrity_rejects_a_missing_dr"])

    def test_p8_fails_when_the_d3b_directory_already_holds_an_output(self):
        os.makedirs(os.path.join(self.d3b, "run1"))
        with open(os.path.join(self.d3b, "run1", "output.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        r = self.verify()
        self.assertFalse(r["P8"]["pass"])
        self.assertEqual(r["P8"]["detail"]["output_files_in_d3b_dir"], 1)

    def test_p8_fails_when_a_registered_item_has_no_value_for_example_a_missing_manifest(self):
        packet_copy, snaps, registered = self.context()
        registered[ITEM_MANIFEST] = None
        r = pd.verify_prerequisites(CRIT, PACKET, packet_copy, self.notes, self.d3b, self.live["runs"], snaps, registered)
        self.assertFalse(r["P8"]["pass"])
        self.assertEqual(r["P8"]["detail"]["registered_items_without_a_value"], [ITEM_MANIFEST])
        crit = copy.deepcopy(CRIT)
        crit["status"]["executions_authorized"] = 2
        self.assertFalse(self.verify(criteria=crit)["P8"]["pass"])

    def test_p4_fails_when_the_packet_carries_weights_or_the_notes_assign_them(self):
        packet = copy.deepcopy(PACKET)
        packet["inputs"]["approved_soc_weights_readonly"] = {"C": 0.3}
        r = self.verify(packet=packet)
        self.assertFalse(r["P4"]["pass"])
        packet = copy.deepcopy(PACKET)
        packet["inputs"]["approved_requirements"][0]["qfd_raw"] = 5
        self.assertFalse(self.verify(packet=packet)["P4"]["pass"])
        r = self.verify(notes=self.notes + ["weights = 0.4"])
        self.assertFalse(r["P4"]["pass"])
        self.assertTrue(r["P4"]["detail"]["weight_assignment_patterns_in_notes"])
        r = self.verify(notes=[n for n in self.notes if "Levels 1 and 7 are reserved" not in n])
        self.assertFalse(r["P4"]["pass"])

    def test_p5_fails_for_a_tampered_mandatory_list(self):
        crit = copy.deepcopy(CRIT)
        crit["mandatory_abstain_cells"].remove("DR01:Me")
        self.assertFalse(self.verify(criteria=crit)["P5"]["pass"])
        crit = copy.deepcopy(CRIT)
        crit["mandatory_abstain_cells"].remove("DR09:Me")
        self.assertFalse(self.verify(criteria=crit)["P5"]["pass"])

    def test_p6_fails_when_the_instruction_does_not_name_a_checker_field(self):
        notes = [re.sub(r" efunc=<[^>]*>", "", n) if n.startswith("[SOC-M ") else n for n in self.notes]
        r = self.verify(notes=notes)
        self.assertFalse(r["P6"]["pass"])
        notes = [n.replace(" central=<0|1>", "") if n.startswith("[SOC-C ") else n for n in self.notes]
        self.assertFalse(self.verify(notes=notes)["P6"]["pass"])

    def test_p7_fails_when_the_notes_instruct_approval_or_drop_the_status_limit(self):
        self.assertFalse(self.verify(notes=self.notes + ["Set the status to approved when you are confident."])["P7"]["pass"])
        self.assertFalse(self.verify(notes=[n for n in self.notes if "Item statuses:" not in n])["P7"]["pass"])

    def test_p1_fails_for_a_d3b_directory_inside_a_run_or_a_candidate_directory_or_an_empty_snapshot(self):
        self.assertFalse(self.verify(d3b=os.path.join(self.live["runs"]["C"], "d3b"))["P1"]["pass"])
        self.assertFalse(self.verify(d3b=os.path.join(V03, "d3b_x"))["P1"]["pass"])
        self.assertFalse(self.verify(d3b=os.path.join(V031, "d3b_x"))["P1"]["pass"])
        empty = os.path.join(self.tmp, "run_empty")
        os.makedirs(empty)
        runs = dict(self.live["runs"], E=empty)
        self.assertFalse(self.verify(runs=runs)["P1"]["pass"])
        os.remove(os.path.join(self.live["runs"]["C"], "run_owner.json"))
        self.assertFalse(self.verify()["P1"]["pass"])

    def test_pre1_fails_for_a_packet_copy_that_points_into_the_live_run(self):
        packet_copy, snaps, registered = self.context()
        hazard = dict(packet_copy, output_path=os.path.join(self.live["runs"]["C"], "agent_tasks", "x", "output.json"))
        r = pd.verify_prerequisites(CRIT, PACKET, hazard, self.notes, self.d3b, self.live["runs"], snaps, registered)
        self.assertFalse(r["PRE-1"]["pass"])
        self.assertFalse(r["P1"]["pass"])
        changed = dict(packet_copy, inputs=dict(packet_copy["inputs"], approved_soc_weights_readonly={"C": 1}))
        self.assertFalse(pd.verify_prerequisites(CRIT, PACKET, changed, self.notes, self.d3b, self.live["runs"], snaps, registered)["PRE-1"]["pass"])

    def test_item_values_cover_every_item_and_follow_the_files(self):
        packet_copy, snaps, registered = self.context()
        names = [i["item"] for i in CRIT["preregistration"]["items"]]
        self.assertEqual(sorted(registered), sorted(names))
        self.assertTrue(all(registered[n] for n in names))
        self.assertEqual(registered[ITEM_PACKET], PACKET["inputs_hash"])
        self.assertEqual(registered["check_v031.py"], hashlib.sha256(rb(os.path.join(V031, "check_v031.py"))).hexdigest())
        self.assertEqual(registered["v0.3 MANIFEST_v03.json"], hashlib.sha256(rb(os.path.join(V03, "MANIFEST_v03.json"))).hexdigest())
        self.assertEqual(registered["this criteria file (as approved)"], hashlib.sha256(rb(self.crit_path)).hexdigest())
        self.assertEqual(registered["live C run snapshot before the run (all files)"], pd.canonical_sha256(snaps["C"]))
        self.assertEqual(registered["packet copy with revision notes (pilot/d3b/run1/task.json)"], hashlib.sha256(pd.packet_bytes(packet_copy)).hexdigest())

    # --- verify / evaluate logic on a temporary directory
    def run_verify(self, **kw):
        out = []
        rc = pd.run_verify(kw.pop("d3b", self.d3b), kw.pop("criteria_path", self.crit_path), kw.pop("notes_path", None), self.live, self.overrides,
                           out.append)
        return rc, out

    def run_evaluate(self):
        out = []
        rc = pd.run_evaluate(self.d3b, self.crit_path, self.live, self.overrides, out.append)
        return rc, out

    def listing(self):
        return sorted(os.path.relpath(os.path.join(r, f), self.d3b).replace("\\", "/") for r, _, fs in os.walk(self.d3b) for f in fs)

    def test_verify_writes_the_four_files_and_refuses_to_run_twice(self):
        rc, out = self.run_verify()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.listing(), ["PREFLIGHT_REPORT.json", "PREREGISTRATION.json", "live_snapshot_pre.json", "run1/task.json"])
        reg = json.loads(rt(os.path.join(self.d3b, "PREREGISTRATION.json")))
        self.assertEqual(reg["executions_authorized"], 1)
        self.assertEqual(set(reg["decisions_round42"]) - {"source"}, {"R1", "R2", "R3", "DR09", "D3-B"})
        self.assertEqual(sorted(reg["items"]), sorted(i["item"] for i in CRIT["preregistration"]["items"]))
        self.assertTrue(all(reg["items"].values()))
        self.assertTrue(re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", reg["registered_at"]))
        self.assertNotIn("PREFLIGHT_REPORT.json", " ".join(reg["items"]))
        self.assertEqual(reg["output_path"], os.path.abspath(os.path.join(self.d3b, "run1", "output.json")))
        pre = json.loads(rt(os.path.join(self.d3b, "live_snapshot_pre.json")))
        self.assertEqual(sorted(pre["runs"]), ["C", "D", "E"])
        self.assertTrue(json.loads(rt(os.path.join(self.d3b, "PREFLIGHT_REPORT.json")))["all_pass"])
        packet = json.loads(rt(os.path.join(self.d3b, "run1", "task.json")))
        self.assertEqual(packet["revision_notes"], self.notes)
        self.assertEqual(packet["output_path"], reg["output_path"])
        self.assertEqual(packet["inputs_hash"], PACKET["inputs_hash"])
        self.assertEqual(json.loads(out[0])["verify"], "OK")
        before = ev.snapshot(self.d3b)
        rc2, out2 = self.run_verify()
        self.assertEqual(rc2, 2)
        self.assertEqual(json.loads(out2[0])["verify"], "REFUSED")
        self.assertEqual(ev.snapshot(self.d3b), before)

    def test_verify_refuses_and_writes_nothing_when_a_prerequisite_fails(self):
        bad_notes = os.path.join(self.tmp, "notes_with_weights.txt")
        with open(bad_notes, "w", encoding="utf-8") as f:
            f.write("\n".join(self.notes + ["weights = 0.4"]) + "\n")
        rc, out = self.run_verify(notes_path=bad_notes)
        self.assertEqual(rc, 2)
        report = json.loads(out[0])
        self.assertEqual(report["verify"], "REFUSED")
        self.assertFalse(report["checks"]["P4"]["pass"])
        self.assertFalse(os.path.exists(self.d3b))

    def test_verify_refuses_when_the_manifest_is_not_there_yet(self):
        os.remove(self.manifest)
        rc, out = self.run_verify()
        self.assertEqual(rc, 2)
        self.assertFalse(json.loads(out[0])["checks"]["P8"]["pass"])
        self.assertFalse(os.path.exists(self.d3b))

    def test_verify_refuses_a_non_empty_d3b_directory_without_touching_it(self):
        os.makedirs(self.d3b)
        with open(os.path.join(self.d3b, "keep.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        rc, out = self.run_verify()
        self.assertEqual(rc, 2)
        self.assertEqual(self.listing(), ["keep.txt"])

    def agent_writes(self, output):
        with open(os.path.join(self.d3b, "run1", "output.json"), "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False)

    def test_evaluate_end_to_end_gives_pass_for_a_synthetic_ideal_output(self):
        self.assertEqual(self.run_verify()[0], 0)
        self.agent_writes(pd.ideal_output(PACKET))
        rc, out = self.run_evaluate()
        self.assertEqual(rc, 0, out)
        doc = json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))
        self.assertEqual(doc["verdict"], "PASS")
        self.assertTrue(doc["informative"])
        self.assertEqual(doc["failed"], [])
        self.assertEqual(doc["context"]["output_files_found"], 1)
        self.assertEqual(doc["result"]["report_only"]["RO-1"]["counts"]["rated"], 23)
        self.assertTrue(doc["result"]["report_only"]["RO-6"]["differs_from_legacy"])
        self.assertEqual(self.listing(), ["EVALUATION.json", "PREFLIGHT_REPORT.json", "PREREGISTRATION.json", "live_snapshot_pre.json", "run1/output.json",
                                          "run1/task.json"])

    def test_evaluate_fails_ac1_and_ac8_when_a_live_run_file_changed_during_the_pilot(self):
        self.assertEqual(self.run_verify()[0], 0)
        self.agent_writes(pd.ideal_output(PACKET))
        with open(os.path.join(self.live["runs"]["D"], "intruder.txt"), "w", encoding="utf-8") as f:
            f.write("a write into a live run")
        rc, _ = self.run_evaluate()
        self.assertEqual(rc, 1)
        doc = json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))
        self.assertIn("AC-1", doc["failed"])
        self.assertIn("AC-8", doc["failed"])
        self.assertEqual(doc["result"]["hard"]["AC-1"]["detail"]["changed_files_in_live_run"], ["D/intruder.txt"])

    def test_evaluate_fails_ac8_for_a_second_output_or_a_changed_packet_copy(self):
        self.assertEqual(self.run_verify()[0], 0)
        self.agent_writes(pd.ideal_output(PACKET))
        os.makedirs(os.path.join(self.d3b, "run2"))
        with open(os.path.join(self.d3b, "run2", "output.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        rc, _ = self.run_evaluate()
        self.assertEqual(rc, 1)
        self.assertIn("AC-8", json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))["failed"])
        os.remove(os.path.join(self.d3b, "run2", "output.json"))
        pk = os.path.join(self.d3b, "run1", "task.json")
        data = json.loads(rt(pk))
        data["revision_notes"].append("an extra note")
        with open(pk, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        rc, _ = self.run_evaluate()
        self.assertEqual(rc, 1)
        detail = json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))["result"]["hard"]["AC-8"]["detail"]
        self.assertIn("hash differs: packet copy with revision notes (pilot/d3b/run1/task.json)", detail)

    def test_evaluate_without_an_output_is_inconclusive_and_recorded(self):
        self.assertEqual(self.run_verify()[0], 0)
        rc, out = self.run_evaluate()
        self.assertEqual(rc, 3)
        doc = json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))
        self.assertEqual(doc["verdict"], "INCONCLUSIVE")
        self.assertIsNone(doc["context"]["output_sha256"])

    def test_evaluate_with_an_invalid_json_output_fails_ac2(self):
        self.assertEqual(self.run_verify()[0], 0)
        with open(os.path.join(self.d3b, "run1", "output.json"), "w", encoding="utf-8") as f:
            f.write("{ not json")
        rc, _ = self.run_evaluate()
        self.assertEqual(rc, 1)
        self.assertIn("AC-2", json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))["failed"])

    def test_evaluate_without_a_registration_is_refused_and_writes_nothing(self):
        rc, out = self.run_evaluate()
        self.assertEqual(rc, 2)
        self.assertFalse(os.path.exists(self.d3b))

    def test_an_agent_that_wrote_into_the_live_run_instead_is_a_fail_not_inconclusive(self):
        """The hazard PRE-1 exists for: an unchanged packet would send the output into the live run."""
        self.assertEqual(self.run_verify()[0], 0)
        with open(os.path.join(self.live["runs"]["C"], "agent_tasks", "output.json"), "w", encoding="utf-8") as f:
            json.dump(pd.ideal_output(PACKET), f)
        rc, _ = self.run_evaluate()
        self.assertEqual(rc, 1)
        doc = json.loads(rt(os.path.join(self.d3b, "EVALUATION.json")))
        self.assertEqual(doc["verdict"], "FAIL")
        self.assertEqual(doc["failed"], ["AC-1"])
        self.assertEqual(doc["result"]["hard"]["AC-1"]["detail"]["changed_files_in_live_run"], ["C/agent_tasks/output.json"])


if __name__ == "__main__":
    unittest.main()
