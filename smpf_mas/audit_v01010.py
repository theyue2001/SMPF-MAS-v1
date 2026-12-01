"""R01-R14 additions to the G2 audit (engine 0.12.0, handbook v0.10.10-dev, RD-V01010-20261122).

Used by g2_audit.py. It holds the extra deterministic facts, the extra agent instructions, the extra output validation and the
extra post-run records. Everything produced here is a PROPOSAL or a derived fact; nothing is approved, applied or
decided here, and the Quality Checking agent only gives verdicts (it never edits a domain answer).
"""
from __future__ import annotations

from . import evaluation_mode
from . import rules_v01010 as r10

# Round 7: the focus and split-review lists are DERIVED from the active case (an earlier version hard-coded another case's UR ids).


def focus_urs(needs: list, env2: dict) -> list:
    """URs whose coverage or support needs a separate look: partial / uncertain / unaddressed coverage, or flagged needs_review."""
    cov = {c["need_id"] for c in env2.get("coverage") or [] if c.get("status") not in ("full", None)}
    flagged = {n["need_id"] for n in needs if n.get("status") == "needs_review"}
    return sorted(cov | flagged)


def split_focus(needs: list, ur_details: list | None = None, reg_items: list | None = None) -> list:
    """URs to look at for a split: URs that carry two or more sub-aspects (the structurer itself saw more than one possible
    objective; the sub-aspects live in ur_details) and URs on which the semantic QC reported SEMANTIC_QC_COMPOUND_NEED."""
    ids = {n["need_id"] for n in needs if len(n.get("sub_aspects") or []) >= 2}
    ids |= {d["need_id"] for d in ur_details or [] if isinstance(d, dict) and len(d.get("sub_aspects") or []) >= 2}
    active = {n["need_id"] for n in needs}
    for it in reg_items or []:
        if it.get("code") == "SEMANTIC_QC_COMPOUND_NEED":
            ids |= {a for a in it.get("affected") or [] if a in active}
    return sorted(ids & active)
TENSION_NOTE = "R13"
VERIFY_TASK = "audit_verify"
VERIFY_KEY = "audit/g2/quality_checker/verification"
VERDICT_KINDS = ("relation", "importance", "coverage", "conflict", "mandatory_review", "issue",
                 "risk", "split", "coverage_track", "need_tension", "dr_revision")


def severity_propagation(audit, concepts: dict, ast: dict) -> list:
    """D2a: the audit's independent evidence check proposes `needs_evidence` for a need / mechanism assumption that the
    DR itself declared supported or partly supported. The release severity used to read only the DR's own declaration.
    The stricter of the two now applies (it is the severity of the item, not a change of any value: a proposal is
    still not a correction). Mutates `ast` in place; returns what changed."""
    out = []
    for x in (audit or {}).get("issues") or []:
        if not isinstance(x, dict) or not x.get("issue_id"):
            continue
        pc = x.get("proposed_change") or {}
        det = pc.get("detail") or {}
        iid = x["issue_id"]
        if (pc.get("type") == "assumption_status" and det.get("status") == "needs_evidence"
                and concepts.get(iid) in ("need", "mechanism") and ast.get(iid) in ("partly_supported", "supported")):
            out.append({"issue_id": iid, "requirement_id": x.get("requirement_id"), "declared": ast[iid],
                        "audit_proposed": "needs_evidence", "concept": concepts.get(iid)})
            ast[iid] = "needs_evidence"
    return out


SEMANTIC_RISK_CATEGORIES = ("safety", "privacy")


def semantic_high_impact(audit, conflict_states, engine_high_open: list) -> dict:
    """D3: an unresolved conflict the domain agent flagged high_impact whose DRs carry a material / serious safety or
    privacy risk (R12 screen, itself checked independently) is treated as a high-risk conflict. A purely semantic flag
    without such a risk stays a recorded difference (`conflict_flag_gap`)."""
    risk = {}
    for r in (audit or {}).get("risk_screen") or []:
        if isinstance(r, dict) and r.get("level") in ("material", "serious"):
            risk[r.get("requirement_id")] = set(r.get("categories") or [])
    state = {c["pair"]: c.get("state") for c in conflict_states}
    added, detail = [], []
    for x in (audit or {}).get("conflicts") or []:
        if not isinstance(x, dict) or not x.get("high_impact"):
            continue
        pair = x.get("pair")
        if pair not in state or pair in engine_high_open or state[pair] in ("resolved", "resolved_simulated"):
            continue
        a, _, b = str(pair).partition("~")
        cats = sorted((risk.get(a, set()) | risk.get(b, set())) & set(SEMANTIC_RISK_CATEGORIES))
        if cats:
            added.append(pair)
            detail.append({"pair": pair, "risk_categories": cats})
    return {"added_pairs": added, "detail": detail}


def k_disputes(audit) -> list:
    """D4: an independent quality check `disagree` on a UR's importance (k) is an unresolved scoring dispute
    (R11 type unresolved_scoring_dispute, blocking). It clears only when the check no longer disagrees."""
    out = []
    for ref, vs in ((audit or {}).get("recheck_verdicts") or {}).items():
        if any(v.get("kind") == "importance" and v.get("verdict") == "disagree" for v in vs or []):
            out.append(ref)
    return sorted(out)


def facts(view, info, env2, calc2, needs, active, reg, conflict_states, recheck, human_importance, mode_dev: bool,
          ur_details: list | None = None) -> dict:
    need_ids = [n["need_id"] for n in needs]
    det = {d["requirement_id"]: d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    audit = None
    try:
        audit = view.get("audit/g2/proposals")
    except Exception:  # noqa: BLE001
        audit = None
    concepts, ast = {}, {}
    for x in (audit or {}).get("issues") or []:
        if isinstance(x, dict) and x.get("issue_id"):
            if x.get("assumption_concept"):
                concepts[x["issue_id"]] = x["assumption_concept"]
    for it in reg["items"]:
        d = (it.get("current_integrity") or {}).get("detail") or {}
        if d.get("status"):
            ast[it["issue_id"]] = d["status"]
    high_open = [c["pair"] for c in conflict_states if c.get("high_impact")
                 and c.get("state") not in ("resolved", "resolved_simulated")]
    # Round 9 (simulated development decisions RD-R9-SIM-D2/D3/D4, tightening only; nothing here relaxes a block):
    sev = severity_propagation(audit, concepts, ast)           # D2a
    sem = semantic_high_impact(audit, conflict_states, high_open)  # D3
    kd = k_disputes(audit)                                      # D4
    release = r10.g2_release(reg["items"], high_open + sem["added_pairs"],
                             {"concepts": concepts, "assumption_status": ast, "k_disputes": kd,
                              "conflict_basis": {p_: "agent_flag_with_safety_privacy_risk" for p_ in sem["added_pairs"]}},
                             mode_dev)
    release["round9_tightening"] = {"severity_propagation": sev, "semantic_high_impact_conflicts": sem["detail"],
                                    "k_disputes": kd,
                                    "decision_refs": ["RD-R9-SIM-D2", "RD-R9-SIM-D3", "RD-R9-SIM-D4"],
                                    "note": "SIMULATED development decisions; they only add blockers, never remove one"}
    cfg = info.get("config")
    from . import rules_r3
    if rules_r3.is_r3(cfg):  # engine 0.23.5, C-7a (RD-R3-C7-20261201): the R3 release status governs an R3 run
        release = r10.superseded_by_r3(release)
    gaps = {rid: g for rid in active if (g := r10.dr_field_gaps(det.get(rid) or {}))}
    partial = sorted(c["need_id"] for c in env2.get("coverage") or [] if c.get("status") not in ("full", None))
    focus = sorted(set(focus_urs(needs, env2)) | set(partial))
    return {"rules_version": r10.RULES_VERSION,
            "risk_seed": r10.risk_seed(env2, active),
            "dr_field_gaps": gaps,
            "stage_ab": r10.stage_ab(env2, need_ids, active, recheck),
            "focus_urs": focus, "split_focus": split_focus(needs, ur_details, reg.get("items")),
            "k_policy": r10.k_review_policy(cfg, mode_dev),
            "k_review": r10.k_review_status(calc2.get("importance_used") or [], human_importance, mode_dev,
                                       evaluation_mode.sandbox_fork_time(view)),
            "hoq_scope": r10.hoq_scope(env2, active, need_ids, info),
            "release": release, "lifecycle_counts": reg.get("lifecycle_counts"),
            "assumption_concepts": concepts}


QFD_ADD = """
【v0.10.10-dev 追加任務（R02、R03、R04、R07、R08、R12、R13）】依下列規則，在輸出 JSON 另加這些欄位（原欄位照舊）：
7. risk_screen：對封包 risk_seed 與 drs 的**每一項有效 DR**都回覆一筆（沒有風險也要寫 level "none"）。
   欄位：{"requirement_id","categories":[privacy|safety|accessibility|security|regulatory|other_significant],
   "level":"none|low|material|serious","detail","risk_status":"confirmed|hypothetical"（材料級以上必填）,"mitigations":[...],
   "decision_authority","seed_reason"（關鍵字種子命中卻評為 none 時必填）,"evidence_ids":[...]}。
   不得只依歷史八項強制審查清單；不得替覆核者做結論。凡機制涉及辨識使用者或其位置、收音、攝影、學習個人資料或遠端連網的 DR，都依其機制重新審視個人／位置偵測，
   說明需要哪些個人或位置資料、是否可不辨識個人完成、資料是否外傳、使用者同意與控制方式。
8. coverage_tracks：對封包 focus_urs 的每個 UR 回覆四條彼此分開的軌：{"need_id","requirement_coverage":"FULL|PARTIAL|UNADDRESSED|UNCERTAIN",
   "technical_feasibility":"untested|documented_assumption|supported|unknown","specification_completeness":"complete|partial|incomplete",
   "product_effectiveness":"not_tested|supported|unknown","supporting_requirement_ids":[...],"reason","evidence_ids":[...]}。
   FULL＝至少一項具體、有明確系統行為與驗收條件的 DR 回應了使用者需求的核心目標；不要求技術可行性或產品效果已被證實；
   籠統、沒有具體系統行為的 DR 不得使 UR 成為 FULL；技術未驗證不得自動算成需求覆蓋失敗；需求本身不明或設計推論無支持時標 UNCERTAIN。
9. 證據四概念（R07）：issues 的每一項另加 "assumption_concept":"need|mechanism|feasibility|effectiveness"
   （A 使用者需求證據／B 設計機制理由／C 技術可行性／D 實際效果）與 "concept_reason"。使用者需求本身證據不足者標 need，並寫明缺什麼。
10. conflicts 每一組（含所有高影響衝突）必須另有：
   "cause"、"competing_user_objectives":[...]、"trigger_conditions":[...]、"acceptance_criteria":[...]、"decision_authority"、
   "revalidation_gate":"G2"。你只提方案，不決定；確認衝突存在不等於已解決。
11. relation_rechecks 另須涵蓋封包 special_cells 的各格，並對每個提案值與現值不同的格說明該格依 r 錨點（0/1/3/5/7/9）落在哪一級；
   r=9 代表設計對應強度，不代表實測效果；沒有證據支撐的推論不得給高分。
"""

IMPORTANCE_ADD = """
【v0.10.10-dev 追加任務（R01、R05、R13）】另加欄位：
split_review：對封包 split_focus（本案含多個子面向的 UR）逐項審視是否含多個「可獨立滿足」的使用者目標：
{"need_id","verdict":"split_recommended|keep_single|uncertain_keep_candidate",
 "independent_objectives":[{"objective","evidence_ids":[...],"classification":{"experience_level":"本能|行為|反思","design_category":"造形|功能|使用|情感"},"reason"}],
 "duplicate_check":{"synonymous_with":[UR編號...],"double_counting_risk":text},
 "k_reassessment":[{"objective","proposed_k":1-5|null,"consequences":{"functional","operational","psychological_support"},"evidence_ids":[...],"rationale","method":"fresh_assessment"}],
 "relations_to_reassess":[DR編號...],"lineage":{"split_from":UR編號,"history":text}}。
同一 Evidence 可支持多個真正獨立的 UR，但同義需求不得只因換句話說就重複計算；拆分不確定時保留為可審查的候選（uncertain_keep_candidate），不要創造獨立需求。
每個子需求的 k 必須各自重新評估（依未滿足的後果），不得從原 UR 複製、除以、平均或加總。拆分只是候選，不代表已改任何 UR、k 或 r。
need_tension：找出「證據支持、但彼此矛盾」的使用者需求（來自不同受訪者），逐一評估並檢視不同模式或使用情境：
[{"need_ids":[UR編號,UR編號],"nature","evidence_ids_by_need":{UR編號:[...]},"usage_modes":[...],"assessment"}]；沒有就回空陣列並在 uncertainties 說明。
"""

RECHECK_ADD = """
【v0.10.10-dev 追加覆核（R04、R08、R09、R12）】另外必須覆核：
- proposals.qfd_translator.risk_screen 的每一項：ref 寫 "RISK-DRxx"，kind "risk"；特別是 level 評為 none 但 risk_seed 命中者，以及 material/serious 者；
- proposals.qfd_translator.coverage_tracks 的每一項：ref 寫 "TRACK-URxx"，kind "coverage_track"（檢查 FULL 是否被籠統 DR 撐起、技術未驗證是否被誤當成覆蓋失敗）；
- proposals.need_structurer.split_review 的每一項：ref 寫 "SPLIT-URxx"，kind "split"（檢查證據是否真支持獨立目標、是否重複計算、k 是否各自重評）；
- proposals.need_structurer.need_tension 的每一項：ref 寫 "TENSION-URa~URb"，kind "need_tension"；
- 衝突提案是否含觸發條件、優先規則與可觀察驗收條件：kind "conflict"，ref 同前。
你只給判定（agree / disagree / uncertain），不得改任何領域答案。
"""

VERIFY_INSTRUCTIONS = """你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是「已套用修正的獨立驗證」（audit_verify）。
封包的 applied 是已實際套用的更正（含更正前後的值與依據）。你獨立檢查：修正後的值是否有 Evidence 支持、是否只改了被授權的欄位、
是否與同一 UR／DR 的其他記錄一致、是否為了讓警示消失而改值。你不改任何答案，只給判定。
輸出 JSON 到 output_path：{"verifications":[{"ref","verdict":"verified|not_verified|uncertain","reason","evidence_ids":[...]}],"summary"}。
ref 寫更正的 audit_ref（議題ID、"DRxx|URyy"、"URxx" 或 "DRa~DRb"）。「警示不再出現」不等於已修正：只有你確認修正內容正確才可給 verified。
任何文字欄位不得出現連續 8 位以上數字。"""


def validate_extra(agent: str, out: dict, evidence: dict, need_ids: set, dr_ids: set, ur_evidence: dict, facts_: dict | None) -> list:
    """Extra validation for the v0.10.10 sections (each is optional for an older packet, required when the packet asked)."""
    errs = []
    f = facts_ or {}
    if agent == "qfd_translator":
        if "risk_screen" in out:
            errs += r10.risk_validate(out.get("risk_screen"), dr_ids, f.get("risk_seed") or {})
        elif f.get("risk_seed") is not None and f.get("require_extra"):
            errs.append("risk_screen is required (every active DR is screened)")
        for i, x in enumerate(out.get("risk_screen") or []):
            bad = sorted(e for e in x.get("evidence_ids") or [] if e not in evidence)
            if bad:
                errs.append(f"risk_screen[{i}]: unknown evidence {bad}")
        dets = f.get("dr_details") or {}
        seen = set()
        for i, x in enumerate(out.get("coverage_tracks") or []):
            nid = x.get("need_id")
            seen.add(nid)
            if nid not in need_ids:
                errs.append(f"coverage_tracks[{i}].need_id unknown")
                continue
            errs += [f"coverage_tracks[{i}] ({nid}): {m}" for m in r10.track_problems(x, dets, x.get("supporting_requirement_ids") or [])]
            bad = sorted(e for e in x.get("evidence_ids") or [] if e not in evidence)
            if bad:
                errs.append(f"coverage_tracks[{i}]: unknown evidence {bad}")
        if f.get("require_extra"):
            miss = sorted(set(f.get("focus_urs") or []) - seen)
            if miss:
                errs.append(f"coverage_tracks: every focus UR is answered; missing {miss}")
        for i, x in enumerate(out.get("issues") or []):
            if f.get("require_extra") and x.get("assumption_concept") not in r10.ASSUMPTION_CONCEPTS:
                errs.append(f"issues[{i}].assumption_concept must be one of {r10.ASSUMPTION_CONCEPTS}")
        for i, x in enumerate(out.get("conflicts") or []):
            if f.get("require_extra"):
                for k in ("cause", "competing_user_objectives", "trigger_conditions", "acceptance_criteria", "decision_authority"):
                    if not x.get(k):
                        errs.append(f"conflicts[{i}] ({x.get('pair')}): {k} is required (R08)")
    elif agent == "need_structurer":
        for i, x in enumerate(out.get("split_review") or []):
            errs += [f"split_review[{i}]: {m}" for m in r10.split_problems(x, need_ids, evidence)]
            for o in x.get("independent_objectives") or []:
                bad = sorted(e for e in o.get("evidence_ids") or [] if e not in ur_evidence.get(x.get("need_id"), set()))
                if bad:
                    errs.append(f"split_review[{i}]: evidence {bad} is not the parent UR's evidence")
        if f.get("require_extra"):
            miss = sorted(set(f.get("split_focus") or []) - {x.get("need_id") for x in out.get("split_review") or []})
            if miss:
                errs.append(f"split_review: every split-focus UR is answered; missing {miss}")
            if not isinstance(out.get("need_tension"), list):
                errs.append("need_tension must be a list (empty when none)")
        for i, x in enumerate(out.get("need_tension") or []):
            if len(x.get("need_ids") or []) < 2 or any(n not in need_ids for n in x.get("need_ids") or []):
                errs.append(f"need_tension[{i}]: needs at least two known URs")
    elif agent == "quality_verifier":
        vs = out.get("verifications")
        if not isinstance(vs, list) or not vs:
            errs.append("verifications must be a non-empty list")
        for i, x in enumerate(vs or []):
            if x.get("verdict") not in ("verified", "not_verified", "uncertain"):
                errs.append(f"verifications[{i}].verdict must be verified / not_verified / uncertain")
            if not str(x.get("ref") or "").strip():
                errs.append(f"verifications[{i}].ref missing")
    return errs
