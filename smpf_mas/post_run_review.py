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
TRIAGE = ("confirmed_error", "design_assumption", "researcher_decision", "pending_specification")
TRIAGE_ZH = {"confirmed_error": "確認錯誤", "design_assumption": "未證實設計假設（合理，待驗證）",
             "researcher_decision": "待研究者決定",
             # 0.9.5: a specification value the design team owes (decision-maker and timing recorded); not a defect
             "pending_specification": "待定規格（設計團隊）"}
MR_STATUS = ("pending", "completed")
MR_STATUS_ZH = {"pending": "待覆核（紀錄已備妥，未核准）", "completed": "已完成覆核"}
# 0.9.5: the four outcomes a named reviewer can record. Only the first two close the review and the items handed to
# it; 'revise_dr' and 'not_acceptable' keep them open (a recorded "no" is never a pass).
MR_OUTCOMES = ("approved", "approved_with_conditions", "revise_dr", "not_acceptable")
MR_CLOSING_OUTCOMES = ("approved", "approved_with_conditions")
MR_OUTCOME_ZH = {"approved": "通過", "approved_with_conditions": "附條件通過", "revise_dr": "要求修改 DR",
                 "not_acceptable": "不接受"}
MANDATORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "regulatory": "法規"}
# 0.9.4: the proposed G4 release criteria an entry belongs to (release_criteria.py; proposed, not binding)
RELEASE_CRITERIA = ("RC1", "RC2", "RC3", "RC4", "RC5", "RC6", "RC7", "RC8", "RC9", "RC10")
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
        errs += _validate_conditional(f"issue_triage[{i}]", t, decisions)
    for i, t in enumerate(d.get("added_items") or []):
        for k in ("key", "code", "gate", "subject", "triage", "finding"):
            if not t.get(k):
                errs.append(f"added_items[{i}].{k} missing")
        if t.get("triage") not in TRIAGE:
            errs.append(f"added_items[{i}].triage must be one of {TRIAGE}")
        if t.get("correction") is not None and not (t["correction"] or {}).get("op_id"):
            errs.append(f"added_items[{i}].correction needs op_id")
        errs += _validate_conditional(f"added_items[{i}]", t, decisions)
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
            if r.get("outcome") and r["outcome"] not in MR_OUTCOMES:
                errs.append(f"mandatory_reviews[{i}].outcome must be one of {MR_OUTCOMES}")
            if r.get("outcome") in ("approved_with_conditions", "revise_dr") and not r.get("conditions"):
                errs.append(f"mandatory_reviews[{i}]: outcome {r['outcome']} needs the conditions / requested changes")
        pv = r.get("product_validation")  # 0.9.4: validating the implemented product is a separate, later step
        if pv is not None:
            if pv.get("status") not in PV_STATUS:
                errs.append(f"mandatory_reviews[{i}].product_validation.status must be one of {PV_STATUS}")
            if pv.get("status") == "completed" and not (pv.get("validated_by") and pv.get("evidence_ref")):
                errs.append(f"mandatory_reviews[{i}].product_validation completed needs validated_by and evidence_ref")
    if errs:
        raise ReviewFileError("; ".join(errs))


def _validate_conditional(where: str, t: dict, decisions: set) -> list[str]:
    """0.9.5: 'conditional' = [{"requires": [{"decision_id", "option"} | {"review_passed": "MR-DRxx"}], "after": {...}}]:
    the classification an entry takes once the listed recorded decisions / passed reviews exist. Nothing here decides;
    without the records the entry keeps its own classification."""
    errs = []
    for j, c in enumerate(t.get("conditional") or []):
        req = c.get("requires") or []
        if not req:
            errs.append(f"{where}.conditional[{j}].requires missing")
        for r in req:
            if not (r.get("review_passed") or (r.get("decision_id") and r.get("option"))):
                errs.append(f"{where}.conditional[{j}].requires needs decision_id+option or review_passed")
            if r.get("decision_id") and r["decision_id"] not in decisions:
                errs.append(f"{where}.conditional[{j}]: decision {r['decision_id']} not in decisions")
        a = c.get("after") or {}
        if a.get("triage") not in TRIAGE:
            errs.append(f"{where}.conditional[{j}].after.triage must be one of {TRIAGE}")
        if a.get("triage") == "design_assumption":
            vp = a.get("verification_plan") or {}
            for k in ("method", "measure", "threshold_owner", "timing"):
                if not vp.get(k):
                    errs.append(f"{where}.conditional[{j}].after.verification_plan.{k} missing")
        if a.get("triage") == "confirmed_error":
            errs.append(f"{where}.conditional[{j}]: a decision cannot turn an item into a confirmed error")
    return errs


def effective_entry(t: dict, decisions: dict, passed: set) -> tuple[dict, dict | None]:
    """0.9.5: the entry with the first conditional classification whose requirements are all on record (recorded
    researcher decision with that option; mandatory review passed by its named reviewer). Returns (entry, applied
    conditional or None)."""
    for c in t.get("conditional") or []:
        ok = all((r.get("review_passed") in passed) if r.get("review_passed") else
                 ((decisions.get(r["decision_id"]) or {}).get("option") == r["option"]) for r in c["requires"])
        if ok:
            out = {k: v for k, v in t.items() if k != "conditional"}
            out.update(c["after"])
            return out, c
    return t, None


def waiting_reviews(t: dict, decisions: dict, passed: set) -> list[str]:
    """0.9.6: the mandatory reviews a conditional classification still waits for, once every recorded-decision
    requirement of it is met (the researcher has decided; the item moves only when the review has passed)."""
    for c in t.get("conditional") or []:
        reqs = c["requires"]
        if all((decisions.get(r["decision_id"]) or {}).get("option") == r["option"]
               for r in reqs if not r.get("review_passed")):
            wait = [r["review_passed"] for r in reqs if r.get("review_passed") and r["review_passed"] not in passed]
            if wait:
                return wait
    return []


def merge_mr_results(review: dict, ops: list) -> dict:
    """0.9.5: the review's mandatory review records with the results their named reviewers SUBMITTED (recorded and
    verified mandatory_review_result operations). A record the file itself marks completed, without a submitted
    result, is not a review: it stays pending and is flagged."""
    from .post_run_correction import recorded_reviews
    res = recorded_reviews(ops or [])
    out = dict(review)
    mrs = []
    for r in review.get("mandatory_reviews") or []:
        x = dict(r)
        got = res.get(r["review_id"])
        if got:
            s = got.get("set") or {}
            x.update(status="completed", reviewer_id=got.get("reviewer_id"), reviewer_role=got.get("reviewer_role"),
                     reviewed_at=got.get("decided_at"), outcome=got.get("outcome"), conditions=s.get("conditions") or [],
                     spec_resolutions=s.get("spec_resolutions") or [], review_notes=s.get("notes"),
                     recorded_ref=f"{got['decision_ref']}#{got['op_id']}", unsubmitted_completion=False)
        else:
            x.update(unsubmitted_completion=r.get("status") == "completed", status="pending")
            for k in ("reviewer_id", "reviewer_role", "reviewed_at", "outcome"):
                x[k] = None
        mrs.append(x)
    out["mandatory_reviews"] = mrs
    return out


def conditions_text(conds) -> str:
    if not conds:
        return ""
    if isinstance(conds, str):
        return conds
    from .post_run_correction import TIMING_ZH
    return "；".join(f"{c.get('id')} {c.get('text')}（{c.get('owner')}，{TIMING_ZH.get(c.get('due'), c.get('due'))}）"
                    for c in conds)


def field_of(t: dict) -> str | None:
    return t.get("field_key")


def triage_view(t: dict, review: dict) -> dict:
    return {"triage": t["triage"], "triage_zh": TRIAGE_ZH[t["triage"]], "field": t.get("field"),
            "finding": t.get("finding"), "evidence": t.get("evidence") or [], "proposed_action": t.get("proposed_action"),
            "decision_id": t.get("decision_id"), "coverage_impact": t.get("coverage_impact"),
            "verification_plan": t.get("verification_plan"), "release_criterion": t.get("release_criterion"),
            "source": f"post-run review {review['review_id']} ({review['prepared_by'].get('role')})"}


def blocks_text(items: list, rc: dict | None = None) -> str:
    """Whether the linked registry items block a complete result (computed, not typed). 0.9.6: once the researcher's
    adoption of the release criteria is recorded (rc['binding']), the answer follows the criterion each item is held
    under: only an open item of a layer-A criterion (RC1-RC7), or an item failing the visibility requirement of
    RC8-RC10, holds the analysis back; a design assumption awaiting prototype validation, a pending specification or
    a tracked review condition does not."""
    if any(i["blocking"] for i in items):
        return "是（確認錯誤 → 封鎖／診斷結果）"
    if rc and rc.get("binding"):
        return _blocks_under_criteria(items, rc)
    if any(i["status"] == "unresolved" for i in items):
        return "是（未解決 → 部分結果）"
    if any(i["status"] == "approved_exception" and i["marker"] for i in items):
        return "否（現行規則：已核准例外，條件仍在）"
    return "—（規則確認，無直接議題）" if not items else "否"


def _blocks_under_criteria(items: list, rc: dict) -> str:
    from .release_criteria import RC_DEFICIENT_ZH, RC_SHORT_ZH
    rows = {r["id"]: r for r in rc["criteria"]}
    order = [r["id"] for r in rc["criteria"]]
    hit = {}
    for i in items:
        cid = (rc.get("issue_criterion") or {}).get(i["issue_id"])
        if cid:
            hit.setdefault(cid, []).append(i["issue_id"])
    held = [c for c in order if c in hit and set(hit[c]) & set(rows[c].get("deficient_items") or [])]
    by_id = {i["issue_id"]: i for i in items}

    def why(c):
        if not rows[c]["blocks_complete"]:
            return RC_DEFICIENT_ZH.get(c, RC_SHORT_ZH[c])
        # the researcher has decided; the item moves to prototype validation only once its review has passed
        waits = [(by_id[x].get("triage") or {}).get("waiting_on_review") for x in hit[c]]
        if c == "RC4" and all(waits):
            return f"研究者已決定，待 {'、'.join(sorted({w for ws in waits for w in ws}))} 通過後改列待原型驗證"
        return RC_SHORT_ZH[c]

    if held:
        return f"是（{rc['version']}：" + "；".join(f"{c} {why(c)}" for c in held) + " → 部分結果）"
    seen = [c for c in order if c in hit]
    if seen:
        tail = "；完成驗證前不得宣稱產品已驗證" if {"RC8", "RC10"} & set(seen) else ""
        return (f"否（{rc['version']}：" + "；".join(f"{c} {RC_SHORT_ZH[c]}" for c in seen) + "，不阻擋分析完成"
                + tail + "）")
    if any(i["status"] == "approved_exception" and i["marker"] for i in items):
        return "否（已核准例外，條件仍在）"
    return "—（規則確認，無直接議題）" if not items else "否"


def blocks_header(rc: dict | None) -> str:
    """The one column title of the field in both files, naming the rule it follows."""
    return f"是否阻擋分析完成（{rc['version']}）" if rc and rc.get("binding") else "是否阻擋完整結果（現行規則）"


def blocks_note(rc: dict | None) -> str:
    if rc and rc.get("binding"):
        return (f"「{blocks_header(rc)}」依研究者已採用的 {rc['version']}，由同一份議題登錄算出：只有 A 層準則（RC1–RC7）"
                "的未決項目，或未滿足 RC8–RC10 可見性要求的項目，會阻擋開發試行分析完成；待原型驗證的設計假設（RC8）、"
                "待定規格（RC9）與覆核條件（RC10）不阻擋分析，但完成驗證前不得宣稱產品已驗證。")
    return "「是否阻擋完整結果」由同一份議題登錄依現行規則算出。"


def mr_closed(r: dict) -> bool:
    """0.9.5: a mandatory review closes only when a named person completed it with a closing outcome."""
    return r.get("status") == "completed" and r.get("outcome") in MR_CLOSING_OUTCOMES


DECISION_STATUS_ZH = {"decided": "已決定", "partly_decided": "部分決定", "open": "待決定"}


def decision_rows(review: dict, registry: dict, corrections: list | None = None, rc: dict | None = None) -> list:
    """One row per decision of the review. 0.9.5: the status is computed, never typed: the researcher's recorded
    post-run correction operations and completed mandatory reviews for the decision, against the registry items that
    are still open for it. 'decided' needs a recorded decision and no open linked item; a decision with a recorded
    operation but an open linked item is 'partly_decided'; anything else is 'open'."""
    review = merge_mr_results(review, corrections or [])  # submitted review results only
    ops_by = {}
    for c in corrections or []:
        if c.get("type") != "mandatory_review_result":  # shown once, through the merged review record
            ops_by.setdefault(c.get("decision_id"), []).append(c)
    mrs_by = {}
    for r in review.get("mandatory_reviews") or []:
        mrs_by.setdefault(r.get("decision_id"), []).append(r)
    out = []
    for d in review.get("decisions") or []:
        did = d["decision_id"]
        linked = [i for i in registry["items"] if (i.get("triage") or {}).get("decision_id") == did]
        still = [i for i in linked if i["status"] == "unresolved" or i["marker"]]
        ops = ops_by.get(did) or []
        mrs = [r for r in mrs_by.get(did) or [] if r.get("status") == "completed"]
        recorded = ([f"{c['op_id']}" + (f" 選 {c['option']}" if c.get("option") else "")
                     + f"（{c.get('reviewer_role')} {c.get('reviewer_id')}，{str(c.get('decided_at'))[:10]}"
                     + ("" if c.get("verified") else f"，已由 {c['superseded_by']} 取代" if c.get("superseded_by")
                        else "，未驗證") + "）" for c in ops]
                    + [f"{r['review_id']} {MR_OUTCOME_ZH.get(r.get('outcome'), r.get('outcome'))}（{r.get('reviewer_role')} "
                       f"{r.get('reviewer_id')}，{str(r.get('reviewed_at'))[:10]}）" for r in mrs])
        # an item left open only for prototype validation (or as a specification the design team owes, with its
        # decision-maker and timing recorded) is not a decision still owed by the researcher
        owed = [i for i in still if (i.get("triage") or {}).get("triage") not in ("design_assumption",
                                                                                   "pending_specification")]
        if recorded and not owed:
            status = "decided"
        elif recorded:
            status = "partly_decided"
        else:
            status = "open"
        proto = [i["issue_id"] for i in still if i not in owed]
        out.append({**d, "linked_issue_ids": [i["issue_id"] for i in linked], "blocks": blocks_text(linked, rc),
                    "status": status, "status_zh": DECISION_STATUS_ZH[status]
                    + ("（另有待原型驗證或待定規格項目）" if status == "decided" and proto else ""),
                    "recorded": recorded, "still_open_ids": [i["issue_id"] for i in owed], "prototype_ids": proto})
    return out


def decision_status_text(rows: list) -> str:
    """The one wording of the decision-table status used in both files."""
    n = {k: sum(1 for r in rows if r["status"] == k) for k in DECISION_STATUS_ZH}
    return (f"研究者決策表 {len(rows)} 列：已決定 {n['decided']}、部分決定 {n['partly_decided']}、待決定 {n['open']}"
            "（依已記錄的研究者決定與仍未解決的議題計算）")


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
def hypothesis_rows(registry: dict, details: dict, g2_ref: dict | None = None, rc: dict | None = None) -> list[dict]:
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
            "dr_verification": dd.get("verification"), "blocks": blocks_text([it], rc),
            "registry_status": it["status_zh"], "marker": it["marker"], "corrected_by": it.get("corrected_by")})
    return sorted(out, key=lambda r: (int(str(r["requirement_id"])[2:] or 0), r["index"]))


def plan_text(vp: dict | None) -> str:
    if not vp:
        return "（尚無驗證計畫）"
    return (f"方法：{vp.get('method')}｜觀察：{vp.get('measure')}｜判準決定者：{vp.get('threshold_owner')}｜"
            f"時機：{vp.get('timing')}" + (f"｜備註：{vp['note']}" if vp.get("note") else ""))
