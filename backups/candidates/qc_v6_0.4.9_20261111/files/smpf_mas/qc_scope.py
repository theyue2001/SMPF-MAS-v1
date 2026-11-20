"""Deterministic scope of a semantic QC review (Q-2 / Q-3, RD-Q2/RD-Q3-20261109).

Q-2: the stage-specific checklist. Every reviewable item of the stage output gets an
item ID; the reviewer must return one verdict per item ("ok", "finding",
"not_applicable"). An incomplete ledger means the review is not complete, which the
gate already treats as "semantic QC not performed" — stricter, never looser.

Q-3: change-impact scope between revisions. Against the last version that had a
complete full-scope review at the same gate, the items whose stored content changed
are expanded to the items they can affect, plus every item that had no "ok" verdict.
A gate may only pass on a version that has its own complete full-scope review
(enforced in agents/quality.py); impact-scope reviews only shorten intermediate rounds.

Pure functions: nothing here reads or writes the run.
"""
from __future__ import annotations

CHECKLIST_VERSION = "qc-checklist-3"  # v6 candidate (isolated test; not integrated until the researcher confirms)
# qc-checklist-1 (0.4.5): one verdict per item.
# qc-checklist-2 (0.4.8, RD-QCA-20261111, researcher approved QC improvement A): the same items,
# plus the evidence / design-hypothesis check for named interface details, entry points and
# states (prompt v5), with deterministic `attention` hints. Item IDs are unchanged, so earlier
# ledgers, impact scope and qualifies_for_approval work exactly as before.
SOC_DIMS = ("comprehensibility", "manageability", "meaningfulness")
VERDICTS = ("ok", "finding", "not_applicable")

# Words that name a concrete interface element, an entry point or a state/mode. A hint only
# points the reviewer at a clause; it is never a finding and never decides anything.
DESIGN_DETAIL_TERMS = {
    "interface": ("畫面", "頁面", "首頁", "設定頁", "頁", "介面", "視窗", "彈窗", "按鈕", "選單", "圖示", "小工具",
                  "捷徑", "分頁", "卡片", "橫幅", "screen", "page", "homepage", "home screen", "settings", "button",
                  "menu", "icon", "widget", "tab", "banner", "popup", "dialog"),
    "entry_point": ("入口", "通知", "推播", "點選", "點擊", "notification", "push", "tap", "click", "entry point"),
    "state": ("狀態", "模式", "state", "status", "mode"),
}
HYPOTHESIS_MARKERS = ("暫定設計假設", "設計假設", "design hypothesis", "provisional")
_TEXT_FIELD = {"need": "text", "requirement": "requirement_text", "roof": "rationale",
               "soc_rating": "system_level_rationale"}


def _clauses(text: str) -> list[str]:
    import re
    return [c.strip() for c in re.split(r"[。；;\n]|(?<=[.!?])\s+", text or "") if c.strip()]


def _terms_in(clause: str) -> list[dict]:
    import re
    low, hits = clause.lower(), []
    for kind, words in DESIGN_DETAIL_TERMS.items():
        for w in words:
            found = re.search(rf"\b{re.escape(w)}\b", low) if w.isascii() else (w in clause)
            if found and not any(w != h["term"] and w in h["term"] for h in hits):
                hits.append({"term": w, "kind": kind})
    return hits


def design_detail_hints(text: str) -> dict | None:
    """Clauses of an item's text that name an interface element, entry point or state,
    and whether the text carries a design-hypothesis label anywhere (a later sentence may
    label the earlier one). None when nothing is named."""
    found = []
    for c in _clauses(text):
        t = _terms_in(c)
        if t:
            found.append({"clause": c[:160], "terms": sorted({h["term"] for h in t}),
                          "kinds": sorted({h["kind"] for h in t})})
    if not found:
        return None
    low = (text or "").lower()
    return {"design_detail_clauses": found,
            "hypothesis_label_present": any(m.lower() in low for m in HYPOTHESIS_MARKERS)}


def _with_hint(item: dict, obj: dict) -> dict:
    h = design_detail_hints(obj.get(_TEXT_FIELD[item["type"]]) or "") if item["type"] in _TEXT_FIELD else None
    return dict(item, attention=h) if h else item


# qc-checklist-3 (v6 candidate, RD-QCA-20261111 follow-up; isolated test only): roof consistency.
# Words that make a claim about HOW two DRs relate (necessity, dependency, strength, conflict).
RELATIONSHIP_TERMS = ("必要", "必須", "前提", "才能", "才可", "取決", "依賴", "主要", "關鍵", "一定", "直接", "互斥",
                      "競爭", "衝突", "抵觸", "共用", "沿用", "necessary", "prerequisite", "precondition", "requires",
                      "depends on", "only if", "must", "key", "primary", "conflict", "compete")


def roof_context(payload: dict, rf: dict) -> dict:
    """Deterministic context for one roof pair: the stated correlation, the clauses of its
    rationale that claim how the two DRs relate, the other roof pairs that share a DR (for
    consistency), and roof evidence that neither DR cites. Context only, never a finding."""
    import re
    a, b = rf.get("requirement_a"), rf.get("requirement_b")
    claims = []
    for c in _clauses(rf.get("rationale") or ""):
        low = c.lower()
        terms = [t for t in RELATIONSHIP_TERMS
                 if (re.search(rf"\b{re.escape(t)}\b", low) if t.isascii() else t in c)]
        if terms:
            claims.append({"clause": c[:160], "terms": sorted(set(terms))})
    drs = {r["requirement_id"]: r for r in payload.get("requirements") or []}
    dr_ev = set((drs.get(a) or {}).get("evidence_ids") or []) | set((drs.get(b) or {}).get("evidence_ids") or [])
    related = [{"pair": f"roof:{o['requirement_a']}~{o['requirement_b']}", "correlation": o.get("correlation")}
               for o in payload.get("roof") or []
               if o is not rf and {o.get("requirement_a"), o.get("requirement_b")} & {a, b}]
    low_all = (rf.get("rationale") or "").lower()
    return {"correlation": rf.get("correlation"), "relationship_claims": claims, "related_pairs": related,
            "roof_evidence_not_cited_by_either_dr": sorted(set(rf.get("evidence_ids") or []) - dr_ev),
            "hypothesis_label_present": any(m.lower() in low_all for m in HYPOTHESIS_MARKERS)}


def _roof_item(payload: dict, rf: dict) -> dict:
    item = _with_hint({"item_id": f"roof:{rf['requirement_a']}~{rf['requirement_b']}", "type": "roof"}, rf)
    att = dict(item.get("attention") or {})
    att["roof_consistency"] = roof_context(payload, rf)
    return dict(item, attention=att)


# ---------------------------------------------------------------- Q-2: checklist
def checklist_items(gate: str, payload: dict | None) -> list[dict]:
    """Item IDs the reviewer must give a verdict on, in a stable order (qc-checklist-2:
    items whose text names interface details carry an `attention` hint)."""
    p = payload or {}
    items: list[dict] = []
    if gate == "G1":
        for n in p.get("needs") or []:
            if n.get("status") != "abstain":
                items.append(_with_hint({"item_id": n["need_id"], "type": "need"}, n))
    elif gate == "G2":
        for r in p.get("requirements") or []:
            rid = r["requirement_id"]
            items.append(_with_hint({"item_id": rid, "type": "requirement"}, r))
            for rel in r.get("relations") or []:
                s = rel.get("strength")
                if isinstance(s, (int, float)) and not isinstance(s, bool) and s > 0:
                    items.append({"item_id": f"{rid}|{rel['need_id']}", "type": "relation"})
        for rf in p.get("roof") or []:
            items.append(_roof_item(p, rf))
    elif gate == "G3":
        for a in p.get("assessments") or []:
            for d in SOC_DIMS:
                items.append(_with_hint({"item_id": f"{a['requirement_id']}:{d}", "type": "soc_rating"}, a))
    return items


def owner(item_id: str) -> str:
    """The subject a finding about this item may also use: the DR of a cell or a SOC rating."""
    if "|" in item_id:
        return item_id.split("|")[0]
    if ":" in item_id and not item_id.startswith("roof:"):
        return item_id.split(":")[0]
    return item_id


def item_content(gate: str, payload: dict | None, item_id: str):
    """Stored content of one checklist item (for change detection). None = item absent."""
    p = payload or {}
    if gate == "G1":
        return next((n for n in p.get("needs") or [] if n.get("need_id") == item_id), None)
    if gate == "G2":
        if item_id.startswith("roof:"):
            a, _, b = item_id[5:].partition("~")
            return next((r for r in p.get("roof") or []
                         if (r.get("requirement_a"), r.get("requirement_b")) == (a, b)), None)
        rid, _, ur = item_id.partition("|")
        dr = next((r for r in p.get("requirements") or [] if r.get("requirement_id") == rid), None)
        if dr is None:
            return None
        if ur:
            return next((x for x in dr.get("relations") or [] if x.get("need_id") == ur), None)
        return {k: v for k, v in dr.items() if k not in ("relations", "qfd_raw")}
    if gate == "G3":
        rid, _, dim = item_id.partition(":")
        a = next((x for x in p.get("assessments") or [] if x.get("requirement_id") == rid), None)
        if a is None:
            return None
        return {"rating": (a.get("ratings") or {}).get(dim), "evidence_ids": a.get("evidence_ids"),
                "system_level_rationale": a.get("system_level_rationale"), "status": a.get("status"),
                "human_review": (a.get("human_reviews") or {}).get(dim)}  # P1 record laid over (engine 0.4.5)
    return None


def validate_coverage(gate: str, payload: dict | None, results, findings, required_ids=None) -> dict:
    """Check the reviewer's per-item ledger against the required items.

    complete = every required item has exactly one valid verdict, and every "finding"
    verdict is backed by a finding whose subject is the item or its owner."""
    required = list(required_ids) if required_ids is not None else [i["item_id"] for i in checklist_items(gate, payload)]
    req_set = set(required)
    seen: dict[str, str] = {}
    duplicate, invalid, unexpected = [], [], []
    for r in results or []:
        if not isinstance(r, dict) or not isinstance(r.get("item_id"), str):
            invalid.append(str(r)[:80])
            continue
        iid, verdict = r["item_id"], r.get("verdict")
        if verdict not in VERDICTS:
            invalid.append(iid)
            continue
        if iid not in req_set:
            unexpected.append(iid)
            continue
        if iid in seen:
            duplicate.append(iid)
            continue
        seen[iid] = verdict
    subjects = {f.get("subject") for f in findings or []}
    unbacked = sorted(i for i, v in seen.items() if v == "finding" and not ({i, owner(i)} & subjects))
    missing = [i for i in required if i not in seen]
    complete = not (missing or duplicate or invalid or unbacked)
    return {"checklist_version": CHECKLIST_VERSION, "required": len(required), "covered": len(seen),
            "missing": missing, "duplicate": sorted(set(duplicate)), "invalid": invalid,
            "unexpected": sorted(set(unexpected)), "finding_without_finding": unbacked, "complete": complete,
            "verdicts": {v: sum(1 for x in seen.values() if x == v) for v in VERDICTS}, "verdict_by_item": seen}


# ---------------------------------------------------------------- Q-3: change impact
def changed_items(gate: str, base: dict | None, cur: dict | None) -> list[str]:
    """Items of `cur` that are new or whose content differs from `base`; plus base items now absent."""
    cur_ids = [i["item_id"] for i in checklist_items(gate, cur)]
    base_ids = [i["item_id"] for i in checklist_items(gate, base)]
    out = [i for i in cur_ids if item_content(gate, base, i) != item_content(gate, cur, i)]
    out += [i for i in base_ids if i not in set(cur_ids)]
    return out


def impact_items(gate: str, base: dict | None, cur: dict | None, base_ledger: dict | None) -> dict:
    """Items an impact-scope review must cover, with the reason each was included.

    G2: a changed DR -> its cells and roof pairs; a changed cell -> its DR, every
        non-zero cell of the same UR column and the DR's roof pairs; a changed roof
        pair -> both DRs. G1: a changed UR -> URs sharing an Evidence ID with it.
    G3: a changed rating -> the DR's other dimensions and the same dimension of
        every DR (anchor consistency).
    All gates: every current item without an "ok" verdict in the base ledger."""
    items = checklist_items(gate, cur)
    cur_ids = [i["item_id"] for i in items]
    cur_set = set(cur_ids)
    reasons: dict[str, set] = {}

    def add(iid, why):
        if iid in cur_set:
            reasons.setdefault(iid, set()).add(why)

    changed = changed_items(gate, base, cur)
    for c in changed:
        add(c, "changed")
    if gate == "G2":
        for c in changed:
            dr, _, ur = c.partition("|")
            if c.startswith("roof:"):
                a, _, b = c[5:].partition("~")
                add(a, f"roof {c} changed")
                add(b, f"roof {c} changed")
                continue
            for i in cur_ids:
                if i.startswith(f"{dr}|"):
                    add(i, f"{dr} changed" if not ur else f"same DR as {c}")
                if i.startswith("roof:") and dr in i[5:].split("~"):
                    add(i, f"roof pair of {dr}")
            if ur:
                add(dr, f"cell {c} changed")
                for i in cur_ids:
                    if i.endswith(f"|{ur}"):
                        add(i, f"same UR column as {c}")
    elif gate == "G1":
        ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in (cur or {}).get("needs") or []}
        for c in changed:
            for other, e in ev.items():
                if other != c and e & ev.get(c, set()):
                    add(other, f"shares evidence with {c}")
    elif gate == "G3":
        for c in changed:
            dr, _, dim = c.partition(":")
            for i in cur_ids:
                if i.startswith(f"{dr}:"):
                    add(i, f"same DR as {c}")
                if i.endswith(f":{dim}"):
                    add(i, f"anchor consistency with {c}")
    ok = {k for k, v in ((base_ledger or {}).get("verdict_by_item") or {}).items() if v == "ok"}
    for i in cur_ids:
        if i not in ok:
            add(i, "no ok verdict in the base review")
    ordered = [i for i in cur_ids if i in reasons]
    return {"items": ordered, "changed": changed, "reasons": {k: sorted(v) for k, v in reasons.items()},
            "all_items": len(cur_ids), "is_everything": len(ordered) == len(cur_ids)}
