"""Engine 0.19.0, R3 B7 item 6: synthetic X05 sealed-results samples for the evaluation website's import test.

Runs the real engine (conditions A and B1) on the SYNTHETIC pilot case synthetic_01 with the R3 engineering config,
answers the task packets with the synthetic test answers (tests/r3_helpers.answer), fills Step 5 / Step 10 with the
registered SIMULATED_USER_CONSENSUS generator (A7) and exports. No research data, no interview text, no real person:
every value is synthetic and every file says DEVELOPMENT / SIMULATED.

Scenarios
    A_complete   condition A, every stage, complete release
    B1_complete  condition B1, G1-G4 (gate decisions by the synthetic test reviewer of the test suite), complete
    A_partial    condition A stopped by D04 (stagnation at stage 2): stage 1 only, no ranks
    A_blocked    condition A stopped by D04 at stage 1: no legal stage, no ranks
    B1_partial   condition B1 stopped by a researcher stop record "no_consensus" while waiting for Step 5

No mandatory safety review is simulated (CLAUDE.md: never replaced by a simulated decision); the safety-review block
path is covered by tests/test_r3_b7.py only.

    python tools/r3_exchange_samples.py [--out docs/r3_exchange_samples]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import ENGINE_VERSION, r3_export as rx  # noqa: E402
from smpf_mas.agents.backends import ClaudeCodeTaskBackend  # noqa: E402
from smpf_mas.baseline import BaselineRun  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402
from smpf_mas.cli import main as cli_main  # noqa: E402
from smpf_mas.exports.runner import export_run  # noqa: E402
from smpf_mas.reviewer import review_until_blocked  # noqa: E402
from smpf_mas.util import read_json  # noqa: E402
from smpf_mas.workflow import MASRun  # noqa: E402
from tests.helpers import SYN, submit_output  # noqa: E402
from tests.r3_helpers import answer, fill_consensus  # noqa: E402
from tests.test_r3_b3 import r3cfg  # noqa: E402

SCENARIOS = ("A_complete", "B1_complete", "A_partial", "A_blocked", "B1_partial")


def stagnate_stage2(task, out):
    if task == "translate_qfd":
        out["dr_details"][0]["r3_assumption"]["assumption_class"] = "assumption_to_validate"


def stagnate_stage1(task, out):
    if task == "structure_needs":
        for x in out["evidence_links"]:
            if x["target_id"] == "UR02":
                x["role"] = "counterevidence"


def case_folder(tmp: Path) -> Path:
    dst = tmp / "synthetic_01_r3"
    shutil.copytree(SYN[0], dst)
    p = dst / "structured_needs.json"
    needs = read_json(p)
    for n in needs:
        n["importance"] = None  # R3: k only from the users' consensus
    p.write_text(json.dumps(needs, ensure_ascii=False, indent=2), encoding="utf-8")
    return dst


def drive_a(run, folder, edit=None, consensus=True):
    res = None
    for _ in range(40):
        res = run.advance()
        if res["status"] == "waiting_user_rating" and consensus:
            fill_consensus(run, seed=1207)
            continue
        if res["status"] != "awaiting_agent":
            break
        for t in res["pending_agent_tasks"]:
            pk = read_json(t["packet_path"])
            submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
    return res


def drive_b1(run, case, folder, consensus=True):
    def pump():
        st = None
        for _ in range(40):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        return run.state()
    st = pump()
    for _ in range(12):
        if st["status"] == "waiting_user_rating" and consensus:
            fill_consensus(run, seed=1208)
        elif st["status"] == "awaiting_human":
            review_until_blocked(run, case, max_rounds=5)
        else:
            break
        st = pump()
    return st


def stop(run_dir):
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        cli_main(["r3-stop", str(run_dir), "--reason", "no_consensus", "--by", "SYNTHETIC-SAMPLE-GENERATOR",
                  "--note", "synthetic fixture of the no-consensus stop path (not a researcher decision)"])


def build(out: Path) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="r3_samples_"))
    try:
        folder = case_folder(tmp)
        runs = tmp / "runs"
        made = {}
        for sc in SCENARIOS:
            if sc.startswith("A_"):
                run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), runs)
                edit = {"A_partial": stagnate_stage2, "A_blocked": stagnate_stage1}.get(sc)
                drive_a(run, folder, edit=edit)
            else:
                case = load_case(folder)
                run = MASRun.create(case, "B1", ClaudeCodeTaskBackend(), r3cfg(), runs)
                drive_b1(run, case, folder, consensus=sc == "B1_complete")
                if sc == "B1_partial":
                    stop(run.run_dir)
            res = export_run(run.run_dir)
            d = out / sc
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
            shutil.copy2(res["x05"]["path"], d / "x05_sealed_results.json")
            (d / "x05_sealed_results.json").chmod(0o644)
            shutil.copy2(res["pdf"], d / Path(res["pdf"]).name)
            shutil.copy2(res["xlsx"], d / Path(res["xlsx"]).name)
            doc = read_json(d / "x05_sealed_results.json")
            made[sc] = {"exchange_id": doc["exchange_id"], "condition": doc["condition"],
                        "analysis_status": doc["release"]["analysis_status"],
                        "export_check": res["export_check"]["status"],
                        "engine_problems": rx.x05_problems(doc) + rx.recompute_problems(doc),
                        "needs": len(doc["needs"]), "requirements": len(doc["requirements"]),
                        "rating_records": len(doc["r3_audit"]["rating_records"]),
                        "ranks": any(x["rank_step12_m"] is not None for x in doc["scores"])}
        return made
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "docs" / "r3_exchange_samples"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    made = build(out)
    sums = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS.txt", "validation.json", "README.md", "website_crosscheck.json"):
            sums.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    (out / "validation.json").write_text(json.dumps({"engine_version": ENGINE_VERSION, "scenarios": made},
                                                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(made, ensure_ascii=False, indent=2))
    return 0 if all(not m["engine_problems"] and m["export_check"] == "pass" for m in made.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
