"""Synthetic example packages of the shared rating exchange contract R3-ext-0.4-draft (engine 0.31.0).

Runs the real engine (conditions A and B1) on the SYNTHETIC smart-air-conditioner fixture (no participant, no interview
text), with scripted subagent answers and SIMULATED_PARTICIPANT_RATINGS (five pseudonymous raters, seeded) through the
person's import path, and collects, per condition:

    X01_pending_ur_ratings.json        engine -> website   Step 5 UR export
    X02A_ur_aggregate_ratings.json     website -> engine   Step 5 aggregate-rating import
    X03_pending_dr_ratings.json        engine -> website   Step 10 DR export
    X04A_soc_aggregate_ratings.json    website -> engine   Step 10 aggregate-rating import
    X05_sealed_results.json            engine -> website   final experimental output

plus `negative/` (one deliberately wrong X02A per rule, each with the rule the engine refuses it under) and the JSON
Schemas. Every value says DEVELOPMENT / SIMULATED; nothing is a research result.

    python tools/r3_rating_contract_samples.py [--out docs/r3_rating_contract_v04]
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import ENGINE_VERSION, consensus, rating_input  # noqa: E402
from smpf_mas import r3_export as rx  # noqa: E402
from smpf_mas.agents.backends import ClaudeCodeTaskBackend  # noqa: E402
from smpf_mas.baseline import BaselineRun  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402
from smpf_mas.exports.runner import export_run  # noqa: E402
from smpf_mas.schema import validate_named  # noqa: E402
from smpf_mas.util import now_iso, read_json  # noqa: E402
from tests.test_r3_gov_v2_flows import v2edit  # noqa: E402
from tests.test_rating_input import IndependentFlows, icfg  # noqa: E402

SCHEMAS = ("r3x01_pending_ur_ratings", "r3x02a_ur_aggregate_ratings", "r3x03_pending_dr_ratings",
           "r3x04a_soc_aggregate_ratings", "r3x05_sealed_results")


def harness() -> IndependentFlows:
    t = IndependentFlows("test_step5_pauses_and_the_list_states_the_rating_design")
    t.setUp()
    return t


def copy_exchange(run, src_rel: str, dest: Path) -> dict:
    raw = (Path(run.run_dir) / src_rel).read_bytes()
    dest.write_bytes(raw)
    return json.loads(raw.decode("utf-8"))


def drive(t: IndependentFlows, run, folder, is_a: bool, seeds: dict, out: Path) -> dict:
    """Pump the run; at each pause export the list, answer with a simulated aggregate, import it."""
    files = {}
    for _ in range(60):
        st = run.advance() if is_a else t.pump_b1(run, folder, edit=v2edit())
        status = st["status"]
        if is_a and status == "awaiting_agent":
            from tests.helpers import submit_output
            from tests.r3_helpers import answer
            for task in st["pending_agent_tasks"]:
                pk = read_json(task["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=v2edit()), ensure_ascii=False), encoding="utf-8")
            continue
        if status == "waiting_user_rating":
            step = st["waiting_user_rating"]["step"]
            e, pend, sha = t.pending(run, step)
            name = "X01_pending_ur_ratings.json" if step == 5 else "X03_pending_dr_ratings.json"
            copy_exchange(run, e["file"], out / name)
            doc = t.sim(run, step, seed=seeds[step])
            doc["source_versions"] = {"system": "evaluation_website", "system_version": "SYNTHETIC-SAMPLE-GENERATOR",
                                      "commit": None, "config_sha256": None, "rules_sha256": None,
                                      "calc_module_sha256": None, "schema_bundle_sha256": None}
            fname = "X02A_ur_aggregate_ratings.json" if step == 5 else "X04A_soc_aggregate_ratings.json"
            (out / fname).write_bytes(consensus.dump(doc))
            t.do_import(run, doc)
            files[step] = fname
        elif status == "awaiting_human":
            req = run.requests()[0]
            t.decide(run, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
        else:
            return {"status": status, "files": files}
    raise RuntimeError("run did not settle")


def negatives(t: IndependentFlows, run, out: Path) -> dict:
    """Deliberately wrong Step 5 aggregate files, each refused by the engine (run waiting at Step 5)."""
    e, pend, sha = t.pending(run, 5)
    base = t.sim(run, 5, seed=99)
    first = pend["items"][0]["need_id"]
    low = t.sim(run, 5, seed=99, overrides={first: {"P05": "missing"}})
    bad_low = copy.deepcopy(low)
    bad_low["records"][0].update(rating_status="approved", approved_score=4.0)
    cases = {
        "NEG_mean_is_rounded": ("V-31", lambda d: d["records"][0].update(approved_score=round(d["records"][0]["approved_score"]))
                                if d["records"][0]["approved_score"] != round(d["records"][0]["approved_score"])
                                else d["records"][0].update(approved_score=d["records"][0]["approved_score"] + 0.5)),
        "NEG_missing_rated_as_zero": ("schema", lambda d: d["records"][0]["individual_ratings"][0].update(rating=0, state="rated")),
        "NEG_below_release_threshold_but_approved": ("V-31|V-32|V-33", None),
        "NEG_other_condition": ("V-04", lambda d: d.update(condition="A" if d["condition"] == "B1" else "B1")),
        "NEG_other_run": ("V-04", lambda d: d.update(run_id="RUN-NOT-THIS-ONE")),
        "NEG_outdated_item_version": ("V-03", lambda d: d["records"][0].update(item_hash="0" * 64)),
        "NEG_wrong_pending_list": ("V-02", lambda d: d["responds_to"].update(file_sha256="f" * 64)),
        "NEG_incomplete_coverage": ("V-05", lambda d: d.update(records=d["records"][:-1])),
        "NEG_no_researcher_approval": ("V-36", lambda d: d.update(approval={"status": "not_approved", "approved_by": None,
                                                                            "approved_at": None, "approval_ref": None})),
        "NEG_release_policy_not_the_runs": ("V-35", lambda d: d["release_policy"].update(min_valid_responses=3)),
    }
    (out / "negative").mkdir(exist_ok=True)
    res = {}
    for name, (rule, fn) in cases.items():
        d = copy.deepcopy(bad_low if fn is None else base)
        if fn is not None:
            fn(d)
        p = out / "negative" / f"{name}.json"
        p.write_bytes(consensus.dump(d))
        try:
            t.do_import(run, d)
            res[name] = {"expected_rule": rule, "refused": False}
        except consensus.ConsensusError as exc:
            res[name] = {"expected_rule": rule, "refused": True, "engine_message": str(exc).split("\n")[1][:200]}
    return res


def build(out: Path) -> dict:
    t = harness()
    made = {}
    try:
        for cond in ("B1", "A"):
            d = out / f"{cond}_complete"
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
            folder = t.fresh_folder()
            if cond == "A":
                run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), icfg(), t.runs)
            else:
                run = t.new_b1(folder, icfg())
            r = drive(t, run, folder, cond == "A", {5: 1205, 10: 1210}, d)
            exp = export_run(run.run_dir)
            shutil.copy2(exp["x05"]["path"], d / "X05_sealed_results.json")
            (d / "X05_sealed_results.json").chmod(0o644)
            problems = {}
            for fname, schema in (("X01_pending_ur_ratings.json", "r3x01_pending_ur_ratings"),
                                  ("X02A_ur_aggregate_ratings.json", "r3x02a_ur_aggregate_ratings"),
                                  ("X03_pending_dr_ratings.json", "r3x03_pending_dr_ratings"),
                                  ("X04A_soc_aggregate_ratings.json", "r3x04a_soc_aggregate_ratings"),
                                  ("X05_sealed_results.json", "r3x05_sealed_results")):
                problems[fname] = validate_named(schema, read_json(d / fname))
            x05 = read_json(d / "X05_sealed_results.json")
            problems["X05_engine_rules"] = rx.x05_problems(x05) + rx.recompute_problems(x05)
            made[cond] = {"status": r["status"], "export_check": exp["export_check"]["status"],
                          "problems": problems, "schema_version": x05["schema_version"],
                          "decimal_importance_examples": [n["importance"] for n in x05["needs"]][:5]}
            if cond == "B1":  # the negatives need a run waiting at Step 5
                f2 = t.fresh_folder()
                w = t.new_b1(f2, icfg())
                for _ in range(40):
                    st = t.pump_b1(w, f2, edit=v2edit())
                    if st["status"] == "waiting_user_rating":
                        break
                    if st["status"] == "awaiting_human":
                        req = w.requests()[0]
                        t.decide(w, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
                made["negative_examples_B1"] = negatives(t, w, out)
    finally:
        t.tearDown()
    (out / "schemas").mkdir(exist_ok=True)
    for s in SCHEMAS:
        shutil.copy2(ROOT / "smpf_mas" / "schemas" / f"{s}.schema.json", out / "schemas" / f"{s}.schema.json")
    return made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "docs" / "r3_rating_contract_v04"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    made = build(out)
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out)}" for p in sorted(out.rglob("*"))
            if p.is_file() and p.name not in ("SHA256SUMS.txt", "validation.json")]
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    (out / "validation.json").write_text(json.dumps({"engine_version": ENGINE_VERSION, "contract": rating_input.SCHEMA_VERSION,
                                                    "generated_at": now_iso(), "results": made}, ensure_ascii=False,
                                                   indent=2, default=str) + "\n", encoding="utf-8")
    bad = [k for c in ("A", "B1") for k, v in made[c]["problems"].items() if v]
    neg_ok = all(v["refused"] for v in made["negative_examples_B1"].values())
    print(json.dumps({"files_with_problems": bad, "negatives_all_refused": neg_ok,
                      "status": {c: made[c]["status"] for c in ("A", "B1")}}, ensure_ascii=False, indent=2))
    return 0 if not bad and neg_ok and all(made[c]["status"] == "completed" and made[c]["export_check"] == "pass"
                                           for c in ("A", "B1")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
