"""Development integration batch for the evaluation website (independent-mean exchange R3-ext-0.4-draft).

SYNTHETIC only: the SYN_R3_SMART_AC fixture, scripted subagent answers (tests/r3_helpers), synthetic test-reviewer gate
decisions. No real research data, no formal run (DEVELOPMENT, allow_formal_run stays false). Conditions A and B1 run
strictly one after the other and stay paused at the rating steps between invocations (checkpointed in their run folders).

    python tools/r3_integration_batch.py create  --base <dir>
    python tools/r3_integration_batch.py check   --base <dir> --step 5 A-5.json B1-5.json     # read-only match report
    python tools/r3_integration_batch.py import  --base <dir> --step 5 A-5.json B1-5.json     # check, import, continue
    python tools/r3_integration_batch.py import  --base <dir> --step 10 A-10.json B1-10.json

The score files given to `check` / `import` are never modified. A file imports only if condition, run ID, step, case,
anonymous version ID and the SHA-256 of the pending list it answers all match this batch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas import consensus, rating_input  # noqa: E402
from smpf_mas.baseline import BaselineRun  # noqa: E402
from smpf_mas.exports.runner import export_run  # noqa: E402
from smpf_mas.agents.backends import ClaudeCodeTaskBackend  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402
from smpf_mas.util import now_iso, read_json  # noqa: E402
from smpf_mas.workflow import MASRun  # noqa: E402
from tests.helpers import submit_output  # noqa: E402
from tests.r3_helpers import answer  # noqa: E402
from tests.test_r3_gov_v2_flows import v2edit  # noqa: E402
from tests.test_rating_input import CID, FOLDERS, IndependentFlows, icfg  # noqa: E402

CONDITIONS = ("A", "B1")


def harness(base: Path) -> IndependentFlows:
    t = IndependentFlows("test_step5_pauses_and_the_list_states_the_rating_design")
    t.setUp()
    t.runs = base / "runs"
    t.runs.mkdir(parents=True, exist_ok=True)
    return t


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def open_run(base: Path, cond: str):
    m = read_json(base / "batch.json")["conditions"][cond]
    cls = BaselineRun if cond == "A" else MASRun
    return cls.open(m["run_dir"]), Path(m["case_folder"])


def advance(t, run, folder, cond: str) -> dict:
    """Advance until the run waits for ratings or ends; B1's gate questions are answered by the synthetic test reviewer."""
    for _ in range(80):
        if cond == "A":
            st = run.advance()
            if st["status"] == "awaiting_agent":
                for task in st["pending_agent_tasks"]:
                    pk = read_json(task["packet_path"])
                    submit_output(pk, json.dumps(answer(folder, pk, edit=v2edit()), ensure_ascii=False), encoding="utf-8")
                continue
        else:
            st = t.pump_b1(run, folder, edit=v2edit())
            if st["status"] == "awaiting_human":
                req = run.requests()[0]
                t.decide(run, "accept", issue_ids=[i["issue_id"] for i in req["issues"] if i.get("resolution") == "open"] or None)
                continue
        return st
    raise RuntimeError("no settled state")


def export_pending(run, step: int, base: Path, cond: str) -> dict:
    e = [x for x in consensus._exports(run.ctx.memory.view("human"))["exports"] if x["step"] == step][-1]
    dst = base / "pending" / cond
    dst.mkdir(parents=True, exist_ok=True)
    out = dst / Path(e["file"]).name
    shutil.copy2(Path(run.run_dir) / e["file"], out)
    doc = read_json(out)
    return {"file": str(out), "exchange_id": e["exchange_id"], "file_sha256": e["file_sha256"],
            "anonymous_version_id": doc["anonymous_version_id"], "items": [i.get("need_id") or i.get("requirement_id")
                                                                           for i in doc["items"]],
            "item_hashes": {(i.get("need_id") or i.get("requirement_id")): i["item_hash"] for i in doc["items"]}}


def cmd_create(a) -> int:
    base = Path(a.base).expanduser().resolve()
    if (base / "batch.json").exists():
        print(f"refused: {base / 'batch.json'} exists (a batch is never overwritten)")
        return 2
    base.mkdir(parents=True, exist_ok=True)
    t = harness(base)
    batch = {"created_at": now_iso(), "engine": __import__("smpf_mas").ENGINE_VERSION, "mode": "DEVELOPMENT",
             "synthetic_only": True, "case_id": CID, "conditions": {}}
    for cond in CONDITIONS:  # strictly sequential
        folder = base / "case_folders" / cond
        shutil.copytree(FOLDERS / CID, folder)
        if cond == "A":
            run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), icfg(), t.runs)
        else:
            run = t.new_b1(folder, icfg())
        st = advance(t, run, folder, cond)
        if st["status"] != "waiting_user_rating" or st["waiting_user_rating"]["step"] != 5:
            print(f"{cond}: did not reach the Step 5 pause: {st['status']}")
            return 1
        batch["conditions"][cond] = {"run_id": run.ctx.run_id, "run_dir": str(run.run_dir), "case_folder": str(folder),
                                     "step5": export_pending(run, 5, base, cond)}
        run.ctx.memory.close()
    (base / "batch.json").write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({c: {"run_id": v["run_id"], "batch_exchange_id": v["step5"]["exchange_id"],
                          "pending_file": v["step5"]["file"], "sha256": v["step5"]["file_sha256"]}
                      for c, v in batch["conditions"].items()}, ensure_ascii=False, indent=2))
    return 0


def match_report(base: Path, step: int, files: dict) -> dict:
    batch = read_json(base / "batch.json")
    rep = {}
    for cond, path in files.items():
        r = {"file": str(path), "file_sha256": sha(path), "checks": {}}
        try:
            doc = read_json(path)
        except Exception as exc:  # noqa: BLE001
            r["checks"]["readable_json"] = str(exc)
            rep[cond] = r
            continue
        if cond not in batch["conditions"]:
            r["checks"]["file_name_starts_with_A_or_B1"] = False
            r["match"] = False
            rep[cond] = r
            continue
        c = batch["conditions"][cond]
        rounds = (c.get("rounds") or {}).get(str(step))
        pend = rounds[-1] if rounds else (c["step5"] if step == 5 else c.get("step10"))  # the latest list of this step
        ck = r["checks"]
        ck["step"] = doc.get("step") == step
        ck["condition"] = doc.get("condition") == cond
        ck["run_id"] = doc.get("run_id") == c["run_id"]
        ck["case_id"] = doc.get("case_id") == batch["case_id"]
        if pend is None:
            ck["pending_list_exists_for_this_step"] = False
        else:
            ck["pending_list_still_open"] = not pend.get("answered")
            rt = doc.get("responds_to") or {}
            ck["anonymous_version_id"] = doc.get("anonymous_version_id") == pend["anonymous_version_id"]
            ck["responds_to.exchange_id"] = rt.get("exchange_id") == pend["exchange_id"]
            ck["responds_to.file_sha256 == pending list sha256"] = rt.get("file_sha256") == pend["file_sha256"]
            ck["item_hashes"] = all(pend["item_hashes"].get(rec.get("need_id") or rec.get("requirement_id")) == rec.get("item_hash")
                                    for rec in doc.get("records") or [])
        r["match"] = all(v is True for v in ck.values())
        r["got"] = {k: doc.get(k) for k in ("condition", "run_id", "step", "case_id", "anonymous_version_id")}
        r["got"]["responds_to"] = doc.get("responds_to")
        r["expected"] = {"run_id": c["run_id"], **({"responds_to.exchange_id": pend["exchange_id"],
                                                   "responds_to.file_sha256": pend["file_sha256"],
                                                   "anonymous_version_id": pend["anonymous_version_id"]} if pend else {})}
        rep[cond] = r
    return rep


def parse_files(a) -> dict:
    files = {}
    for f in a.files:
        p = Path(f).expanduser()
        stem = p.name.split("-")[0]
        files[stem] = p
    return files


def cmd_check(a) -> int:
    base = Path(a.base).expanduser().resolve()
    rep = match_report(base, a.step, parse_files(a))
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if all(r.get("match") for r in rep.values()) else 1


def cmd_import(a) -> int:
    base = Path(a.base).expanduser().resolve()
    files = parse_files(a)
    rep = match_report(base, a.step, files)
    if not files or not set(files) <= set(CONDITIONS) or not all(r.get("match") for r in rep.values()):
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        print("refused: not every file matches this batch; nothing was imported")
        return 1
    t = harness(base)
    batch = read_json(base / "batch.json")
    summary = {}
    for cond in [c for c in CONDITIONS if c in files]:  # sequential: A first, then B1
        run, folder = open_run(base, cond)
        try:
            res = consensus.import_file(run.ctx, run.run_dir, files[cond], "dev-integration-test", now_iso())
        except consensus.ConsensusError as exc:  # the engine refused: nothing was stored; stop (sequential)
            summary[cond] = {"import": {"status": "refused", "reason": str(exc).split("\n", 1)[1][:600]},
                             "state_after": "unchanged"}
            run.ctx.memory.close()
            print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
            return 1
        doc = read_json(files[cond])
        stored = [r for r in consensus._imports(run.ctx.memory.view("human")) if r["exchange_id"] == doc["exchange_id"]][0]
        decimals_kept = [(r.get("need_id") or r.get("requirement_id"), r.get("dimension"), r["approved_score"])
                         for r in stored["records"] if isinstance(r.get("approved_score"), float)
                         and r["approved_score"] != int(r["approved_score"])]
        same = all(a_["approved_score"] == b_["approved_score"] for a_, b_ in zip(doc["records"], stored["records"]))
        cur = batch["conditions"][cond]
        rr = (cur.setdefault("rounds", {}).setdefault(str(a.step), [dict(cur["step5"] if a.step == 5 else cur["step10"])]))
        rr[-1]["answered"] = True
        st = advance(t, run, folder, cond)
        s = {"import": res, "decimals_kept_exactly": same, "decimal_examples": decimals_kept[:6],
             "state_after": st["status"], "phase": st.get("phase")}
        if st["status"] == "waiting_user_rating":
            w = st["waiting_user_rating"]["step"]
            s["waiting_step"] = w
            ent = export_pending(run, w, base, cond)
            cur.setdefault("rounds", {}).setdefault(str(w), [])
            if not cur["rounds"][str(w)] or cur["rounds"][str(w)][-1]["exchange_id"] != ent["exchange_id"]:
                cur["rounds"][str(w)].append(ent)
            if w == 10:
                cur["step10"] = ent
            s["next_pending"] = {"exchange_id": ent["exchange_id"], "file": ent["file"], "items": ent["items"]}
        elif st["status"] == "completed":
            exp = export_run(run.run_dir)
            dst = base / "results" / cond
            dst.mkdir(parents=True, exist_ok=True)
            for k in ("pdf", "xlsx"):
                shutil.copy2(exp[k], dst / Path(exp[k]).name)
            shutil.copy2(exp["x05"]["path"], dst / "X05_sealed_results.json")
            x05 = read_json(dst / "X05_sealed_results.json")
            s["results"] = {"dir": str(dst), "export_check": exp["export_check"]["status"],
                            "x05_schema": x05["schema_version"], "release": x05["release"]["analysis_status"],
                            "importance_kept": [n["importance"] for n in x05["needs"]]}
        summary[cond] = s
        run.ctx.memory.close()
    (base / "batch.json").write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("create", cmd_create), ("check", cmd_check), ("import", cmd_import)):
        p = sub.add_parser(name)
        p.add_argument("--base", required=True)
        if name != "create":
            p.add_argument("--step", type=int, choices=(5, 10), required=True)
            p.add_argument("files", nargs="+")
        p.set_defaults(fn=fn)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
