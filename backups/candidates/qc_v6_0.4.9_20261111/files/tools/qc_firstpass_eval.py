"""Sandbox first-pass QC evaluation (engine 0.4.8, RD-QCA-20261111). Read-only on the run.

Researcher 2026-11-11: QC improvement A is tested before it is integrated, and the report
gives the first-pass coverage after the improvement. This tool:

  packet  builds one full-scope G2 semantic-QC packet for an EARLIER stage2/requirements
          version of a run, exactly as QualityChecker.semantic_review does for a first review
          of a version (no human adjudication, review_run 1), with the prompt and checklist
          of the engine it is run from (--engine-root). The run is read with sqlite mode=ro;
          the packet goes to --out only. Nothing is written to the run.
  score   reads the subagent's answer from --out, checks the per-item ledger, and compares
          the findings with the findings that the run's own QC history raised on items whose
          content is identical to that version (the qc_rounds first-pass definition).

Item-level matching: a finding counts for a known item when its subject is that item, or
the DR that owns it (a relation cell's DR), or vice versa. A deterministic proxy, as in
qc_rounds; it does not say two findings mean the same thing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _engine(root: str | None):
    sys.path.insert(0, str(Path(root).resolve() if root else Path(__file__).resolve().parents[1]))
    import smpf_mas  # noqa: F401
    from smpf_mas import evidence as ev
    from smpf_mas import g2_targeted, qc_consistency, qc_scope
    from smpf_mas.agents.backends import AgentTask, AgentTaskPending, ClaudeCodeTaskBackend, timed_generate
    from smpf_mas.views import approved_needs, slim_evidence
    return {"ev": ev, "g2_targeted": g2_targeted, "qcc": qc_consistency, "qc_scope": qc_scope,
            "AgentTask": AgentTask, "AgentTaskPending": AgentTaskPending, "Backend": ClaudeCodeTaskBackend,
            "timed_generate": timed_generate, "approved_needs": approved_needs, "slim": slim_evidence,
            "engine_version": smpf_mas.ENGINE_VERSION}


def build_task(E, run_dir: Path, version: int, payload_file: str | None = None):
    view = E["qcc"].ReadOnlyView(run_dir)
    try:
        payload = view.get("stage2/requirements", version)
        if payload_file:  # a seeded synthetic variant of that version (evaluation only)
            payload = json.loads(Path(payload_file).read_text(encoding="utf-8"))
        if not payload:
            raise SystemExit(f"no stage2/requirements v{version}")
        meta = view.get("input/case_meta")
        evidence = view.get("input/evidence") or []
        needs = E["approved_needs"](view)
    finally:
        view.close()
    auth = meta["authorization"]
    usable = [e for e in evidence if E["ev"].usable_for_analysis(e, auth)[0]]
    cited = {e for it in payload.get("requirements") or [] for e in it.get("evidence_ids", [])}
    cited |= {e for n in needs for e in n.get("evidence_ids", [])}
    stage_output = {k: v for k, v in payload.items() if k != "targeted_revision"}
    checklist = E["qc_scope"].checklist_items("G2", payload)
    inputs = {"gate_id": "G2", "stage_output": stage_output,
              "evidence": [E["slim"](e) for e in usable if e["evidence_id"] in cited],
              "approved_needs": needs, "review_scope": "full",
              "checklist_version": E["qc_scope"].CHECKLIST_VERSION, "checklist": checklist, "review_run": 1}
    if hasattr(E["g2_targeted"], "review_safe_tree"):
        inputs = E["g2_targeted"].review_safe_tree(inputs)
    sent = {e["evidence_id"] for e in inputs["evidence"]}
    task = E["AgentTask"]("quality_checker", "semantic_qc", meta["case_id"], inputs, auth, version, [],
                          [e for e in evidence if e["evidence_id"] in sent])
    return task, payload, checklist


def known_items(E, run_dir: Path, version: int) -> dict:
    """{subject: [{qc_version, code, first_review_of_version}]} for findings raised by the run's
    own QC on items whose content equals their content in `version`."""
    view = E["qcc"].ReadOnlyView(run_dir)
    try:
        base = view.get("stage2/requirements", version)
        out = {}
        for r in E["qcc"].load_reviews(view, "G2"):
            if r["status"] != "completed" or not r["subject_ref"]:
                continue
            pl = E["qcc"].subject_payload(view, "G2", r["subject_ref"])
            for f in r["findings"]:
                item = f.get("subject")
                c0 = E["qc_scope"].item_content("G2", base, item)
                if c0 is not None and c0 == E["qc_scope"].item_content("G2", pl, item):
                    out.setdefault(item, []).append({"qc_version": r["version"], "code": f.get("code"),
                                                     "subject_version": r["subject_ref"]["version"]})
        return out
    finally:
        view.close()


def _match(a: str, b: str, owner) -> bool:
    return a == b or owner(a) == b or owner(b) == a


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["packet", "score"])
    ap.add_argument("run_dir")
    ap.add_argument("--version", type=int, required=True, help="stage2/requirements version to review")
    ap.add_argument("--out", required=True, help="sandbox folder for the packet (never inside the run)")
    ap.add_argument("--engine-root", help="engine to build the packet with (default: this repository)")
    ap.add_argument("--payload-file", help="seeded synthetic variant of the stage output (evaluation only)")
    ap.add_argument("--truth-file", help="JSON list of seeded item IDs; replaces the run-history known set")
    args = ap.parse_args(argv)
    E = _engine(args.engine_root)
    run_dir, out = Path(args.run_dir).resolve(), Path(args.out).resolve()
    if run_dir in out.parents or out == run_dir:
        raise SystemExit("refused: --out must be outside the run dir")
    task, payload, checklist = build_task(E, run_dir, args.version, args.payload_file)
    backend = E["Backend"](out / "agent_tasks")
    try:
        result, _ = E["timed_generate"](backend, task)
    except E["AgentTaskPending"] as pending:
        print(json.dumps({"status": "pending", "engine": E["engine_version"], "packet": pending.info},
                         ensure_ascii=False, indent=2))
        return 0
    if args.mode == "packet":
        print(json.dumps({"status": "answered", "note": "an answer already exists; use score"}))
        return 0
    raw = result.payload if isinstance(result.payload, dict) else {}
    findings = [f for f in raw.get("findings") or [] if isinstance(f, dict)]
    cov = E["qc_scope"].validate_coverage("G2", payload, raw.get("checklist_results"), findings,
                                          required_ids=[c["item_id"] for c in checklist])
    known = (({i: [{"qc_version": 0, "code": "SEEDED", "subject_version": args.version}]
              for i in json.loads(Path(args.truth_file).read_text(encoding="utf-8"))})
             if args.truth_file else known_items(E, run_dir, args.version))
    owner = E["qc_scope"].owner
    on_version = [h["qc_version"] for hits in known.values() for h in hits if h["subject_version"] == args.version]
    first_qc = min(on_version) if on_version else None
    first = {s for s, hits in known.items() if any(h["qc_version"] == first_qc for h in hits)}
    detected = sorted(s for s in known if any(_match(f.get("subject", ""), s, owner) for f in findings))
    extra = sorted({f.get("subject") for f in findings if not any(_match(f.get("subject", ""), s, owner) for s in known)})
    hinted = {c["item_id"] for c in checklist if c.get("attention")}
    rep = {"engine": E["engine_version"], "prompt_version": result.prompt_version, "version": args.version,
           "coverage_complete": cov.get("complete"), "findings": len(findings),
           "known_items": len(known), "detected_known": detected,
           "first_pass_coverage": round(len(detected) / len(known), 3) if known else None,
           "baseline_first_qc_items": sorted(first),
           "missed_known": sorted(set(known) - set(detected)), "extra_items": extra,
           "hinted_items": len(hinted), "known_items_hinted": sorted(s for s in known if s in hinted),
           "finding_list": [{"subject": f.get("subject"), "code": f.get("code")} for f in findings],
           "verdicts": cov.get("verdict_by_item") or {}}
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    (out / "score.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
