"""Mandatory design-risk review states (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122). Read-only.

A mandatory-review tag (privacy / safety / accessibility / regulatory) on a DR is never removed because the DR ranks low:
the review is about the design risk, not the priority. Each tag has ONE state, derived from the run's records:

  pending              tagged, nothing recorded beyond the tag
  acknowledged_only    the tag list was acknowledged at G4 (MANDATORY_REVIEW_ACK); acknowledging is NOT reviewing
  analysis_proposed    a domain agent's risk analysis exists (g2_audit proposal): risk, impact, criteria, confirmed vs
                       hypothetical, mitigations, decision authority - a proposal, not a review outcome
  reviewed_simulated   a SIMULATED development review outcome (DEVELOPMENT mode only; never a real reviewer's decision)
  reviewed_formal      a named, real reviewer submitted the outcome (post_run_correction mandatory_review_result)

Only reviewed_formal can satisfy formal eligibility, and only a closing outcome (approved / approved_with_conditions)
settles the review; revise_dr / not_acceptable leave the DR open.
"""
from __future__ import annotations

from .views import current_approval

STATES = ("pending", "acknowledged_only", "analysis_proposed", "reviewed_simulated", "reviewed_formal")
STATE_ZH = {"pending": "待審查", "acknowledged_only": "僅確認清單（未審查）", "analysis_proposed": "已有代理風險分析（提案，未審查）",
            "reviewed_simulated": "模擬審查（開發測試，非實際覆核）", "reviewed_formal": "實際具名覆核已完成"}
CATEGORY_ZH = {"privacy": "隱私", "safety": "安全", "accessibility": "無障礙", "regulatory": "法規",
               "security": "資訊安全", "other_significant": "其他重大風險"}
# who has to decide; the same roles the MR review forms (REV017) already name - a role, never a person picked here
AUTHORITY = {"security": "資訊安全覆核者（具名）＋設計團隊負責人", "other_significant": "具名覆核者＋設計團隊負責人",
             "privacy": "隱私／資料保護覆核者（具名）＋設計團隊負責人", "safety": "安全／法規覆核者（具名）＋設計團隊負責人",
             "accessibility": "無障礙覆核者（具名）＋設計團隊負責人", "regulatory": "法規覆核者（具名）＋設計團隊負責人"}
CLOSING = ("approved", "approved_with_conditions")


def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001
        return None


def tags(view) -> list:
    ap2 = current_approval(view, "G2")
    if ap2:
        env2 = _get(view, ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) or {}
    else:
        env2 = _get(view, "stage2/requirements") or {}
    return [t for t in env2.get("mandatory_review_tags") or [] if isinstance(t, dict)]


def states(view) -> list:
    from . import evaluation_mode as em
    from . import post_run_correction as prc
    try:
        ops = prc.applied_ops(view)
    except Exception:  # noqa: BLE001
        ops = []
    results = {}
    for op in ops:
        if op.get("type") == "mandatory_review_result" and op.get("verified"):
            results[op.get("requirement_id")] = op
    acked = set()
    for w in (_get(view, "workflow/waivers") or {}).values():
        if w.get("code") == "MANDATORY_REVIEW_ACK":
            acked.add("ALL")
    proposals = {}
    audit = _get(view, "audit/g2/proposals") or {}
    for x in (audit.get("mandatory_reviews") or []):
        if isinstance(x, dict) and x.get("requirement_id"):
            proposals[x["requirement_id"]] = x
    out = []
    # v0.10.10-dev (R12): the review list is not only the historical tag list - a DR whose dynamic risk screen (a domain
    # agent's screen of ALL DRs, checked independently) finds a material / serious risk joins it
    rows = [dict(t, _source="historical_tag") for t in tags(view)]
    tagged = {t.get("requirement_id") for t in rows}
    screen = {x.get("requirement_id"): x for x in (audit.get("risk_screen") or []) if isinstance(x, dict)}
    for rid, x in sorted(screen.items()):
        if x.get("level") in ("material", "serious") and rid not in tagged:
            cats = [c for c in x.get("categories") or []]
            rows.append({"requirement_id": rid, "category": cats[0] if cats else "other_significant",
                         "note": x.get("detail"), "_source": "dynamic_risk_screen", "_categories": cats})
    for rid, x in screen.items():
        if x.get("level") in ("material", "serious"):
            proposals.setdefault(rid, {"requirement_id": rid, "risk": x.get("detail"), "impact": x.get("detail"),
                                       "review_criteria": [], "risk_status": x.get("risk_status"),
                                       "mitigations": x.get("mitigations") or [],
                                       "decision_authority": x.get("decision_authority"),
                                       "evidence_ids": x.get("evidence_ids") or []})
    # Round 9 (RD-R9-ROOTCAUSE): a DR's material / serious screened categories were lost when the DR already carried a
    # historical tag of another category (the dynamic row was only added for untagged DRs) and a dynamic row kept only
    # its first category as `category`. Every screened material / serious category now reaches the row's `categories`;
    # the review_id (one review per DR, MR-<requirement_id>), the primary `category` and the row count are unchanged.
    have = {}
    for t in rows:  # categories this DR already has on ANY of its rows (a DR may carry several historical tags)
        have.setdefault(t.get("requirement_id"), set()).update(t.get("_categories") or ([t.get("category")] if t.get("category") else []))
    done = set()
    for t in rows:
        rid = t.get("requirement_id")
        x = screen.get(rid) or {}
        if x.get("level") in ("material", "serious") and rid not in done:
            extra = [c for c in x.get("categories") or [] if c not in have.get(rid, set())]
            done.add(rid)  # added once, on the DR's first row
            if extra:
                base = list(t.get("_categories") or ([t.get("category")] if t.get("category") else []))
                t["_categories"] = base + extra
                t["_categories_added_by_screen"] = extra
    verdicts = audit.get("recheck_verdicts") or {}
    for t in rows:
        rid, cat = t.get("requirement_id"), t.get("category")
        op = results.get(rid)
        prop = proposals.get(rid)
        if op is not None:
            sim = em.is_simulated_decision({"reviewer_role": op.get("reviewer_role"),
                                            "simulated_decision": op.get("simulated_decision")})
            state = "reviewed_simulated" if sim else "reviewed_formal"
        elif prop is not None:
            state = "analysis_proposed"
        elif acked:
            state = "acknowledged_only"
        else:
            state = "pending"
        out.append({"review_id": f"MR-{rid}", "requirement_id": rid, "category": cat,
                    "category_zh": CATEGORY_ZH.get(cat, cat), "tag_note": t.get("note"), "state": state,
                    "state_zh": STATE_ZH[state], "outcome": (op or {}).get("outcome"),
                    "settled": bool(op) and (op or {}).get("outcome") in CLOSING,
                    "reviewer_id": (op or {}).get("reviewer_id"), "reviewer_role": (op or {}).get("reviewer_role"),
                    "decision_ref": (op or {}).get("decision_ref"),
                    "authority": (prop or {}).get("decision_authority") or AUTHORITY.get(cat, "具名覆核者＋設計團隊負責人"),
                    "risk": (prop or {}).get("risk"), "impact": (prop or {}).get("impact"),
                    "review_criteria": (prop or {}).get("review_criteria") or [],
                    "risk_status": (prop or {}).get("risk_status"),
                    "mitigations": (prop or {}).get("mitigations") or [],
                    "evidence_ids": (prop or {}).get("evidence_ids") or [],
                    "acknowledged_at_g4": bool(acked),
                    "source": t["_source"], "categories": t.get("_categories") or ([cat] if cat else []),
                    "categories_added_by_risk_screen": t.get("_categories_added_by_screen") or [],
                    "risk_level": (screen.get(rid) or {}).get("level"),
                    "qc_verdicts": [v_.get("verdict") for v_ in verdicts.get(f"RISK-{rid}") or []],
                    "escalated": ((screen.get(rid) or {}).get("level") == "serious"
                                  or any(v_.get("verdict") in ("disagree", "uncertain") for v_ in verdicts.get(f"RISK-{rid}") or [])),
                    "never_excluded_for_rank": True})
    return out
