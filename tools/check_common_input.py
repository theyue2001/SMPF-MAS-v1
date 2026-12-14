"""R5 acceptance check: did condition A and condition B1 read the SAME structured input when the analysis began?

  python tools/check_common_input.py --a <A run dir> --b <B1 run dir> [--expect-input-hash H] [--expect-fields-sha H]

Reads each run's own record - run.json, the run_created event and the FIRST context_analysis task packet, which is what
the agent was actually handed - and compares them. Output = one line per item, PASS / FAIL / NOT_VERIFIED, and hashes
only: no field text, no evidence text is ever printed.

Items: C1 same engine input hash; C2 same engine version; C3 both runs have a context_analysis packet; C4 the Excel
background fields (names, order, verbatim text) are identical in the two packets; C5 the interview evidence list in the
two packets is identical; C6 the case title is identical; C7 the run_created record of the background is identical;
C8 the background is labelled context-only (not evidence) in both packets and cites no Evidence ID; C9 the optional
expected hashes given on the command line match. Exit code 0 only if there is no FAIL and no NOT_VERIFIED.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas.util import sha256_obj  # noqa: E402


def _read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def first_context_packet(run_dir: Path):
    best = None
    for p in (run_dir / "agent_tasks").glob("*/task.json"):
        pk = _read(p)
        if pk.get("task") == "context_analysis":
            key = (p.stat().st_mtime_ns, p.parent.name)
            if best is None or key < best[0]:
                best = (key, pk)
    return best[1] if best else None


def fingerprint(run_dir) -> dict:
    run_dir = Path(run_dir)
    run = _read(run_dir / "run.json")
    pk = first_context_packet(run_dir)
    events = [json.loads(x) for x in (run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x]
    created = next((e for e in events if e.get("event_type") == "run_created"), {})
    details = created.get("details") or {}
    inp = (pk or {}).get("inputs") or {}
    bg = inp.get("case_background")
    return {"run_dir": str(run_dir), "condition": run.get("condition_id"), "input_hash": run.get("input_hash"),
            "engine_version": run.get("engine_version"), "has_packet": pk is not None,
            "bg_present": bg is not None,
            "bg_fields_sha": sha256_obj(bg["fields"]) if isinstance(bg, dict) and "fields" in bg else None,
            "bg_field_names": [f.get("field_name") for f in (bg or {}).get("fields", [])],
            "bg_use": (bg or {}).get("use"),
            "evidence_sha": sha256_obj(inp.get("evidence")) if "evidence" in inp else None,
            "evidence_count": len(inp.get("evidence") or []),
            "evidence_ids": [e.get("evidence_id") for e in inp.get("evidence") or []],
            "title_sha": sha256_obj(inp.get("case_title")) if "case_title" in inp else None,
            "created_bg": details.get("case_background"),
            "input_hash_in_event": created.get("input_hash")}


def compare(a: dict, b: dict, expect_input_hash=None, expect_fields_sha=None) -> list:
    out = []

    def add(item, ok, what, detail=""):
        out.append({"item": item, "result": "PASS" if ok is True else "FAIL" if ok is False else "NOT_VERIFIED",
                    "what": what, "detail": detail})

    add("C1", a["input_hash"] == b["input_hash"] and bool(a["input_hash"]) and
        a["input_hash_in_event"] == a["input_hash"] and b["input_hash_in_event"] == b["input_hash"],
        "same engine input hash in run.json and run_created", f"A={a['input_hash']} B1={b['input_hash']}")
    add("C2", a["engine_version"] == b["engine_version"] and bool(a["engine_version"]), "same engine version",
        f"A={a['engine_version']} B1={b['engine_version']}")
    if not (a["has_packet"] and b["has_packet"]):
        for i, w in (("C4", "background fields identical"), ("C5", "evidence identical"), ("C6", "title identical"),
                     ("C8", "context-only label")):
            add(i, None, w + " in the first context_analysis packet",
                f"packet found: A={a['has_packet']} B1={b['has_packet']} (the run has not reached the analysis)")
        add("C3", False if (a["has_packet"] or b["has_packet"]) else None,
            "both runs have a context_analysis packet", f"A={a['has_packet']} B1={b['has_packet']}")
    else:
        add("C3", True, "both runs have a context_analysis packet")
        add("C4", a["bg_present"] and b["bg_present"] and a["bg_fields_sha"] == b["bg_fields_sha"]
            and a["bg_field_names"] == b["bg_field_names"],
            "background fields (names, order, verbatim text) identical in the two packets",
            f"A={a['bg_fields_sha']} B1={b['bg_fields_sha']} names={a['bg_field_names']}")
        add("C5", a["evidence_sha"] == b["evidence_sha"] and a["evidence_count"] == b["evidence_count"]
            and a["evidence_count"] > 0, "interview evidence list identical in the two packets",
            f"A={a['evidence_sha']} B1={b['evidence_sha']} count={a['evidence_count']}")
        add("C6", a["title_sha"] == b["title_sha"] and a["title_sha"] is not None, "case title identical",
            f"A={a['title_sha']} B1={b['title_sha']}")
        no_cite = all(isinstance(i, str) and i for i in a["evidence_ids"])
        add("C8", all("NOT evidence" in str(x["bg_use"]) for x in (a, b)) and no_cite,
            "background labelled 'NOT evidence' in both packets; evidence list holds interview items only")
    add("C7", a["created_bg"] == b["created_bg"] and a["created_bg"] is not None,
        "run_created records the same background (schema, field names, fields hash, source file hash)",
        f"A={json.dumps(a['created_bg'], ensure_ascii=False)[:160]}")
    if expect_input_hash or expect_fields_sha:
        ok = ((not expect_input_hash) or (a["input_hash"] == expect_input_hash == b["input_hash"])) and \
             ((not expect_fields_sha) or (a["bg_fields_sha"] == expect_fields_sha == b["bg_fields_sha"]
                                          and (a["created_bg"] or {}).get("fields_sha256") == expect_fields_sha))
        add("C9", ok, "hashes equal the expected common input version",
            f"input_hash={expect_input_hash} fields_sha={expect_fields_sha}")
    else:
        add("C9", None, "hashes equal the expected common input version", "no expected hash was given")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--expect-input-hash")
    ap.add_argument("--expect-fields-sha")
    n = ap.parse_args()
    res = compare(fingerprint(n.a), fingerprint(n.b), n.expect_input_hash, n.expect_fields_sha)
    for r in res:
        print(f"{r['item']} {r['result']:<12} {r['what']}" + (f"  [{r['detail']}]" if r["detail"] else ""))
    bad = [r for r in res if r["result"] != "PASS"]
    print("RESULT:", "ALL PASS" if not bad else f"{len(bad)} item(s) not PASS")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
