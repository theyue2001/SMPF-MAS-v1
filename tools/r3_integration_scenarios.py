"""Development integration scenarios of the independent-rating flow (engine 0.31.0), SYNTHETIC only.

Scenario files are generated here by the engine's DEVELOPMENT generator (SIMULATED_PARTICIPANT_RATINGS), NOT by the
evaluation website. Run through tools/r3_integration_batch.py exactly as the website's files would be.

  1. differentiated scores: varied decimals, an item below the release threshold (missing rater), an unable-to-judge
     rater, the follow-up round that lists only the missing items, then Step 10 and results
  2. refusals: swapped / foreign / tampered / duplicated files, nothing stored
  3. A / B1 rater comparison (read-only) incl. a participant who rated only one condition

    python tools/r3_integration_scenarios.py [--base <dir>]
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import r3_integration_batch as ib  # noqa: E402  (same folder)
from smpf_mas import consensus, rating_pair_check  # noqa: E402
from smpf_mas.util import now_iso, read_json  # noqa: E402
from tests.test_rating_input import icfg  # noqa: E402

SRC = {"system": "evaluation_website", "system_version": "SCENARIO-GENERATOR (simulated, not the website)"}


class Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def make_file(base: Path, cond: str, step: int, seed: int, out: Path, overrides=None, exchange_suffix="",
              carry_from: Path | None = None) -> Path:
    """carry_from: the earlier file of this step. A follow-up list names whole items (a DR = three cells), so the cells
    that were already approved must be sent again UNCHANGED (an approved score is never changed)."""
    batch = read_json(base / "batch.json")
    c = batch["conditions"][cond]
    rounds = (c.get("rounds") or {}).get(str(step))
    p = rounds[-1] if rounds else (c["step5"] if step == 5 else c["step10"])
    pend = read_json(p["file"])
    doc = consensus.simulate_aggregate_response(
        step, pend, p["file_sha256"], seed=seed, exchange_id=f"XSCN-{cond}-{step}-{seed}{exchange_suffix}",
        created_at=now_iso(), confirmed={}, source_versions=SRC, config=icfg(), overrides=overrides)
    if carry_from is not None:
        old = {(r.get("need_id") or r.get("requirement_id"), r.get("dimension")): r
               for r in read_json(carry_from)["records"] if r["rating_status"] == "approved"}
        doc["records"] = [old.get((r.get("need_id") or r.get("requirement_id"), r.get("dimension")), r)
                          for r in doc["records"]]
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"{cond}-{step}.json"
    f.write_bytes(consensus.dump(doc))
    return f


def run_import(base: Path, step: int, files: dict) -> dict:
    """The tool's import, returning its printed summary (stdout captured)."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ib.cmd_import(Args(base=str(base), step=step, files=[str(p) for p in files.values()]))
    txt = buf.getvalue()
    try:
        return {"rc": rc, "summary": json.loads(txt)}
    except ValueError:
        return {"rc": rc, "text": txt[-400:]}


def imports_count(base: Path, cond: str) -> int:
    run, _ = ib.open_run(base, cond)
    try:
        return len(consensus._imports(run.ctx.memory.view("human")))
    finally:
        run.ctx.memory.close()


def scenario(base: Path) -> dict:
    res: dict = {}
    ib.cmd_create(Args(base=str(base)))
    work = base / "scenario_files"
    batch = read_json(base / "batch.json")
    pend5 = {c: batch["conditions"][c]["step5"] for c in ib.CONDITIONS}

    # ---------------- scenario 2 (before any import): refusals on a fresh batch
    ref: dict = {}
    a5 = make_file(base, "A", 5, 101, work / "r1")
    b5 = make_file(base, "B1", 5, 102, work / "r1")
    sw = work / "swapped"
    sw.mkdir(exist_ok=True)
    shutil.copy(b5, sw / "A-5.json")   # B1's content under A's name
    shutil.copy(a5, sw / "B1-5.json")
    ck = ib.match_report(base, 5, {"A": sw / "A-5.json", "B1": sw / "B1-5.json"})
    ref["swapped_A_B1"] = {"match": {c: v["match"] for c, v in ck.items()},
                           "failed": {c: [k for k, x in v["checks"].items() if x is not True] for c, v in ck.items()}}
    foreign = Path.home() / "Desktop/SMPF_INTEGRATION_BATCH_20261212/incoming_step5"
    if foreign.exists():
        ck = ib.match_report(base, 5, {"A": foreign / "A-5.json", "B1": foreign / "B1-5.json"})
        ref["other_batch_files"] = {c: v["match"] for c, v in ck.items()}
    d = json.loads(a5.read_text())
    d["records"][0]["approved_score"] += 0.2   # a mean that is not sum / n
    t = work / "tampered"
    t.mkdir(exist_ok=True)
    (t / "A-5.json").write_bytes(consensus.dump(d))
    out = run_import(base, 5, {"A": t / "A-5.json"})
    ref["tampered_mean_import_rc"] = out["rc"]
    before = imports_count(base, "A")
    try:
        run, _ = ib.open_run(base, "A")
        consensus.import_file(run.ctx, run.run_dir, t / "A-5.json", "scenario", now_iso())
        ref["tampered_mean_engine"] = "ACCEPTED (bug)"
    except consensus.ConsensusError as exc:
        ref["tampered_mean_engine"] = "refused: " + str(exc).split("\n")[1][:90]
    finally:
        run.ctx.memory.close()
    ref["imports_stored_after_refusals"] = {"A": imports_count(base, "A"), "B1": imports_count(base, "B1"),
                                           "A_before": before}
    res["2_refusals"] = ref

    # ---------------- scenario 1: differentiated scores, follow-up round
    ids5 = pend5["A"]["items"]
    a5 = make_file(base, "A", 5, 101, work / "r1", overrides={ids5[1]: {"P05": "missing"}})
    b5 = make_file(base, "B1", 5, 102, work / "r1",
                   overrides={ids5[3]: {"P01": "unable_to_judge"}, ids5[4]: {"P03": "missing"}})
    out = run_import(base, 5, {"A": a5, "B1": b5})
    res["1_step5_round1"] = {c: {"import": v["import"], "state": v["state_after"], "waiting_step": v.get("waiting_step"),
                                 "next_list_items": v.get("next_pending", {}).get("items")}
                             for c, v in out["summary"].items()}
    a5b = make_file(base, "A", 5, 111, work / "r2")
    b5b = make_file(base, "B1", 5, 112, work / "r2")
    out = run_import(base, 5, {"A": a5b, "B1": b5b})
    res["1_step5_round2_followup"] = {c: {"import": v["import"], "state": v["state_after"],
                                          "waiting_step": v.get("waiting_step")} for c, v in out["summary"].items()}
    # Step 10: A has one unable-to-judge cell, B1 is complete at once
    ids10 = read_json(base / "batch.json")["conditions"]["A"]["step10"]["items"]
    a10 = make_file(base, "A", 10, 121, work / "s10", overrides={(ids10[2], "meaningfulness"): {"P02": "unable_to_judge"}})
    b10 = make_file(base, "B1", 10, 122, work / "s10")
    out = run_import(base, 10, {"A": a10, "B1": b10})
    res["1_step10_round1"] = {c: {"import": v["import"], "state": v["state_after"], "results": v.get("results"),
                                  "next_list_items": v.get("next_pending", {}).get("items")}
                              for c, v in out["summary"].items()}
    a10b = make_file(base, "A", 10, 131, work / "s10b", carry_from=a10)
    out = run_import(base, 10, {"A": a10b})
    res["1_step10_round2_followup_A"] = {c: {"import": v["import"], "state": v["state_after"], "results": v.get("results")}
                                         for c, v in out["summary"].items()}
    # duplicate / changed re-import after completion
    run, _ = ib.open_run(base, "A")
    try:
        dup = consensus.import_file(run.ctx, run.run_dir, a10b, "scenario", now_iso())
        n1 = len(consensus._imports(run.ctx.memory.view("human")))
    finally:
        run.ctx.memory.close()
    res["2_refusals"]["duplicate_reimport"] = {"result": dup["status"], "imports_stored": n1}

    # results: differentiated?
    summ = {}
    for c in ib.CONDITIONS:
        x05 = read_json(base / "results" / c / "X05_sealed_results.json")
        rows = x05["scores"]
        summ[c] = {"release": x05["release"]["analysis_status"], "schema": x05["schema_version"],
                   "k": [n["importance"] for n in x05["needs"]],
                   "S": sorted({round(r["s_weighted"], 4) for r in rows}),
                   "M_rank": {r["requirement_id"]: r["rank_step12_m"] for r in rows},
                   "rating_records": len(x05["r3_audit"]["rating_records"])}
    res["1_results"] = summ
    # ---------------- scenario 3: A / B1 comparison
    res["3_pair_check_real_runs"] = rating_pair_check.compare(batch["conditions"]["A"]["run_dir"],
                                                             batch["conditions"]["B1"]["run_dir"])
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=None)
    a = ap.parse_args(argv)
    base = Path(a.base).expanduser().resolve() if a.base else Path(tempfile.mkdtemp(prefix="smpf_scn_"))
    res = scenario(base)
    (base / "scenario_report.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n",
                                               encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
    print("base:", base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
