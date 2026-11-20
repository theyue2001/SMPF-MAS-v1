"""Proposed G4 release criteria G4-RC-0.1 (engine 0.9.4; PROPOSED, NOT BINDING).

The analysis status a deliverable shows is still computed by integrity.analysis_status (the current rule: every
unresolved review item keeps a result partial). This module only shows, next to it, what the proposed criteria would
say, so that the researcher can decide whether to adopt them. It never changes a status, a gate rule or a threshold.

The proposal separates analytical validity (blocks a complete result) from design validation (stays visible, does
not block the analysis, but blocks any claim that the product has been validated):

  analytical validity                                          design validation / specification (do not block)
  RC1 no confirmed error                                       RC8 design assumptions awaiting prototype validation,
  RC2 every number reproducible with the pinned formulas           each listed with provenance, evidence /
  RC3 every active UR answered; coverage labels match the          counter-evidence and a verification plan
      recorded gaps                                            RC9 specification values the design team still owes
  RC4 no open doubt on a human judgment that enters a number       (none of them used by r, k or SOC)
      (or on any other analytical item)
  RC5 every partially answered UR has a documented gap and a
      researcher disposition
  RC6 mandatory design-risk reviews done by named people on the
      design specification (product validation comes later)
  RC7 the design team's method decision is recorded
"""
from __future__ import annotations

VERSION = "G4-RC-0.1"
STATUS = "proposed"
CRITERIA = (
    ("RC1", "analytical_validity", True, "無確認錯誤：完整性檢核與議題登錄的紅字皆為 0"),
    ("RC2", "analytical_validity", True, "計算可重現：以釘選模組重算 h、Q、S、M、P 一致，三種排序俱在"),
    ("RC3", "analytical_validity", True, "每個有效 UR 至少有一個有效 DR 回應，且覆蓋標示與已記錄缺口一致"),
    ("RC4", "analytical_validity", True, "進入計算的人工判斷（r、k、SOC）與其他分析議題沒有未決質疑"),
    ("RC5", "analytical_validity", True, "每個部分回應的 UR 都有文件化缺口與研究者處置"),
    ("RC6", "analytical_validity", True, "強制設計風險覆核（安全、隱私、無障礙）已由具名人員對設計規格完成並記錄"),
    ("RC7", "analytical_validity", True, "G4 設計團隊方法決策已記錄"),
    ("RC8", "design_validation", False, "待原型驗證的設計假設逐項可見：來源、假設、證據／反證、驗證計畫；不自動關閉"),
    ("RC9", "design_specification", False, "設計團隊待定的規格值列出決定者；不影響已算出的 r、k、SOC"),
)
GROUP_ZH = {"analytical_validity": "分析效度（阻擋完整結果）",
            "design_validation": "設計驗證（不阻擋分析；阻擋「產品已驗證」的宣稱）",
            "design_specification": "設計規格待定（不阻擋分析）"}
CALC = ("IC_CALC_MISMATCH", "IC_CALC_MODULE_CHANGED", "IC_UNASSESSED_DR_RANKED", "CALC_ERROR")
RC3_CODES = ("IC_UR_UNADDRESSED", "IC_COVERAGE_RECHECK", "IC_COVERAGE_UNCERTAIN", "UR_UNADDRESSED_AFTER_DR_CHANGE",
             "TRACE_UR_NOT_ADDRESSED", "COVERAGE_GAP_AFTER_EXCLUSION", "COVERAGE_RECHECK_REQUIRED")
RC5_CODES = ("IC_UR_PARTIAL", "COVERAGE_GAP", "COVERAGE_ASPECT_GAP")


def criterion_of(it: dict) -> str:
    tri = it.get("triage") or {}
    if it.get("blocking"):
        return "RC1"
    if tri.get("release_criterion"):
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


def is_open(it: dict) -> bool:
    """Unresolved, or an accepted item that a post-run review links to a researcher decision that is still open."""
    return it["status"] == "unresolved" or bool(it.get("triage") and it.get("marker"))


def evaluate(integrity: dict, registry: dict, review: dict | None = None, analysis: dict | None = None) -> dict:
    per = {c[0]: [] for c in CRITERIA}
    for it in registry["items"]:
        if is_open(it):
            per[criterion_of(it)].append(it)
    calc = [f for f in integrity["findings"] if f["code"] in CALC]
    rows = []
    for cid, group, blocking, text in CRITERIA:
        items = per[cid]
        if cid == "RC1":
            ok = registry["open_red"] == 0 and integrity["counts"]["red"] == 0
        elif cid == "RC2":
            ok = not calc and not items
        elif cid == "RC7":
            ok = bool((analysis or {}).get("decided", True))
        elif cid == "RC8":
            ok = all((i.get("triage") or {}).get("verification_plan") for i in items)
        elif cid == "RC9":
            ok = all((i.get("triage") or {}).get("decision_id") for i in items)  # listed with who decides
        else:
            ok = not items
        status = "pass" if ok else "fail"
        if not blocking and ok:
            status = "visible" if items else "pass"
        rows.append({"id": cid, "group": group, "group_zh": GROUP_ZH[group], "blocks_complete": blocking,
                     "text_zh": text, "status": status, "open_items": [i["issue_id"] for i in items],
                     "open_count": len(items) + (len(calc) if cid == "RC2" else 0)})
    failed_blocking = [r["id"] for r in rows if r["blocks_complete"] and r["status"] == "fail"]
    failed_visibility = [r["id"] for r in rows if not r["blocks_complete"] and r["status"] == "fail"]
    if "RC1" in failed_blocking or not (analysis or {}).get("completed", True):
        would = "blocked_diagnostic"
    elif failed_blocking or failed_visibility:
        would = "partial"
    else:
        would = "complete"
    return {"version": VERSION, "status": STATUS, "binding": False, "criteria": rows,
            "would_be_status": would, "failed": failed_blocking + failed_visibility,
            "design_validation_open": len(per["RC8"]), "specification_open": len(per["RC9"]),
            "note": "提案中的 G4 發布準則（未授權、不具約束力）；交付檔的分析狀態仍依現行規則。"}
