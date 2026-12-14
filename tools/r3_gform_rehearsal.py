"""Local rehearsal of the Google Forms route (DEVELOPMENT, SYNTHETIC; nothing here is a research result).

Real engine, conditions A and B1, SYNTHETIC smart-air-conditioner case, scripted subagent answers (labelled test
doubles). The five "participants" are a seeded generator that writes Google-Forms-shaped CSVs; the CSVs go through
tools/r3_gform_csv_to_aggregate.py; the emitted X02A / X04A are imported into the SAME runs with the engine's own
import function. Run with an interpreter that has reportlab / openpyxl (the engine's export needs them):

    /opt/miniconda3/bin/python tools/r3_gform_rehearsal.py --out ~/Desktop/SMPF_GFORM_REHEARSAL_20261214
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import hashlib
import io
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import ENGINE_VERSION, consensus, rating_input, rating_pair_check  # noqa: E402
from smpf_mas import r3_export as rx  # noqa: E402
from smpf_mas.agents.backends import ClaudeCodeTaskBackend  # noqa: E402
from smpf_mas.baseline import BaselineRun  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402
from smpf_mas.exports.runner import export_run  # noqa: E402
from smpf_mas.schema import validate_named  # noqa: E402
from smpf_mas.util import now_iso, read_json  # noqa: E402
from tests.helpers import submit_output  # noqa: E402
from tests.r3_helpers import answer  # noqa: E402
from tests.test_r3_gov_v2_flows import v2edit  # noqa: E402
from tests.test_rating_input import IndependentFlows, icfg as _icfg  # noqa: E402
from tools import r3_gform_csv_to_aggregate as cv  # noqa: E402

CFG_OVER: dict = {}   # set by --policy-config: the registered rating_release_policy of the R4 formal-config proposal


def icfg(**kw) -> dict:
    return _icfg(**dict(CFG_OVER, **kw))


ROSTER = ["P01", "P02", "P03", "P04", "P05"]
# researcher-assigned rotation (rehearsal values): who sees X first. X = A, Y = B1 in this rehearsal.
PLAN = {"order_scheme_id": "REHEARSAL-ROTATION-v1", "form_labels": {"A": "X", "B1": "Y"},
        "rater_order": {"P01": ["X", "Y"], "P02": ["Y", "X"], "P03": ["X", "Y"], "P04": ["Y", "X"], "P05": ["X", "Y"]}}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_cv(argv: list) -> tuple:
    buf = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = cv.main(argv)
    out = buf.getvalue()
    return rc, (json.loads(out) if out.strip().startswith("{") else {"stdout": out, "stderr": err.getvalue()})


class Rehearsal(IndependentFlows):
    def runTest(self):  # pragma: no cover - harness object only
        pass

    # -- drive a run until it needs a rating or ends
    def advance_to_wait(self, run, folder, is_a: bool) -> dict:
        for _ in range(80):
            st = run.advance() if is_a else self.pump_b1(run, folder, edit=v2edit())
            if st["status"] == "awaiting_agent" and is_a:
                for task in st["pending_agent_tasks"]:
                    pk = read_json(task["packet_path"])
                    submit_output(pk, json.dumps(answer(folder, pk, edit=v2edit()), ensure_ascii=False), encoding="utf-8")
                continue
            if st["status"] == "awaiting_human":
                req = run.requests()[0]
                self.decide(run, "accept",
                            issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
                continue
            return st
        raise RuntimeError("run did not settle")


def plan_hours(cond: str, raters: list) -> list:
    """Timestamp hours (PM) that follow the researcher's rotation: the first-planned form is filled at 3, the second at 5."""
    lab = PLAN["form_labels"][cond]
    return [3 + 2 * PLAN["rater_order"][c].index(lab) for c in raters]


def synth_csv(path: Path, titles: list, raters: list, seed: int, low: int, high: int, hours: list,
              mutate=None) -> None:
    """A Google-Forms-shaped CSV of SYNTHETIC ratings (zh-TW timestamps). `mutate(rows)` injects a defect."""
    rng = random.Random(seed)
    rows = []
    for i, code in enumerate(raters):
        rows.append([f"2026/12/14 下午 {hours[i]}:{10 + i}:00", code] + [str(rng.randint(low, high)) for _ in titles])
    if mutate:
        mutate(rows)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["時間戳記", "評分者代碼"] + titles)
        w.writerows(rows)


def titles_of(qdir: Path, cond: str, step: int) -> list:
    with (qdir / f"form_questions_{cond}_step{step}.csv").open(encoding="utf-8-sig", newline="") as fh:
        return [r["question_title"] for r in csv.DictReader(fh)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--policy-config", help="a FORMAL experiment config (e.g. the R4 proposal): its rating_release_policy "
                    "(RESEARCHER_APPROVED + approval_ref) is used for every run, so X01 / X02A / X04A carry it and the "
                    "FORMAL view of the converted file can be checked against it")
    a = ap.parse_args(argv)
    CFG_OVER.clear()
    if a.policy_config:
        CFG_OVER["rating_release_policy"] = json.loads(Path(a.policy_config).read_text(encoding="utf-8"))["rating_release_policy"]
    out = Path(a.out).expanduser()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    t = Rehearsal()
    t.setUp()
    res = {"engine_version": ENGINE_VERSION, "contract": rating_input.SCHEMA_VERSION, "label": "DEVELOPMENT / SYNTHETIC",
           "steps": {}, "negatives": {}, "engine": {}}
    try:
        runs = {}
        for cond in ("A", "B1"):
            folder = t.fresh_folder()
            run = (BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), icfg(), t.runs) if cond == "A"
                   else t.new_b1(folder, icfg()))
            runs[cond] = (run, folder)
        for step in (5, 10):
            sd = out / f"step{step}"
            (sd / "pending").mkdir(parents=True)
            (sd / "forms").mkdir()
            (sd / "csv").mkdir()
            st = {c: t.advance_to_wait(runs[c][0], runs[c][1], c == "A") for c in runs}
            res["steps"][str(step)] = {"engine_status_before": {c: s["status"] for c, s in st.items()}}
            assert all(s["status"] == "waiting_user_rating" and s["waiting_user_rating"]["step"] == step
                       for s in st.values()), st
            pend = {}
            for c, (run, _) in runs.items():
                e, doc, psha = t.pending(run, step)
                pf = sd / "pending" / Path(e["file"]).name
                shutil.copy2(Path(run.run_dir) / e["file"], pf)
                assert sha(pf) == psha
                pend[c] = pf
                res["steps"][str(step)].setdefault("x01_x03_release_policy", {})[c] = doc["release_policy"]
                rc, rep = run_cv(["questions", str(pf), "--out-dir", str(sd / "forms")])
                assert rc == 0, rep
            low, high = rating_input.SCALE[step]
            for c in pend:
                synth_csv(sd / "csv" / f"responses_{c}.csv", titles_of(sd / "forms", c, step), ROSTER,
                          seed=(1400 if c == "A" else 1401) + step, low=low, high=high, hours=plan_hours(c, ROSTER))
            plan = out / "presentation_plan_REHEARSAL.json"
            plan.write_text(json.dumps(PLAN, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            base = ["convert", "--input", str(pend["A"]), str(sd / "csv" / "responses_A.csv"), "--input", str(pend["B1"]),
                    str(sd / "csv" / "responses_B1.csv"), "--raters", ",".join(ROSTER), "--plan", str(plan),
                    "--simulated", "--out-dir", str(sd / "converted")]
            rc, chk = run_cv(base)
            res["steps"][str(step)]["check_only"] = {"rc": rc, **chk}
            assert rc == 0 and chk["status"] == "CHECKED_NOT_EMITTED" and not list((sd / "converted").glob("X0*")), chk
            rc, emit = run_cv(base + ["--emit"])
            assert rc == 0 and emit["status"] == "EMITTED", emit
            res["steps"][str(step)]["emit"] = {"rc": rc, **emit}
            res["steps"][str(step)]["imports"] = {}
            for c, (run, _) in runs.items():
                f = sd / "converted" / f"{cv.OUT_PREFIX[step]}_{run.ctx.run_id}.json"
                doc = json.loads(f.read_bytes())
                ir = consensus.import_file(run.ctx, run.run_dir, f, "REHEARSAL-RESEARCHER (not a person)", now_iso())
                res["steps"][str(step)]["imports"][c] = {"file": f.name, "file_sha256": sha(f), "import_result": ir,
                                                         "schema_errors": validate_named(cv.OUT_SCHEMA[step], doc)}
                assert ir["status"] == "imported" and ir["waiting"] == 0, ir
            # FORMAL view of the SAME file: what would still be refused (no import is made)
            fdoc = json.loads((sd / "converted" / f"{cv.OUT_PREFIX[step]}_{runs['A'][0].ctx.run_id}.json").read_bytes())
            e, pdoc, psha = t.pending(runs["A"][0], step)
            fdoc = dict(fdoc, evaluation_mode="FORMAL", contains_simulated=False)
            pdoc = dict(pdoc, evaluation_mode="FORMAL")
            res["steps"][str(step)]["formal_view_of_same_file"] = consensus.validate_aggregate_response(
                step, pdoc, psha, fdoc, run_mode="FORMAL", config=icfg(evaluation_mode="FORMAL"), confirmed={})
            if step == 5:
                res["negatives"] = negatives(t, out, sd, pend)
            else:
                res["negatives"].update(negatives10(out, sd, pend))
        # finish both runs
        for c, (run, folder) in runs.items():
            st = t.advance_to_wait(run, folder, c == "A")
            res["engine"][c] = {"final_status": st["status"]}
            exp = export_run(run.run_dir)
            d = out / "final" / c
            d.mkdir(parents=True)
            shutil.copy2(exp["x05"]["path"], d / "X05_sealed_results.json")
            x05 = read_json(d / "X05_sealed_results.json")
            res["engine"][c].update(export_check=exp["export_check"]["status"], schema_errors=validate_named(
                "r3x05_sealed_results", x05), engine_rules=rx.x05_problems(x05) + rx.recompute_problems(x05),
                publication=x05.get("publication_status") or x05.get("release_status"),
                decimal_importance=[n["importance"] for n in x05["needs"]],
                ranks_visible=[(r.get("requirement_id"), r.get("rank")) for r in (x05.get("requirements") or [])][:3])
        res["engine"]["pair_check"] = rating_pair_check.compare(runs["A"][0].run_dir, runs["B1"][0].run_dir)
        res["engine_insufficient_flow"] = insufficient_flow(t, out)
    finally:
        t.tearDown()
    (out / "rehearsal_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n",
                                               encoding="utf-8")
    ok = (all(res["engine"][c]["final_status"] == "completed" and res["engine"][c]["export_check"] == "pass"
              and not res["engine"][c]["schema_errors"] and not res["engine"][c]["engine_rules"] for c in ("A", "B1"))
          and all(v["as_expected"] for v in res["negatives"].values()))
    print(json.dumps({"all_expected": ok, "engine": {c: res["engine"][c]["final_status"] for c in ("A", "B1")},
                      "negatives": {k: v["as_expected"] for k, v in res["negatives"].items()}}, ensure_ascii=False,
                     indent=2))
    return 0 if ok else 1


def negatives(t, out: Path, sd: Path, pend: dict) -> dict:
    """Step 5 defects: each must give the stated outcome; nothing is imported."""
    res = {}
    qd = sd / "forms"
    low, high = rating_input.SCALE[5]
    base_titles = {c: titles_of(qd, c, 5) for c in ("A", "B1")}
    nd = out / "negative_cases"
    nd.mkdir()

    def case(name, expect_rc, expect_text, mut_a=None, mut_b=None, titles_b=None, extra=None, raters=None, emit=True, plan_on=False):
        d = nd / name
        d.mkdir()
        synth_csv(d / "A.csv", base_titles["A"], ROSTER, 7, low, high, plan_hours("A", ROSTER), mut_a)
        synth_csv(d / "B1.csv", titles_b or base_titles["B1"], ROSTER, 8, low, high, plan_hours("B1", ROSTER), mut_b)
        argv = ["convert", "--input", str(pend["A"]), str(d / "A.csv"), "--input", str(pend["B1"]), str(d / "B1.csv"),
                "--raters", ",".join(ROSTER), "--simulated", "--out-dir", str(d / "converted")] + (["--emit"] if emit else []) \
            + (["--plan", str(out / "presentation_plan_REHEARSAL.json")] if plan_on else []) + (extra or [])
        rc, rep = run_cv(argv)
        text = json.dumps(rep, ensure_ascii=False)
        res[name] = {"rc": rc, "expected_rc": expect_rc, "expected_text": expect_text, "status": rep.get("status"),
                     "errors": rep.get("errors"), "warnings": rep.get("warnings"),
                     "emitted": [e["file"] for e in rep.get("emitted", [])],
                     "as_expected": rc == expect_rc and expect_text in text}
        return rep

    def dup(rows):
        rows.append(list(rows[2]))  # P03 submits twice (spreadsheet row 7)
    case("dup_submission", 2, "重複提交", mut_a=dup)

    case("dup_resolved_by_researcher_exclusion", 0, "EMITTED", mut_a=dup,
         extra=["--exclude-row", "A:7", "--exclude-reason", "REHEARSAL: researcher keeps the first P03 row"])
    case("only_one_condition_rater", 0, "只評一組", mut_b=lambda rows: rows.__delitem__(4))
    case("no_show_in_both", 0, "缺交", mut_a=lambda rows: rows.__delitem__(1), mut_b=lambda rows: rows.__delitem__(1))
    case("score_out_of_range", 2, "不是 1–5 的整數", mut_a=lambda rows: rows[0].__setitem__(3, "6"))
    case("score_zero", 2, "不是 1–5 的整數", mut_a=lambda rows: rows[1].__setitem__(4, "0"))
    case("score_decimal", 2, "不是 1–5 的整數", mut_b=lambda rows: rows[0].__setitem__(2, "3.5"))
    case("score_unable_to_judge_text", 2, "不是 1–5 的整數", mut_b=lambda rows: rows[3].__setitem__(5, "無法判斷"))
    case("blank_required_cell", 0, "空白", mut_a=lambda rows: rows[2].__setitem__(4, ""))
    case("unknown_rater_code", 2, "不在名單", mut_a=lambda rows: rows[0].__setitem__(1, "P09"))
    case("bad_rater_format", 2, "格式不是", mut_a=lambda rows: rows[0].__setitem__(1, "王小明"))
    case("form_built_from_other_condition", 2, "匿名版本碼", titles_b=base_titles["A"])
    case("order_differs_from_plan", 0, "呈現順序：P01 計畫先填 X", plan_on=True,
         mut_a=lambda rows: rows[0].__setitem__(0, "2026/12/14 下午 9:10:00"))
    case("question_removed_from_form", 2, "沒有對應欄位", titles_b=[t_ for t_ in base_titles["B1"][:-1]],
         mut_b=None)
    return res




def negatives10(out: Path, sd: Path, pend: dict) -> dict:
    """Step 10 (1-7 scale, three dimensions per DR): an 8 is out of range; the same CSV without the 8 passes."""
    d = out / "negative_cases" / "step10_score_8"
    d.mkdir(parents=True)
    ts = {c: titles_of(sd / "forms", c, 10) for c in ("A", "B1")}
    synth_csv(d / "A.csv", ts["A"], ROSTER, 7, 1, 7, plan_hours("A", ROSTER), lambda rows: rows[0].__setitem__(5, "8"))
    synth_csv(d / "B1.csv", ts["B1"], ROSTER, 8, 1, 7, plan_hours("B1", ROSTER))
    rc, rep = run_cv(["convert", "--input", str(pend["A"]), str(d / "A.csv"), "--input", str(pend["B1"]), str(d / "B1.csv"),
                      "--raters", ",".join(ROSTER), "--simulated", "--out-dir", str(d / "converted"), "--emit"])
    return {"step10_score_8": {"rc": rc, "expected_rc": 2, "status": rep.get("status"), "errors": rep.get("errors"),
                               "as_expected": rc == 2 and "不是 1–7 的整數" in json.dumps(rep, ensure_ascii=False)}}


def insufficient_flow(t, out: Path) -> dict:
    """P05 rated only A. Policy: excluded from both -> every cell has 4 valid ratings (< 5) -> insufficient_responses.
    Observe what the engine does with such a file (no value is filled; the run should keep waiting)."""
    rep: dict = {"purpose": "engine behaviour when every cell is below the release threshold (observation)"}
    runs = {}
    for cond in ("A", "B1"):
        folder = t.fresh_folder()
        run = (BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), icfg(), t.runs) if cond == "A"
               else t.new_b1(folder, icfg()))
        st = t.advance_to_wait(run, folder, cond == "A")
        runs[cond] = (run, folder, st)
    d = out / "insufficient_flow"
    (d / "forms").mkdir(parents=True)
    pend = {}
    for c, (run, folder, st) in runs.items():
        e, doc, psha = t.pending(run, 5)
        pf = d / Path(e["file"]).name
        shutil.copy2(Path(run.run_dir) / e["file"], pf)
        pend[c] = pf
        run_cv(["questions", str(pf), "--out-dir", str(d / "forms")])
    for c in pend:
        synth_csv(d / f"{c}.csv", titles_of(d / "forms", c, 5), ROSTER, 31 if c == "A" else 32, 1, 5, plan_hours(c, ROSTER),
                  None if c == "A" else (lambda rows: rows.__delitem__(4)))
    rc, rp = run_cv(["convert", "--input", str(pend["A"]), str(d / "A.csv"), "--input", str(pend["B1"]), str(d / "B1.csv"),
                     "--raters", ",".join(ROSTER), "--simulated", "--out-dir", str(d / "converted"), "--emit"])
    rep["convert"] = {"rc": rc, "status": rp.get("status"), "warnings": rp.get("warnings"),
                      "cells": {c: {k: v for k, v in i.items() if k in ("cells_approved", "cells_insufficient")}
                                for c, i in rp.get("per_condition", {}).items()}}
    rep["import"] = {}
    for c, (run, folder, st) in runs.items():
        f = next((d / "converted").glob(f"X02A_{run.ctx.run_id}.json"), None)
        if f is None:
            rep["import"][c] = "no file emitted"
            continue
        try:
            rep["import"][c] = consensus.import_file(run.ctx, run.run_dir, f, "REHEARSAL-RESEARCHER (not a person)", now_iso())
        except consensus.ConsensusError as exc:
            rep["import"][c] = {"refused": str(exc)[:600]}
    rep["after_import"] = {}
    for c, (run, folder, st) in runs.items():
        try:
            st2 = t.advance_to_wait(run, folder, c == "A")
            rep["after_import"][c] = {"status": st2["status"], "waiting_user_rating": st2.get("waiting_user_rating")}
            e, doc, psha = t.pending(run, 5)
            rep["after_import"][c]["latest_pending_items"] = [i["need_id"] for i in doc["items"]]
            rep["after_import"][c]["latest_pending_exchange"] = doc["exchange_id"]
        except Exception as exc:  # observation only
            rep["after_import"][c] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    return rep


if __name__ == "__main__":
    raise SystemExit(main())
