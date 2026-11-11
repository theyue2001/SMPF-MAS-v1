"""Per-round finding tracking and review-workload metrics for one gate (read-only).

RD-Q3-20261109 asks to "Track new, repeated, reopened, resolved, blocking, and
advisory findings per review round" and to "Evaluate first-pass coverage and
human-review workload". This module derives those numbers from what the run
already stores; it writes nothing, decides nothing and never waives a finding.

A *review round* is one gate check (one `gate/<G>/report` version). Definitions
(docs/QC_ROUNDS.md):

- identity of a finding: deterministic issues = (code, subject); semantic-QC
  findings = (code, subject, cited evidence IDs), because the reviewer's free
  text differs on every run. This is a deterministic proxy, not a judgement that
  two findings mean the same thing.
- status of an open issue in round r:
  new       identity not raised in any earlier round of this gate;
  carried   the same issue (same content-bound issue_id) was open in round r-1;
  reopened  the identity was accepted by a person earlier, and the acceptance no
            longer applies because the content it was bound to changed;
  repeated  the identity was raised earlier and resolved without acceptance
            (revision, exclusion or not re-raised), and is raised again.
- resolved (between round r and r+1): an open issue of round r that is accepted
  (`waived_by_human`) or absent in round r+1, split by how it went away.
- category of an open issue: blocking = cannot be accepted (only new content or
  input resolves it); advisory = semantic-QC finding (a person may accept it);
  review = any other issue a person may accept. All three hold the gate until a
  person acts; this module changes nothing about that.
"""
from __future__ import annotations

import re

REVIEWED_REF = {"G1": "needs", "G2": "requirements", "G3": "soc", "G4": "prioritization"}
ID_RX = re.compile(r"\b(?:DR|UR)\d+\b")
CELL_RX = re.compile(r"^(DR\d+)\|(UR\d+)$")
OPEN_STATUSES = ("new", "carried", "reopened", "repeated")


# ---------------------------------------------------------------- identity / category
def is_semantic(issue: dict) -> bool:
    return str(issue.get("code", "")).startswith("SEMANTIC_QC_") and issue.get("code") not in (
        "SEMANTIC_QC_NOT_PERFORMED", "SEMANTIC_QC_MALFORMED")


def identity(issue: dict) -> str:
    base = f"{issue.get('code')}|{issue.get('subject')}"
    if is_semantic(issue):
        return base + "|" + ",".join(sorted(issue.get("evidence_ids") or []))
    return base


def category(issue: dict) -> str:
    if not issue.get("waivable"):
        return "blocking"
    return "advisory" if is_semantic(issue) else "review"


def subject_refs(subject: str) -> dict:
    """DRs and URs named by an issue subject (cell 'DRa|URb', roof 'roof:DRa~DRb', 'DRa', 'URb')."""
    s = str(subject or "")
    m = CELL_RX.match(s)
    if m:
        return {"drs": [m.group(1)], "urs": [m.group(2)]}
    ids = ID_RX.findall(s)
    return {"drs": sorted({x for x in ids if x.startswith("DR")}), "urs": sorted({x for x in ids if x.startswith("UR")})}


def subject_content(payload: dict | None, subject: str):
    """The stored content an issue subject points at, for change detection. None = not locatable."""
    if not payload:
        return None
    s = str(subject or "")
    m = CELL_RX.match(s)
    if m:
        dr = next((r for r in payload.get("requirements") or [] if r.get("requirement_id") == m.group(1)), None)
        return None if dr is None else next((x for x in dr.get("relations") or [] if x.get("need_id") == m.group(2)),
                                            {"absent": True})
    if s.startswith("roof:"):
        a, _, b = s[5:].partition("~")
        return next((r for r in payload.get("roof") or [] if {r.get("requirement_a"), r.get("requirement_b")} == {a, b}),
                    None)
    for lst, key in (("requirements", "requirement_id"), ("needs", "need_id"), ("assessments", "requirement_id")):
        hit = next((r for r in payload.get(lst) or [] if r.get(key) == s), None)
        if hit is not None:
            return hit
    return None


# ---------------------------------------------------------------- rounds
def _requests_by_attempt(view, gate) -> dict:
    out = {}
    for rid, r in sorted((view.get("human/requests") or {}).items()):
        if r.get("gate_id") == gate:
            out.setdefault(r.get("gate_attempt"), []).append(r)
    return out


def _decisions_by_request(view) -> dict:
    out = {}
    for d in view.get("human/decisions") or []:
        out.setdefault(d.get("request_id"), []).append(d)
    return out


def _qc_for(view, gate, ref) -> list:
    """Semantic-QC records of this gate that reviewed this output version (oldest first). At G3 the
    subject may also name the human SOC reviews (0.4.5); those count for the same output version."""
    key = f"gate/{gate}/semantic_qc"
    out = []
    for n in range(1, (view.latest_version(key) or 0) + 1):
        q = view.get(key, n)
        sr = (q or {}).get("subject_ref") or {}
        if q and (sr.get("key"), sr.get("version")) == (ref.get("key"), ref.get("version")):
            out.append(dict(q, _version=n))
    return out


def load_rounds(view, gate: str) -> list[dict]:
    key = f"gate/{gate}/report"
    reqs, decs = _requests_by_attempt(view, gate), _decisions_by_request(view)
    rounds = []
    for n in range(1, (view.latest_version(key) or 0) + 1):
        rep = view.get(key, n)
        if not rep:
            continue
        ref = (rep.get("input_refs") or {}).get(REVIEWED_REF.get(gate, ""))
        rq = reqs.get(rep.get("attempt"), [])
        rounds.append({"report_version": n, "attempt": rep.get("attempt"), "decision": rep.get("decision"),
                       "reviewed_ref": ref, "issues": rep.get("issues") or [],
                       "requests": [r["request_id"] for r in rq],
                       "human_decisions": [d for r in rq for d in decs.get(r["request_id"], [])],
                       "qc": _qc_for(view, gate, ref) if ref else []})
    return rounds


def _accepted_ids(round_: dict) -> set:
    return {x for d in round_["human_decisions"] if d.get("decision") == "accept" for x in d.get("issue_ids") or []}


def track(view, gate: str) -> dict:
    """Per-round statuses, resolutions, categories and workload; plus first-pass coverage."""
    rounds = load_rounds(view, gate)
    history: dict[str, list] = {}  # identity -> [(round index, issue_id, resolution, outcome)]
    out_rounds = []
    for r, rd in enumerate(rounds):
        prev = rounds[r - 1] if r else None
        prev_open = {i["issue_id"] for i in (prev or {}).get("issues", []) if i.get("resolution") == "open"}
        items, counts = [], {s: 0 for s in OPEN_STATUSES + ("accepted_kept", "informational")}
        cats = {"blocking": 0, "advisory": 0, "review": 0}
        for i in rd["issues"]:
            res = i.get("resolution")
            ident = identity(i)
            if res == "informational":
                counts["informational"] += 1
                continue
            if res == "waived_by_human":
                status = "accepted_kept"
            else:
                past = history.get(ident, [])
                if not past:
                    status = "new"
                elif i["issue_id"] in prev_open or (past[-1][0] == r - 1 and past[-1][3] == "still_open"):
                    status = "carried"
                elif any(o == "accepted" for _, _, _, o in past):
                    status = "reopened"
                else:
                    status = "repeated"
                cats[category(i)] += 1
            counts[status] += 1
            items.append({"issue_id": i["issue_id"], "identity": ident, "code": i.get("code"),
                          "subject": i.get("subject"), "status": status, "category": category(i),
                          "semantic": is_semantic(i), "evidence_ids": i.get("evidence_ids") or []})
        # how this round's open issues went away by the next round
        resolved = {"accepted": 0, "revised": 0, "input_provided": 0, "excluded": 0, "not_reraised": 0, "pending": 0}
        nxt = rounds[r + 1] if r + 1 < len(rounds) else None
        kinds = {d.get("decision") for d in rd["human_decisions"]}
        accepted_now = _accepted_ids(rd)
        nxt_by_ident = {}
        for j in (nxt or {}).get("issues", []):
            nxt_by_ident.setdefault(identity(j), []).append(j)
        for it in items:
            if it["status"] == "accepted_kept":
                outcome = "accepted"
            elif nxt is None:
                outcome = "pending"
            else:
                later = nxt_by_ident.get(it["identity"], [])
                if it["issue_id"] in accepted_now or any(j.get("resolution") == "waived_by_human" for j in later):
                    outcome = "accepted"
                elif any(j.get("resolution") == "open" for j in later):
                    outcome = "still_open"
                elif "explicitly_not_evaluate" in kinds:
                    outcome = "excluded"
                elif "provide_input" in kinds and it["category"] == "blocking":
                    outcome = "input_provided"  # e.g. k_i entered for IMPORTANCE_MISSING
                elif "request_revision" in kinds:
                    outcome = "revised"
                elif "provide_input" in kinds:
                    outcome = "input_provided"
                else:
                    outcome = "not_reraised"
            it["outcome"] = outcome
            if it["status"] != "accepted_kept" and outcome in resolved:
                resolved[outcome] += 1
            history.setdefault(it["identity"], []).append((r, it["issue_id"], it["status"], outcome))
        open_items = [it for it in items if it["status"] in OPEN_STATUSES]
        qc = rd["qc"]
        out_rounds.append({
            "round": r + 1, "attempt": rd["attempt"], "report_version": rd["report_version"],
            "gate_decision": rd["decision"], "reviewed_ref": rd["reviewed_ref"], "requests": rd["requests"],
            "status_counts": counts, "category_counts_open": cats, "resolved_by_next_round": resolved,
            "workload": {"open_items": len(open_items),
                         "distinct_subjects": len({it["subject"] for it in open_items}),
                         "human_decision_records": len(rd["human_decisions"]),
                         "human_decision_kinds": sorted(kinds - {None}),
                         "semantic_qc_runs_on_this_version": len(qc),
                         "qc_scope": [q.get("scope") or "pre-0.4.5" for q in qc]},
            "items": items})
    return {"gate_id": gate, "rounds": out_rounds, "first_pass": first_pass(view, gate, rounds, out_rounds),
            "totals": _totals(out_rounds)}


def _totals(out_rounds) -> dict:
    t = {s: 0 for s in OPEN_STATUSES}
    for rd in out_rounds:
        for s in OPEN_STATUSES:
            t[s] += rd["status_counts"][s]
    human_rounds = sum(1 for rd in out_rounds if rd["workload"]["human_decision_records"])
    return {"rounds": len(out_rounds), "rounds_with_human_decisions": human_rounds,
            "human_decision_records": sum(rd["workload"]["human_decision_records"] for rd in out_rounds),
            "items_presented": sum(rd["workload"]["open_items"] for rd in out_rounds), **t}


def first_pass(view, gate, rounds, out_rounds) -> dict:
    """How much of what semantic QC eventually raised was already raisable at the first QC.

    latent = a semantic finding first raised in a later round on a subject whose
    stored content is identical to the content the first QC reviewed: the first
    pass could have raised it. A proxy (identity is heuristic); see docs/QC_ROUNDS.md.
    With a Q-2 coverage ledger the ledger completeness is reported as well."""
    first = next((k for k, rd in enumerate(rounds) if any(q.get("status") == "completed" for q in rd["qc"])), None)
    if first is None:
        return {"available": False, "reason": "no completed semantic QC in this gate"}
    ref0 = rounds[first]["reviewed_ref"]
    base = view.get(ref0["key"], ref0["version"])
    first_ids = {it["identity"] for it in out_rounds[first]["items"] if it["semantic"] and it["status"] == "new"}
    latent, changed, unknown = [], [], []
    for k in range(first + 1, len(rounds)):
        ref = rounds[k]["reviewed_ref"]
        cur = view.get(ref["key"], ref["version"]) if ref else None
        for it in out_rounds[k]["items"]:
            if it["status"] != "new" or not it["semantic"]:
                continue
            c0, c1 = subject_content(base, it["subject"]), subject_content(cur, it["subject"])
            row = {"round": k + 1, "issue_id": it["issue_id"], "code": it["code"], "subject": it["subject"]}
            if c0 is None or c1 is None:
                unknown.append(row)
            elif c0 == c1:
                latent.append(row)
            else:
                changed.append(row)
    n0 = len(first_ids)
    ledger = None
    q0 = next((q for q in rounds[first]["qc"] if q.get("status") == "completed"), {})
    if isinstance(q0.get("coverage"), dict):
        cov = q0["coverage"]
        ledger = {"required": cov.get("required"), "covered": cov.get("covered"),
                  "missing": cov.get("missing", []), "checklist_version": cov.get("checklist_version")}
    return {"available": True, "first_qc_round": first + 1, "first_reviewed_ref": ref0,
            "first_pass_findings": n0, "latent_later": latent, "after_content_change": changed,
            "not_locatable": unknown,
            "coverage_proxy": (round(n0 / (n0 + len(latent)), 3) if (n0 + len(latent)) else None),
            "coverage_ledger": ledger}


# ---------------------------------------------------------------- rendering
STATUS_ZH = {"new": "新增", "carried": "延續", "reopened": "重新開啟", "repeated": "重複", "accepted_kept": "已接受（保留）"}
OUTCOME_ZH = {"accepted": "人工接受", "revised": "修訂後消失", "input_provided": "人工補輸入", "excluded": "排除",
              "not_reraised": "未再提出",
              "pending": "待決", "still_open": "仍開啟"}


def render_markdown(t: dict, case_id: str = "") -> str:
    g = t["gate_id"]
    L = [f"# {g} 逐輪 finding 追蹤 — {case_id}".rstrip(" —"), "",
         "唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。", "",
         "| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rd in t["rounds"]:
        s, c, rs, w = rd["status_counts"], rd["category_counts_open"], rd["resolved_by_next_round"], rd["workload"]
        ref = rd["reviewed_ref"] or {}
        solved = "、".join(f"{OUTCOME_ZH[k]} {v}" for k, v in rs.items() if v and k != "pending") or "—"
        if rs.get("pending"):
            solved += f"（待決 {rs['pending']}）"
        L.append(f"| {rd['round']} | {rd['attempt']} | `{rd['gate_decision']}` | {ref.get('key', '—')} v{ref.get('version', '—')} | "
                 f"{s['new']} | {s['carried']} | {s['reopened']} | {s['repeated']} | {c['blocking']} | {c['advisory']} | "
                 f"{c['review']} | {s['accepted_kept']} | {solved} | {w['human_decision_records']} | "
                 f"{w['semantic_qc_runs_on_this_version']}（{'、'.join(w['qc_scope']) or '—'}） |")
    tt = t["totals"]
    L += ["", f"合計：{tt['rounds']} 輪；有人工決定的輪數 {tt['rounds_with_human_decisions']}；人工決定紀錄 {tt['human_decision_records']} 筆；"
          f"呈現給人的待決項目 {tt['items_presented']} 項（新增 {tt['new']}、延續 {tt['carried']}、重新開啟 {tt['reopened']}、重複 {tt['repeated']}）。", ""]
    fp = t["first_pass"]
    L += ["## 首輪覆蓋", ""]
    if not fp.get("available"):
        L.append(f"（無：{fp.get('reason')}）")
    else:
        L += [f"- 首次完成的語意 QC：第 {fp['first_qc_round']} 輪（{fp['first_reviewed_ref']['key']} v{fp['first_reviewed_ref']['version']}），提出 {fp['first_pass_findings']} 項。",
              f"- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：{len(fp['latent_later'])} 項。",
              f"- 之後新增、主體內容已改變：{len(fp['after_content_change'])} 項；無法定位主體：{len(fp['not_locatable'])} 項。",
              f"- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：{fp['coverage_proxy'] if fp['coverage_proxy'] is not None else '—'}"]
        if fp.get("coverage_ledger"):
            cl = fp["coverage_ledger"]
            L.append(f"- Q-2 逐項清單：應檢 {cl['required']}、已檢 {cl['covered']}、缺 {len(cl['missing'] or [])}（清單版本 {cl['checklist_version']}）")
        for row in fp["latent_later"]:
            L.append(f"  - 潛伏：第 {row['round']} 輪 `{row['code']}` {row['subject']}（`{row['issue_id']}`）")
    L += ["", "## 逐輪明細", ""]
    for rd in t["rounds"]:
        if not rd["items"]:
            continue
        L += [f"### 第 {rd['round']} 輪（檢核第 {rd['attempt']} 次；請求 {'、'.join(rd['requests']) or '—'}）", "",
              "| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |", "|---|---|---|---|---|---|"]
        for it in rd["items"]:
            L.append(f"| `{it['issue_id']}` | {it['code']} | {it['subject']} | {STATUS_ZH[it['status']]} | {it['category']} | "
                     f"{OUTCOME_ZH.get(it['outcome'], it['outcome'])} |")
        L.append("")
    return "\n".join(L)
