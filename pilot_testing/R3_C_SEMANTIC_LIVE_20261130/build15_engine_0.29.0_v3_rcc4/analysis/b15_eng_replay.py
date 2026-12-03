#!/usr/bin/env python
"""build15 controlled revalidation (RD-R3-B15-ENG-20261203, addendum 2 section 4): the corrected engine-0.29.1 checks
replayed on COPIES of the build15 runs. Read-only: the copies' SQLite stores are opened with mode=ro, nothing is
written to any run, no decision is made or simulated, no agent is asked. The original runs stay as they were.

    python -B analysis/b15_eng_replay.py <B1_run_copy> <A_run_copy> <out.json>

B1 (G2):
  1. the automatic return after v3 (gate attempt 3): the scope 0.29.0 bound (from the execution log) and the scope
     0.29.1 binds (r3_lifecycle.return_scope with the report's open issues);
  2. v4 checked against that scope: R3_REVISION_OUT_OF_SCOPE items and R3_SCOPE_EXPANSION_REQUEST escalations (the
     agent's v4 requests plus the v3 requests still pending);
  3. the P-2 / P-4 items of v3 and v4 under 0.29.0 (scope base) and 0.29.1 (latest QC-reviewed version), with the
     findings they give against the stored v4 QC record (which had none of the new items);
  4. what the corrected gate would decide at attempt 4 (return or escalate) and the budget state.
A (stage 2): the scope of each self-revision under 0.29.0 (packet) and 0.29.1, and the changes the 0.29.1 scope would
  refuse (A records its own expansions; none were recorded); the P-2 / P-4 items of A's versions under both baselines.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from smpf_mas import ENGINE_VERSION, r3_audit, r3_gov, r3_v3  # noqa: E402
from smpf_mas import r3_lifecycle as lc  # noqa: E402


class Store:
    def __init__(self, run: Path):
        self.con = sqlite3.connect(f"file:{run / 'memory.sqlite'}?mode=ro", uri=True)

    def versions(self, key):
        return [r[0] for r in self.con.execute("select version from entries where key=? order by version", (key,))]

    def get(self, key, version=None):
        if version is None:
            vs = self.versions(key)
            if not vs:
                return None
            version = vs[-1]
        row = self.con.execute("select payload from entries where key=? and version=?", (key, version)).fetchone()
        return json.loads(row[0]) if row else None


def log(run: Path):
    return [json.loads(x) for x in (run / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]


def item_view(items):
    return [{k: i.get(k) for k in ("item_id", "type", "triggers", "baseline_version", "supporting_before",
                                   "supporting_now", "fulfilment_before", "fulfilment_now", "subject", "evidence_id",
                                   "was_in", "revision_log_reason") if k in i}
            for i in items if i["type"] in ("coverage_effect", "counterevidence_removed")]


def finding_view(found):
    return [{"code": f[0], "severity": f[1], "subject": f[2], "waivable": f[4], "message": f[3][:400]} for f in found]


def b1(run: Path) -> dict:
    st = Store(run)
    cfg = json.loads((run / "run.json").read_text(encoding="utf-8"))["config"]
    key = "stage2/requirements"
    envs = {v: st.get(key, v) for v in st.versions(key)}
    qc = [st.get("gate/G2/semantic_qc", v) for v in st.versions("gate/G2/semantic_qc")]
    reviewed = r3_v3.qc_reviewed(qc)
    ap1 = st.get("approved/G1")
    cores = r3_audit.core_map(st.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]))
    reports = {v: st.get("gate/G2/report", v) for v in st.versions("gate/G2/report")}
    out = {"stage2_versions": {v: {"scope_base": ((e.get("r3_revision_scope") or {}).get("base_ref") or {}).get("version"),
                                   "scope_allowed": (e.get("r3_revision_scope") or {}).get("allowed_items"),
                                   "qc_reviewed": reviewed(key, v)} for v, e in envs.items()},
           "gate_reports": {v: {"attempt": r["attempt"], "decision": r["decision"],
                                "requirements_version": r["input_refs"]["requirements"]["version"]}
                            for v, r in reports.items()},
           "core_urs": sorted(u for u, c in cores.items() if c)}

    # 1. the automatic return after v3
    rep3 = next(r for r in reports.values() if r["input_refs"]["requirements"]["version"] == 3)
    open3 = [i for i in rep3["issues"] if i["resolution"] == "open"]
    ret3 = [i for i in open3 if i["severity"] == "return"]
    ev = next(e for e in log(run) if e["event_type"] == "return_to_domain_agent" and e.get("gate_id") == "G2"
              and (e.get("details") or {}).get("revision_scope", {}).get("issue_keys")
              and any("COUNTEREVIDENCE" in k for k in e["details"]["revision_scope"]["issue_keys"]))
    new_scope = lc.return_scope("stage2", envs[3], 3, ret3, cfg, st.get, open_issues=open3)
    out["auto_return_after_v3"] = {
        "returning_issues": [(i["code"], i["subject"]) for i in ret3],
        "open_expansion_requests_at_v3": [i["subject"] for i in open3 if i["code"] == lc.EXPANSION],
        "scope_0_29_0_logged": ev["details"]["revision_scope"],
        "scope_0_29_1": {k: new_scope.get(k) for k in ("base_ref", "allowed_items", "dependent_items", "issue_keys",
                                                       "whole_output_by", "unresolved_subjects",
                                                       "pending_expansion_requests")},
        "classification": {i["subject"]: lc.classify_subject("stage2", i["subject"], envs[3])[0] for i in ret3}}
    out["auto_return_after_v3"]["scope_0_29_1"]["base_ref"] = {
        k: v for k, v in new_scope["base_ref"].items() if k != "content_sha256"}

    # 2. v4 against the corrected scope
    v4 = dict(envs[4], r3_revision_scope=new_scope)
    sf = lc.scope_findings("stage2", envs[3], v4, new_scope)
    old_sf = lc.scope_findings("stage2", envs[3], envs[4], envs[4]["r3_revision_scope"])
    out["v4_scope_check"] = {
        "changed_items_v3_to_v4": lc.changed_items("stage2", envs[3], envs[4]),
        "v4_agent_expansion_requests": [x["item_id"] for x in lc.expansion_requests(envs[4])],
        "findings_0_29_0": finding_view(old_sf),
        "findings_0_29_1": finding_view(sf),
        "expansion_requests_detail": [{"item_id": f[5].get("item_id"), "reason": f[5].get("reason"),
                                       "dependency_impact": f[5].get("dependency_impact"),
                                       "carried_from_v3": "requested in version" in f[3]}
                                      for f in sf if f[0] == lc.EXPANSION]}

    # 3. P-2 / P-4 items, both baselines
    def items(v, rv):
        return item_view(r3_v3.g2_items(envs[v], st.get, cfg, cores, rv))
    qc4 = next((r for r in qc if (r.get("subject_ref") or {}).get("version") == 4), None)
    ass4 = ((qc4 or {}).get("r3_v2") or {}).get("assessments")
    it4 = r3_v3.g2_items(envs[4], st.get, cfg, cores, reviewed)
    out["v3_items"] = {"0_29_0": items(3, None), "0_29_1": items(3, reviewed),
                       "validation_base": {k: v for k, v in r3_v3.validation_base(envs[3], st.get, reviewed).items()
                                           if k != "env" and k != "intermediate_envs"}}
    out["v4_items"] = {"0_29_0": items(4, None), "0_29_1": items(4, reviewed),
                       "validation_base": {k: v for k, v in r3_v3.validation_base(envs[4], st.get, reviewed).items()
                                           if k != "env" and k != "intermediate_envs"},
                       "v4_qc_record_items": [i["item_id"] for i in ((qc4 or {}).get("r3_v2") or {}).get("items") or []],
                       "findings_against_stored_v4_qc_0_29_1": finding_view(
                           r3_gov.tagged(r3_v3.g2_extra_findings(it4, ass4, envs[4]), cfg))}
    cov4 = {c["need_id"]: c for c in envs[4].get("coverage") or []}
    out["v4_coverage_records"] = {u: {k: cov4.get(u, {}).get(k) for k in ("status", "supporting_requirement_ids",
                                                                         "gap")}
                                  for u in sorted(cov4)}

    # 4. the corrected gate at attempt 4 (deterministic part only; the QC part needs the checker)
    rep4 = next(r for r in reports.values() if r["input_refs"]["requirements"]["version"] == 4)
    sev = {f[1] for f in sf} | {f[1] for f in r3_gov.tagged(r3_v3.g2_extra_findings(it4, ass4, envs[4]), cfg)}
    b = next((e["details"].get("budget") for e in reversed(log(run)) if e["event_type"] == "d04_round"
              and e.get("gate_id") == "G2"), None)
    out["gate_attempt_4"] = {"stored_decision_0_29_0": rep4["decision"],
                             "corrected_has_return_finding": "return" in sev,
                             "corrected_new_severities": sorted(sev),
                             "budget_at_last_round": b}
    return out


def a(run: Path) -> dict:
    st = Store(run)
    cfg = json.loads((run / "run.json").read_text(encoding="utf-8"))["config"]
    out = {"self_revisions": []}
    for d in sorted((run / "agent_tasks").glob("single_llm__self_revise_*")):
        pk = json.loads((d / "task.json").read_text(encoding="utf-8"))
        inp = pk["inputs"]
        stage = "stage1" if "needs" in d.name else "stage2"
        key = lc.STAGE_KEYS[stage]
        base_ver = inp["revision_scope"]["base_ref"]["version"]
        base = st.get(key, base_ver)
        new = json.loads((d / "output.json").read_text(encoding="utf-8")) if (d / "output.json").exists() else None
        sc_new = lc.scope_of(stage, base, base_ver, inp["issues"], cfg)
        req = {x["item_id"] for x in lc.expansion_requests(new)} if new else set()
        rec = {"task": d.name, "stage": stage, "base_version": base_ver,
               "scope_0_29_0": inp["revision_scope"]["allowed_items"],
               "scope_0_29_1": sc_new["allowed_items"], "dependent_0_29_1": sc_new["dependent_items"],
               "whole_output_by": sc_new.get("whole_output_by"),
               "unresolved_subjects": [u["subject"] for u in sc_new.get("unresolved_subjects") or []],
               "bookkeeping_subjects": sorted({i["subject"] for i in inp["issues"]
                                               if lc.classify_subject(stage, i["subject"], base)[0] == "bookkeeping"}),
               "expansions_recorded_by_A": sorted(req)}
        if new is not None:
            rec["changed_items"] = lc.changed_items(stage, base, new)
            rec["refused_under_0_29_0"] = lc.scope_violations(stage, base, new, inp["revision_scope"], req)
            rec["refused_under_0_29_1"] = lc.scope_violations(stage, base, new, sc_new, req)
        out["self_revisions"].append(rec)
    sc = [st.get("selfcheck/stage2", v) for v in st.versions("selfcheck/stage2")]
    rv = r3_v3.selfcheck_reviewed(sc)
    cores = r3_audit.core_map(st.get("stage1/needs"))
    out["stage2_items"] = {}
    for v in st.versions("stage2/requirements"):
        env = st.get("stage2/requirements", v)
        out["stage2_items"][v] = {"0_29_0": item_view(r3_v3.g2_items(env, st.get, cfg, cores, None)),
                                  "0_29_1": item_view(r3_v3.g2_items(env, st.get, cfg, cores, rv)),
                                  "same": item_view(r3_v3.g2_items(env, st.get, cfg, cores, None))
                                  == item_view(r3_v3.g2_items(env, st.get, cfg, cores, rv))}
    return out


def main(b1_run, a_run, dest):
    res = {"engine_version": ENGINE_VERSION, "note": "read-only replay on run copies; no decision, no agent, no write "
                                                     "to any run (RD-R3-B15-ENG-20261203)",
           "B1": b1(Path(b1_run)), "A": a(Path(a_run))}
    Path(dest).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"B1_v4_findings": [(f["code"], f["subject"]) for f in res["B1"]["v4_scope_check"]
                                         ["findings_0_29_1"]],
                      "B1_v4_items_0_29_1": [i["item_id"] for i in res["B1"]["v4_items"]["0_29_1"]],
                      "A_refused_0_29_1": [(r["task"][-8:], r.get("refused_under_0_29_1"))
                                           for r in res["A"]["self_revisions"]]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
