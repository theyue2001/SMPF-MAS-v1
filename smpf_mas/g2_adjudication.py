"""G2 human-review report (read-only renderer, engine 0.3.7 compatible).

Renders, for one open G2 request, a Markdown report and a JSON decision
worksheet grouped by subject so that each item is decided once: UR importance
k_i, DRs with issues, single UR×DR relation cells, roof pairs, reported
conflicts, advisory semantic-QC findings and other issues.

Read-only: it reads the run through the 'human' memory view (which, like every
SharedMemory read, appends op=read rows to the access table) and writes nothing
else. It proposes no k_i, relation strength, roof correlation, DR or text. The
options it lists are the decisions the engine accepts today, including the
restricted targeted G2 revision of engine 0.4.0–0.4.1 (E-1: person-stated relation values,
authorized DR wording and roof-rationale corrections only; see docs/G2_ADJUDICATION.md §3–3.1).
"""
from __future__ import annotations

import re

from . import adjudication as g1

DR_RX = re.compile(r"\bDR\d+\b")
UR_RX = g1.UR_RX
CELL_RX = re.compile(r"^(DR\d+)\|(UR\d+)$")
NULL_TEXT = "未評估（null）"
E1_NOTE = ("G2 逐項修訂（E-1，引擎 0.4.0–0.4.1，範圍受限）：只能設定人指定的 UR×DR 強度、依人的指示改寫 DR 文字，"
           "或只更正某個屋頂配對的理由文字（相關類型、證據、狀態不變）；不能新增證據 ID、改屋頂相關類型、"
           "排除或保留 DR、補 k_i，也不能讓代理重評；`roof:` 議題本身仍須另行處理。其餘只能用下列引擎既有的裁決。"
           "要移除某個 UR：G2 不可對 UR 標不評估（RD-OD19），須 `request_revision`（target_stage stage1，payload "
           "`{\"revision_scope\":\"targeted\"}`）退回 G1 只做移除，之後 Stage 2 只刪該 UR 的關係欄（RD-OD19a，"
           "見 docs/G2_ADJUDICATION.md §4）。")


# a candidate with a score can be accepted; an abstained one is answered with importance_records (own score)
REVIEWABLE = ("IMPORTANCE_AI_CANDIDATE_REVIEW", "IMPORTANCE_AI_NEEDS_REVIEW")


def pair_key(a, b) -> tuple:
    return tuple(sorted([str(a), str(b)]))


def classify(issue: dict) -> tuple[str, object]:
    """What kind of item an open G2 issue is about, and its key."""
    s = issue.get("subject") or ""
    if (issue.get("code") or "").startswith("IMPORTANCE_") and issue.get("code") != "IMPORTANCE_POLICY_NOT_APPROVED":
        return "importance", s
    m = CELL_RX.match(s)
    if m:
        return "cell", (m.group(1), m.group(2))
    if s.startswith("roof:"):
        a, _, b = s[5:].partition("~")
        return "roof", pair_key(a, b)
    if issue.get("code") == "AGENT_REPORTED_CONFLICT":
        return "conflict", issue["issue_id"]
    drs = DR_RX.findall(s)
    if drs:
        return "requirement", tuple(sorted(set(drs)))
    return "other", issue["issue_id"]


def open_issues(request: dict) -> list[dict]:
    return [i for i in request["issues"] if i["resolution"] == "open"]


def exclusion_subjects(request: dict) -> set:
    """Subjects explicitly_not_evaluate accepts for this request (same rule as
    MASRun.submit_decision: issue subjects, plus the DR of a DR|UR subject)."""
    valid = {i["subject"] for i in request["issues"]}
    return valid | {s.split("|")[0] for s in valid if "|" in s}


def _relmap(dr: dict) -> dict:
    return {r.get("need_id"): r for r in dr.get("relations") or []}


def _strength(s) -> str:
    return NULL_TEXT if s is None else str(s)


_cell = g1._cell
_classification = g1._classification


def _ev_table(ids, evidence) -> list[str]:
    rows = ["| Evidence | 類型 | 參與者 | 情境 | 原文 |", "|---|---|---|---|---|"]
    for i in ids:
        e = evidence.get(i)
        if e is None:
            rows.append(f"| {i} | （不在案例證據中） | — | — | — |")
            continue
        rows.append(f"| {i} | {e.get('evidence_type')} | {_cell(e.get('participant_id'))} | "
                    f"{_cell(e.get('context_id'))} | {_cell(e.get('text'))} |")
    return rows


def _issue_line(i) -> str:
    msg = i["message"].replace("[semantic QC, advisory] ", "")
    tag = "（語意 QC，advisory）" if i["code"].startswith("SEMANTIC_QC_") else ""
    return f"- `{i['code']}`{tag}（`{i['issue_id']}`，{i['severity']}，{'可接受' if i['waivable'] else '不可接受'}）：{_cell(msg)}"


# consequences of the decisions the engine accepts today (05/02 step 4)
CONSEQUENCE = {
    "accept": "`accept`（issue_ids {ids}）：只豁免這些議題並留紀錄，內容不變，回同一 G2 重驗。",
    "exclude_dr": "`explicitly_not_evaluate`（subjects {drs}）：該 DR 離開 Min–Max 有效集合，其餘 DR 的 Q 重新正規化；"
                  "G3 不評 SOC（OD-4）；屋頂相關不再顯示；必備覆核標記仍列出。",
    "revision": "`request_revision`（target_stage stage2）：QFD 轉譯代理重新產生**全部** DR 與整個關係矩陣，"
                "不保留逐項裁決；之後重走 G2。",
    "targeted": "`request_revision` + payload `{{\"revision_scope\":\"targeted\",\"g2_revision\":…}}`（E-1）："
                "只套用人指定的關係值或 DR 文字（{what}），其餘 DR、格子、屋頂不變，確定性檢查後回同一 G2；"
                "必須涵蓋本請求每一項開啟議題，否則整筆被拒（見 docs/G2_ADJUDICATION.md §3）。",
    "importance": "`provide_input`：payload `importance_review`（每個 UR 一筆 `accept` AI 候選分數，或 `override` 自填 1–5 分並附理由）"
                  "或 `importance_records`（自填，provenance `human_entry`）；寫入 `human/importance`，回同一 G2 重新計算 h_j。"
                  "AI 候選分數永遠標 `ai_estimate`，未經接受不會成為 k_i；系統不補值，缺值時 G2 持續阻擋。",
}


def _options(issues: list, request: dict, excl: set, roof_pairs: set | None = None) -> str:
    """The engine's current decisions that answer these issues, with consequences."""
    allowed = set(request["allowed_decisions"])
    kinds = [classify(i) for i in issues]
    out = []
    if any(k == "importance" for k, _ in kinds) and "provide_input" in allowed:
        out.append(CONSEQUENCE["importance"])
    waivable = [i["issue_id"] for i in issues if i["waivable"]]
    if waivable and "accept" in allowed:
        out.append(CONSEQUENCE["accept"].format(ids="、".join(f"`{x}`" for x in waivable)))
    fixed = sorted({i["code"] for i in issues if not i["waivable"] and not i["code"].startswith("IMPORTANCE_")})
    if fixed:
        out.append(f"不可接受（豁免無效）：{'、'.join(fixed)}")
    drs = sorted({d for k, key in kinds for d in ([key[0]] if k == "cell" else key if k in ("requirement", "roof") else [])
                  if d in excl})
    if drs and "explicitly_not_evaluate" in allowed:
        out.append(CONSEQUENCE["exclude_dr"].format(drs="／".join(drs)))
    roof_pairs = roof_pairs or set()
    targetable = [(k, key) for k, key in kinds
                  if k in ("cell", "requirement") or (k == "roof" and key in roof_pairs)]
    if "request_revision" in allowed and targetable:
        what = "、".join(sorted({f"{key[0]}×{key[1]} 強度" if k == "cell"
                                 else f"屋頂 {key[0]}~{key[1]} 的理由文字（相關類型、證據、狀態不變）" if k == "roof"
                                 else f"{'/'.join(key)} 的關係值、文字或所屬屋頂配對的理由"
                                 for k, key in targetable}))
        out.append(CONSEQUENCE["targeted"].format(what=what))
    if any(k == "roof" and key not in roof_pairs for k, key in kinds):
        out.append("此配對不在屋頂提案中：E-1 不能新增屋頂配對，只能 `accept`，或整段重跑 Stage 2。")
    if "request_revision" in allowed and any(k != "importance" for k, _ in kinds):
        out.append(CONSEQUENCE["revision"])
    return "\n".join(f"  - {o}" for o in out)


def _base_version(v, request) -> int:
    if request.get("base_ref"):
        return request["base_ref"]["version"]
    latest = v.latest_version("gate/G2/report") or 0
    for n in range(latest, 0, -1):
        rep = v.get("gate/G2/report", n)
        if rep["attempt"] == request["gate_attempt"]:
            return rep["input_refs"]["requirements"]["version"]
    return v.latest_version("stage2/requirements")


def render_report(run, request: dict) -> tuple[str, dict]:
    """Markdown report + JSON decision worksheet for one open G2 request. Content is
    copied from the run; nothing is proposed. null is shown as 未評估, never 0."""
    from . import calc, importance
    from .views import approved_needs, human_importance
    if request.get("gate_id") != "G2":
        raise ValueError(f"{request.get('request_id')} is not a G2 request")
    v = run.ctx.memory.view("human")
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    ver = _base_version(v, request)
    env = v.get("stage2/requirements", ver) or {"requirements": [], "roof": []}
    reqs = {r["requirement_id"]: r for r in env.get("requirements", [])}
    roof = {pair_key(r.get("requirement_a"), r.get("requirement_b")): r for r in env.get("roof", [])}
    tags = {}
    for t in env.get("mandatory_review_tags") or []:
        tags.setdefault(t.get("requirement_id"), []).append(t)
    needs = approved_needs(v)
    by_need = {n["need_id"]: n for n in needs}
    _, used, _ = calc.resolve_importance(list(by_need), v.get("input/importance_records"), human_importance(v))
    used_by = {r["need_id"]: r for r in used}
    imported = v.get("input/importance_records") or []
    clues = {c.get("clue_id"): c for c in v.get("input/need_clues") or []}
    qcalc = v.get("stage2/qfd_calc") or {}
    uncertain = env.get("uncertainties") or []
    excl = exclusion_subjects(request)
    issues = open_issues(request)
    groups: dict[str, list] = {"importance": [], "cell": [], "roof": [], "conflict": [], "requirement": [], "other": []}
    for i in issues:
        groups[classify(i)[0]].append(i)
    imp_missing = {i["subject"]: i for i in groups["importance"]}
    ip_entry = v.get_entry("stage2/importance")
    ai_cand = {p.get("need_id"): p for p in ((ip_entry or {}).get("payload") or {}).get("proposals", [])}
    dr_issues: dict[str, list] = {}
    for i in groups["requirement"]:
        for d in classify(i)[1]:
            dr_issues.setdefault(d, []).append(i)
    cell_issues: dict[tuple, list] = {}
    for i in groups["cell"]:
        cell_issues.setdefault(classify(i)[1], []).append(i)
    roof_issues: dict[tuple, list] = {}
    for i in groups["roof"]:
        roof_issues.setdefault(classify(i)[1], []).append(i)
    qc_issues = [i for i in issues if i["code"].startswith("SEMANTIC_QC_")]
    dr_list = sorted(dr_issues, key=lambda x: (len(x), x))
    L = [f"# G2 人工審查報告 — {run.ctx.case_id}", "",
         f"- 執行：`{run.run_dir.name}`；請求：`{request['request_id']}`（{request['kind']}，G2 第 {request['gate_attempt']} 次檢核）",
         f"- 受審提案：`stage2/requirements` v{ver}（QFD 轉譯代理）；G1 核准 UR {len(needs)} 項；"
         f"QFD 計算狀態：`{qcalc.get('status')}`；本請求可用裁決：{'、'.join(f'`{d}`' for d in request['allowed_decisions'])}",
         "- 本報告只複製執行內已存的證據、代理輸出與檢核結果；不提議 k_i、關係強度、屋頂相關、DR 或文字。",
         f"- 關係格的 null 一律顯示為「{NULL_TEXT}」，不是 0；0 表示代理確認無關。",
         "- 語意 QC（advisory）的內容是**建議**，不是事實。標「自動擷取」或「僅供參考」者是依代碼或證據 ID 整理，不是判斷。",
         f"- {E1_NOTE}任何項目都可 `pause`（請求暫停，不改內容）。", ""]
    # ---- overview
    L += ["## 1. 待決總覽", "", "| 類別 | 項目 | 議題數 |", "|---|---|---|",
          f"| UR 重要度 k_i 缺 | {'、'.join(sorted(imp_missing)) or '—'} | {len(groups['importance'])} |",
          f"| DR 需覆核 | {'、'.join(dr_list) or '—'} | {len(groups['requirement'])} |",
          f"| 關係格 | {'、'.join(f'{a}×{b}' for a, b in sorted(cell_issues)) or '—'} | {len(groups['cell'])} |",
          f"| 屋頂 | {'、'.join(f'{a}~{b}' for a, b in sorted(roof_issues)) or '—'} | {len(groups['roof'])} |",
          f"| 代理回報的衝突 | {len(groups['conflict'])} 項 | {len(groups['conflict'])} |",
          f"| 其他 | {'、'.join(i['code'] for i in groups['other']) or '—'} | {len(groups['other'])} |", "",
          f"共 {len(issues)} 項待決議題；其中語意 QC 建議 {len(qc_issues)} 項（已併入對應主體，原文見第 7 節）。", ""]
    # ---- Q-1 (RD-Q1-20261109): related issues grouped by DR / UR / shared evidence, with history
    from . import issue_groups
    glines, groups_json = issue_groups.render_groups(v, request, env, heading="##")
    L += [glines[0].replace("## ", "## 1A. ", 1)] + glines[1:]
    # ---- engine 0.42.1: the same open issues, one card per DR with its mandatory-review rows (presentation only)
    from . import dr_review
    dlines, dcentral = dr_review.render_for_view(v, request, env, run.ctx.config, heading="##")
    L += [dlines[0].replace("## ", "## 1B. ", 1)] + dlines[1:]
    # ---- UR / k_i
    L += ["## 2. UR 與重要度 k_i", "",
          "「匯入重要度紀錄」是以需求線索（CL）登錄的分數，與 UR 的對映規則未定。"
          "**OD-5 未決：不自動對映，僅供參考。** 只列證據 ID 與該 UR 重疊的紀錄；重疊不代表同一需求。", ""]
    for nid, n in by_need.items():
        L += [f"### {nid}：{n.get('text')}", f"- 雙層分類：{_classification(n)}"]
        if nid in imp_missing:
            L.append(f"- k_i：**缺**（`{imp_missing[nid]['code']}`，`{imp_missing[nid]['issue_id']}`）")
            cand = ai_cand.get(nid)
            if cand:  # 0.5.0: AI candidate, copied from stage2/importance; labelled, never a user rating
                L.append(f"- AI 候選（`ai_estimate`，rubric `{importance.RUBRIC_VERSION}`〔未核定〕，狀態 `{cand.get('status')}`）："
                         f"分數 {_cell(cand.get('candidate_score'))}；引用證據 {'、'.join(cand.get('evidence_ids') or []) or '—'}；"
                         f"理由：{_cell(cand.get('rationale'))}；不確定：{_cell(cand.get('uncertainty_note'))}")
        elif nid in used_by:
            r = used_by[nid]
            L.append(f"- k_i：已登錄 {r['score']}（provenance `{r['provenance']}`；{_cell(r.get('source_or_protocol'))}）")
        else:
            L.append("- k_i：缺")
        ids = n.get("evidence_ids") or []
        L += [""] + _ev_table(ids, evidence) + [""]
        refs = []
        for rec in imported:
            clue = clues.get(rec.get("need_id"))
            if clue:
                ov = sorted(set(clue.get("evidence_ids") or []) & set(ids))
                if ov:
                    refs.append((rec, clue, ov))
        if nid in imp_missing or refs:
            L.append("**參考：匯入重要度紀錄（OD-5 未決：不自動對映，僅供參考）**")
            if refs:
                L += ["", "| 紀錄 | 需求線索原文 | 分數 | provenance | 重疊 Evidence | 線索其他 Evidence | 來源／程序 |",
                      "|---|---|---|---|---|---|---|"]
                for rec, clue, ov in refs:
                    rest = sorted(set(clue.get("evidence_ids") or []) - set(ov))
                    L.append(f"| {rec['need_id']} | {_cell(clue.get('text'))} | {rec.get('score')} | {rec.get('provenance')} | "
                             f"{'、'.join(ov)} | {'、'.join(rest) or '—'} | {_cell(rec.get('source_or_protocol'))} |")
            else:
                L.append("- （無與此 UR 證據重疊的匯入紀錄）")
            L.append("")
        if nid in imp_missing:
            L += ["可選：", _options([imp_missing[nid]], request, excl),
                  "  - OD-13：B 條件可在此補登，A 條件不能；正式實驗前宜預先登錄全部 k_i。UR 不可在 G2 排除（OD-19）。", ""]
    # ---- DRs
    L += ["## 3. 有議題的 DR", ""]
    if not dr_list:
        L += ["（無）", ""]
    for rid in dr_list:
        r = reqs.get(rid)
        if r is None:
            L += [f"### {rid}（不在受審提案中）"] + [_issue_line(i) for i in dr_issues[rid]] + [""]
            continue
        L += [f"### {rid}（狀態 `{r.get('status')}`）", f"- 文字（代理提案原文）：{_cell(r.get('requirement_text'))}",
              f"- 連結 UR：{'、'.join(r.get('linked_need_ids') or []) or '—'}", "", "**議題**"]
        L += [_issue_line(i) for i in dr_issues[rid]]
        for t in tags.get(rid, []):
            L.append(f"- 必備覆核標記（代理提案）：`{t.get('category')}` — {_cell(t.get('note'))}")
        for x in uncertain:
            if re.search(rf"\b{rid}\b", x):
                L.append(f"- 代理不確定事項（原文）：{_cell(x)}")
        rm = _relmap(r)
        mentioned = sorted({u for i in dr_issues[rid] if i["code"].startswith("SEMANTIC_QC_")
                            for u in UR_RX.findall(i["message"])})
        if mentioned:
            L.append("- QC 原文提及的關係格（自動擷取，僅供定位）：" + "、".join(
                f"{rid}×{u} 目前 {_strength((rm.get(u) or {}).get('strength'))}" for u in mentioned))
        L += ["", "**證據（DR 引用）**", ""] + _ev_table(r.get("evidence_ids") or [], evidence)
        L += ["", "**關係列（UR×此 DR）**", "", "| UR | 需求 | 強度 | 方向 |", "|---|---|---|---|"]
        for nid, n in by_need.items():
            cell = rm.get(nid)
            L.append(f"| {nid} | {_cell(n.get('text'))} | {_strength((cell or {}).get('strength'))}"
                     f"{'' if cell else '（無此格）'} | {_cell((cell or {}).get('direction'))} |")
        pairs = [k for k in roof if rid in k]
        if pairs:
            L += ["", "- 屋頂（代理提案）：" + "；".join(f"{a}~{b} `{roof[(a, b)].get('correlation') or NULL_TEXT}`"
                                                    f"（{roof[(a, b)].get('status')}）" for a, b in pairs)]
        L += ["", "可選：", _options(dr_issues[rid], request, excl), ""]
    # ---- cells
    L += ["## 4. 關係格", ""]
    if not cell_issues:
        L += ["（無）", ""]
    for (rid, nid), its in sorted(cell_issues.items()):
        r, n = reqs.get(rid, {}), by_need.get(nid, {})
        cur = _relmap(r).get(nid)
        L += [f"### {rid} × {nid}（目前 {_strength((cur or {}).get('strength'))}）"] + [_issue_line(i) for i in its]
        L += [f"- UR {nid}：{_cell(n.get('text'))}（{_classification(n) if n else '—'}）",
              f"- DR {rid}：{_cell(r.get('requirement_text'))}"]
        for x in uncertain:
            if re.search(rf"\b{rid}\b", x) and re.search(rf"\b{nid}\b", x):
                L.append(f"- 代理不確定事項（原文）：{_cell(x)}")
        L += ["", f"**{nid} 的證據**", ""] + _ev_table(n.get("evidence_ids") or [], evidence)
        L += ["", f"**{rid} 的證據**", ""] + _ev_table(r.get("evidence_ids") or [], evidence)
        L += ["", "可選：", _options(its, request, excl),
              "  - OD-6：負向影響不得以負數輸入主矩陣，只能記於屋頂或衝突。", ""]
    # ---- roof
    L += ["## 5. 屋頂相關", ""]
    if not roof_issues:
        L += ["（無）", ""]
    for k2, its in sorted(roof_issues.items()):
        rf = roof.get(k2, {})
        L += [f"### {k2[0]} ~ {k2[1]}（`{rf.get('correlation') or NULL_TEXT}`，狀態 `{rf.get('status')}`）"]
        L += [_issue_line(i) for i in its]
        L += [f"- 代理理由（原文）：{_cell(rf.get('rationale'))}",
              f"- {k2[0]}：{_cell(reqs.get(k2[0], {}).get('requirement_text'))}",
              f"- {k2[1]}：{_cell(reqs.get(k2[1], {}).get('requirement_text'))}", ""]
        L += _ev_table(rf.get("evidence_ids") or [], evidence)
        L += ["", "可選（屋頂為質性紀錄，不進入 h_j）：", _options(its, request, excl, set(roof)), ""]
    # ---- conflicts
    L += ["## 6. 代理回報的衝突", ""]
    if not groups["conflict"]:
        L += ["（無）", ""]
    for n_, c in enumerate(groups["conflict"], 1):
        obj = g1.conflict_object(c["message"])
        L += [f"### 衝突 {n_}（`{c['issue_id']}`，類型 `{obj['kind']}`，涉及 {'、'.join(obj['subjects']) or '—'}）",
              f"- 依證據標記歸類（僅供參考）：{g1.conflict_category(obj['evidence_ids'], evidence)}",
              f"- 代理描述（原文）：{_cell(obj['description'])}", ""]
        L += _ev_table(obj["evidence_ids"], evidence) + ["", "可選：", _options([c], request, excl), ""]
    # ---- QC
    L += ["## 7. 語意 QC 建議（advisory，原文）", ""]
    if not qc_issues:
        L.append("（無）")
    for i in qc_issues:
        L.append(f"- 主體 {i['subject']}：" + _issue_line(i)[2:])
    # ---- other
    L += ["", "## 8. 其他議題", ""]
    if not groups["other"]:
        L.append("（無）")
    for i in groups["other"]:
        L += [_issue_line(i), _options([i], request, excl)]
    L += ["", "## 9. 回覆方式", "",
          "依主體逐項回覆，例如：", "```",
          "URxx k=4（來源：…）", "DRxx: accept（REQUIREMENT_NEEDS_REVIEW）；理由 …",
          "DRxx: explicitly_not_evaluate；理由 …", "roof DRxx~DRyy: accept；理由 …", "衝突1: accept；理由 …", "```",
          "我只照你寫的內容轉錄成裁決紀錄（附原文與 SHA-256）；未決的議題會被引擎擋下，不會自動通過。"
          "`worksheet.provide_input_payload` 可直接作為 `decide --decision provide_input --payload` 的檔案內容；"
          "其餘欄位只是逐項記錄表，引擎不會直接讀取。", ""]
    template = {
        "request_id": request["request_id"], "gate_id": "G2", "requirements_version": ver,
        "note": "Worksheet only. provide_input_payload is accepted by the engine today; item_decisions record the "
                "person's per-item choice among the request's allowed decisions. A per-cell strength is recorded "
                "for the researcher; a stated strength or DR wording is applied only through the restricted targeted "
                "G2 revision (E-1, engine 0.4.0, docs/G2_ADJUDICATION.md §3). null is not evaluated, never 0.",
        "provide_input_payload": {"importance_records": [
            {"need_id": u, "score": None, "source_or_protocol": "", "provenance": "human_entry"}
            for u in sorted(imp_missing) if imp_missing[u]["code"] in ("IMPORTANCE_MISSING", "IMPORTANCE_AI_ABSTAIN")],
            **({"importance_review": [
                {"need_id": u, "action": None, "score": None, "note": ""}
                for u in sorted(imp_missing) if imp_missing[u]["code"] in REVIEWABLE]}
               if any(i["code"] in REVIEWABLE for i in groups["importance"]) else {})},
        "item_decisions": {
            "requirements": [{"requirement_id": d, "issue_ids": [i["issue_id"] for i in dr_issues[d]],
                              "decision": None, "rationale": ""} for d in dr_list],
            "relations": [{"requirement_id": a, "need_id": b, "issue_ids": [i["issue_id"] for i in its],
                           "current_strength": (_relmap(reqs.get(a, {})).get(b) or {}).get("strength"),
                           "strength": None, "decision": None, "rationale": ""}
                          for (a, b), its in sorted(cell_issues.items())],
            "roof": [{"requirement_a": a, "requirement_b": b, "issue_ids": [i["issue_id"] for i in its],
                      "decision": None, "rationale": ""} for (a, b), its in sorted(roof_issues.items())],
            "conflicts": [{"issue_id": c["issue_id"], "decision": None, "rationale": ""} for c in groups["conflict"]],
            "other_issues": [{"issue_id": i["issue_id"], "decision": None, "rationale": ""} for i in groups["other"]]},
        "item_groups": groups_json,
        "dr_central": dr_review.worksheet_summary(dcentral),
        "allowed_decisions": request["allowed_decisions"]}
    return "\n".join(L), template


def render_ur_removal(run, request: dict) -> tuple[str, dict]:
    """Report + template for an open RD-OD19 'ur_removal' G1 request (engine 0.4.3).
    Lists the G1-approved URs that may be removed; proposes nothing."""
    v = run.ctx.memory.view("human")
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    base = request["base_ref"]
    needs = {n["need_id"]: n for n in v.get(base["key"], base["version"])["needs"]}
    L = [f"# G1 移除 UR（RD-OD19）— {run.ctx.case_id}", "",
         f"- 請求：`{request['request_id']}`（自 {request['returned_from']} 退回，原請求 `{request['adjudication_of']}`）",
         f"- 基準：`{base['key']}` v{base['version']}（G1 核准）；可用裁決：{', '.join(request['allowed_decisions'])}",
         "- 只接受 `exclude`（至少一項）；其他 UR 一律不變，G1 不重產。G1 重檢通過後，Stage 2 只刪被移除 UR 的關係欄"
         "（RD-OD19a），不再連結任何 UR 的 DR 會在 G2 交人決定，不自動刪除。", "- 本報告不建議移除任何 UR。", "",
         "## 可移除的 UR（G1 核准）", ""]
    for nid in request["removable_need_ids"]:
        n = needs.get(nid, {})
        L += [f"### {nid}：{_cell(n.get('text'))}",
              f"- 雙層分類：{n.get('experience_level')}／{n.get('design_category')}；狀態 `{n.get('status')}`"]
        L += _ev_table(n.get("evidence_ids") or [], evidence) + [""]
    template = {"request_id": request["request_id"], "note": "Fill needs with exclude decisions only; "
                "removable_need_ids is for reference. Nothing is pre-selected.",
                "removable_need_ids": list(request["removable_need_ids"]),
                "payload": {"g1_adjudication": {"needs": []}}}
    return "\n".join(L), template
