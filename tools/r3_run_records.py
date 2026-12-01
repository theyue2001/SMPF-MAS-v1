#!/usr/bin/env python
"""Descriptive execution records of R3 runs (conditions A and B1), read-only.

Why: 08_Evaluation_Protocol/02 C07 keeps "時間與可取得 token（缺漏不估算）". These are execution records, NOT an
efficiency or human-intervention-effectiveness comparison: 08/07 and 08/06 forbid adding such comparisons, so this
tool reports each run on its own and never ranks A against B1.

Sources (nothing in a run is written; SQLite is opened with mode=ro&immutable=1):
  execution_log.jsonl                 event timestamps and kinds
  control.sqlite  packets / lease     agent work intervals; which sessions held the run
  `python -m smpf_mas r3-release`     the release status, run on a throwaway copy (the engine's memory views log
                                      every read in memory_access.sqlite, so the real run is never opened)
  Claude Code stream files (optional, --sessions)   harness-reported tokens, matched to the run through the lease's
                                      owner_session_id = the stream's session_id; a session without a saved stream
                                      (e.g. the person-side operator) is listed as missing, never estimated

Operational definitions (engineering, pending the researcher's confirmation; no research measure is defined here):
  span            first to last event of the log; `ended` only when the run stopped or its release is not in_progress
  waits           person: escalate_to_human -> the first non-pause human_decision on that request;
                  user ratings: waiting_user_rating -> user_rating_imported of that step (R09; a shared rating step,
                  not a human intervention, 08/02 R3 addendum); safety review: waiting_safety_review ->
                  safety_review_recorded. A wait with no closing event is reported open (no end, no duration)
  agent work      sum of packet claimed_at -> submitted_at (backend_call.duration_ms only times file ingestion)
  revisions       stage attempts beyond the first per stage; returns to the domain agent; targeted revisions;
                  D04 rounds; A's self-revision tasks; person request_revision decisions - each counted separately
  interventions   human_decision (person vs simulated_* role kept apart), safety reviews (simulated flag kept),
                  r3-stop; consensus imports and pre-registered records are listed separately and not counted
  completion      r3-release analysis_status (complete / partial / blocked / in_progress); with one run per condition
                  this is a per-run state, not a rate

    python tools/r3_run_records.py RUN_DIR [RUN_DIR ...] [--sessions DIR ...] [--out records.json]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def ts(s):
    return datetime.fromisoformat(s) if s else None


def secs(a, b):
    return round((ts(b) - ts(a)).total_seconds(), 3) if a and b else None


def ro(path: Path):
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def events(run: Path) -> list[dict]:
    return [json.loads(x) for x in (run / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def release(run: Path) -> dict:
    """r3-release reads the run through the engine's memory views, which append rows to the run's access-audit log
    (memory_access.sqlite). To keep the run untouched, it runs on a throwaway copy that is deleted afterwards."""
    tmp = Path(tempfile.mkdtemp(prefix="r3_records_"))
    try:
        copy = tmp / run.name
        shutil.copytree(run, copy)
        p = subprocess.run([sys.executable, "-m", "smpf_mas", "r3-release", str(copy)], cwd=REPO,
                           capture_output=True, text=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        d = json.loads(p.stdout)
        return {"analysis_status": d.get("analysis_status"), "reasons": d.get("reasons")}
    except ValueError:
        return {"analysis_status": None, "error": (p.stderr or p.stdout)[-300:]}


def waits(ev: list[dict]) -> list[dict]:
    out = []
    by_req = defaultdict(list)
    for e in ev:
        d = e.get("details") or {}
        if e["event_type"] in ("escalate_to_human", "human_decision") and d.get("request_id"):
            by_req[d["request_id"]].append(e)
    for req, es in by_req.items():
        start = next((e for e in es if e["event_type"] == "escalate_to_human"), None)
        if not start:
            continue
        end = next((e for e in es if e["event_type"] == "human_decision" and e["ts"] >= start["ts"]
                    and (e.get("status") or e.get("decision")) != "pause"), None)
        out.append({"kind": "person", "gate": start.get("gate_id"), "request_id": req, "start": start["ts"],
                    "end": end["ts"] if end else None, "seconds": secs(start["ts"], end["ts"]) if end else None,
                    "closed_by": (end.get("reviewer_role") if end else None)})
    pending = {}
    for e in ev:
        d = e.get("details") or {}
        if e["event_type"] == "waiting_user_rating":
            pending.setdefault(d.get("step"), e)
        elif e["event_type"] == "user_rating_imported":
            step = int(str(e.get("stage") or "step0").replace("step", "") or 0)
            s = pending.pop(step, None)
            if s:
                out.append({"kind": "user_rating", "step": step, "start": s["ts"], "end": e["ts"],
                            "seconds": secs(s["ts"], e["ts"]), "contains_simulated": d.get("contains_simulated")})
        elif e["event_type"] == "waiting_safety_review":
            pending.setdefault("safety", e)
        elif e["event_type"] == "safety_review_recorded" and "safety" in pending:
            s = pending.pop("safety")
            out.append({"kind": "safety_review", "start": s["ts"], "end": e["ts"], "seconds": secs(s["ts"], e["ts"])})
    for k, s in pending.items():
        out.append({"kind": "user_rating" if k != "safety" else "safety_review", "step": k if k != "safety" else None,
                    "start": s["ts"], "end": None, "seconds": None})
    return out


def packets(run: Path) -> dict:
    p = run / "control.sqlite"
    if not p.is_file():
        return {"available": False}
    con = ro(p)
    try:
        rows = con.execute("select task, agent_id, claimed_at, submitted_at, state from packets").fetchall()
        leases = con.execute("select owner_kind, owner_session_id, owner_label, acquired_at, ended_at, end_reason "
                             "from lease order by generation").fetchall()
    finally:
        con.close()
    work = [secs(c, s) for _, _, c, s, _ in rows if c and s]
    return {"available": True, "packets": len(rows), "with_interval": len(work),
            "agent_work_seconds": round(sum(work), 3) if work else None,
            "by_task": dict(Counter(t for t, *_ in rows)),
            "leases": [{"owner_kind": k, "session_id": sid, "label": lab, "acquired_at": a, "ended_at": e,
                        "end_reason": r} for k, sid, lab, a, e, r in leases]}


def revisions(ev: list[dict]) -> dict:
    attempts = defaultdict(set)
    for e in ev:
        if e["event_type"] == "stage_started" and e.get("stage"):
            attempts[e["stage"]].add((e.get("details") or {}).get("attempt"))
    c = Counter(e["event_type"] for e in ev)
    self_rev = sum(1 for e in ev if e["event_type"] == "backend_call"
                   and str((e.get("details") or {}).get("task") or "").startswith("self_revise"))
    person_rev = sum(1 for e in ev if e["event_type"] == "human_decision"
                     and (e.get("status") or e.get("decision")) == "request_revision")
    return {"stage_reruns": {s: max(len(a) - 1, 0) for s, a in sorted(attempts.items())},
            "return_to_domain_agent": c["return_to_domain_agent"],
            "targeted_revision_requested": c["targeted_revision_requested"], "d04_rounds": c["d04_round"],
            "a_self_revision_tasks": self_rev, "self_check_events": c["self_check"],
            "person_request_revision": person_rev}


def interventions(ev: list[dict]) -> dict:
    dec = [e for e in ev if e["event_type"] == "human_decision"]
    sim = [e for e in dec if str(e.get("reviewer_role") or "").lower().startswith("simulated")]
    sr = [e for e in ev if e["event_type"] == "safety_review_recorded"]
    imports = [e for e in ev if e["event_type"] == "user_rating_imported"]
    return {"person_decisions": len(dec) - len(sim), "simulated_decisions": len(sim),
            "decisions_by_kind": dict(Counter(f"{e.get('gate_id')}:{e.get('status')}" for e in dec)),
            "safety_reviews_person": sum(1 for e in sr if not (e.get("details") or {}).get("simulated_review")),
            "safety_reviews_simulated": sum(1 for e in sr if (e.get("details") or {}).get("simulated_review")),
            "person_stops": sum(1 for e in ev if e["event_type"] == "run_stopped" and e.get("agent_id") == "human"),
            "not_counted": {"consensus_imports": len(imports),
                            "consensus_imports_simulated": sum(1 for e in imports
                                                               if (e.get("details") or {}).get("contains_simulated")),
                            "preregistered_records": sum(1 for e in ev
                                                         if e["event_type"] == "preregistered_human_record")}}


def stream_index(dirs: list[Path]) -> dict:
    idx = {}
    for d in dirs:
        for f in sorted(Path(d).glob("*.stream.jsonl")):
            sid, results = None, []
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.startswith("{"):
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                sid = sid or o.get("session_id")
                if o.get("type") == "result":
                    results.append(o)
            if sid and results:
                idx[sid] = {"file": str(f), "results": results}
    return idx


def tokens(leases: list[dict], idx: dict) -> dict:
    per_model = defaultdict(Counter)
    matched, missing, dur, cost = [], [], 0, 0.0
    for sid in dict.fromkeys(le["session_id"] for le in leases if le.get("session_id")):
        s = idx.get(sid)
        if not s:
            missing.append(sid)
            continue
        matched.append(Path(s["file"]).name)
        for r in s["results"]:  # a session file can hold more than one result line (resumed session)
            dur += r.get("duration_ms") or 0
            cost += r.get("total_cost_usd") or 0
            for m, u in (r.get("modelUsage") or {}).items():
                for k in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"):
                    per_model[m][k] += u.get(k) or 0
    return {"source": "harness-reported (Claude Code stream result lines, modelUsage); not estimated",
            "sessions_matched": matched, "lease_sessions_without_saved_stream": missing,
            "per_model": {m: dict(c) for m, c in per_model.items()},
            "session_duration_ms": dur or None, "reported_cost_usd": round(cost, 4) if cost else None}


def record(run: Path, idx: dict) -> dict:
    ev = events(run)
    info = json.loads((run / "run.json").read_text(encoding="utf-8")) if (run / "run.json").is_file() else {}
    rel = release(run)
    pk = packets(run)
    stopped = any(e["event_type"] == "run_stopped" for e in ev)
    ended = stopped or rel.get("analysis_status") not in (None, "in_progress")
    w = waits(ev)
    out = {"run_dir": str(run), "run_id": ev[0].get("run_id"), "condition": ev[0].get("condition_id"),
           "case_id": ev[0].get("case_id"), "engine_version": info.get("engine_version"),
           "evaluation_mode": (info.get("config") or {}).get("evaluation_mode"),
           "span": {"first_event": ev[0]["ts"], "last_event": ev[-1]["ts"], "seconds": secs(ev[0]["ts"], ev[-1]["ts"]),
                    "ended": ended, "note": None if ended else "the run is not finished; span ends at the last event"},
           "waits": {"items": w, "closed_seconds_by_kind": {k: round(sum(x["seconds"] for x in w if x["kind"] == k
                                                                        and x["seconds"] is not None), 3)
                                                           for k in sorted({x["kind"] for x in w})},
                     "open": sum(1 for x in w if x["end"] is None)},
           "agent_work": {k: pk.get(k) for k in ("available", "packets", "with_interval", "agent_work_seconds",
                                                  "by_task")},
           "revisions": revisions(ev), "interventions": interventions(ev),
           "completion": rel,
           "tokens": tokens(pk.get("leases") or [], idx) if idx else {"source": "no --sessions given"}}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--sessions", nargs="*", default=[])
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    idx = stream_index([Path(d) for d in a.sessions])
    recs = [record(Path(r), idx) for r in a.runs]
    doc = {"kind": "R3 descriptive execution records (08/02 C07)",
           "not": "not an efficiency or human-intervention-effectiveness comparison (08/06, 08/07); no A-vs-B1 ranking",
           "definitions": "see the docstring of tools/r3_run_records.py (engineering, pending researcher confirmation)",
           "runs": recs}
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
