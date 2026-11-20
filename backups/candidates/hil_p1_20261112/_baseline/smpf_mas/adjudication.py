"""G1 targeted human adjudication (engine 0.3.2).

05_Workflow_and_Stage_Gates/02 step 4–5: the approver may accept, request a
revision, explicitly not evaluate or pause; "保留原提議與裁決差異"; any change is
made by the ORIGINAL responsible agent and the run returns to the SAME gate.

A targeted revision keeps the context analysis and every undisputed UR as they
are. The person decides each disputed UR / conflict individually; only the need
structurer applies those decisions (task `revise_needs`, no replicates); the
quality checker then verifies, deterministically, that exactly the decisions were
applied and nothing else changed, and G1 is checked again.

Nothing here creates evidence, classifications or text: every value comes from
the stored run or from the person's adjudication.
"""
from __future__ import annotations

import re

from . import evidence as ev

LEVELS = ("visceral", "behavioral", "reflective")
CATEGORIES = ("form", "function", "use", "emotion")
NEED_ACTIONS = ("keep", "revise", "split", "exclude")
CONFLICT_RESOLUTIONS = ("real_conflict_keep_both", "context_dependent_difference", "participant_difference",
                        "insufficient_evidence", "not_a_conflict")
CHANGE_FIELDS = ("text", "experience_level", "design_category", "secondary_levels", "secondary_categories",
                 "remove_evidence_ids", "add_evidence_ids", "correct_note")
# correct_note (0.3.6): the person's description of what in the UR's ambiguity_note is out of date
# after their decisions; the need structurer rewrites only that, the note must then differ
COMPARED = ("text", "experience_level", "design_category", "secondary_levels", "secondary_categories", "evidence_ids")
UR_RX = re.compile(r"\bUR\d+\b")


class AdjudicationError(ValueError):
    pass


# ------------------------------------------------------------------ parsing helpers
def parse_conflict(text: str) -> tuple[str, frozenset]:
    """'[kind] subjects | E1,E2 | description' -> (kind, {E1, E2})."""
    m = re.match(r"\[(\w+)\]\s*(.*?)\s*\|\s*(.*?)\s*\|", text or "")
    if not m:
        return "", frozenset()
    return m.group(1), frozenset(x.strip() for x in m.group(3).split(",") if x.strip())


def conflict_object(text: str) -> dict:
    """Stored conflict string -> the structured form agents write (lossless for
    kind, subjects, evidence IDs and description)."""
    m = re.match(r"\[(\w+)\]\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*)$", text or "", flags=re.S)
    if not m:
        return {"kind": "other", "description": text, "evidence_ids": [], "subjects": []}
    return {"kind": m.group(1), "description": m.group(4).strip(),
            "evidence_ids": [x.strip() for x in m.group(3).split(",") if x.strip()],
            "subjects": [x.strip() for x in m.group(2).split("+") if x.strip()]}


def subject_urs(subject: str) -> list[str]:
    return UR_RX.findall(subject or "")


def _norm(n: dict) -> dict:
    return {"text": (n.get("text") or "").strip(), "experience_level": n.get("experience_level"),
            "design_category": n.get("design_category"),
            "secondary_levels": sorted(n.get("secondary_levels") or []),
            "secondary_categories": sorted(n.get("secondary_categories") or []),
            "evidence_ids": sorted(set(n.get("evidence_ids") or []))}


def expected_after(base_need: dict, entry: dict) -> dict:
    """The UR the person decided on, starting from the agent's proposal."""
    exp = _norm(base_need)
    for f in ("text", "experience_level", "design_category"):
        if entry.get(f) is not None:
            exp[f] = entry[f].strip() if f == "text" else entry[f]
    for f in ("secondary_levels", "secondary_categories"):
        if entry.get(f) is not None:
            exp[f] = sorted(entry[f])
    ids = (set(exp["evidence_ids"]) - set(entry.get("remove_evidence_ids") or [])) | set(entry.get("add_evidence_ids") or [])
    exp["evidence_ids"] = sorted(ids)
    return exp


# ------------------------------------------------------------------ validation
def merge_payloads(payloads: list[dict]) -> dict:
    """Combine partial adjudications in the order they were recorded; a later
    decision on the same UR / issue replaces the earlier one (both stay in the
    decision log)."""
    out = {"needs": {}, "conflicts": {}, "other_issues": {}, "advisory_responses": {}}
    for p in payloads:
        for e in p.get("needs") or []:
            out["needs"][e.get("need_id")] = e
        for k in ("conflicts", "other_issues", "advisory_responses"):
            for e in p.get(k) or []:
                out[k][e.get("issue_id")] = e
    return {k: list(v.values()) for k, v in out.items()}


def uncovered(request: dict, payload: dict) -> list[dict]:
    """Open issues of the request that no human decision in payload answers yet."""
    decided = {e.get("need_id") for e in payload.get("needs") or []}
    covered = {c.get("issue_id") for c in (payload.get("conflicts") or []) + (payload.get("other_issues") or [])}
    out = []
    for i in request["issues"]:
        if i["resolution"] != "open" or i["issue_id"] in covered:
            continue
        urs = subject_urs(i["subject"])
        if urs and set(urs) <= decided:
            continue
        out.append(i)
    return out


def validate(payload: dict, base_env: dict, request: dict, evidence: dict, authorization: dict,
             require_coverage: bool = True) -> dict:
    """Checks a g1_adjudication payload against the agent proposal it answers and
    the open issues of the adjudication request. Returns the normalised record
    (with the original conflict text kept for matching); raises on any problem."""
    if not isinstance(payload, dict):
        raise AdjudicationError("g1_adjudication must be an object")
    unknown = set(payload) - {"needs", "conflicts", "other_issues", "advisory_responses"}
    if unknown:
        raise AdjudicationError(f"unknown g1_adjudication keys {sorted(unknown)}")
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    issues = {i["issue_id"]: i for i in request["issues"]}
    errs: list[str] = []
    needs, seen = [], set()
    used_ids = set(base)
    for e in payload.get("needs") or []:
        nid, act = e.get("need_id"), e.get("action")
        where = f"needs[{nid}]"
        if nid not in base:
            errs.append(f"{where}: {nid} is not a UR of the proposal under review")
            continue
        if nid in seen:
            errs.append(f"{where}: decided twice")
        seen.add(nid)
        if act not in NEED_ACTIONS:
            errs.append(f"{where}: action must be one of {NEED_ACTIONS}")
            continue
        if not (e.get("rationale") or "").strip():
            errs.append(f"{where}: rationale is required")
        # clearing secondary tags ([]) is a change; empty evidence add/remove lists are not
        changes = [f for f in CHANGE_FIELDS if f in e and e[f] is not None
                   and not (f.endswith("_evidence_ids") and not e[f])]
        if act in ("keep", "exclude") and (changes or e.get("split_into")):
            errs.append(f"{where}: '{act}' takes no change fields (got {changes or ['split_into']})")
        if act == "revise":
            if not changes:
                errs.append(f"{where}: 'revise' needs at least one of {CHANGE_FIELDS}")
            errs += _check_fields(where, e, evidence, authorization)
            cur = set(base[nid].get("evidence_ids") or [])
            bad = set(e.get("remove_evidence_ids") or []) - cur
            if bad:
                errs.append(f"{where}: cannot remove {sorted(bad)}, not cited by {nid}")
            if not expected_after(base[nid], e)["evidence_ids"]:
                errs.append(f"{where}: a UR needs at least one evidence ID")
        if act == "split":
            parts = e.get("split_into") or []
            if len(parts) < 2:
                errs.append(f"{where}: 'split' needs split_into with at least two parts")
            cur = set(base[nid].get("evidence_ids") or [])
            for k, p in enumerate(parts, 1):
                pw = f"{where}.split_into[{k}]"
                if not (p.get("text") or "").strip():
                    errs.append(f"{pw}: text is required")
                ids = set(p.get("evidence_ids") or [])
                if not ids:
                    errs.append(f"{pw}: evidence_ids required")
                if ids - cur:
                    errs.append(f"{pw}: evidence {sorted(ids - cur)} is not cited by {nid}; a split only divides "
                                "the original evidence")
                if p.get("experience_level") is None or p.get("design_category") is None:
                    errs.append(f"{pw}: experience_level and design_category are required")
                errs += _check_fields(pw, p, evidence, authorization)
                pid = p.get("need_id")
                if pid is not None:
                    if pid in used_ids and pid != nid:
                        errs.append(f"{pw}: need_id {pid} already used")
                    used_ids.add(pid)
        needs.append({k: v for k, v in e.items() if v is not None})
    conflicts = []
    for c in payload.get("conflicts") or []:
        iid = c.get("issue_id")
        i = issues.get(iid)
        if i is None or i["code"] != "AGENT_REPORTED_CONFLICT":
            errs.append(f"conflicts[{iid}]: not a reported conflict of this request")
            continue
        if c.get("resolution") not in CONFLICT_RESOLUTIONS:
            errs.append(f"conflicts[{iid}]: resolution must be one of {CONFLICT_RESOLUTIONS}")
        if not (c.get("rationale") or "").strip():
            errs.append(f"conflicts[{iid}]: rationale is required")
        conflicts.append(dict(c, conflict_text=i["message"], reported_by=i["subject"]))
    others = []
    for o in payload.get("other_issues") or []:
        iid = o.get("issue_id")
        i = issues.get(iid)
        if i is None:
            errs.append(f"other_issues[{iid}]: not an issue of this request")
            continue
        if o.get("response") != "accept" or not i["waivable"]:
            errs.append(f"other_issues[{iid}]: only 'accept' of a waivable issue is possible here; "
                        "use a full request_revision for anything else")
        if not (o.get("rationale") or "").strip():
            errs.append(f"other_issues[{iid}]: rationale is required")
        others.append(dict(o, code=i["code"], subject=i["subject"]))
    for a in payload.get("advisory_responses") or []:
        if a.get("issue_id") not in issues or a.get("response") not in ("agree", "disagree", "noted"):
            errs.append(f"advisory_responses[{a.get('issue_id')}]: unknown issue or response not agree/disagree/noted")
    # coverage: every open issue needs an explicit human answer (not for a partial record)
    missing = [f"{i['code']} @ {i['subject']} ({i['issue_id']})" for i in uncovered(request, payload)] \
        if require_coverage else []
    if missing:
        errs.append("no human decision for: " + "; ".join(missing))
    if errs:
        raise AdjudicationError("; ".join(errs))
    return {"needs": needs, "conflicts": conflicts, "other_issues": others,
            "advisory_responses": list(payload.get("advisory_responses") or [])}


def _check_fields(where, e, evidence, authorization) -> list[str]:
    errs = []
    if e.get("experience_level") is not None and e["experience_level"] not in LEVELS:
        errs.append(f"{where}: experience_level must be one of {LEVELS}")
    if e.get("design_category") is not None and e["design_category"] not in CATEGORIES:
        errs.append(f"{where}: design_category must be one of {CATEGORIES}")
    for f, allowed, prim in (("secondary_levels", LEVELS, "experience_level"),
                             ("secondary_categories", CATEGORIES, "design_category")):
        vals = e.get(f)
        if vals is None:
            continue
        if not isinstance(vals, list) or any(v not in allowed for v in vals):
            errs.append(f"{where}: {f} must be a list of {allowed}")
        elif e.get(prim) in vals:
            errs.append(f"{where}: {f} repeats the primary {e.get(prim)}")
    if e.get("text") is not None and not str(e["text"]).strip():
        errs.append(f"{where}: text may not be empty")
    if e.get("correct_note") is not None and not str(e["correct_note"]).strip():
        errs.append(f"{where}: correct_note must say what in the note is out of date")
    for eid in e.get("add_evidence_ids") or []:
        item = evidence.get(eid)
        if item is None:
            errs.append(f"{where}: {eid} does not exist in the case evidence")
            continue
        ok, why = ev.usable_for_analysis(item, authorization)
        if not ok:
            errs.append(f"{where}: {eid} is not usable ({why})")
        elif not ev.is_primary_user_evidence(item):
            errs.append(f"{where}: {eid} is researcher inference, not user evidence")
    return errs


# ------------------------------------------------------------------ fidelity
def check_fidelity(base_env: dict, revised_env: dict, adjudication: dict) -> list[tuple[str, str, str]]:
    """(code, subject, message) for every place where the revised output does not
    equal 'agent proposal + the person's decisions'. Deterministic."""
    base = {n["need_id"]: n for n in base_env.get("needs", [])}
    rev = {n["need_id"]: n for n in revised_env.get("needs", [])}
    decided = {e["need_id"]: e for e in adjudication.get("needs", [])}
    out, accounted = [], set()
    for nid, b in base.items():
        e = decided.get(nid)
        if e is None or e["action"] in ("keep", "exclude"):
            code = "UNADJUDICATED_UR_CHANGED" if e is None else "ADJUDICATION_NOT_APPLIED"
            if nid not in rev:
                out.append(("UNADJUDICATED_UR_REMOVED" if e is None else code, nid,
                            f"{nid} is missing from the revision; it was to be kept unchanged"))
                continue
            accounted.add(nid)
            diff = [f for f in COMPARED if _norm(rev[nid])[f] != _norm(b)[f]]
            if e is None and rev[nid].get("status") != b.get("status"):
                diff.append("status")
            if diff:
                out.append((code, nid, f"{nid} changed {diff} although "
                            + ("no human decision covered it" if e is None else f"the decision was '{e['action']}'")))
        elif e["action"] == "revise":
            if nid not in rev:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} is missing; the decision was to revise it"))
                continue
            accounted.add(nid)
            exp, got = expected_after(b, e), _norm(rev[nid])
            diff = [f for f in COMPARED if got[f] != exp[f]]
            if diff:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} differs from the human decision in {diff}"))
            if e.get("correct_note") and (rev[nid].get("ambiguity_note") or "").strip() == \
                    (b.get("ambiguity_note") or "").strip():
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} ambiguity_note was to be corrected "
                            f"({e['correct_note'][:80]}) but is unchanged"))
        elif e["action"] == "split":
            for k, p in enumerate(e.get("split_into") or [], 1):
                exp = _norm(p)
                hit = [rid for rid, r in rev.items() if rid not in accounted and
                       _norm(r)["text"] == exp["text"] and _norm(r)["evidence_ids"] == exp["evidence_ids"]
                       and r.get("experience_level") == p["experience_level"]
                       and r.get("design_category") == p["design_category"]
                       and _norm(r)["secondary_levels"] == exp["secondary_levels"]
                       and _norm(r)["secondary_categories"] == exp["secondary_categories"]
                       and (p.get("need_id") is None or rid == p["need_id"])]
                if not hit:
                    out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} split part {k} ('{exp['text'][:40]}') "
                                "not found with the decided text, evidence and classification"))
                else:
                    accounted.add(hit[0])
            if nid in rev and nid not in accounted:
                out.append(("ADJUDICATION_NOT_APPLIED", nid, f"{nid} still present after the decision to split it"))
                accounted.add(nid)
    for rid in rev:
        if rid not in accounted:
            out.append(("UNADJUDICATED_UR_ADDED", rid, f"{rid} is new and was not created by a human decision"))
    kept = {parse_conflict(c) for c in revised_env.get("conflicts") or []}
    for c in base_env.get("conflicts") or []:
        if parse_conflict(c) not in kept:
            out.append(("CONFLICT_DROPPED", "conflicts", f"reported conflict no longer listed (must be copied): {c[:160]}"))
    return out


def conflict_resolution(conflict_text: str, adjudication: dict):
    """The person's resolution of a reported conflict (matched by kind and
    evidence set, so a reworded but identical conflict is still recognised)."""
    kind, ids = parse_conflict(conflict_text)
    for c in adjudication.get("conflicts") or []:
        if c.get("conflict_text") == conflict_text:
            return c
        k2, ids2 = parse_conflict(c.get("conflict_text", ""))
        if kind and k2 == kind and ids and ids2 == ids:
            return c
    return None


def revision_notes(adjudication: dict) -> list[str]:
    """Readable summary for the packet's revision_notes (structured data goes in inputs)."""
    lines = []
    for e in adjudication.get("needs", []):
        detail = {k: v for k, v in e.items() if k not in ("need_id", "action", "rationale")}
        lines.append(f"human decision {e['need_id']}: {e['action']} {detail if detail else ''} — {e['rationale']}".strip())
    for c in adjudication.get("conflicts", []):
        lines.append(f"human conflict resolution ({c['resolution']}): {c['conflict_text'][:160]} — {c['rationale']}")
    return lines


# ------------------------------------------------------------------ report
def _cell(s) -> str:
    return str(s if s is not None else "—").replace("|", "／").replace("\n", " ")


def _classification(n: dict) -> str:
    sec = ""
    if n.get("secondary_levels") or n.get("secondary_categories"):
        sec = f"（次：{'、'.join(n.get('secondary_levels') or []) or '—'}／{'、'.join(n.get('secondary_categories') or []) or '—'}）"
    return f"{n.get('experience_level')}／{n.get('design_category')}{sec}"


def conflict_category(ids, evidence: dict) -> str:
    items = [evidence[i] for i in ids if i in evidence]
    ctxs = {x.get("context_id") for x in items}
    parts = {x.get("participant_id") for x in items if x.get("participant_id")}
    if len(ctxs) > 1:
        return "情境差異（證據分屬不同情境：" + "、".join(sorted(c or "無情境" for c in ctxs)) + "）"
    if len(parts) > 1:
        return f"同情境、不同參與者（{next(iter(ctxs)) or '無情境'}；" + "、".join(sorted(parts)) + "）"
    return "同情境、同一參與者"


def render_report(run, request: dict, progress=None) -> tuple[str, dict]:
    """Markdown adjudication report + a JSON decision template for one open G1
    request. Content is copied from the run; categories are derived from evidence
    metadata only and labelled as such."""
    v = run.ctx.memory.view("human")
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    env = v.get("stage1/needs")
    ctx_env = v.get("stage1/context_analysis") or {}
    needs = {n["need_id"]: n for n in env["needs"]}
    alts = {c["need_id"]: c["alternatives"] for c in env.get("classification_review") or []}
    reps = {}
    for d in (env.get("replicate_check") or {}).get("disagreements", []):
        reps.setdefault(d.get("need_id"), []).append(d)
    open_issues = [i for i in request["issues"] if i["resolution"] == "open"]
    by_ur: dict[str, list] = {}
    conflicts, others = [], []
    for i in open_issues:
        urs = subject_urs(i["subject"])
        if i["code"] == "AGENT_REPORTED_CONFLICT":
            conflicts.append(i)
        elif urs:
            for u in urs:
                by_ur.setdefault(u, []).append(i)
        else:
            others.append(i)
    for c in conflicts:  # URs named in a conflict are disputed too
        for u in subject_urs(c["message"].split("|")[0]):
            by_ur.setdefault(u, [])
    disputed = sorted(by_ur, key=lambda x: int(x[2:]))
    uncertain = env.get("uncertainties") or []
    case_id = run.ctx.case_id
    L = [f"# G1 人工裁決報告 — {case_id}", "",
         f"- 執行：`{run.run_dir.name}`；請求：`{request['request_id']}`（G1 第 {request['gate_attempt']} 次檢核）",
         f"- 受審提案：`stage1/needs` v{run.ctx.memory.latest_version('human', 'stage1/needs')}"
         "（需求結構化代理第 1 次作答為提案；第 2 次獨立作答只作比對）",
         "- 本報告只複製執行內已存的證據、代理輸出與檢核結果，不新增證據或結論。"
         "「衝突類型」依證據的情境／參與者標記自動歸類，僅供參考；最終判斷由人工決定。",
         "- 品質檢核（語意 QC，advisory）的內容是**建議**，不是事實。", ""]
    if progress and any(progress[0].values()):
        merged, pending = progress
        L += ["## 0. 已記錄的部分裁決（尚未套用；全部待決項目裁決後才執行修訂與 G1 重驗）", ""]
        for e in merged.get("needs") or []:
            L.append(f"- {e['need_id']}：`{e['action']}` — {e.get('rationale', '')}")
        for c in merged.get("conflicts") or []:
            L.append(f"- 衝突 `{c['issue_id']}`：`{c.get('resolution')}` — {c.get('rationale', '')}")
        for o in merged.get("other_issues") or []:
            L.append(f"- 議題 `{o['issue_id']}`：`{o.get('response')}` — {o.get('rationale', '')}")
        L += ["", "**仍待裁決的議題**：" + ("；".join(f"`{i['code']}` @ {i['subject']}（`{i['issue_id']}`）" for i in pending)
                                         or "無"), ""]
    # ---- overview
    L += ["## 1. 爭議 UR 總覽", "", "| UR | 需求（代理提案） | 提案分類 | 狀態 | 衝突 | 分類爭議 | 證據狀況 | QC 建議 |",
          "|---|---|---|---|---|---|---|---|"]
    conflict_urs = {u for c in conflicts for u in subject_urs(c["message"].split("|")[0])}
    for u in disputed:
        n = needs.get(u, {})
        ids = n.get("evidence_ids") or []
        parts = {evidence[i].get("participant_id") for i in ids if i in evidence and evidence[i].get("participant_id")}
        cls_dispute = bool(alts.get(u)) or any(d["field"] in ("experience_level", "design_category", "status", "structure")
                                               for d in reps.get(u, [])) or \
            any(i["code"] == "SEMANTIC_QC_CLASSIFICATION_DOUBT" for i in by_ur.get(u, []))
        qc = sorted({i["code"].replace("SEMANTIC_QC_", "") for i in by_ur.get(u, []) if i["code"].startswith("SEMANTIC_QC_")})
        L.append(f"| {u} | {_cell(n.get('text'))} | {_classification(n)} | {n.get('status')} | "
                 f"{'是' if u in conflict_urs else '—'} | {'是' if cls_dispute else '—'} | "
                 f"{len(ids)} 筆／{len(parts)} 位參與者 | {'、'.join(qc) or '—'} |")
    L.append("")
    # ---- grouping by kind of question (metadata-derived, for orientation only)
    cat_conf = {"real": [], "context": []}
    for k, c in enumerate(conflicts, 1):
        _, ids = parse_conflict(c["message"])
        cat_conf["context" if conflict_category(sorted(ids), evidence).startswith("情境差異") else "real"].append(f"衝突 {k}")
    single = [u for u in disputed if len({evidence[i].get("participant_id") for i in needs.get(u, {}).get("evidence_ids", [])
                                          if i in evidence and evidence[i].get("participant_id")}) <= 1]
    cls_urs = [u for u in disputed if alts.get(u) or any(d["field"] in ("experience_level", "design_category", "status",
                                                                         "structure") for d in reps.get(u, []))]
    qc_urs = [u for u in disputed if any(i["code"].startswith("SEMANTIC_QC_") for i in by_ur.get(u, []))]
    L += ["**依問題性質分組（依證據標記與檢核代碼自動整理）**", "",
          f"- 同情境內的真實衝突：{'、'.join(cat_conf['real']) or '無'}",
          f"- 情境差異（不同情境方向相反）：{'、'.join(cat_conf['context']) or '無'}",
          f"- 證據不足（僅單一參與者）：{'、'.join(single) or '無'}",
          f"- 分類爭議（代理列替代分類或兩次作答不同）：{'、'.join(cls_urs) or '無'}",
          f"- 品質檢核建議（advisory）：{'、'.join(qc_urs) or '無'}", ""]
    # ---- conflicts
    L += ["## 2. 衝突與情境差異", ""]
    if not conflicts:
        L += ["（無代理回報的衝突）", ""]
    for k, c in enumerate(conflicts, 1):
        kind, ids = parse_conflict(c["message"])
        L += [f"### 衝突 {k}（`{c['issue_id']}`，由 {c['subject']} 回報，類型 `{kind}`）",
              f"- 依證據標記歸類：**{conflict_category(sorted(ids), evidence)}**",
              f"- 代理描述（原文）：{_cell(c['message'].split('|', 2)[-1].strip())}",
              "", "| Evidence | 類型 | 參與者 | 情境 | 原文 |", "|---|---|---|---|---|"]
        for i in sorted(ids):
            e = evidence.get(i, {})
            L.append(f"| {i} | {e.get('evidence_type')} | {_cell(e.get('participant_id'))} | {_cell(e.get('context_id'))} | {_cell(e.get('text'))} |")
        L += ["", "可選裁決：`real_conflict_keep_both`（真實衝突，兩邊都保留）／`context_dependent_difference`（情境差異）／"
              "`participant_difference`（參與者間差異）／`insufficient_evidence`（證據不足以判定）／`not_a_conflict`", ""]
    # ---- per UR
    L += ["## 3. 逐項 UR", ""]
    for u in disputed:
        n = needs.get(u)
        if n is None:
            continue
        L += [f"### {u}：{n['text']}", f"- 代理提案：**{_classification(n)}**，狀態 `{n['status']}`"]
        for a in alts.get(u, []):
            L.append(f"- 代理列出的替代主分類：{a.get('experience_level') or '（層次同提案）'}／"
                     f"{a.get('design_category') or '（面向同提案）'} — 理由：{_cell(a.get('reason'))}")
        for d in reps.get(u, []):
            L.append(f"- 第 2 次獨立作答不同：`{d['field']}` = {_cell(d['replicate_value'])}（提案為 {_cell(d['canonical'])}）")
        L += ["", "| Evidence | 類型 | 參與者 | 情境 | 原文 |", "|---|---|---|---|---|"]
        ids = n.get("evidence_ids") or []
        for i in ids:
            e = evidence.get(i, {})
            L.append(f"| {i} | {e.get('evidence_type')} | {_cell(e.get('participant_id'))} | {_cell(e.get('context_id'))} | {_cell(e.get('text'))} |")
        parts = [evidence[i].get("participant_id") for i in ids if i in evidence and evidence[i].get("participant_id")]
        dup = sorted({p for p in parts if parts.count(p) > 1})
        L += ["", "**證據狀況（依證據標記計算）**",
              f"- {len(ids)} 筆證據、{len(set(parts))} 位參與者"
              + (f"；同一參與者多筆（非獨立來源）：{'、'.join(dup)}" if dup else "")
              + ("；**僅單一參與者**" if len(set(parts)) == 1 else "")]
        if n.get("ambiguity_note"):
            L.append(f"- 代理說明（原文）：{_cell(n['ambiguity_note'])}")
        for x in uncertain:
            if re.search(rf"\b{u}\b", x):
                L.append(f"- 代理不確定事項（原文）：{_cell(x)}")
        qc = [i for i in by_ur.get(u, []) if i["code"].startswith("SEMANTIC_QC_")]
        if qc:
            L.append("")
            L.append("**品質檢核建議（advisory，非事實）**")
            for i in qc:
                L.append(f"- `{i['code'].replace('SEMANTIC_QC_', '')}`（`{i['issue_id']}`）：{_cell(i['message'].replace('[semantic QC, advisory] ', ''))}")
        rest = [i for i in by_ur.get(u, []) if not i["code"].startswith("SEMANTIC_QC_")]
        if rest:
            L.append("")
            L.append("**其他待決議題**：" + "；".join(f"`{i['code']}`（{i['severity']}）" for i in rest))
        L += ["", "可選裁決：`keep`（維持提案）／`revise`（改分類、文字、移除證據，或以 correct_note 更正過時註記）／`split`（拆成多個 UR，只分配原證據）／"
              "`exclude`（明確不評估）", ""]
    # ---- other issues
    L += ["## 4. 其他議題（非單一 UR）", ""]
    if not others:
        L.append("（無）")
    for i in others:
        L.append(f"- `{i['code']}` @ {i['subject']}（`{i['issue_id']}`，{i['severity']}）：{_cell(i['message'])}")
    if ctx_env.get("status"):
        L.append(f"- 情境分析狀態：`{ctx_env['status']}`（targeted 修訂不重跑情境分析）")
    L += ["", "## 5. 回覆方式", "",
          "每個 UR 一行即可，例如：", "```",
          "UR05: revise 分類 behavioral/use；理由 …", "UR09: keep；理由 …", "UR03: revise 移除 E13；理由 …",
          "UR09: split → (1) 文字… 證據 E08 分類 … (2) 文字… 證據 E09 分類 …；理由 …",
          "衝突1: context_dependent_difference；理由 …", "其他議題 <id>: accept；理由 …", "```",
          "我只照你寫的內容轉錄成裁決紀錄（附原文與 SHA-256）；未裁決的爭議項目會被引擎擋下，不會自動通過。", ""]
    template = {"g1_adjudication": {
        "needs": [{"need_id": u, "action": "keep", "rationale": ""} for u in disputed],
        "conflicts": [{"issue_id": c["issue_id"], "resolution": None, "rationale": ""} for c in conflicts],
        "other_issues": [{"issue_id": i["issue_id"], "response": "accept", "rationale": ""} for i in others]}}
    return "\n".join(L), template
