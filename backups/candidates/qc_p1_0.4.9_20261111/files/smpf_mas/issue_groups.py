"""Q-1 (RD-Q1-20261109): consolidate the open issues of one human request (read-only).

"Group related findings by DR, UR, and shared evidence. Preserve individual issue
IDs and decision history." Two open issues are linked when they name the same DR,
the same UR (issue subject), or cite a common Evidence ID; a group is a connected
set of linked issues. Every issue keeps its own issue_id and is decided on its own:
grouping only puts related items next to each other. Nothing is proposed, waived
or approved here.

Also listed, for locating only:
- decision history: earlier rounds of the same gate that raised the same finding
  identity (qc_rounds.identity) and what happened to it;
- reopen preview: acceptances at this gate bound to the content of a DR in the
  group, which a content change to that DR would reopen (they are never carried
  over automatically);
- principle sweep (relation doubts): the other non-zero cells in the same UR
  column, so a principle the person states can be applied to all of them at once.
"""
from __future__ import annotations

import re

from . import qc_rounds

UR_RX = re.compile(r"\bUR\d+\b")


def issue_refs(issue: dict) -> dict:
    refs = qc_rounds.subject_refs(issue.get("subject"))
    return {"drs": set(refs["drs"]), "urs": set(refs["urs"]), "evidence": set(issue.get("evidence_ids") or [])}


def same_cause_sets(members: list[dict]) -> list[list[str]]:
    """P1 (presentation only): issues that carry the same code and subject - the same finding raised by the
    impact review and again by the full review of one round. Every issue keeps its own issue_id, Evidence IDs
    and decision; nothing is merged or waived. Deterministic; sets of two or more only."""
    by: dict[tuple, list] = {}
    for m in members:
        by.setdefault((m.get("code"), m.get("subject")), []).append(m["issue_id"])
    return [sorted(v) for _, v in sorted(by.items(), key=lambda kv: (str(kv[0][1]), str(kv[0][0]))) if len(v) > 1]


def group_issues(issues: list[dict]) -> list[dict]:
    """Connected groups of issues linked by a shared DR, UR or Evidence ID (deterministic order)."""
    issues = [i for i in issues if i.get("resolution") == "open"]
    parent = {i["issue_id"]: i["issue_id"] for i in issues}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owners: dict[tuple, str] = {}
    links: dict[str, list] = {i["issue_id"]: [] for i in issues}
    for i in issues:
        r = issue_refs(i)
        for kind, vals in (("DR", r["drs"]), ("UR", r["urs"]), ("Evidence", r["evidence"])):
            for val in sorted(vals):
                first = owners.setdefault((kind, val), i["issue_id"])
                if first != i["issue_id"]:
                    parent[find(i["issue_id"])] = find(first)
                    links[i["issue_id"]].append(f"{kind} {val}")
    comps: dict[str, list] = {}
    for i in issues:
        comps.setdefault(find(i["issue_id"]), []).append(i)

    def sort_key(members):
        r = [issue_refs(m) for m in members]
        ids = sorted({x for rr in r for x in rr["drs"] | rr["urs"]})
        return (0 if ids else 1, ids[:1], -len(members), min(m["issue_id"] for m in members))

    out = []
    for n, members in enumerate(sorted(comps.values(), key=sort_key), 1):
        refs = [issue_refs(m) for m in members]
        out.append({"group_id": f"Q1-{n}",
                    "issue_ids": [m["issue_id"] for m in members],
                    "drs": sorted(set().union(*(r["drs"] for r in refs))),
                    "urs": sorted(set().union(*(r["urs"] for r in refs))),
                    "evidence_ids": sorted(set().union(*(r["evidence"] for r in refs))),
                    "shared": sorted({x for m in members for x in links[m["issue_id"]]}),
                    "same_cause": same_cause_sets(members),
                    "issues": members})
    return out


def decision_history(tracked: dict, issue: dict) -> list[dict]:
    """Earlier rounds that raised the same finding identity, with what became of it."""
    ident = qc_rounds.identity(issue)
    last = tracked["rounds"][-1] if tracked["rounds"] else None
    rows = []
    for rd in tracked["rounds"]:
        for it in rd["items"]:
            if it["identity"] != ident or (rd is last and it["issue_id"] == issue["issue_id"]):
                continue
            rows.append({"round": rd["round"], "attempt": rd["attempt"], "issue_id": it["issue_id"],
                         "status": it["status"], "outcome": it["outcome"], "requests": rd["requests"]})
    return rows


def reopen_preview(view, gate: str, drs: list[str]) -> list[dict]:
    """Acceptances at this gate whose subject is one of these DRs (alone, in a cell or a roof pair)."""
    reqs = view.get("human/requests") or {}
    out = []
    for iid, w in sorted((view.get("workflow/waivers") or {}).items()):
        if (reqs.get(w.get("request_id")) or {}).get("gate_id") != gate:
            continue
        refs = qc_rounds.subject_refs(w.get("subject"))
        if set(refs["drs"]) & set(drs):
            out.append({"issue_id": iid, "code": w.get("code"), "subject": w.get("subject"),
                        "request_id": w.get("request_id"), "decided_at": w.get("decided_at")})
    return out


def principle_sweep(payload: dict | None, issue: dict) -> list[dict]:
    """For a relation doubt: the other non-zero cells in each UR column the finding names."""
    if not payload or not str(issue.get("code", "")).endswith("RELATION_DOUBT"):
        return []
    refs = qc_rounds.subject_refs(issue.get("subject"))
    urs = set(refs["urs"]) | set(UR_RX.findall(issue.get("message") or ""))
    out = []
    for ur in sorted(urs):
        cells = []
        for r in payload.get("requirements") or []:
            rel = next((x for x in r.get("relations") or [] if x.get("need_id") == ur), None)
            if rel and isinstance(rel.get("strength"), (int, float)) and rel["strength"] > 0:
                cells.append({"requirement_id": r["requirement_id"], "strength": rel["strength"],
                              "evidence_ids": rel.get("evidence_ids") or r.get("evidence_ids") or []})
        out.append({"need_id": ur, "nonzero_cells": cells})
    return out


STATUS_ZH = qc_rounds.STATUS_ZH
OUTCOME_ZH = qc_rounds.OUTCOME_ZH


def render_groups(view, request: dict, payload: dict | None = None, heading: str = "##") -> tuple[list[str], list[dict]]:
    """Markdown lines of the grouped section + JSON groups for a worksheet."""
    gate = request["gate_id"]
    tracked = qc_rounds.track(view, gate)
    current = {it["issue_id"]: it for it in (tracked["rounds"][-1]["items"] if tracked["rounds"] else [])}
    groups = group_issues(request["issues"])
    L = [f"{heading} 相關議題分組（Q-1，RD-Q1-20261109）", "",
         "依共同的 DR、UR 或 Evidence ID 把相關議題放在一起；**每個議題仍保留自己的 issue ID，逐項決定**，分組不代表同一個決定。"
         "「狀態」是與本 Gate 前幾輪比較的結果（定義見 docs/QC_ROUNDS.md）。以下只供定位，不是建議。", ""]
    out = []
    if not groups:
        L += ["（無待決議題）", ""]
    for g in groups:
        L += [f"{heading}# {g['group_id']}：{'、'.join(g['drs'] + g['urs']) or '無 DR/UR 主體'}"
              f"（{len(g['issues'])} 項；共同：{'、'.join(g['shared']) or '—'}）", "",
              "| issue | 代碼 | 主體 | 狀態 | 類別 | Evidence |", "|---|---|---|---|---|---|"]
        hist_rows, sweeps = [], []
        for i in g["issues"]:
            cur = current.get(i["issue_id"], {})
            L.append(f"| `{i['issue_id']}` | {i['code']} | {i['subject']} | {STATUS_ZH.get(cur.get('status'), '—')} | "
                     f"{qc_rounds.category(i)} | {'、'.join(i.get('evidence_ids') or []) or '—'} |")
            hist = decision_history(tracked, i)
            if hist:
                path = " → ".join(f"第 {h['round']} 輪{STATUS_ZH.get(h['status'], h['status'])}"
                                  f"（{OUTCOME_ZH.get(h['outcome'], h['outcome'])}）" for h in hist)
                ids = sorted({h["issue_id"] for h in hist} - {i["issue_id"]})
                reqs = sorted({x for h in hist for x in h["requests"]})
                hist_rows.append(f"- `{i['issue_id']}`：{path}"
                                 + (f"；先前 issue ID {'、'.join(f'`{x}`' for x in ids)}" if ids else "")
                                 + f"；請求 {'、'.join(reqs) or '—'}")
            for s in principle_sweep(payload, i):
                cells = "、".join(f"{c['requirement_id']}={c['strength']}" for c in s["nonzero_cells"]) or "—"
                sweeps.append(f"- `{i['issue_id']}` 提及 {s['need_id']}：此欄目前非零的格 {cells}")
        L.append("")
        if g["same_cause"]:
            L += ["**同一原因（同代碼、同主體；僅呈現合併）**：每個議題仍保留自己的 issue ID 與 Evidence ID，逐項決定，引擎不合併、不豁免："]
            L += ["- " + "、".join(f"`{x}`" for x in ids) for ids in g["same_cause"]] + [""]
        if hist_rows:
            L += ["**決定歷程（同一 finding 的前幾輪）**"] + hist_rows + [""]
        pre = reopen_preview(view, gate, g["drs"])
        if pre:
            L += ["**重新開啟預告**：若修訂本組的 DR，下列已接受的項目綁定原內容，內容改變後會重新開啟，須再次明確決定（不自動延續）："]
            L += [f"- `{p['issue_id']}` {p['code']} {p['subject']}（接受於 {p['request_id']}）" for p in pre] + [""]
        if sweeps:
            L += ["**同欄掃描（僅供定位）**：若對本組做原則性判斷，可一併檢視同一 UR 欄的其他非零格："] + sweeps + [""]
        out.append({k: g[k] for k in ("group_id", "issue_ids", "drs", "urs", "evidence_ids", "shared", "same_cause")}
                   | {"reopen_if_revised": [p["issue_id"] for p in pre]})
    return L, out


def render_request(view, request: dict, case_id: str = "") -> tuple[str, dict]:
    """Stand-alone grouped view of any gate's open request (G1–G4)."""
    from .agents.quality import QualityChecker
    key = QualityChecker.SEMANTIC_KEYS.get(request["gate_id"])
    payload = view.get(key) if key else None
    L = [f"# {request['gate_id']} 待決議題分組 — {case_id}".rstrip(" —"), "",
         f"- 請求：`{request['request_id']}`（{request.get('kind')}，第 {request.get('gate_attempt')} 次檢核）；"
         f"可用裁決：{'、'.join(f'`{d}`' for d in request.get('allowed_decisions') or [])}",
         "- 唯讀：不提議、不豁免、不核准任何項目。", ""]
    lines, groups = render_groups(view, request, payload)
    L += lines
    L += ["## 議題原文", ""]
    for i in request["issues"]:
        if i.get("resolution") == "open":
            L.append(f"- `{i['issue_id']}` `{i['code']}`（{i['severity']}，{'可接受' if i.get('waivable') else '不可接受'}）"
                     f"{i['subject']}：{(i.get('message') or '').replace(chr(10), ' ')}")
    return "\n".join(L) + "\n", {"request_id": request["request_id"], "gate_id": request["gate_id"], "groups": groups}
