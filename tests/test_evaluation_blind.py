"""Phase 4 expert blind review: package export, leak scanner, blinding key,
returned-ratings import. Ratings used here are synthetic test values."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from smpf_mas.evaluation.blind import (BlindExportRefused, LeakDetected, TEMPLATE_PATH, assign_orders, blind_export,
                                       rating_record, write_workbook)
from smpf_mas.evaluation.cli import register
from smpf_mas.evaluation.leaks import run_literals, scan_package
from smpf_mas.evaluation.ratings import RatingsImportError, import_ratings
from smpf_mas.evaluation.reader import RunReader
from smpf_mas.exports.model import collect
from smpf_mas.schema import validate_named
from smpf_mas.util import read_json

from tests.fixtures.evaluation.builders import FIXTURES, SYN_B, build_runs

EXPERTS = ["E01", "E02", "E03", "E04"]
_SHARED = {}


def setUpModule():
    tmp = Path(tempfile.mkdtemp(prefix="smpf_blind_"))
    runs = build_runs(SYN_B, tmp / "r", ("A", "B1"))
    # a synthetic case whose UR text carries a run-ID-like token: the export must refuse it
    leaky = tmp / "leaky_case"
    shutil.copytree(SYN_B, leaky)
    p = leaky / "structured_needs.json"
    needs = json.loads(p.read_text(encoding="utf-8"))
    needs[0]["text"] += "（參照 RUN-20990101T000000-abcdef）"
    p.write_text(json.dumps(needs, ensure_ascii=False, indent=2), encoding="utf-8")
    _SHARED.update(tmp=tmp, runs=runs, leaky=build_runs(leaky, tmp / "l", ("A", "B1")))


def tearDownModule():
    shutil.rmtree(_SHARED["tmp"], ignore_errors=True)


def _files(d: Path) -> dict:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(d).rglob("*")) if p.is_file()}


class BlindCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.runs = _SHARED["tmp"], _SHARED["runs"]

    def out(self, name="out"):
        return self.tmp / "exports" / f"{self._testMethodName}_{name}"

    def export(self, name="out", experts=EXPERTS, seed="seed-2026", scheme="balanced", **kw):
        return blind_export(self.runs["A"], self.runs["B1"], experts, seed, scheme, self.out(name), **kw)


class TestBlindExport(BlindCase):
    def test_package_is_clean_and_key_is_separate(self):
        res = self.export(include_excerpts=True)
        out = self.out()
        self.assertEqual(sorted(p.name for p in (out / "packages").iterdir()), EXPERTS)
        for e in EXPERTS:
            self.assertEqual(sorted(p.name for p in (out / "packages" / e).iterdir()),
                             [f"rating_record_{e}.json", f"review_{e}.xlsx"])
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["packages", "researcher_only"])
        key = read_json(res["key"])
        self.assertEqual(validate_named("eval_blinding_key", key), [])
        self.assertEqual(Path(res["key"]).parent.name, "researcher_only")
        with RunReader(self.runs["A"]) as ra, RunReader(self.runs["B1"]) as rb:
            lits = run_literals(ra, rb)
            ids = {ra.run_id, rb.run_id}
        self.assertTrue(ids <= set(lits))
        self.assertEqual(scan_package(out / "packages", lits), [])
        for rp in (out / "packages").rglob("*.json"):
            text = rp.read_text(encoding="utf-8")
            self.assertFalse(any(t in text for t in ids | {"B1", "single_llm", "full_mas"}), rp)
        self.assertEqual(sorted(key["experts"]), EXPERTS)
        self.assertEqual(sorted(tuple(v[x] for x in ("X", "Y")) for v in key["experts"].values()),
                         [("A", "B1"), ("A", "B1"), ("B1", "A"), ("B1", "A")])  # balanced, both orders used
        self.assertTrue(key["final_order_shown"])
        self.assertEqual(res["first_presented_counts"], {"A": 2, "B1": 2})
        for e in EXPERTS:
            for rel, sha in key["experts"][e]["package_files"].items():
                self.assertEqual(hashlib.sha256((out / rel).read_bytes()).hexdigest(), sha)

    def test_same_layout_for_both_outputs(self):
        self.export()
        wb = load_workbook(self.out() / "packages" / "E01" / "review_E01.xlsx")
        names = wb.sheetnames
        self.assertEqual(names[:2], ["說明", "共同證據"])
        x = [n[1:] for n in names if n.startswith("X")]
        y = [n[1:] for n in names if n.startswith("Y")]
        self.assertEqual(x, y)
        self.assertEqual(len(x), 5)
        for sx, sy in zip([n for n in names if n.startswith("X")], [n for n in names if n.startswith("Y")]):
            hx = [c.value for c in wb[sx][2]]
            hy = [c.value for c in wb[sy][2]]
            self.assertEqual(hx, hy)
        props = wb.properties
        self.assertEqual((props.created.year, props.modified.year), (2000, 2000))

    def test_deterministic_for_fixed_seed(self):
        k1 = read_json(self.export("a")["key"])
        k2 = read_json(self.export("b")["key"])
        self.assertEqual(_files(self.out("a") / "packages"), _files(self.out("b") / "packages"))
        self.assertEqual(k1["experts"], k2["experts"])
        self.assertEqual(k1["seed"], "seed-2026")

    def test_independent_orders_differ_across_experts_and_are_seeded(self):
        experts = [f"E{i:02d}" for i in range(1, 9)]
        o1 = assign_orders(experts, "seed-2026", "independent")
        self.assertEqual(o1, assign_orders(experts, "seed-2026", "independent"))
        self.assertEqual(len(set(o1.values())), 2)
        b = assign_orders(experts, "seed-2026", "balanced")
        self.assertEqual(sorted(v[0] for v in b.values()), ["A"] * 4 + ["B1"] * 4)
        with self.assertRaises(ValueError):
            assign_orders(experts, "s", "alternating")

    def test_rendering_follows_the_mapping(self):
        with RunReader(self.runs["A"]) as ra:
            ma = collect(ra, ra.run_dir, draft=True)
        mb = copy.deepcopy(ma)
        mb["needs"][0]["text"] = "第二份輸出的需求描述"
        path = self.tmp / "exports" / "mapping.xlsx"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_workbook(path, {"X": "B1", "Y": "A"}, {"A": ma, "B1": mb}, True, ["need_translation"], "t", False)
        wb = load_workbook(path)
        self.assertEqual(wb["X1_使用者需求"]["B3"].value, "第二份輸出的需求描述")
        self.assertEqual(wb["Y1_使用者需求"]["B3"].value, ma["needs"][0]["text"])
        self.assertEqual(wb["共同證據"]["D3"].value, "（未附摘錄）")

    def test_rating_record_follows_template(self):
        tpl = read_json(TEMPLATE_PATH)
        rec = rating_record(tpl, "CASE", "E01")
        self.assertEqual(list(rec), list(tpl))
        self.assertEqual(list(rec["ratings"]), list(tpl["ratings"]))
        self.assertTrue(all(v == {"X": None, "Y": None} for v in rec["ratings"].values()))
        self.assertEqual((rec["scale"], rec["completed_before_system_use"]), (tpl["scale"], False))
        self.assertEqual(validate_named("eval_blind_rating_record", rec), [])

    def test_refusals(self):
        with self.assertRaises(BlindExportRefused):
            blind_export(self.runs["B1"], self.runs["B1"], EXPERTS, "s", "balanced", self.out("same"))
        with self.assertRaises(BlindExportRefused):
            self.export("badid", experts=["E 01"])
        with self.assertRaises(BlindExportRefused):
            self.export("dup", experts=["E01", "E01"])
        with self.assertRaises(BlindExportRefused):
            self.export("noseed", seed="")
        with self.assertRaises(BlindExportRefused):
            self.export("noscheme", scheme=None)
        busy = self.out("busy")
        busy.mkdir(parents=True)
        (busy / "x.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(BlindExportRefused):
            self.export("busy")

    def test_export_fails_closed_on_leak(self):
        leaky = _SHARED["leaky"]
        out = self.out("leak")
        with self.assertRaises(LeakDetected) as cm:
            blind_export(leaky["A"], leaky["B1"], EXPERTS, "s", "balanced", out)
        pats = {f["pattern"] for f in cm.exception.findings}
        self.assertIn("run_id", pats)
        self.assertTrue(any("X1_使用者需求" in f["location"] for f in cm.exception.findings))
        self.assertFalse(out.exists())


class TestLeakScanner(BlindCase):
    def test_planted_run_id_and_condition_strings_are_caught(self):
        self.export()
        src = self.out() / "packages"
        with RunReader(self.runs["B1"]) as rb:
            run_id = rb.run_id
        cases = {}
        for name in ("cell", "property", "filename", "json"):
            d = self.tmp / "exports" / f"planted_{name}"
            shutil.copytree(src, d)
            cases[name] = d
        wbp = cases["cell"] / "E01" / "review_E01.xlsx"
        wb = load_workbook(wbp)
        wb["X5_排序"]["A20"] = f"note {run_id}"
        wb.save(wbp)
        wbp = cases["property"] / "E02" / "review_E02.xlsx"
        wb = load_workbook(wbp)
        wb.properties.creator = "full_mas run"
        wb.save(wbp)
        (cases["filename"] / "E03" / "B1_notes.json").write_text("{}", encoding="utf-8")
        rp = cases["json"] / "E04" / "rating_record_E04.json"
        rec = json.loads(rp.read_text(encoding="utf-8"))
        rec["comments"] = "passed G2 after quality_checker review"
        rp.write_text(json.dumps(rec), encoding="utf-8")
        expect = {"cell": {"run_id", "literal"}, "property": {"condition_name", "multi_agent"},
                  "filename": {"condition_id"}, "json": {"gate", "agent_id"}}
        for name, d in cases.items():
            with self.subTest(case=name):
                found = scan_package(d, [run_id])
                self.assertTrue(expect[name] <= {f["pattern"] for f in found}, found)
        self.assertEqual(scan_package(src, [run_id]), [])


class TestRatingsImport(BlindCase):
    A_VALS = {"E01": 4, "E02": 5, "E03": 3, "E04": 4}
    B_VALS = {"E01": 2, "E02": 3, "E03": 2, "E04": 5}

    def filled(self, name="out", completed=None):
        res = self.export(name)
        key = read_json(res["key"])
        recdir = self.out(name) / "returned"
        recdir.mkdir()
        for e in EXPERTS:
            rec = read_json(self.out(name) / "packages" / e / f"rating_record_{e}.json")
            inv = {cond: lab for lab, cond in key["experts"][e].items() if lab in ("X", "Y")}
            for dim in rec["ratings"]:
                rec["ratings"][dim][inv["A"]] = self.A_VALS[e]
                rec["ratings"][dim][inv["B1"]] = self.B_VALS[e]
            rec["completed_before_system_use"] = (completed or {}).get(e, True)
            (recdir / f"{e}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        return res["key"], recdir

    def test_roundtrip_unblinds_and_summarises(self):
        key, recdir = self.filled()
        s = import_ratings(key, [recdir])
        self.assertEqual(s["included_experts"], EXPERTS)
        for dim, by in s["by_dimension"].items():
            # A: [4,5,3,4] -> median 4, range 3-5; B1: [2,3,2,5] -> median 2.5, range 2-5
            self.assertEqual(by["A"], {"n": 4, "n_missing": 0, "median": 4.0, "min": 3, "max": 5})
            self.assertEqual(by["B1"], {"n": 4, "n_missing": 0, "median": 2.5, "min": 2, "max": 5})
        self.assertEqual(s["unblinded_records"]["E02"]["ratings"]["need_translation"], {"A": 5, "B1": 3})
        self.assertIn("no inferential", s["note"])

    def test_not_confirmed_before_system_use_is_excluded(self):
        key, recdir = self.filled(completed={"E04": False})
        s = import_ratings(key, [recdir])
        self.assertEqual([x["expert_id"] for x in s["excluded"]], ["E04"])
        by = s["by_dimension"]["need_translation"]
        self.assertEqual(by["A"], {"n": 3, "n_missing": 0, "median": 4, "min": 3, "max": 5})
        self.assertEqual(by["B1"]["median"], 2)

    def test_null_is_missing_not_zero(self):
        key, recdir = self.filled()
        p = recdir / "E01.json"
        rec = read_json(p)
        rec["ratings"]["need_translation"] = {"X": None, "Y": None}
        p.write_text(json.dumps(rec), encoding="utf-8")
        by = import_ratings(key, [recdir])["by_dimension"]["need_translation"]
        self.assertEqual((by["A"]["n"], by["A"]["n_missing"], by["A"]["median"]), (3, 1, 4))

    def test_rejects_out_of_scale_and_non_integer(self):
        key, recdir = self.filled()
        good = read_json(recdir / "E01.json")
        for v in read_json(FIXTURES / "invalid_rating_values.json")["values"]:
            with self.subTest(value=v):
                rec = copy.deepcopy(good)
                rec["ratings"]["need_translation"]["X"] = v
                (recdir / "E01.json").write_text(json.dumps(rec), encoding="utf-8")
                with self.assertRaises(RatingsImportError):
                    import_ratings(key, [recdir])
        edits = {"unknown_expert": lambda r: r.update(expert_id="E99"),
                 "wrong_case": lambda r: r.update(case_id="OTHER"),
                 "flag_not_bool": lambda r: r.update(completed_before_system_use="yes"),
                 "extra_key": lambda r: r.update(condition="A"),
                 "missing_dimension": lambda r: r["ratings"].pop("need_translation"),
                 "relabelled": lambda r: r.update(presentation_order=["Y", "X"])}
        for name, edit in edits.items():
            with self.subTest(edit=name):
                rec = copy.deepcopy(good)
                edit(rec)
                (recdir / "E01.json").write_text(json.dumps(rec), encoding="utf-8")
                with self.assertRaises(RatingsImportError):
                    import_ratings(key, [recdir])
        (recdir / "E01.json").write_text(json.dumps(good), encoding="utf-8")
        (recdir / "E01_copy.json").write_text(json.dumps(good), encoding="utf-8")
        with self.assertRaises(RatingsImportError):
            import_ratings(key, [recdir])

    def test_cli_export_and_import(self):
        p = argparse.ArgumentParser()
        register(p.add_subparsers(dest="cmd", required=True))

        def run(*argv):
            args = p.parse_args(["eval", *map(str, argv)])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = args.fn(args)
            return rc, json.loads(buf.getvalue())

        out = self.out("cli")
        rc, res = run("blind-export", "--a", self.runs["A"], "--b1", self.runs["B1"], "--experts", "E01,E02",
                      "--seed", "7", "--scheme", "independent", "--out", out)
        self.assertEqual((rc, res["status"]), (0, "exported"))
        rc, res = run("leak-scan", out / "packages")
        self.assertEqual((rc, res["status"]), (0, "clean"))
        rc, res = run("blind-import", "--key", out / "researcher_only" / "blinding_key.json", out / "packages" / "E01")
        self.assertEqual(rc, 0)
        self.assertEqual(res["by_dimension"]["need_translation"]["A"]["n"], 0)  # unfilled record: not confirmed, all null
        rc, res = run("blind-export", "--a", self.runs["A"], "--b1", self.runs["B1"], "--experts", "E01",
                      "--seed", "7", "--scheme", "balanced", "--out", out)
        self.assertEqual((rc, res["status"]), (2, "refused"))


if __name__ == "__main__":
    unittest.main()
