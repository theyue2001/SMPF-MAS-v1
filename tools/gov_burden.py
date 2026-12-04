#!/usr/bin/env python3
"""Governance-burden measurement (S5 M-1..M-6, RD-R3-M2-IMPL-20261204). READ-ONLY.

Extracts the preregistered governance-burden tables from a finished or paused run directory and writes CSV files:

  ledger    T1 attempt issue ledger + T2 attempt summary     <- memory.sqlite (gate/<G>/report versions)
  human     T3 human interventions                           <- execution_log.jsonl
  rounds    T6 revision rounds                               <- execution_log.jsonl
  usage     T5 CLI session cost / usage transcription        <- CLI *.stream.jsonl (last `result` line)
  validate  checks a directory of T1..T6 CSV files (columns, decider_kind, simulated time, digit sequences)
  hashes    SHA-256 list of the files to quote in the preregistration

Nothing is written into a run: memory.sqlite is opened with `mode=ro&immutable=1`, logs are only read, the engine is not
imported and no engine command runs. The tool never changes a rule, a prompt, the class table or a budget, and its
results must not be used to adjust a pilot while it runs (preregistration item 7). T4 (researcher review time) is a
self-reported sheet and has no extractor. Fields that need a human transcript are left empty on purpose.

Keys (S5 M-3): lineage_key = first 16 hex of sha256("<gate>|<code>|<subject_key>") with subject_key = the subject
before the first "@"; issue_id = the engine's content-bound id; content_hash = the engine's `content_hash` when the
issue has it (engine >= this patch), else empty. Repeat statuses compare consecutive attempts of one gate:
new / reappeared / repeat_unchanged (same issue_id) / repeat_changed (same lineage, other issue_id).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLASS_TABLE = ROOT / "configs" / "issue_class_table_v1.json"
TEMPLATES = ROOT / "docs" / "gov_burden_templates"
GATES = ("G1", "G2", "G3", "G4")

T1 = ["case_id", "condition", "run_id", "rule_set", "engine_version", "gate", "attempt_no", "checked_at",
      "input_version_hash", "lineage_key", "subject_key", "issue_id", "content_hash_if_available", "code",
      "code_migrated", "subject", "severity", "waivable", "resolution", "issue_class_ABCD", "class_table_version",
      "first_seen_attempt", "seen_count_so_far", "repeat_status_new_repeat_unchanged_repeat_changed_reappeared",
      "evidence_ids"]
T2 = ["case_id", "condition", "run_id", "gate", "attempt_no", "checked_at", "open_total", "open_mandatory_nonwaivable",
      "open_class_B", "open_class_C", "open_class_D_routine", "new_vs_prev", "reappeared_vs_prev",
      "repeat_unchanged_vs_prev", "repeat_changed_vs_prev", "gone_vs_prev", "code_migrated_vs_prev", "qc_performed",
      "decision_taken", "budget_gate_total", "budget_gate_cap", "budget_run_total", "budget_run_cap",
      "concern_human_max", "active_dr_count", "active_ur_count"]
T3 = ["case_id", "condition", "run_id", "gate", "request_id", "delivered_at", "decided_at", "decision",
      "decider_kind_PERSON_SIMULATED_TEST", "reviewer_role", "reviewer_code_anonymous", "items_in_request",
      "items_decided_named", "items_bulk", "message_ref", "doc_chars_delivered", "counts_toward_budget",
      "researcher_time_logged_in_T4_yes_no"]
T5 = ["case_id", "condition", "run_id", "rule_set", "engine_version", "session_id", "phase", "written_at", "duration_s",
      "api_duration_s", "input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens", "turns",
      "subagent_calls_total", "subagent_calls_by_type_json", "cost_usd_list_price_estimate", "source_file_sha256",
      "duration_inconsistency_flag"]
T6 = ["case_id", "condition", "run_id", "stage_or_gate", "round_no", "round_kind_auto_return_PERSON_REQUEST_SELF_CHECK",
      "decider_kind", "scope_items", "scope_basis_ref", "budget_gate_used", "budget_gate_cap", "budget_run_used",
      "budget_run_cap", "issues_named", "issues_closed_after", "issues_new_after"]
T4 = ["session_id", "case_id", "condition", "run_id", "request_id", "reviewer_code", "role",
      "consent_to_record_yes_no", "start_ts", "end_ts", "elapsed_minutes", "active_minutes", "interruption_minutes",
      "activity_READ_DECIDE_WRITE_REPLY_OTHER", "materials_opened_doc_ids", "items_reviewed",
      "self_reported_load_1to5", "notes_no_personal_data_no_participant_content"]
HEADERS = {"T1_attempt_issue_ledger.csv": T1, "T2_attempt_summary.csv": T2, "T3_human_interventions.csv": T3,
           "T4_researcher_review_time_log.csv": T4, "T5_cost_usage_sessions.csv": T5, "T6_revision_rounds.csv": T6}
LONG_DIGITS = re.compile(r"\d{8,}")


# ------------------------------------------------------------------ helpers
def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lineage_key(gate: str, code: str, subject_key: str) -> str:
    return hashlib.sha256(f"{gate}|{code}|{subject_key}".encode("utf-8")).hexdigest()[:16]


def subject_key_of(subject: str) -> str:
    return (subject or "").split("@")[0].strip()


def load_class_table(path=CLASS_TABLE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def classify(issue: dict, table: dict) -> str:
    """A (non-waivable) -> B (evidence / safeguard / core coverage list) -> C (other SEMANTIC_QC_*) -> D (the rest)."""
    if not issue.get("waivable"):
        return "A"
    code = issue.get("code") or ""
    if code in table["B_evidence_safeguard_core"]:
        return "B"
    if code.startswith("SEMANTIC_QC_"):
        return "C"
    return "D"


def ro(path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def read_run_meta(run_dir: Path) -> dict:
    r = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    cfg = r.get("config") or {}
    return {"case_id": r.get("case_id"), "condition": r.get("condition_id"), "run_id": r.get("run_id"),
            "rule_set": cfg.get("r3_ruleset") or cfg.get("rule_revision") or "", "engine_version": r.get("engine_version")}


def _latest(conn, key):
    row = conn.execute("select payload from entries where key=? order by version desc limit 1", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def events(run_dir: Path) -> list[dict]:
    p = run_dir / "execution_log.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()] if p.exists() else []


def decider_kind(reviewer_role: str | None, reviewer_id: str | None = None) -> str:
    """simulated_* roles -> SIMULATED; test records and the synthetic reviewer -> TEST; everything else -> PERSON."""
    role = (reviewer_role or "").lower()
    rid = (reviewer_id or "").upper()
    if role.startswith("simulated"):
        return "SIMULATED"
    if "TEST" in rid or role in ("synthetic_test_reviewer", "test"):
        return "TEST"
    return "PERSON"


def write_csv(path: Path, header: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in header})
    return path


# ------------------------------------------------------------------ T1 + T2
def ledger(run_dir, gates=GATES, table: dict | None = None) -> tuple[list[dict], list[dict]]:
    run_dir = Path(run_dir)
    table = table or load_class_table()
    meta = read_run_meta(run_dir)
    conn = ro(run_dir / "memory.sqlite")
    try:
        n_dr = len((_latest(conn, "stage2/requirements") or {}).get("requirements") or []) or ""
        n_ur = len((_latest(conn, "stage1/needs") or {}).get("needs") or []) or ""
        t1, t2 = [], []
        for gate in gates:
            rows = conn.execute("select version,payload from entries where key=? order by version",
                                (f"gate/{gate}/report",)).fetchall()
            prev_lin, prev_ids, prev_subj, seen = {}, {}, {}, {}
            for ver, pl in rows:
                rep = json.loads(pl)
                issues = rep.get("issues") or []
                lin_open = {}
                for i in issues:
                    if i.get("resolution") == "open":
                        lin_open[lineage_key(gate, i["code"], subject_key_of(i["subject"]))] = i
                ids = {k: v["issue_id"] for k, v in lin_open.items()}
                subj_now = {}
                for k, i in lin_open.items():
                    subj_now.setdefault(subject_key_of(i["subject"]), set()).add(i["code"])
                new = [k for k in lin_open if k not in prev_lin and k not in seen]
                reapp = [k for k in lin_open if k not in prev_lin and k in seen]
                same = [k for k in lin_open if k in prev_lin and ids[k] == prev_ids.get(k)]
                chg = [k for k in lin_open if k in prev_lin and ids[k] != prev_ids.get(k)]
                gone = [k for k in prev_lin if k not in lin_open]
                migrated = {k for k, i in lin_open.items()
                            if k not in prev_lin and prev_subj.get(subject_key_of(i["subject"]), set()) - {i["code"]}
                            and i["code"] not in prev_subj.get(subject_key_of(i["subject"]), set())}
                status = {**{k: "new" for k in new}, **{k: "reappeared" for k in reapp},
                          **{k: "repeat_unchanged" for k in same}, **{k: "repeat_changed" for k in chg}}
                open_issues = [i for i in issues if i.get("resolution") == "open"]
                cls = [classify(i, table) for i in open_issues]   # per issue (two issues may share one lineage key)
                for i in issues:
                    k = lineage_key(gate, i["code"], subject_key_of(i["subject"]))
                    is_open = i.get("resolution") == "open"
                    if is_open:
                        seen.setdefault(k, ver)
                    t1.append({**{m: meta[m] for m in ("case_id", "condition", "run_id", "rule_set", "engine_version")},
                               "gate": gate, "attempt_no": rep.get("attempt", ver), "checked_at": rep.get("checked_at"),
                               "input_version_hash": "", "lineage_key": k, "subject_key": subject_key_of(i["subject"]),
                               "issue_id": i["issue_id"], "content_hash_if_available": i.get("content_hash") or "",
                               "code": i["code"], "code_migrated": ("yes" if k in migrated else "no") if is_open else "",
                               "subject": i["subject"], "severity": i.get("severity"), "waivable": i.get("waivable"),
                               "resolution": i.get("resolution"),
                               "issue_class_ABCD": classify(i, table) if is_open else "",
                               "class_table_version": table["table_version"].split(" ")[0],
                               "first_seen_attempt": seen.get(k, "") if is_open else "",
                               "seen_count_so_far": "",
                               "repeat_status_new_repeat_unchanged_repeat_changed_reappeared": status.get(k, "")
                               if is_open else "",
                               "evidence_ids": ";".join(i.get("evidence_ids") or [])})
                codes = {i["code"] for i in issues}
                t2.append({**{m: meta[m] for m in ("case_id", "condition", "run_id")}, "gate": gate,
                           "attempt_no": rep.get("attempt", ver), "checked_at": rep.get("checked_at"),
                           "open_total": len(open_issues),
                           "open_mandatory_nonwaivable": cls.count("A"),
                           "open_class_B": cls.count("B"), "open_class_C": cls.count("C"),
                           "open_class_D_routine": cls.count("D"),
                           "new_vs_prev": len(new), "reappeared_vs_prev": len(reapp),
                           "repeat_unchanged_vs_prev": len(same), "repeat_changed_vs_prev": len(chg),
                           "gone_vs_prev": len(gone), "code_migrated_vs_prev": len(migrated),
                           "qc_performed": "no" if "SEMANTIC_QC_NOT_PERFORMED" in codes else "yes",
                           "decision_taken": rep.get("decision"), "active_dr_count": n_dr, "active_ur_count": n_ur})
                prev_lin, prev_ids = lin_open, ids
                prev_subj = subj_now
        # seen_count_so_far: how many attempts of the gate listed this lineage as open, up to and including this one
        run_counts: dict = {}
        for r in t1:
            if r["resolution"] == "open":
                key = (r["gate"], r["lineage_key"], r["attempt_no"])
                run_counts[key] = True
        by_lin: dict = {}
        for (g, k, a) in sorted(run_counts, key=lambda x: (x[0], x[1], x[2])):
            by_lin.setdefault((g, k), []).append(a)
        for r in t1:
            if r["resolution"] == "open":
                r["seen_count_so_far"] = sum(1 for a in by_lin[(r["gate"], r["lineage_key"])]
                                             if a <= r["attempt_no"])
        return t1, t2
    finally:
        conn.close()


# ------------------------------------------------------------------ T3
def human(run_dir) -> list[dict]:
    run_dir = Path(run_dir)
    meta = read_run_meta(run_dir)
    ev = events(run_dir)
    delivered = {}
    for e in ev:
        if e["event_type"] == "escalate_to_human":
            delivered[(e.get("details") or {}).get("request_id")] = e["ts"]
    conn = ro(run_dir / "memory.sqlite")
    try:
        reqs = _latest(conn, "human/requests") or {}
        rows = []
        for e in ev:
            if e["event_type"] != "human_decision":
                continue
            d = e.get("details") or {}
            rid = d.get("request_id")
            req = reqs.get(rid) or {}
            gate = e.get("gate_id")
            items = None
            if gate and req.get("gate_attempt"):
                row = conn.execute("select payload from entries where key=? and version=?",
                                   (f"gate/{gate}/report", req["gate_attempt"])).fetchone()
                if row:
                    items = sum(1 for i in json.loads(row[0]).get("issues") or [] if i.get("resolution") == "open")
            named = len(d.get("issue_ids") or [])
            rows.append({**{m: meta[m] for m in ("case_id", "condition", "run_id")}, "gate": gate, "request_id": rid,
                         "delivered_at": delivered.get(rid), "decided_at": e["ts"], "decision": e.get("decision"),
                         "decider_kind_PERSON_SIMULATED_TEST": decider_kind(e.get("reviewer_role"), d.get("reviewer_id")),
                         "reviewer_role": e.get("reviewer_role"), "reviewer_code_anonymous": "",
                         "items_in_request": items, "items_decided_named": named, "items_bulk": "",
                         "message_ref": "", "doc_chars_delivered": "", "counts_toward_budget": "",
                         "researcher_time_logged_in_T4_yes_no": ""})
        return rows
    finally:
        conn.close()


# ------------------------------------------------------------------ T6
def rounds(run_dir) -> list[dict]:
    run_dir = Path(run_dir)
    meta = read_run_meta(run_dir)
    out, n = [], {}
    for e in events(run_dir):
        t, d = e["event_type"], e.get("details") or {}
        where = e.get("gate_id") or e.get("stage") or ""
        kind = decider = scope = None
        if t == "return_to_domain_agent":
            kind, decider, scope = "AUTO_RETURN", "ENGINE", len(d.get("rerun_agents") or []) or ""
        elif t == "self_check" and d.get("findings"):
            kind, decider, scope = "SELF_CHECK", "AGENT", d.get("findings")
        elif t == "human_decision" and e.get("decision") == "request_revision":
            kind, decider = "PERSON_REQUEST", decider_kind(e.get("reviewer_role"), d.get("reviewer_id"))
            scope = len(d.get("issue_ids") or d.get("subjects") or []) or ""
        if kind is None:
            continue
        n[(where, kind)] = n.get((where, kind), 0) + 1
        out.append({**{m: meta[m] for m in ("case_id", "condition", "run_id")}, "stage_or_gate": where,
                    "round_no": n[(where, kind)], "round_kind_auto_return_PERSON_REQUEST_SELF_CHECK": kind,
                    "decider_kind": decider, "scope_items": scope, "scope_basis_ref": f"execution_log seq {e['seq']}",
                    "issues_named": len(d.get("issue_ids") or []) or ""})
    return out


# ------------------------------------------------------------------ T5
def usage(paths, *, case_id="", condition="", run_id="", rule_set="", engine_version="") -> list[dict]:
    rows = []
    for p in map(Path, paths):
        last, subs, by_type = None, 0, {}
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "result":
                last = o
            msg = o.get("message") if isinstance(o.get("message"), dict) else {}
            for b in (msg.get("content") or []) if isinstance(msg.get("content"), list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Agent", "Task"):
                    subs += 1
                    st = (b.get("input") or {}).get("subagent_type") or "general-purpose"
                    by_type[st] = by_type.get(st, 0) + 1
        if last is None:
            rows.append({"case_id": case_id, "condition": condition, "run_id": run_id, "rule_set": rule_set,
                         "engine_version": engine_version, "session_id": p.stem, "phase": "no result line",
                         "source_file_sha256": sha256_file(p)})
            continue
        mu = last.get("modelUsage") or {}
        tot = lambda k: sum((v or {}).get(k, 0) for v in mu.values())  # noqa: E731
        dur, api = last.get("duration_ms"), last.get("duration_api_ms")
        rows.append({"case_id": case_id, "condition": condition, "run_id": run_id, "rule_set": rule_set,
                     "engine_version": engine_version, "session_id": last.get("session_id") or p.stem, "phase": p.stem,
                     "written_at": "", "duration_s": round(dur / 1000, 1) if dur is not None else "",
                     "api_duration_s": round(api / 1000, 1) if api is not None else "",
                     "input_tokens": tot("inputTokens"), "output_tokens": tot("outputTokens"),
                     "cache_read_tokens": tot("cacheReadInputTokens"),
                     "cache_creation_tokens": tot("cacheCreationInputTokens"), "turns": last.get("num_turns"),
                     "subagent_calls_total": subs,
                     "subagent_calls_by_type_json": json.dumps(by_type, sort_keys=True, ensure_ascii=False),
                     "cost_usd_list_price_estimate": last.get("total_cost_usd"),
                     "source_file_sha256": sha256_file(p),
                     "duration_inconsistency_flag": "yes" if (dur is not None and api is not None and api > dur)
                     else "no"})
    return rows


# ------------------------------------------------------------------ validate / hashes
def validate(directory) -> list[str]:
    d = Path(directory)
    problems = []
    t3_requests = {}
    for name, header in HEADERS.items():
        f = d / name
        if not f.exists():
            continue
        with open(f, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            if rd.fieldnames != header:
                problems.append(f"{name}: columns differ from the template")
                continue
            rows = list(rd)
        for n, r in enumerate(rows, start=2):
            for col, val in r.items():
                if val and LONG_DIGITS.search(val):
                    problems.append(f"{name} line {n} column {col}: a digit sequence of 8 or more (identifier risk)")
            if name == "T3_human_interventions.csv":
                k = r["decider_kind_PERSON_SIMULATED_TEST"]
                if k not in ("PERSON", "SIMULATED", "TEST"):
                    problems.append(f"{name} line {n}: decider_kind must be PERSON, SIMULATED or TEST")
                t3_requests[r["request_id"]] = (k, r["researcher_time_logged_in_T4_yes_no"])
            if name == "T6_revision_rounds.csv" and not r["decider_kind"]:
                problems.append(f"{name} line {n}: decider_kind is empty")
            if name == "T4_researcher_review_time_log.csv":
                if r["consent_to_record_yes_no"] not in ("yes", "no"):
                    problems.append(f"{name} line {n}: consent_to_record_yes_no must be yes or no")
                if r["consent_to_record_yes_no"] == "no" and (r["elapsed_minutes"] or r["active_minutes"]):
                    problems.append(f"{name} line {n}: time recorded without consent")
    for rid, (kind, logged) in t3_requests.items():
        if kind in ("SIMULATED", "TEST") and logged == "yes":
            problems.append(f"T3 request {rid}: a {kind} decision cannot have researcher time in T4 (it is 0)")
    t4 = d / "T4_researcher_review_time_log.csv"
    if t4.exists():
        with open(t4, newline="", encoding="utf-8") as fh:
            for n, r in enumerate(csv.DictReader(fh), start=2):
                kind = t3_requests.get(r.get("request_id"), (None,))[0]
                if kind in ("SIMULATED", "TEST"):
                    problems.append(f"T4 line {n}: request {r['request_id']} was decided by {kind}; its researcher "
                                    "time is 0 and must not be entered")
    return problems


def hashes(files) -> dict:
    return {str(Path(f)): sha256_file(f) for f in files}


def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("ledger", "human", "rounds"):
        p = sub.add_parser(name)
        p.add_argument("run_dir")
        p.add_argument("--out", required=True)
    p = sub.add_parser("usage")
    p.add_argument("files", nargs="+")
    p.add_argument("--out", required=True)
    for k in ("case", "condition", "run", "rule_set", "engine_version"):
        p.add_argument(f"--{k}", default="")
    p = sub.add_parser("validate")
    p.add_argument("directory")
    p = sub.add_parser("hashes")
    p.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    if a.cmd == "ledger":
        t1, t2 = ledger(a.run_dir)
        print(write_csv(Path(a.out) / "T1_attempt_issue_ledger.csv", T1, t1))
        print(write_csv(Path(a.out) / "T2_attempt_summary.csv", T2, t2))
    elif a.cmd == "human":
        print(write_csv(Path(a.out) / "T3_human_interventions.csv", T3, human(a.run_dir)))
    elif a.cmd == "rounds":
        print(write_csv(Path(a.out) / "T6_revision_rounds.csv", T6, rounds(a.run_dir)))
    elif a.cmd == "usage":
        print(write_csv(Path(a.out) / "T5_cost_usage_sessions.csv", T5,
                        usage(a.files, case_id=a.case, condition=a.condition, run_id=a.run, rule_set=a.rule_set,
                              engine_version=a.engine_version)))
    elif a.cmd == "validate":
        pr = validate(a.directory)
        print("\n".join(pr) if pr else "ok")
        return 1 if pr else 0
    elif a.cmd == "hashes":
        files = a.files or [str(Path(__file__).resolve()), str(CLASS_TABLE)]
        print(json.dumps(hashes(files), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
