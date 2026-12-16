"""Engine 0.42.1 (researcher decision 2026-12-16): central human-review presentation, one card per DR.

PRESENTATION ONLY. Nothing here writes memory, records a decision or a waiver, changes an issue's resolution or
severity, calls an agent, or touches a mandatory-review record. The same open issues, with the same issue IDs, the
same evidence and the same independent decisions, are put next to each other so that a person reads one DR once:

  * every open issue appears in exactly ONE place (the card of its owner DR, or the non-DR list), with its own
    issue_id; it is still decided on its own (an issue named in a card is never decided by a decision on a neighbour);
  * an issue that names several DRs (a roof pair, a conflict) is owned by the first DR and only cross-referenced
    (no decision line) on the other cards, so the same item is not asked twice;
  * each mandatory-review (privacy / safety / accessibility / regulatory) pair of a DR keeps its OWN row: its own
    category, status, reviewer, evidence and authority. A central card never merges categories, never marks a pair
    reviewed, and never lifts a block: only the engine's own records (a named reviewer's `safety-review`) change a status;
  * a DR with a mandatory pair but no open issue still shows on the mandatory ledger (it cannot disappear from the screen
    because nothing else is open on it).

The mandatory-review rows are COPIED from the engine's records (safety_review.states for an R3 run, otherwise
mandatory_review.states); this module never recomputes a status.
"""
from __future__ import annotations

import copy
import re


VERSION = "dr_review.v1"
DR_RX = re.compile(r"\bDR\d+\b")
# the only issue codes that are about a mandatory-review pair of a DR (shown as "linked", for reading only)
MANDATORY_LINKED_CODES = ("R3_TAGGED_ASSUMPTION_CONFIRM", "R3_SELF_UNTAG", "MANDATORY_TAG_UNKNOWN_DR",
                          "MANDATORY_REVIEW_ACK", "R3_SAFETY_REVIEW_BLOCK", "R3_SAFETY_REVIEW_PENDING")
CATEGORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "regulatory": "法規",
               "security": "資訊安全", "other_significant": "其他重大風險"}
STATUS_ZH = {"pending": "尚無覆核", "stale": "DR 文字已改，先前覆核失效", "pass": "通過", "conditional": "附條件通過",
             "block": "具名覆核者判定阻擋", "acknowledged_only": "僅確認清單（未審查）",
             "analysis_proposed": "代理風險分析（提案，未審查）", "reviewed_simulated": "模擬審查（開發測試，非實際覆核）",
             "reviewed_formal": "具名覆核已完成"}
SETTLED_STATUS = ("pass", "conditional", "reviewed_formal")
KIND_ZH = {"cell": "關係格", "roof": "屋頂", "conflict": "代理回報的衝突", "dr": "DR 本身", "other": "其他"}


def _kind(issue: dict) -> str:
    s = str(issue.get("subject") or "")
    if issue.get("code") == "AGENT_REPORTED_CONFLICT":
        return "conflict"
    if "|" in s and re.match(r"^DR\d+\|UR\d+$", s):
        return "cell"
    if s.startswith("roof:"):
        return "roof"
    if DR_RX.findall(s):
        return "dr"
    return "other"


def _drs_of(issue: dict) -> list:
    """DRs the issue names, in order of first mention (a conflict's header is read like issue_groups does)."""
    from . import issue_groups
    refs = issue_groups.issue_refs(issue)
    s = str(issue.get("subject") or "")
    ordered = []
    for d in DR_RX.findall(s):  # subject order first (roof:DRa~DRb -> a, b)
        if d not in ordered:
            ordered.append(d)
    return ordered + sorted(d for d in refs["drs"] if d not in ordered)


def owner_of(issue: dict) -> tuple:
    """(owner DR or None, [other DRs]) - the issue's single decision line is on the owner's card."""
    drs = sorted(_drs_of(issue), key=lambda d: (int(d[2:]), d))
    if not drs:
        return None, []
    return drs[0], drs[1:]


def _item(issue: dict, linked: bool) -> dict:
    return {"issue_id": issue["issue_id"], "code": issue.get("code"), "severity": issue.get("severity"),
            "subject": issue.get("subject"), "kind": _kind(issue), "waivable": bool(issue.get("waivable")),
            "evidence_ids": list(issue.get("evidence_ids") or []),
            "mandatory_linked": bool(linked), "own_decision": True}


def mandatory_rows(view, run_config=None) -> list:
    """The engine's own mandatory-review rows, copied (never recomputed). R3 run: the shared safety review pairs
    (one per DR x category); otherwise the older per-DR review states."""
    from . import rules_r3
    rows = []
    try:
        if run_config is not None and rules_r3.is_r3(run_config):
            from . import safety_review
            for r in safety_review.states(view, "B1"):
                rows.append({"requirement_id": r["requirement_id"], "category": r["category"], "status": r["status"],
                             "review_id": r.get("review_id"), "reviewer_id": r.get("reviewer_id"),
                             "simulated": bool(r.get("simulated")), "note": r.get("note"),
                             "block_confirmed": bool(r.get("block_confirmed")), "source": "safety_review"})
            return rows
    except Exception:  # noqa: BLE001 - presentation must never fail a report
        rows = []
    try:
        from . import mandatory_review
        for r in mandatory_review.states(view):
            rows.append({"requirement_id": r["requirement_id"], "category": r["category"], "status": r["state"],
                         "review_id": r.get("review_id"), "reviewer_id": r.get("reviewer_id"),
                         "simulated": r.get("state") == "reviewed_simulated", "note": r.get("tag_note"),
                         "block_confirmed": False, "source": "mandatory_review",
                         "evidence_ids": list(r.get("evidence_ids") or []), "authority": r.get("authority"),
                         "risk": r.get("risk")})
    except Exception:  # noqa: BLE001
        pass
    return rows


def build(issues: list, payload: dict | None = None, mandatory: list | None = None) -> dict:
    """Pure: cards per DR from the OPEN issues (inputs are copied, never changed)."""
    issues = [copy.deepcopy(i) for i in issues if i.get("resolution") == "open"]
    mandatory = copy.deepcopy(mandatory or [])
    reqs = {r.get("requirement_id"): r for r in (payload or {}).get("requirements") or []}
    by_dr_mand: dict = {}
    for m in mandatory:
        by_dr_mand.setdefault(m["requirement_id"], []).append(m)
    cards: dict = {}
    non_dr, see_also_total = [], 0

    def card(dr):
        if dr not in cards:
            r = reqs.get(dr) or {}
            cards[dr] = {"dr": dr, "requirement_text": r.get("requirement_text"), "dr_status": r.get("status"),
                         "linked_urs": list(r.get("linked_need_ids") or []),
                         "evidence_ids": list(r.get("evidence_ids") or []), "items": [], "see_also": [],
                         "mandatory": []}
        return cards[dr]

    for i in sorted(issues, key=lambda x: x["issue_id"]):
        owner, others = owner_of(i)
        if owner is None:
            non_dr.append(_item(i, False))
            continue
        linked = bool(by_dr_mand.get(owner)) and i.get("code") in MANDATORY_LINKED_CODES
        card(owner)["items"].append(_item(i, linked))
        for d in others:
            card(d)["see_also"].append({"issue_id": i["issue_id"], "code": i.get("code"), "subject": i.get("subject"),
                                        "decided_on_card": owner})
            see_also_total += 1
    for dr, rows in by_dr_mand.items():
        c = card(dr)
        c["mandatory"] = [{"category": m["category"], "category_zh": CATEGORY_ZH.get(m["category"], m["category"]),
                           "status": m["status"], "status_zh": STATUS_ZH.get(m["status"], m["status"]),
                           "settled": m["status"] in SETTLED_STATUS, "review_id": m.get("review_id"),
                           "reviewer_id": m.get("reviewer_id"), "simulated": bool(m.get("simulated")),
                           "block_confirmed": bool(m.get("block_confirmed")), "note": m.get("note"),
                           "source": m.get("source")} for m in sorted(rows, key=lambda x: x["category"])]
    ordered = [cards[k] for k in sorted(cards, key=lambda d: (int(d[2:]) if d[2:].isdigit() else 10 ** 9, d))]
    ids = [x["issue_id"] for c in ordered for x in c["items"]] + [x["issue_id"] for x in non_dr]
    open_ids = [i["issue_id"] for i in issues]
    inv = {"every_open_issue_once": sorted(ids) == sorted(open_ids) and len(ids) == len(set(ids)),
           "decision_lines": len(ids), "open_issues": len(open_ids), "see_also_references": see_also_total,
           "mandatory_pairs": len(mandatory),
           "mandatory_statuses_copied_unchanged": True}
    return {"version": VERSION, "dr_cards": ordered, "non_dr": non_dr,
            "mandatory_ledger": [dict(m) for m in sorted(mandatory, key=lambda x: (x["requirement_id"], x["category"]))],
            "invariants": inv}


def render(central: dict, heading: str = "##") -> list:
    """Markdown lines of the central view (reading aid; no option is pre-selected, nothing is proposed)."""
    inv = central["invariants"]
    L = [f"{heading} 以 DR 為單位的集中審查（引擎 0.42.1，僅呈現）", "",
         "每個 DR 一張卡片，把同一個 DR 的待決議題與強制覆核放在一起讀；**每個議題仍保留自己的 issue ID，逐項決定**，"
         "卡片不代表同一個決定。跨 DR 的議題（屋頂、衝突）只在第一個 DR 的卡片上有決定行，其他卡片只標「另見」。"
         "**集中呈現不改變任何議題的狀態，也不解除任何強制覆核（隱私、安全、無障礙、法規）：每一類各自保留，"
         "只有具名真人以 `safety-review` 登錄的紀錄才會改變其狀態。**", "",
         f"- 待決議題 {inv['open_issues']} 項 → 決定行 {inv['decision_lines']} 項（每項恰出現一次："
         f"{'是' if inv['every_open_issue_once'] else '否（請檢查）'}）；另見參照 {inv['see_also_references']} 項；"
         f"強制覆核配對 {inv['mandatory_pairs']} 組", ""]
    if central["dr_cards"]:
        L += ["| DR | 待決議題 | 另見 | 強制覆核類別（狀態） |", "|---|---|---|---|"]
        for c in central["dr_cards"]:
            mand = "；".join(f"{m['category_zh']}（{m['status_zh']}）" for m in c["mandatory"]) or "—"
            L.append(f"| {c['dr']} | {len(c['items'])} | {len(c['see_also'])} | {mand} |")
        L.append("")
    for c in central["dr_cards"]:
        L += [f"{heading}# DR 卡片：{c['dr']}" + (f"（提案狀態 {c['dr_status']}）" if c.get("dr_status") else ""), ""]
        if c.get("requirement_text"):
            L.append(f"- 文字（代理提案原文）：{str(c['requirement_text']).replace(chr(10), ' ')}")
        if c["linked_urs"]:
            L.append(f"- 連結 UR：{'、'.join(c['linked_urs'])}")
        if c["evidence_ids"]:
            L.append(f"- DR 引用證據：{'、'.join(c['evidence_ids'])}")
        L.append("")
        if c["mandatory"]:
            L += ["**強制覆核（各類別獨立；集中呈現不解除任何一類）**", "",
                  "| 類別 | 狀態 | 覆核紀錄 | 覆核者 | 備註 |", "|---|---|---|---|---|"]
            for m in c["mandatory"]:
                L.append(f"| {m['category_zh']}（{m['category']}） | {m['status_zh']}"
                         f"{'（模擬，非實際覆核）' if m['simulated'] else ''}"
                         f"{'；阻擋經複審確認' if m['block_confirmed'] else ''} | {m['review_id'] or '—'} | "
                         f"{m['reviewer_id'] or '—'} | {str(m.get('note') or '—').replace(chr(10), ' ')} |")
            L.append("")
        if c["items"]:
            L += ["**待決議題（逐項決定）**", "", "| issue | 代碼 | 類型 | 主體 | 嚴重度 | 可接受 | Evidence | 與強制覆核相關 |",
                  "|---|---|---|---|---|---|---|---|"]
            for x in c["items"]:
                L.append(f"| `{x['issue_id']}` | {x['code']} | {KIND_ZH[x['kind']]} | {x['subject']} | {x['severity']} | "
                         f"{'是' if x['waivable'] else '否'} | {'、'.join(x['evidence_ids']) or '—'} | "
                         f"{'是' if x['mandatory_linked'] else '—'} |")
            L.append("")
        if c["see_also"]:
            L += ["**另見（決定在其他 DR 的卡片上，此處不重複詢問）**"]
            L += [f"- `{x['issue_id']}` {x['code']} {x['subject']} → 於 {x['decided_on_card']} 卡片決定" for x in c["see_also"]]
            L.append("")
    if central["non_dr"]:
        L += [f"{heading}# 不屬於任何 DR 的議題", "", "| issue | 代碼 | 主體 | 嚴重度 | 可接受 | Evidence |", "|---|---|---|---|---|---|"]
        for x in central["non_dr"]:
            L.append(f"| `{x['issue_id']}` | {x['code']} | {x['subject']} | {x['severity']} | "
                     f"{'是' if x['waivable'] else '否'} | {'、'.join(x['evidence_ids']) or '—'} |")
        L.append("")
    ledger = [m for m in central["mandatory_ledger"]]
    if ledger:
        shown = {c["dr"] for c in central["dr_cards"] if c["items"] or c["see_also"]}
        L += [f"{heading}# 強制覆核總帳（每個 DR × 類別一列，狀態直接複製自引擎紀錄）", "",
              "| DR | 類別 | 狀態 | 此 DR 目前有待決議題 |", "|---|---|---|---|"]
        for m in ledger:
            L.append(f"| {m['requirement_id']} | {CATEGORY_ZH.get(m['category'], m['category'])} | "
                     f"{STATUS_ZH.get(m['status'], m['status'])} | {'是' if m['requirement_id'] in shown else '否（仍列於此）'} |")
        L.append("")
    return L


def render_for_view(view, request: dict, payload: dict | None = None, config=None, heading: str = "##"):
    """Central view of one request, mandatory rows copied from the run's own records."""
    if payload is None:
        env = view.get("stage2/requirements")
        payload = env if isinstance(env, dict) else None
    central = build(request["issues"], payload, mandatory_rows(view, config))
    return render(central, heading), central


def worksheet_summary(central: dict) -> dict:
    """Short JSON for a decision worksheet: ids only (no texts)."""
    return {"version": central["version"], "invariants": central["invariants"],
            "dr_cards": [{"dr": c["dr"], "issue_ids": [x["issue_id"] for x in c["items"]],
                          "see_also": [x["issue_id"] for x in c["see_also"]],
                          "mandatory": [{"category": m["category"], "status": m["status"]} for m in c["mandatory"]]}
                         for c in central["dr_cards"]],
            "non_dr_issue_ids": [x["issue_id"] for x in central["non_dr"]]}

