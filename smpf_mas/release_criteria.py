"""G4 release criteria G4-RC-0.2 (engine 0.9.5, development; not ratified as a method rule).

Without a recorded adoption the analysis status of a deliverable is the current rule (integrity.analysis_status:
every unresolved review item keeps a result partial) and this module only shows, next to it, what the criteria would
say. The criteria become BINDING for a run only when the researcher's decision PRR-D14 adopting this exact version is
recorded through the post-run decision submission (post_run_correction decision_record, own reviewer id, verified).
They never change a formula, a threshold, a ranking or a recorded gate decision.

Three layers are kept apart:

  A. analysis completeness (blocks "開發試行分析完成")
     RC1 no confirmed error (deterministic check and the shared registry)
     RC2 every number reproducible with the pinned formulas, three rankings present
     RC3 every active UR answered by an active DR; coverage labels agree with the recorded gaps
     RC4 no open doubt on a human judgment that enters a number; every researcher decision owed is decided
     RC5 every partially answered UR has a documented gap and a researcher disposition
     RC6 every mandatory design-risk review submitted by a named, independent reviewer with outcome approved /
         approved_with_conditions, and every risk-bound specification item settled inside that review
     RC7 the design team's method decision is recorded
  B. prototype validation (visible; never blocks the analysis; blocks any claim that the product or design works)
     RC8  design assumptions awaiting prototype validation, each with provenance, evidence / counter-evidence (a
          counter-evidenced one names its recorded risk and mitigation status) and a verification plan
     RC9  (L4) every design-team specification item, each with its decision-maker and timing (or the mandatory review
          that settles it); none of them is used by r, k or SOC
     RC10 (L5) every condition of a passed mandatory review, with owner and due point; a safety condition is due before
          the prototype is built or before any participant tests it; never closed automatically
  C. formal research evaluation (out of scope here): real data, formal weights and anchors, the A/B comparison.

Fixes over the 0.1 proposal: L1 a recorded 'revise_dr' / 'not_acceptable' never closes a review (issue_registry); L2 an
item still waiting for a researcher decision never sits in RC8 / RC9; L3 counter-evidence needs the recorded risk; L4
all design-team specification items are listed; L5 review conditions are tracked.
"""
from __future__ import annotations

VERSION = "G4-RC-0.2"
STATUS = "proposed"
CRITERIA = (
    ("RC1", "analytical_validity", True, "無確認錯誤：完整性檢核與議題登錄的紅字皆為 0"),
    ("RC2", "analytical_validity", True, "計算可重現：以釘選模組重算 h、Q、S、M、P 一致，三種排序俱在"),
    ("RC3", "analytical_validity", True, "每個有效 UR 至少有一個有效 DR 回應，且覆蓋標示與已記錄缺口一致"),
    ("RC4", "analytical_validity", True, "進入計算的人工判斷（r、k、SOC）與其他分析議題沒有未決質疑；待研究者決定的事項已決定"),
    ("RC5", "analytical_validity", True, "每個部分回應的 UR 都有文件化缺口與研究者處置"),
    ("RC6", "analytical_validity", True, "強制設計風險覆核由具名且獨立的覆核者經提交機制完成，結果為通過或附條件通過；"
                                         "風險相關規格已在覆核內決定或列為條件"),
    ("RC7", "analytical_validity", True, "G4 設計團隊方法決策已記錄"),
    ("RC8", "design_validation", False, "待原型驗證的設計假設逐項可見：來源、假設、證據／反證、驗證計畫；有反證者須連到已記錄的風險與緩解狀態；不自動關閉"),
    ("RC9", "design_specification", False, "設計團隊待定的規格逐項列出決定者與時機（或負責決定的強制覆核）；不影響已算出的 r、k、SOC"),
    ("RC10", "design_validation", False, "強制覆核的條件逐項追蹤負責人與期限；安全相關條件須在原型建置前或受測者參與前完成；不自動關閉"),
)
GROUP_ZH = {"analytical_validity": "A 分析完整性（阻擋「開發試行分析完成」）",
            "design_validation": "B 原型驗證（不阻擋分析；阻擋「產品已驗證」的宣稱）",
            "design_specification": "B 待定規格（不阻擋分析；原型實作前須決定）"}
LAYER_C_ZH = "C 正式研究評估（不在本準則範圍）"
CALC = ("IC_CALC_MISMATCH", "IC_CALC_MODULE_CHANGED", "IC_UNASSESSED_DR_RANKED", "CALC_ERROR")
RC3_CODES = ("IC_UR_UNADDRESSED", "IC_COVERAGE_RECHECK", "IC_COVERAGE_UNCERTAIN", "UR_UNADDRESSED_AFTER_DR_CHANGE",
             "TRACE_UR_NOT_ADDRESSED", "COVERAGE_GAP_AFTER_EXCLUSION", "COVERAGE_RECHECK_REQUIRED")
RC5_CODES = ("IC_UR_PARTIAL", "COVERAGE_GAP", "COVERAGE_ASPECT_GAP")
STATUS_ZH = {"complete": "開發試行分析完成", "partial": "部分結果", "blocked_diagnostic": "封鎖／診斷結果"}
# 0.9.6: the short reason an issue sits under a criterion (the "blocks analysis completion" field of both files)
RC_SHORT_ZH = {"RC1": "確認錯誤", "RC2": "計算不一致", "RC3": "UR 覆蓋未確認", "RC4": "待研究者決定或分析質疑未決",
               "RC5": "部分回應缺研究者處置", "RC6": "強制覆核未完成", "RC7": "G4 方法決策未記錄",
               "RC8": "待原型驗證的設計假設", "RC9": "待定規格（設計團隊）", "RC10": "覆核條件（原型階段追蹤）"}
# what makes an item of a non-blocking criterion fail its visibility requirement (and so hold the analysis back)
RC_DEFICIENT_ZH = {"RC8": "缺驗證計畫或反證的風險紀錄", "RC9": "缺決定者或時機", "RC10": "條件缺負責人或期限"}
SPEC_STATE_ZH = {"resolved_in_review": "已於強制覆核內決定", "condition_in_review": "已列為強制覆核條件",
                 "awaiting_review": "待強制覆核決定", "listed": "待設計團隊決定（已列決定者與時機）",
                 "unlisted": "未列決定者與時機"}


def criterion_of(it: dict) -> str:
    tri = it.get("triage") or {}
    if it.get("blocking"):
        return "RC1"
    if tri.get("triage") == "pending_specification":
        return "RC9"
    if tri.get("release_criterion"):
        # L2: a decision the researcher still owes never passes as merely 'visible'
        if (it.get("status") == "unresolved" and tri.get("triage") == "researcher_decision"
                and tri["release_criterion"] in ("RC8", "RC9", "RC10")):
            return "RC4"
        return tri["release_criterion"]
    code, fk = it["code"], it.get("field_key") or "entity"
    if code in CALC:
        return "RC2"
    if code in RC3_CODES:
        return "RC3"
    if code in RC5_CODES:
        return "RC5"
    if code == "MANDATORY_REVIEW_PENDING":
        return "RC6"
    if code == "IC_DESIGN_ASSUMPTION_UNCONFIRMED" and tri.get("triage") in (None, "design_assumption"):
        return "RC8"
    if fk.startswith("spec:"):
        return "RC9"
    return "RC4"


def _risk_named(it: dict) -> bool:
    """L3: an assumption with counter-evidence is a known risk; it may wait for the prototype only when the risk it
    belongs to and the status of its mitigation are recorded."""
    det = (it.get("current_integrity") or {}).get("detail") or {}
    return not det.get("counter_evidence_ids") or bool(det.get("risk_ref") and det.get("mitigation_effectiveness"))


def is_open(it: dict) -> bool:
    """Unresolved, or an accepted item that a post-run review links to a decision or specification still open."""
    return it["status"] == "unresolved" or bool(it.get("triage") and it.get("marker"))


# ------------------------------------------------------------------------------------------------ context (L4, L5, RC6)
def context_from_view(view, review: dict | None = None) -> dict:
    """Everything beyond the registry the criteria read, all from the run's Shared Memory: the design-team
    specification items of the current approved G2 output, the researcher's recorded decisions and the mandatory
    review results their named reviewers submitted. The review file only adds which specification items its records
    bind to a review."""
    from . import post_run_correction as prc
    from .views import current_approval
    ops = prc.applied_ops(view)
    ap2 = current_approval(view, "G2")
    env2 = view.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) if ap2 else {}
    bound = {}
    for r in (review or {}).get("mandatory_reviews") or []:
        for item in r.get("bound_spec_items") or []:
            bound[(r["requirement_id"], item)] = r["review_id"]
    return {"specs": prc.design_team_specs(env2 or {}), "decisions": prc.recorded_decisions(ops),
            "reviews": prc.recorded_reviews(ops), "bound": bound,
            "researchers": sorted({o["reviewer_id"] for o in ops if o["type"] != "mandatory_review_result"
                                   and o.get("reviewer_id")}),
            "mr_ids": [r["review_id"] for r in (review or {}).get("mandatory_reviews") or []]}


def adoption(ctx: dict | None) -> dict | None:
    """The recorded researcher decision adopting this version (PRR-D14), or None."""
    d = ((ctx or {}).get("decisions") or {}).get("PRR-D14")
    return d if d and d.get("adopt") == VERSION else None


def spec_register(ctx: dict | None) -> list[dict]:
    """L4: one row per design-team specification item, with its decision-maker and timing from the adopted register,
    or the mandatory review that must settle it, and what that review recorded."""
    from .post_run_correction import TIMING_ZH
    from .post_run_review import MR_CLOSING_OUTCOMES
    if not ctx:
        return []
    reg_rows = {}
    for d in (ctx.get("decisions") or {}).values():
        for r in d.get("spec_register") or []:
            reg_rows[(r["requirement_id"], r["item"])] = {**r, "decision_ref": f"{d['decision_ref']}#{d['op_id']}"}
    out = []
    for s in ctx.get("specs") or []:
        k = (s["requirement_id"], s["item"])
        r = reg_rows.get(k) or {}
        mr_id = r.get("resolve_in") or ctx["bound"].get(k)
        res = (ctx.get("reviews") or {}).get(mr_id) if mr_id else None
        closed = bool(res) and res.get("outcome") in MR_CLOSING_OUTCOMES
        rec = next((x for x in ((res or {}).get("set") or {}).get("spec_resolutions") or [] if x.get("item") == s["item"]),
                   None) if closed else None
        if mr_id and rec:
            state = "resolved_in_review" if rec["resolution"] == "decided" else "condition_in_review"
        elif mr_id:
            state = "awaiting_review"
        elif r.get("decision_maker") and r.get("timing"):
            state = "listed"
        else:
            state = "unlisted"
        out.append({"id": f"SPEC:{s['requirement_id']}:{s['item']}", "requirement_id": s["requirement_id"],
                    "item": s["item"], "value": s.get("value"), "decision_maker": r.get("decision_maker"),
                    "timing": r.get("timing"), "timing_zh": TIMING_ZH.get(r.get("timing"), r.get("timing")),
                    "resolve_in": mr_id, "resolution": rec, "state": state, "state_zh": SPEC_STATE_ZH[state],
                    "note": r.get("note"), "decision_ref": r.get("decision_ref")})
    return out


def review_conditions(ctx: dict | None) -> list[dict]:
    """L5: every condition of every passed mandatory review (submitted by its named reviewer)."""
    from .post_run_correction import TIMING_ZH
    from .post_run_review import MR_CLOSING_OUTCOMES
    out = []
    for rid, op in sorted(((ctx or {}).get("reviews") or {}).items()):
        if op.get("outcome") not in MR_CLOSING_OUTCOMES:
            continue
        for c in (op.get("set") or {}).get("conditions") or []:
            out.append({"id": f"{rid}:{c.get('id')}", "review_id": rid, "condition_id": c.get("id"), "text": c.get("text"),
                        "owner": c.get("owner"), "due": c.get("due"), "due_zh": TIMING_ZH.get(c.get("due"), c.get("due")),
                        "safety": "safety" in (op.get("categories") or []),
                        "status_zh": "未完成（原型階段追蹤；不自動關閉）",
                        "reviewer": f"{op.get('reviewer_role')} {op.get('reviewer_id')}"})
    return out


def _review_problems(ctx: dict | None) -> list[str]:
    """RC6 beyond the registry: a review submitted by someone who also submitted the researcher's decisions is not
    independent; a risk-bound specification item must be settled inside its passed review."""
    out = []
    if not ctx:
        return out
    for rid, op in sorted((ctx.get("reviews") or {}).items()):
        if op.get("reviewer_id") in (ctx.get("researchers") or []):
            out.append(f"{rid}:NOT_INDEPENDENT")
    for row in spec_register(ctx):
        if row["state"] == "awaiting_review" and row["resolve_in"] in (ctx.get("reviews") or {}):
            out.append(f"{row['id']}:NOT_SETTLED_IN_REVIEW")
    return out


# ------------------------------------------------------------------------------------------------ evaluation
def evaluate(integrity: dict, registry: dict, review=None, analysis: dict | None = None, ctx: dict | None = None,
             data: str = "development_test") -> dict:
    per = {c[0]: [] for c in CRITERIA}
    for it in registry["items"]:
        if is_open(it):
            per[criterion_of(it)].append(it)
    calc = [f for f in integrity["findings"] if f["code"] in CALC]
    specs = spec_register(ctx)
    conds = review_conditions(ctx)
    rp = _review_problems(ctx)
    awaiting = [s for s in specs if s["state"] == "awaiting_review"]
    rows = []
    for cid, group, blocking, text in CRITERIA:
        items = [i["issue_id"] for i in per[cid]]
        deficient = None  # non-blocking criteria: the items that fail its visibility requirement
        if cid == "RC1":
            ok = registry["open_red"] == 0 and integrity["counts"]["red"] == 0
        elif cid == "RC2":
            ok = not calc and not items
        elif cid == "RC6":
            items = items + rp + [s["id"] for s in awaiting if s["id"] + ":NOT_SETTLED_IN_REVIEW" not in rp]
            ok = not items
        elif cid == "RC7":
            ok = bool((analysis or {}).get("decided", True))
        elif cid == "RC8":
            deficient = [i["issue_id"] for i in per[cid]
                         if not ((i.get("triage") or {}).get("verification_plan") and _risk_named(i))]
            ok = not deficient
        elif cid == "RC9":
            seen = {f"SPEC:{i['subject']}:{(i.get('field_key') or '')[5:]}" for i in per[cid]
                    if (i.get("field_key") or "").startswith("spec:")}
            pend = [s for s in specs if s["state"] in ("listed", "unlisted") and s["id"] not in seen]
            items = items + [s["id"] for s in pend]
            deficient = [i["issue_id"] for i in per[cid] if not (i.get("triage") or {}).get("decision_id")] + (
                [s["id"] for s in specs if s["state"] == "unlisted"] if ctx else [])
            ok = not deficient
        elif cid == "RC10":
            items = [c["id"] for c in conds]
            deficient = [c["id"] for c in conds if not (c["owner"] and c["due"])]
            ok = not deficient
        else:
            ok = not items
        status = "pass" if ok else "fail"
        if not blocking and ok:
            status = "visible" if items else "pass"
        rows.append({"id": cid, "group": group, "group_zh": GROUP_ZH[group], "blocks_complete": blocking,
                     "text_zh": text, "status": status, "open_items": items,
                     "deficient_items": items if blocking and status == "fail" else (deficient or []),
                     "open_count": len(items) + (len(calc) if cid == "RC2" else 0)})
    failed_blocking = [r["id"] for r in rows if r["blocks_complete"] and r["status"] == "fail"]
    failed_visibility = [r["id"] for r in rows if not r["blocks_complete"] and r["status"] == "fail"]
    if "RC1" in failed_blocking or not (analysis or {}).get("completed", True):
        would = "blocked_diagnostic"
    elif failed_blocking or failed_visibility:
        would = "partial"
    else:
        would = "complete"
    adopted = adoption(ctx)
    n8 = len(per["RC8"])
    layers = {
        "A": {"label_zh": GROUP_ZH["analytical_validity"], "status": would, "status_zh": STATUS_ZH[would],
              "failed": failed_blocking + failed_visibility},
        "B": {"label_zh": "B 原型驗證與待定規格（不阻擋分析）",
              "hypotheses": n8, "specs_pending": sum(1 for s in specs if s["state"] in ("listed", "unlisted")),
              "specs_in_review": len(awaiting), "conditions": len(conds),
              "status_zh": f"未開始：設計假設 {n8} 項、待定規格 "
                           f"{sum(1 for s in specs if s['state'] in ('listed', 'unlisted'))} 項、覆核條件 {len(conds)} 項；"
                           "完成前不得宣稱產品已驗證或設計有效"},
        "C": {"label_zh": LAYER_C_ZH,
              "status_zh": "不適用：開發測試資料（模擬），不得作為正式研究結論" if data != "formal_evaluation"
              else "正式評估資料；正式結論另依評估協定"}}
    return {"version": VERSION, "status": "adopted" if adopted else STATUS, "binding": bool(adopted),
            "adopted_by": (f"{adopted['reviewer_role']} {adopted['reviewer_id']}（{adopted['decision_ref']}#"
                           f"{adopted['op_id']}，{str(adopted.get('decided_at'))[:10]}）") if adopted else None,
            "criteria": rows, "would_be_status": would, "failed": failed_blocking + failed_visibility,
            "design_validation_open": n8, "specification_open": len([s for s in specs if s["state"] != "resolved_in_review"]),
            "spec_register": specs, "conditions": conds, "layers": layers,
            # 0.9.6: the criterion each open registry item is held under (the "blocks analysis completion" field)
            "issue_criterion": {i["issue_id"]: cid for cid, its in per.items() for i in its},
            "note": (f"{VERSION} 已由研究者決定 PRR-D14 採用（經提交機制記錄）；分析狀態依本準則判定。" if adopted else
                     f"{VERSION} 尚未經提交機制採用（不具約束力）；交付檔的分析狀態仍依現行規則。")}
