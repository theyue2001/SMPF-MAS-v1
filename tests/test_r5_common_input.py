"""R5 common structured input (engine 0.32.0, researcher's decision of 2026-12-14), verified on a SYNTHETIC case only.

The research team's case background (purpose, subjects, method, execution), extracted once from the original form with
its column names and verbatim text, is registered in the bundle and read by the context analysis of A and B1 alike as
context only - never as evidence. The interview answers stay the only evidence. Nothing here uses real data: the
background text below is invented, the case is the repository's synthetic SYN_R3_SMART_AC bundle, the answers are the
scripted fixture answers. DEVELOPMENT only.

Checks: loader and hash behaviour (a case without a background keeps its hash), strict registration format, A and B1
packets carry identical background and evidence at the start of the analysis, the background is labelled as not
evidence and does not reach later stages, a deliberate mismatch is caught by tools/check_common_input.py, and the
isolated A / B1 packages carry the same case file byte for byte.
"""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import evidence as ev
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import CASE_BACKGROUND_SCHEMA, CaseLoadError, load_bundle
from smpf_mas.isolation import package as iso
from smpf_mas.util import read_json, sha256_obj
from smpf_mas.workflow import MASRun

from tests.helpers import TmpCase, submit_output
from tests.r3_helpers import answer
from tools import check_common_input as cci

ROOT = Path(__file__).resolve().parents[1]
CID = "SYN_R3_SMART_AC"
BUNDLE = ROOT / "tests" / "fixtures" / "r3_semantic" / f"{CID}.json"
FOLDER = ROOT / "tests" / "fixtures" / "r3_two_scenarios" / CID
CONFIG = ROOT / "configs" / "synthetic_r3_engineering_test_v3_ra1.json"
MODEL = "claude-sonnet-5-5"
# the real form's column names; the text is INVENTED for this test (synthetic)
HEADERS = ("研究主題與目的", "研究對象與相關背景", "實際採用的研究方法", "研究期間與執行方式")
TEXTS = ("【合成】探討虛構家電使用情境中的需求。", "【合成】虛構受訪者三位，皆為假設人物。\n第二行說明。\n第三行說明。",
         "【合成】訪談", "【合成】虛構期間，分三次進行。\n第二行。\n第三行。")


def background(texts=TEXTS) -> dict:
    return {"schema": CASE_BACKGROUND_SCHEMA, "use": "context_only_not_evidence",
            "source": {"file_name": "synthetic.xlsx", "file_sha256": "0" * 64, "sheet": "s", "response_row": 2,
                       "form_submitted_at": "synthetic",
                       "field_mapping": [{"role": r, "field_name": h} for r, h in
                                         zip(("研究目的", "研究對象", "研究方法", "執行方式"), HEADERS)]},
            "fields": [{"field_name": h, "text": t} for h, t in zip(HEADERS, texts)]}


def write_bundle(dst: Path, bg=None, name=f"{CID}.json") -> Path:
    b = read_json(BUNDLE)
    if bg is not None:
        b.setdefault("background_scope", {})["case_background"] = bg
    dst.mkdir(parents=True, exist_ok=True)
    p = dst / name
    p.write_text(json.dumps(b, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def first_packet(run, folder, until: str):
    """Drive a run with the scripted answers until a task packet of kind `until` is pending; return that packet."""
    for _ in range(12):
        st = run.advance()
        tasks = st.get("pending_tasks") or st.get("pending_agent_tasks") or []
        for t in tasks:
            pk = read_json(t["packet_path"])
            if pk["task"] == until:
                return pk
        for t in tasks:
            pk = read_json(t["packet_path"])
            submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
    raise AssertionError(f"no {until} packet appeared")


class Loader(TmpCase):
    def test_synthetic_text_carries_no_identifier(self):
        self.assertEqual(ev.pii_flags(json.dumps(background()["fields"], ensure_ascii=False)), [])  # not the hash

    def test_registered_background_is_kept_verbatim_and_enters_the_input_hash(self):
        base = load_bundle(write_bundle(self.tmp / "a"))
        withbg = load_bundle(write_bundle(self.tmp / "b", background()))
        self.assertEqual([f["field_name"] for f in withbg.case_background["fields"]], list(HEADERS))
        self.assertEqual([f["text"] for f in withbg.case_background["fields"]], list(TEXTS))  # incl. line breaks
        self.assertNotEqual(base.input_hash, withbg.input_hash)
        # evidence, title, contexts, authorization are exactly the base case's
        for k in ("evidence", "title", "contexts", "authorization", "need_clues"):
            self.assertEqual(getattr(base, k), getattr(withbg, k), k)
        # a case without a registration keeps its hash and has no such entry
        self.assertNotIn("case_background", base.input_payload())
        self.assertEqual(base.case_background, {})
        # one changed character changes the hash
        other = load_bundle(write_bundle(self.tmp / "c", background(("【合成】探討虛構家電使用情境中的需求！",) + TEXTS[1:])))
        self.assertNotEqual(withbg.input_hash, other.input_hash)

    def test_registration_format_is_strict(self):
        def mutate(f):
            b = background()
            f(b)
            return b
        bad = {
            "wrong schema": mutate(lambda b: b.update(schema="x")),
            "use not context only": mutate(lambda b: b.update(use="evidence")),
            "no source hash": mutate(lambda b: b["source"].pop("file_sha256")),
            "no fields": mutate(lambda b: b.update(fields=[])),
            "duplicate name": mutate(lambda b: b["fields"][1].update(field_name=HEADERS[0])),
            "empty text": mutate(lambda b: b["fields"][2].update(text="  ")),
            "extra key in a field": mutate(lambda b: b["fields"][0].update(evidence_id="E1")),
            "not an object": [],
        }
        for why, raw in bad.items():
            with self.subTest(why):
                with self.assertRaises(CaseLoadError):
                    load_bundle(write_bundle(self.tmp / why.replace(" ", "_"), raw))


class Runs(TmpCase):
    def new_pair(self, bg, tag="x"):
        p = write_bundle(self.tmp / f"case_{tag}", bg)
        cfg = read_json(CONFIG)
        a = BaselineRun.create(load_bundle(p), ClaudeCodeTaskBackend(), cfg, self.runs / f"A_{tag}")
        b = MASRun.create(load_bundle(p), "B1", ClaudeCodeTaskBackend(), cfg, self.runs / f"B1_{tag}")
        return a, b

    def test_a_and_b1_read_the_same_background_and_evidence_at_the_start(self):
        a, b = self.new_pair(background())
        pa, pb = first_packet(a, FOLDER, "context_analysis"), first_packet(b, FOLDER, "context_analysis")
        for pk in (pa, pb):
            self.assertEqual([f["text"] for f in pk["inputs"]["case_background"]["fields"]], list(TEXTS))
            self.assertEqual([f["field_name"] for f in pk["inputs"]["case_background"]["fields"]], list(HEADERS))
            self.assertIn("NOT evidence", pk["inputs"]["case_background"]["use"])
        self.assertEqual(pa["inputs"]["case_background"], pb["inputs"]["case_background"])
        self.assertEqual(pa["inputs"]["evidence"], pb["inputs"]["evidence"])
        self.assertEqual(pa["inputs"]["case_title"], pb["inputs"]["case_title"])
        # the background has no Evidence ID and is not in the evidence list
        self.assertTrue(all(e["evidence_id"] for e in pa["inputs"]["evidence"]))
        self.assertFalse(any(TEXTS[0] in json.dumps(e, ensure_ascii=False) for e in pa["inputs"]["evidence"]))
        # the acceptance tool agrees, item by item
        res = cci.compare(cci.fingerprint(a.run_dir), cci.fingerprint(b.run_dir),
                          expect_input_hash=load_bundle(write_bundle(self.tmp / "h", background())).input_hash,
                          expect_fields_sha=sha256_obj(background()["fields"]))
        self.assertEqual({r["item"]: r["result"] for r in res},
                         {k: "PASS" for k in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9")}, res)
        self.assertEqual(read_json(a.run_dir / "run.json")["input_hash"], read_json(b.run_dir / "run.json")["input_hash"])

    def test_the_background_does_not_reach_later_stages(self):
        a, b = self.new_pair(background(), "later")
        for run in (a, b):
            pk = first_packet(run, FOLDER, "structure_needs")
            self.assertNotIn("case_background", pk["inputs"])
            self.assertNotIn(TEXTS[0], json.dumps(pk, ensure_ascii=False))

    def test_a_case_without_background_is_unchanged(self):
        a, b = self.new_pair(None, "none")
        for run in (a, b):
            pk = first_packet(run, FOLDER, "context_analysis")
            self.assertNotIn("case_background", pk["inputs"])
        res = {r["item"]: r["result"] for r in cci.compare(cci.fingerprint(a.run_dir), cci.fingerprint(b.run_dir))}
        self.assertEqual((res["C4"], res["C7"], res["C9"]), ("FAIL", "FAIL", "NOT_VERIFIED"))  # nothing to compare

    def test_a_deliberate_mismatch_is_caught(self):
        p1, p2 = write_bundle(self.tmp / "m1", background()), write_bundle(self.tmp / "m2", background(
            TEXTS[:3] + ("【合成】虛構期間，分四次進行。\n第二行。\n第三行。",)))
        cfg = read_json(CONFIG)
        a = BaselineRun.create(load_bundle(p1), ClaudeCodeTaskBackend(), cfg, self.runs / "mA")
        b = MASRun.create(load_bundle(p2), "B1", ClaudeCodeTaskBackend(), cfg, self.runs / "mB")
        first_packet(a, FOLDER, "context_analysis")
        first_packet(b, FOLDER, "context_analysis")
        res = {r["item"]: r["result"] for r in cci.compare(cci.fingerprint(a.run_dir), cci.fingerprint(b.run_dir))}
        self.assertEqual((res["C1"], res["C4"], res["C7"]), ("FAIL", "FAIL", "FAIL"))
        self.assertEqual((res["C5"], res["C6"]), ("PASS", "PASS"))  # the evidence itself is still the same

    def test_a_run_that_has_not_started_is_not_verified(self):
        a, b = self.new_pair(background(), "early")
        res = {r["item"]: r["result"] for r in cci.compare(cci.fingerprint(a.run_dir), cci.fingerprint(b.run_dir))}
        self.assertEqual((res["C3"], res["C4"], res["C5"]), ("NOT_VERIFIED",) * 3)
        self.assertEqual((res["C1"], res["C2"]), ("PASS", "PASS"))


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_r5_"))
        cls.bundle = write_bundle(cls.tmp / "case", background())
        cls.rec = iso.build(cls.bundle, out_root=cls.tmp / "pk", config_path=CONFIG, model_id=MODEL,
                            build_id="ISO-UT-R5", audit_base=cls.tmp / "audit")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_both_packages_carry_the_same_case_file_and_input_version(self):
        a = Path(self.rec["packages"]["A"]["project_root"])
        b = Path(self.rec["packages"]["B1"]["project_root"])
        for p in (a, b):
            self.assertTrue(iso.verify_package(p)["ok"], iso.verify_package(p))
        ids = [read_json(p / iso.PACKAGE_FILE) for p in (a, b)]
        want = load_bundle(self.bundle).input_hash
        self.assertEqual({i["case"]["input_hash"] for i in ids}, {want})
        ca, cb = (a / "cases" / self.bundle.name), (b / "cases" / self.bundle.name)
        self.assertEqual(ca.read_bytes(), self.bundle.read_bytes())
        self.assertEqual(ca.read_bytes(), cb.read_bytes())
        self.assertEqual(load_bundle(ca).case_background, load_bundle(cb).case_background)
        vp = iso.verify_pair(a, b)
        res = {c["check"]: c["result"] for c in vp["checks"]}
        for k in ("common_files_identical", "experiment_parameters", "separate_roots_and_storage"):
            self.assertEqual(res[k], "pass", (k, vp))


if __name__ == "__main__":
    unittest.main()
