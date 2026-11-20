"""Post-run review layer (engine 0.9.3, development; not ratified).

A completed run's deliverables are a report of one analysis state. After the run, a reviewer (here: Claude Code
drafting for the researcher) may classify the open issues, prepare the mandatory safety / privacy / accessibility
review records and re-assess partially addressed URs. That work is kept in ONE file next to the run,
`post_run_review.json`, and never in Shared Memory: the stage outputs, gate reports, approvals, human decisions,
formulas and numbers stay exactly as the run recorded them.

What the file can do in the reports:
  * classify a registry item as a confirmed error (red), a legitimate but unvalidated design assumption (yellow) or a
    decision that needs the researcher (yellow), name the specific field and link it to a decision row
  * add a review-found item (for example two fields of one output that contradict each other)
  * add one pending record per mandatory review (never approved by the file's author; a completed review needs the
    reviewer's id, role, time and outcome)
  * carry the researcher decision table and the UR re-assessment shown in both deliverables

What it can never do: close, waive or approve an issue; change a UR, DR, relation, importance, SOC rating, weight,
formula, ranking or gate decision. The file's hash is part of the revision identity, so a reviewed report is a new
revision of the same run, and the original run directory is left untouched (reviews are applied to a copy).
"""
from __future__ import annotations

import json
from pathlib import Path

from .util import sha256_obj

FILE_NAME = "post_run_review.json"
SCHEMA = "smpf-post-run-review-0.1"
TRIAGE = ("confirmed_error", "design_assumption", "researcher_decision")
TRIAGE_ZH = {"confirmed_error": "確認錯誤", "design_assumption": "未證實設計假設（合理，待驗證）",
             "researcher_decision": "待研究者決定"}
MR_STATUS = ("pending", "completed")
MR_STATUS_ZH = {"pending": "待覆核（紀錄已備妥，未核准）", "completed": "已完成覆核"}
MANDATORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "regulatory": "法規"}
# 0.9.4: the proposed G4 release criteria an entry belongs to (release_criteria.py; proposed, not binding)
RELEASE_CRITERIA = ("RC1", "RC2", "RC3", "RC4", "RC5", "RC6", "RC7", "RC8", "RC9")
PV_STATUS = ("not_started", "planned", "in_progress", "completed")
PV_STATUS_ZH = {"not_started": "未開始（原型階段才做）", "planned": "已規劃", "in_progress": "進行中", "completed": "已完成"}


class ReviewFileError(ValueError):
    pass


def load(run_dir) -> dict | None:
    """The run's post-run review, validated; None when the run has none (the original run never has one)."""
    path = Path(run_dir) / FILE_NAME
    if not path.exists():
        return None
    return load_path(path)


def load_path(path) -> dict:
    """A review file at any path (0.9.4: a draft for a preview), validated, with its hash."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    validate(data)
    data["_sha256"] = sha256_obj({k: v for k, v in data.items() if not k.startswith("_")})
    return data


def validate(d: dict) -> None:
    errs = []
    if d.get("schema") != SCHEMA:
        errs.append(f"schema must be {SCHEMA}")
    for k in ("review_id", "prepared_at", "prepared_by", "base"):
        if not d.get(k):
            errs.append(f"missing {k}")
    decisions = {x.get("decision_id") for x in d.get("decisions") or []}
    for i, t in enumerate(d.get("issue_triage") or []):
        if t.get("triage") not in TRIAGE:
            errs.append(f"issue_triage[{i}].triage must be one of {TRIAGE}")
        if not isinstance(t.get("match"), dict) or not t["match"]:
            errs.append(f"issue_triage[{i}].match missing")
        if t.get("decision_id") and t["decision_id"] not in decisions:
            errs.append(f"issue_triage[{i}].decision_id {t['decision_id']} not in decisions")
        if t.get("release_criterion") and t["release_criterion"] not in RELEASE_CRITERIA:
            errs.append(f"issue_triage[{i}].release_criterion must be one of {RELEASE_CRITERIA}")
        c = t.get("correction")
        if c is not None:  # 0.9.4: what the entry becomes once a recorded, verified correction holds
            if not isinstance(c, dict) or not c.get("op_id"):
                errs.append(f"issue_triage[{i}].correction needs op_id")
            elif c.get("after") is not None and (c["after"].get("triage") not in TRIAGE):
                errs.append(f"issue_triage[{i}].correction.after.triage must be one of {TRIAGE}")
            elif c.get("after") and c["after"].get("decision_id") and c["after"]["decision_id"] not in decisions:
                errs.append(f"issue_triage[{i}].correction.after.decision_id not in decisions")
        if t.get("triage") == "design_assumption" and t.get("verification_plan") is not None:
            vp = t["verification_plan"]
            for k in ("method", "measure", "threshold_owner", "timing"):
                if not vp.get(k):
                    errs.append(f"issue_triage[{i}].verification_plan.{k} missing")
    for i, t in enumerate(d.get("added_items") or []):
        for k in ("key", "code", "gate", "subject", "triage", "finding"):
            if not t.get(k):
                errs.append(f"added_items[{i}].{k} missing")
        if t.get("triage") not in TRIAGE:
            errs.append(f"added_items[{i}].triage must be one of {TRIAGE}")
    for i, r in enumerate(d.get("mandatory_reviews") or []):
        if r.get("status") not in MR_STATUS:
            errs.append(f"mandatory_reviews[{i}].status must be one of {MR_STATUS}")
        if r.get("status") == "completed":
            # a completed review is a person's decision: who, in which role, when, with what outcome
            for k in ("reviewer_id", "reviewer_role", "reviewed_at", "outcome"):
                if not r.get(k):
                    errs.append(f"mandatory_reviews[{i}] is completed but {k} is missing")
            if (r.get("reviewer_role") or "").startswith("claude"):
                errs.append(f"mandatory_reviews[{i}]: a review cannot be completed by the drafting assistant")
        pv = r.get("product_validation")  # 0.9.4: validating the implemented product is a separate, later step
        if pv is not None:
            if pv.get("status") not in PV_STATUS:
                errs.append(f"mandatory_reviews[{i}].product_validation.status must be one of {PV_STATUS}")
            if pv.get("status") == "completed" and not (pv.get("validated_by") and pv.get("evidence_ref")):
                errs.append(f"mandatory_reviews[{i}].product_validation completed needs validated_by and evidence_ref")
    if errs:
        raise ReviewFileError("; ".join(errs))


def field_of(t: dict) -> str | None:
    return t.get("field_key")


def triage_view(t: dict, review: dict) -> dict:
    return {"triage": t["triage"], "triage_zh": TRIAGE_ZH[t["triage"]], "field": t.get("field"),
            "finding": t.get("finding"), "evidence": t.get("evidence") or [], "proposed_action": t.get("proposed_action"),
            "decision_id": t.get("decision_id"), "coverage_impact": t.get("coverage_impact"),
            "verification_plan": t.get("verification_plan"), "release_criterion": t.get("release_criterion"),
            "source": f"post-run review {review['review_id']} ({review['prepared_by'].get('role')})"}


def blocks_text(items: list) -> str:
    """Whether the linked registry items block a complete result under the current rules (computed, not typed)."""
    if any(i["blocking"] for i in items):
        return "是（確認錯誤 → 封鎖／診斷結果）"
    if any(i["status"] == "unresolved" for i in items):
        return "是（未解決 → 部分結果）"
    if any(i["status"] == "approved_exception" and i["marker"] for i in items):
        return "否（現行規則：已核准例外，條件仍在）"
    return "—（規則確認，無直接議題）" if not items else "否"


def decision_rows(review: dict, registry: dict) -> list:
    out = []
    for d in review.get("decisions") or []:
        linked = [i for i in registry["items"] if (i.get("triage") or {}).get("decision_id") == d["decision_id"]]
        out.append({**d, "linked_issue_ids": [i["issue_id"] for i in linked], "blocks": blocks_text(linked),
                    "status": "open"})
    return out


# ----------------------------------------------------------------------------------------------- historical audit
def historical_audit(registry: dict) -> dict:
    """Read-only audit of approved exceptions and unverified closures (counted from the shared registry). Nothing is
    re-classified here: the point is to show that neither category is a verified repair."""
    items = registry["items"]
    by = {}
    for it in items:
        by.setdefault(it["status"], []).append(it)
    ae, cu, rv = by.get("approved_exception", []), by.get("closure_unverified", []), by.get("resolved_verified", [])

    def count(xs, key):
        out = {}
        for x in xs:
            out[key(x)] = out.get(key(x), 0) + 1
        return dict(sorted(out.items(), key=lambda kv: (-kv[1], str(kv[0]))))

    batches = {}
    for it in ae:
        last = next((h for h in reversed(it["human_decisions"]) if h["decision"] == "accept"), None)
        if last:
            batches.setdefault(last["request_id"], []).append(it["issue_id"])
    envelope = [it for it in rv if not it["affected"]]
    cu_reason = count(cu, lambda x: ("subject_removed" if x["status_reason"].startswith("subject removed") else
                                     "content_unchanged" if "did not change" in x["status_reason"] else
                                     "changed_without_request"))
    return {
        "approved_exception": {
            "count": len(ae), "by_gate": count(ae, lambda x: x["gate"]), "by_code": count(ae, lambda x: x["code"]),
            "batch_accepts": {k: len(v) for k, v in batches.items()},
            "condition_still_detected": sum(1 for x in ae if x["current_integrity"]),
            "linked_to_open_decision": sum(1 for x in ae if x.get("triage")),
            "statement": "核准的非阻擋例外＝研究者明確接受為已知限制，不是修正；條件仍在者以黃底標在該欄位。"},
        "closure_unverified": {
            "count": len(cu), "by_gate": count(cu, lambda x: x["gate"]), "by_reason": cu_reason,
            "red_class_history": sum(1 for x in cu if x["class"] == "red"),
            "statement": "不再出現但修正未證實＝後續檢核沒再報，但沒有文件化的修正；不算已修正，也不標紅黃。"},
        "resolved_verified": {
            "count": len(rv), "envelope_level": [x["issue_id"] for x in envelope],
            "statement": "已修正並驗證＝有修正請求、內容改變、同一 Gate 重檢與目前檢核都不再發現。"
                         f"其中 {len(envelope)} 項的前後比對是整份輸出層級（不是單一欄位）。"},
        "reported_as_repair": {
            "statement": "兩份交付檔的議題狀態都取自同一份登錄的四種狀態；匯出檢查 REPAIR_LABELS 逐列核對核准例外與"
                         "未證實結案沒有被寫成已修正。"},
    }


# ----------------------------------------------------------------------------------------- 0.9.4 hypothesis register
def hypothesis_rows(registry: dict, details: dict, g2_ref: dict | None = None) -> list[dict]:
    """Every design assumption that is not 'supported', taken from the current integrity check (so none can leave the
    register while it is unconfirmed): provenance, the assumption, supporting and counter-evidence, the recorded risk
    and mitigation status, the classification, the proposed verification plan (a Claude draft until the researcher
    accepts it) and whether it blocks a complete result under the current rule. Nothing is closed here."""
    out = []
    ref = f"{g2_ref['key']}@v{g2_ref['version']}" if g2_ref else "stage2/requirements"
    for it in registry["items"]:
        ci = it.get("current_integrity") or {}
        if it["code"] != "IC_DESIGN_ASSUMPTION_UNCONFIRMED" or not ci:
            continue
        det = ci.get("detail") or {}
        tri = it.get("triage") or {}
        dd = details.get(it["subject"]) or {}
        out.append({
            "issue_id": it["issue_id"], "requirement_id": it["subject"], "index": det.get("assumption_index") or 1,
            "assumption": det.get("assumption"), "status": det.get("status"),
            "evidence_ids": det.get("evidence_ids") or [], "counter_evidence_ids": det.get("counter_evidence_ids") or [],
            "risk_ref": det.get("risk_ref"), "mitigation_effectiveness": det.get("mitigation_effectiveness"),
            "provenance": f"{ref}（QFD 轉譯代理提出，G2 核准）"
                          + (f"；事後更正 {det['correction_ref']}" if det.get("correction_ref") else ""),
            "triage": tri.get("triage"), "triage_zh": tri.get("triage_zh") or "未分類",
            "decision_id": tri.get("decision_id"), "verification_plan": tri.get("verification_plan"),
            "dr_verification": dd.get("verification"), "blocks": blocks_text([it]),
            "registry_status": it["status_zh"], "marker": it["marker"], "corrected_by": it.get("corrected_by")})
    return sorted(out, key=lambda r: (int(str(r["requirement_id"])[2:] or 0), r["index"]))


def plan_text(vp: dict | None) -> str:
    if not vp:
        return "（尚無驗證計畫）"
    return (f"方法：{vp.get('method')}｜觀察：{vp.get('measure')}｜判準決定者：{vp.get('threshold_owner')}｜"
            f"時機：{vp.get('timing')}" + (f"｜備註：{vp['note']}" if vp.get("note") else ""))
