"""R3 candidate rules v2 (engine 0.27.0): R3-CANDIDATE-RULES-v2, DEVELOPMENT, opt-in per run (`r3_ruleset: "v2"`).

Decisions: RD-R3-B12C-R7-20261203 (DX-1..DX-6 conditional approval, R-8 (a)), RD-R3-B12C-S-20261203 (V2-1..V2-8 with the
six corrections C1..C6), RD-R3-B12C-T-20261203 (the plan with its section 10 is the implementation basis),
RD-R3-B12C-TERM-20261203 (implement v2 after build12c; the researcher's decline of an optional scope expansion).
Specification: docs/R3_CANDIDATE_RULES_V2_PLAN_20261203.md (section 10 prevails where it differs).

v2 = v1 (C-8 .. C-11, r3_gov / r3_gov_flow, every v1 check unchanged) plus:

  R-8 / C1-C4  UR text evidence mapping (stage 1): every UR (and sub-aspect) text is cut into segments that join back to
               the text; a `supported` segment quotes its evidence verbatim (C1: the quote is necessary, the checker's
               semantic assessment decides); an `inferred` segment keeps the UR off `direct`; criterion wording is never
               evidence; unsupported claims are never waived, not even by the researcher (C3); the researcher may only
               clarify a criterion, authorise a labelled design inference or add evidence through intake (C4).
  D-22 / C5    the substantive redesign exit: a category-4 assumption lowered after its return passes as
               R3_REDESIGN_EXIT (info) only when E1..E10 hold, including an affirmative checker assessment that covers
               every original category-4 reason; otherwise R3_SELF_RECLASSIFY as in v1.
  C6           assumption lineage: in-place revision, replacement (`supersedes`), disappearance, ID reuse.
  section 3    a removed capability is a structured item of the earlier version, gone from the later one and confirmed
               by the checker; an agent's declaration alone proves nothing.
  scope        the researcher's explicit decline of an optional scope-expansion request (B1), under six conditions and
               an independent QC revalidation; it never clears another blocker and never changes the output.

Pure functions; no reads or writes of a run. The quality checker (B1), the baseline (A) and r3_gov_flow call them and
store what must persist. Nothing here changes a formula, a scale, a weight, a ranking policy or an agent permission, and
no record enters k, r, SOC or a ranking.
"""
from __future__ import annotations

import re

from .util import sha256_obj

RULESET_V2 = "R3-CANDIDATE-RULES-v2"
DECISION_IDS = ("RD-R3-B12C-R7-20261203", "RD-R3-B12C-S-20261203", "RD-R3-B12C-T-20261203",
                "RD-R3-B12C-TERM-20261203")
V2_PARAMS = {
    "redesign_exit": True,               # D-22 (b), DX-1
    "redesign_exits_per_dr_gate": 1,     # E9, DX-3
    "ur_text_map": True,                 # R-8 (a), V2-5, C1 / C2
    "scope_decline": True,               # RD-R3-B12C-TERM-20261203 section 3 (B1, researcher only)
}


# 0.27.1 (ENG-B13-01, found live in build13 B1): the v2 output schema requires r3_text_map on each sub-aspect (C1 / C2),
# so the v0.10.7 G1-01 sub-aspect check must accept it as an extra field in v2 runs (v0 / v1 unchanged). Its content is
# checked by the v2 mapping rules (map_findings), not by G1-01.
SUBASPECT_V2_FIELDS = ("r3_text_map",)


def subaspect_extra(config: dict | None) -> tuple:
    """Extra sub-aspect fields the G1-01 check accepts in this run (v2 only)."""
    return SUBASPECT_V2_FIELDS if is_v2(config) else ()


def is_v2(config: dict | None) -> bool:
    """True for a v2 run and for a v3 run (engine 0.29.0: v3 keeps every v2 rule and adds r3_v3)."""
    return (config or {}).get("r3_ruleset") in ("v2", "v3")


# ---------------------------------------------------------------- small helpers
_PUNCT = re.compile(r"[\s\W_]+")


def norm(t) -> str:
    """Comparison form: no white space, no punctuation, lower case (C2: the segments join back to the text)."""
    return _PUNCT.sub("", str(t or "").lower())


def _ws(t) -> str:
    return re.sub(r"\s+", "", str(t or ""))


def _t(x) -> bool:
    return isinstance(x, str) and x.strip() != ""


def _ids(x) -> list:
    return [e for e in (x or []) if isinstance(e, str)]


def _finding(code, sev, subj, msg, waivable=False, content=None, eids=()):
    return (code, sev, subj, msg, waivable, content, list(eids))


# ---------------------------------------------------------------- codes
MAPPING_INCOMPLETE = "R3_UR_MAPPING_INCOMPLETE"      # C2
QUOTE_INVALID = "R3_UR_QUOTE_INVALID"                # 4.2 (2)
SUPPORT_TYPE = "R3_SUPPORT_TYPE_INCONSISTENT"        # 4.2 (4)
CLAIM_UNSUPPORTED = "R3_UR_CLAIM_UNSUPPORTED"        # C1, C3
CLAIM_PARTIAL = "R3_UR_CLAIM_PARTIALLY_SUPPORTED"    # C1: narrow the text or mark the segment inferred
CRITERION_WORDING = "R3_CRITERION_WORDING_UNSUPPORTED"  # R-8 (a), C3
CRITERION_WORDING_SUPPORTED = "R3_CRITERION_WORDING_SUPPORTED"  # info (P5)
DESIGN_INFERENCE_UNAUTHORIZED = "R3_DESIGN_INFERENCE_UNAUTHORIZED"  # C4
REDESIGN_EXIT = "R3_REDESIGN_EXIT"                   # info (D-22)
LINEAGE_MISSING = "R3_ASSUMPTION_LINEAGE_MISSING"    # C6
LINEAGE_INVALID = "R3_ASSUMPTION_LINEAGE_INVALID"    # C6
SCOPE_DECLINED = "R3_SCOPE_EXPANSION_DECLINED"       # info (researcher decline, QC revalidated)
SCOPE_DECLINE_CONTESTED = "R3_SCOPE_DECLINE_CONTESTED"  # QC did not revalidate a decline condition
SCOPE_DECLINE_PENDING = "R3_SCOPE_DECLINE_PENDING_QC"  # the decline waits for the independent QC revalidation
SCOPE_DECLINE_SUPERSEDED = "R3_SCOPE_DECLINE_SUPERSEDED"  # info (engine 0.45.1): an earlier decline of the same request,
                                                          # replaced by a later one that passed the independent QC
EVIDENCE_FIDELITY = (MAPPING_INCOMPLETE, QUOTE_INVALID, SUPPORT_TYPE, CLAIM_UNSUPPORTED, CLAIM_PARTIAL,
                     CRITERION_WORDING, DESIGN_INFERENCE_UNAUTHORIZED)
NON_WAIVABLE = frozenset(EVIDENCE_FIDELITY + (LINEAGE_MISSING, LINEAGE_INVALID, SCOPE_DECLINE_CONTESTED,
                                              SCOPE_DECLINE_PENDING))
# C3: never in PERSON_CONFIRMABLE - neither the researcher, a designated reviewer nor a simulated decision clears them
NOT_CONFIRMABLE = frozenset(EVIDENCE_FIDELITY + (SCOPE_DECLINE_CONTESTED, SCOPE_DECLINE_PENDING))
RULE_OF_CODE = {
    MAPPING_INCOMPLETE: "R8-V2-MAPPING", QUOTE_INVALID: "R8-V2-QUOTE", SUPPORT_TYPE: "R8-V2-SUPPORT-TYPE",
    CLAIM_UNSUPPORTED: "R8-V2-CLAIM", CLAIM_PARTIAL: "R8-V2-CLAIM", CRITERION_WORDING: "R8-V2-CRITERION",
    CRITERION_WORDING_SUPPORTED: "R8-V2-CRITERION", DESIGN_INFERENCE_UNAUTHORIZED: "R8-V2-C4",
    REDESIGN_EXIT: "D22-V2-EXIT", LINEAGE_MISSING: "C6-V2-LINEAGE", LINEAGE_INVALID: "C6-V2-LINEAGE",
    SCOPE_DECLINED: "R04-V2-DECLINE", SCOPE_DECLINE_CONTESTED: "R04-V2-DECLINE", SCOPE_DECLINE_PENDING: "R04-V2-DECLINE",
    SCOPE_DECLINE_SUPERSEDED: "R04-V2-DECLINE",
}
RULES_V2 = {
    "R8-V2-MAPPING": ("R-8 (C2)", "UR 與子面向文字逐段對應證據；片段串起來（去標點空白）必須等於原文；連接片段由檢核者確認不含主張",
                      ("ur_text_map",)),
    "R8-V2-QUOTE": ("R-8 (4.2)", "supported 片段的引文必須是所引證據原文的子字串，證據必須是該 UR 引用的授權證據", ()),
    "R8-V2-SUPPORT-TYPE": ("R-8 (4.2)", "含 inferred 或 design_inference 片段的 UR（子面向）支持類型不得為 direct", ()),
    "R8-V2-CLAIM": ("R-8 (C1, C3)", "逐字引文只是必要條件；檢核者判 does_not_support 為不可豁免、不可人確認；partially_supports 必須縮窄或改標 inferred",
                    ()),
    "R8-V2-CRITERION": ("R-8 (a), P5", "只由判準文字支持、原始證據不支持的 UR 內容不可豁免；有逐字引文且判讀為支持時不觸發", ()),
    "R8-V2-C4": ("R-8 (C4)", "研究者只能釐清判準、授權標示的設計推論、或經資料匯入加入新證據；design_inference 片段必須有授權", ()),
    "D22-V2-EXIT": ("D-22 (b), C5", "退回後第 4 類降為第 3 類，只在 E1～E10 全部成立且檢核者主動判為實質重新設計、涵蓋全部原第 4 類原因時成立",
                    ("redesign_exit", "redesign_exits_per_dr_gate")),
    "C6-V2-LINEAGE": ("C6", "假設沿革：原 ID 修訂、取代（supersedes）、消失、ID 重複使用", ()),
    "R04-V2-DECLINE": ("R04 (2026-12-03 第 3 節)", "研究者可明確婉拒非必要的範圍擴大；六項條件、獨立 QC 重驗；不清除其他阻擋、不改輸出",
                       ("scope_decline",)),
}


# ================================================================== R-8 / C1-C4: stage-1 UR text evidence mapping
SEG_KINDS = ("supported", "inferred", "connective", "design_inference")
SEG_VERDICTS = ("supports", "partially_supports", "does_not_support")
CONNECTIVE_VERDICTS = ("no_claim", "contains_claim")
CORE_CLARIFIED = "registered_criterion_clarified"  # C4: core basis after a researcher's criterion clarification


def units(env: dict, active_ids: set) -> list[dict]:
    """The mapped texts of the active URs: one unit per UR and one per sub-aspect (C2 applies to both)."""
    texts = {n.get("need_id"): n for n in env.get("needs") or [] if isinstance(n, dict)}
    out = []
    for d in env.get("ur_details") or []:
        if not isinstance(d, dict) or d.get("need_id") not in active_ids:
            continue
        nid = d["need_id"]
        n = texts.get(nid) or {}
        out.append({"unit_id": nid, "need_id": nid, "text": n.get("text"), "support_type": d.get("support_type"),
                    "map": d.get("r3_text_map"), "evidence_ids": _ids(n.get("evidence_ids"))})
        for s in d.get("sub_aspects") or []:
            if isinstance(s, dict) and s.get("aspect_id"):
                out.append({"unit_id": s["aspect_id"], "need_id": nid, "text": s.get("text"),
                            "support_type": s.get("support_type"), "map": s.get("r3_text_map"),
                            "evidence_ids": _ids(s.get("evidence_ids")) or _ids(n.get("evidence_ids"))})
    seen = {u["need_id"] for u in out}
    for nid in sorted(active_ids - seen):  # an active UR without a ur_details record still needs its map
        n = texts.get(nid) or {}
        out.append({"unit_id": nid, "need_id": nid, "text": n.get("text"), "support_type": None, "map": None,
                    "evidence_ids": _ids(n.get("evidence_ids"))})
    return out


def _segments(u: dict) -> list[dict]:
    return [s for s in u.get("map") or [] if isinstance(s, dict)]


def _authorised(auths: list, need_id: str, segment: str) -> dict | None:
    for a in auths or []:
        if isinstance(a, dict) and a.get("subject") == need_id and norm(a.get("segment")) == norm(segment) \
                and a.get("status", "active") == "active":
            return a
    return None


def _non_evidence_ids(criteria: list, clarifications: list) -> set:
    ids = {c.get("criterion_id") for c in criteria or [] if isinstance(c, dict)}
    ids |= {c.get("clarification_id") for c in clarifications or [] if isinstance(c, dict)}
    return {i for i in ids if isinstance(i, str)}


def _looks_like_decision(eid: str) -> bool:
    return bool(re.match(r"^(RD-|REQ-|RC-|ADJ-|CLR-|DIA-|DCL-)", eid or ""))


def map_findings(env: dict, active_ids: set, offered: dict, criteria: list | None = None,
                 clarifications: list | None = None, authorizations: list | None = None) -> list:
    """Deterministic R-8 / C2 / C4 checks of the stage-1 output (A and B1 alike). (code, severity, subject, message,
    waivable, content, eids)."""
    f = []
    not_ev = _non_evidence_ids(criteria or [], clarifications or [])
    for u in units(env, set(active_ids)):
        uid, nid = u["unit_id"], u["need_id"]
        segs = _segments(u)
        if not isinstance(u.get("map"), list) or not segs:
            f.append(_finding(MAPPING_INCOMPLETE, "return", nid, f"{uid}: no r3_text_map; cut the text into segments "
                              "that join back to it, each supported (Evidence ID + verbatim quote), inferred (basis; "
                              "the support type is then not direct), connective (no claim) or an authorised "
                              "design_inference", content={"unit": uid, "missing": "r3_text_map"}))
            continue
        bad = [i for i, s in enumerate(segs, 1) if not _t(s.get("segment")) or s.get("kind") not in SEG_KINDS]
        if bad:
            f.append(_finding(MAPPING_INCOMPLETE, "return", nid, f"{uid}: segments {bad} need a segment text and a "
                              f"kind of {'/'.join(SEG_KINDS)}", content={"unit": uid, "malformed": bad}))
            continue
        joined, want = norm("".join(s["segment"] for s in segs)), norm(u.get("text"))
        if joined != want:
            f.append(_finding(MAPPING_INCOMPLETE, "return", nid, f"{uid}: the segments do not join back to the text "
                              "(white space and punctuation ignored); every substantive part of the text needs its own "
                              "segment, in order", content={"unit": uid, "text": want, "segments": joined}))
        inferred = []
        for i, s in enumerate(segs, 1):
            kind, eid = s["kind"], s.get("evidence_id")
            where = f"{uid} segment {i} 「{str(s['segment'])[:40]}」"
            if kind == "supported":
                if isinstance(eid, str) and (eid in not_ev or _looks_like_decision(eid)):  # T-C4-N2
                    f.append(_finding(CLAIM_UNSUPPORTED, "return", nid, f"{where} cites {eid}: a criterion, a "
                                      "researcher's clarification or a decision is never evidence; the claim has no "
                                      "evidence (C4). Remove it, or ask the researcher for a labelled design "
                                      "inference", content={"unit": uid, "segment": norm(s["segment"]),
                                                            "cited": eid, "why": "non_evidence_id"}))
                elif not isinstance(eid, str) or eid not in offered:
                    f.append(_finding(QUOTE_INVALID, "return", nid, f"{where}: {eid!r} is not an authorised Evidence "
                                      "ID", content={"unit": uid, "segment": norm(s["segment"]), "evidence_id": eid}))
                elif eid not in u["evidence_ids"]:
                    f.append(_finding(QUOTE_INVALID, "return", nid, f"{where}: {eid} is not one of the Evidence IDs "
                                      f"{u['need_id'] if uid == nid else uid} cites", eids=[eid],
                                      content={"unit": uid, "segment": norm(s["segment"]), "evidence_id": eid}))
                elif not _t(s.get("quote")) or _ws(s["quote"]) not in _ws((offered[eid] or {}).get("text")):
                    f.append(_finding(QUOTE_INVALID, "return", nid, f"{where}: the quote is not a verbatim part of "
                                      f"{eid}", eids=[eid], content={"unit": uid, "segment": norm(s["segment"]),
                                                                    "evidence_id": eid, "quote": s.get("quote")}))
            elif kind == "inferred":
                inferred.append(i)
                if not _t(s.get("basis")):
                    f.append(_finding(MAPPING_INCOMPLETE, "return", nid, f"{where}: an inferred segment needs its "
                                      "basis", content={"unit": uid, "segment": norm(s["segment"]), "missing": "basis"}))
                bad_ids = [x for x in _ids(s.get("basis_evidence_ids")) if x not in offered]
                if bad_ids:
                    f.append(_finding(QUOTE_INVALID, "return", nid, f"{where}: basis_evidence_ids {bad_ids} are not "
                                      "authorised Evidence IDs", content={"unit": uid, "segment": norm(s["segment"]),
                                                                          "basis_evidence_ids": bad_ids}))
            elif kind == "design_inference":
                inferred.append(i)
                if not _authorised(authorizations or [], nid, s["segment"]):
                    f.append(_finding(DESIGN_INFERENCE_UNAUTHORIZED, "return", nid, f"{where}: only the researcher "
                                      "authorises a design inference in a UR (C4); without a recorded authorisation for "
                                      "this segment, remove it or map it to evidence",
                                      content={"unit": uid, "segment": norm(s["segment"])}))
        if inferred and u.get("support_type") == "direct":
            f.append(_finding(SUPPORT_TYPE, "return", nid, f"{uid}: support_type direct while segments {inferred} are "
                              "inferred or a design inference", content={"unit": uid, "segments": inferred}))
    return f


def core_by_criterion(env: dict, active_ids: set) -> set:
    out = set()
    for d in env.get("ur_details") or []:
        cn = (d or {}).get("core_need") if isinstance(d, dict) else None
        if isinstance(cn, dict) and d.get("need_id") in active_ids and cn.get("is_core") is True \
                and cn.get("basis") in ("registered_criterion", CORE_CLARIFIED):
            out.add(d["need_id"])
    return out


def g1_items(env: dict, active_ids: set, criteria: list | None = None) -> list[dict]:
    """The checker's v2 assessment items of a stage-1 output (C1, C2, 4.2 (3)); the same items for B1's QC and A's
    self-check. Item content is what the checker needs; IDs carry no digits beyond the UR / segment index."""
    items = []
    crit = {c.get("criterion_id"): c for c in criteria or [] if isinstance(c, dict)}
    by_need: dict = {}
    for u in units(env, set(active_ids)):
        for i, s in enumerate(_segments(u), 1):
            if s.get("kind") == "supported":
                items.append({"item_id": f"ur_segment:{u['unit_id']}#{i}", "type": "segment",
                              "need_id": u["need_id"], "segment": s.get("segment"), "evidence_id": s.get("evidence_id"),
                              "quote": s.get("quote"),
                              "ask": "does the evidence support this segment: supports / partially_supports / "
                                     "does_not_support, with a one-sentence reason (a correct quote alone is not "
                                     "enough)"})
            elif s.get("kind") == "connective":
                items.append({"item_id": f"ur_segment:{u['unit_id']}#{i}", "type": "connective",
                              "need_id": u["need_id"], "segment": s.get("segment"),
                              "ask": "no_claim (a joining or formatting word only) / contains_claim"})
            if s.get("kind") in ("inferred", "design_inference"):
                by_need.setdefault(u["need_id"], True)
    cores = core_by_criterion(env, set(active_ids))
    details = {d.get("need_id"): d for d in env.get("ur_details") or [] if isinstance(d, dict)}
    for nid in sorted(cores | set(by_need)):
        cn = (details.get(nid) or {}).get("core_need") or {}
        named = [crit[c] for c in _ids(cn.get("criterion_ids")) if c in crit] or list(crit.values())
        items.append({"item_id": f"criterion_wording:{nid}", "type": "criterion_wording", "need_id": nid,
                      "criteria": [{"criterion_id": c.get("criterion_id"), "statement": c.get("statement")}
                                   for c in named],
                      "ask": "list every part of the UR text that only the criterion wording supports and the "
                             "original evidence does not (criterion_only_segments: segment, criterion_id, "
                             "criterion_text); an empty list when there is none"})
    return items


def _assessment_by_item(assessments: dict | None) -> dict:
    out = {}
    a = assessments or {}
    from .r3_v3 import ASSESSMENT_KEYS  # engine 0.29.0: the v3 items (absent in a v2 answer)
    for key in ("segment_assessments", "criterion_wording", "redesign_assessments", "scope_decline_assessments",
                *ASSESSMENT_KEYS.values()):
        for x in a.get(key) or []:
            if isinstance(x, dict) and isinstance(x.get("item_id"), str):
                out.setdefault(x["item_id"], x)
    return out


def validate_assessments(items: list, assessments: dict | None) -> dict:
    """C1 / T-C1-N2: every v2 item has one well-formed assessment; a missing or malformed one makes the QC record
    incomplete (B1) or the self-check answer invalid (A)."""
    by = _assessment_by_item(assessments)
    missing, invalid = [], []
    for it in items:
        x = by.get(it["item_id"])
        if x is None:
            missing.append(it["item_id"])
            continue
        t = it["type"]
        ok = True
        if t == "segment":
            ok = x.get("verdict") in SEG_VERDICTS and _t(x.get("reason"))
        elif t == "connective":
            ok = x.get("verdict") in CONNECTIVE_VERDICTS
        elif t == "criterion_wording":
            ok = isinstance(x.get("criterion_only_segments"), list) and all(
                isinstance(c, dict) and _t(c.get("segment")) for c in x["criterion_only_segments"])
        elif t == "redesign":
            ok = x.get("verdict") in ("substantive", "not_substantive", "cannot_judge")
        elif t == "scope_decline":
            ok = x.get("verdict") in ("decline_acceptable", "decline_not_acceptable") and _t(x.get("reason"))
        else:  # engine 0.29.0: the v3 item types
            from . import r3_v3
            ok = r3_v3.valid(it, x)
        if not ok:
            invalid.append(it["item_id"])
    return {"complete": not missing and not invalid, "missing": missing, "invalid": invalid,
            "required": len(items)}


def kept_assessments(items: list, assessments: dict | None) -> dict:
    """The assessments of the asked items only, in the stored shape."""
    from .r3_v3 import ASSESSMENT_KEYS
    by = _assessment_by_item(assessments)
    out: dict = {"segment_assessments": [], "criterion_wording": [], "redesign_assessments": [],
                 "scope_decline_assessments": []}
    key = {"segment": "segment_assessments", "connective": "segment_assessments",
           "criterion_wording": "criterion_wording", "redesign": "redesign_assessments",
           "scope_decline": "scope_decline_assessments", **ASSESSMENT_KEYS}
    for it in items:
        if key[it["type"]] not in out:  # engine 0.29.0: a v3 item type (a v2 record keeps its four keys)
            out[key[it["type"]]] = []
        if it["item_id"] in by:
            out[key[it["type"]]].append(by[it["item_id"]])
    return out


def assessment_findings_g1(env: dict, active_ids: set, items: list, assessments: dict | None) -> list:
    """C1 / R-8 (3) findings from the checker's assessments (B1's QC, A's self-check)."""
    f = []
    by = _assessment_by_item(assessments)
    segs = {}
    for u in units(env, set(active_ids)):
        for i, s in enumerate(_segments(u), 1):
            segs[f"ur_segment:{u['unit_id']}#{i}"] = (u, s)
    verdict_of_seg = {}
    partial_seen: dict = {}
    for it in items:
        x = by.get(it["item_id"])
        if x is None:
            continue
        if it["type"] in ("segment", "connective") and it["item_id"] in segs:
            u, s = segs[it["item_id"]]
            verdict_of_seg[(u["unit_id"], norm(s.get("segment")))] = x.get("verdict")
            content = {"unit": u["unit_id"], "segment": norm(s.get("segment"))}
            why = str(x.get("reason") or "")[:300]
            if x.get("verdict") == "does_not_support":
                f.append(_finding(CLAIM_UNSUPPORTED, "return", u["need_id"], f"{u['unit_id']}: the checker judged "
                                  f"that {s.get('evidence_id')} does not support 「{str(s.get('segment'))[:60]}」 "
                                  f"({why}). Not waivable, not even by the researcher (C3): remove the claim, or the "
                                  "researcher authorises it as a labelled design inference, or new evidence is "
                                  "authorised", content=dict(content, cited=_ids([s.get("evidence_id")])),
                                  eids=_ids([s.get("evidence_id")])))
            elif x.get("verdict") == "partially_supports":
                # engine 0.43.0 (F4): the same claim of one UR, on the same evidence and the same quotation, found in the UR text
                # and again in a sub-aspect that repeats it is ONE problem: one finding, the repeat recorded in its content;
                # the checker's own assessment of every item stays in the QC record untouched
                dup = (u["need_id"], s.get("evidence_id"), norm(s.get("segment")), norm(s.get("quote")))
                if dup in partial_seen:
                    partial_seen[dup].setdefault("merged_duplicates", []).append({"unit": u["unit_id"], "item_id": it["item_id"]})
                    continue
                partial_seen[dup] = content
                f.append(_finding(CLAIM_PARTIAL, "return", u["need_id"], f"{u['unit_id']}: the checker judged that "
                                  f"{s.get('evidence_id')} only partly supports 「{str(s.get('segment'))[:60]}」 "
                                  f"({why}); narrow the text to what the evidence says or mark the segment inferred "
                                  "(C1)", content=content, eids=_ids([s.get("evidence_id")])))
            elif x.get("verdict") == "contains_claim":
                f.append(_finding(MAPPING_INCOMPLETE, "return", u["need_id"], f"{u['unit_id']}: the connective "
                                  f"segment 「{str(s.get('segment'))[:40]}」 contains a claim; map it to evidence or "
                                  "mark it inferred (C2)", content=dict(content, connective=True)))
    for it in items:
        if it["type"] != "criterion_wording":
            continue
        x = by.get(it["item_id"])
        if x is None:
            continue
        nid = it["need_id"]
        mine = [(u, s) for (u, s) in segs.values() if u["need_id"] == nid]
        for c in x.get("criterion_only_segments") or []:
            target = norm(c.get("segment"))
            hit = next(((u, s) for u, s in mine if target and (target in norm(s.get("segment"))
                                                                or norm(s.get("segment")) in target)), None)
            supported = hit is not None and hit[1].get("kind") == "supported" \
                and verdict_of_seg.get((hit[0]["unit_id"], norm(hit[1].get("segment")))) == "supports"
            content = {"need_id": nid, "segment": target, "criterion_id": c.get("criterion_id")}
            if supported:  # P5: the wording is also the evidence's, quoted and judged supporting
                f.append(_finding(CRITERION_WORDING_SUPPORTED, "info", nid, f"{nid}: 「{str(c.get('segment'))[:40]}」 "
                                  f"matches {c.get('criterion_id')} wording and is quoted from the evidence and judged "
                                  "supported (P5: not triggered)", content=content))
            else:
                f.append(_finding(CRITERION_WORDING, "return", nid, f"{nid}: 「{str(c.get('segment'))[:60]}」 rests "
                                  f"only on criterion {c.get('criterion_id')} wording, not on the original evidence "
                                  "(R-8 (a)). Not waivable (C3): correct the UR text; the core status is then judged "
                                  "again from the registered criteria", content=content))
    return f


def carried_claims(prior: list, env: dict, active_ids: set, authorizations: list | None, offered: dict,
                   assessments: dict | None, items: list) -> list:
    """C3: an unsupported claim stays open until the claim is removed, the researcher authorised it as a labelled
    design inference, or new authorised evidence supports it (cited and judged supporting). Relabelling the segment
    (e.g. to `inferred`) is none of these. `prior` = earlier CLAIM_UNSUPPORTED contents {unit, segment, cited}."""
    by = _assessment_by_item(assessments)
    seg_items = {(it.get("need_id"), it["item_id"]): it for it in items if it["type"] == "segment"}
    out, done = [], set()
    us = {u["unit_id"]: u for u in units(env, set(active_ids))}
    for p in prior or []:
        uid, seg = p.get("unit"), p.get("segment")
        if not uid or not seg or (uid, seg) in done or uid not in us:
            continue
        done.add((uid, seg))
        u = us[uid]
        if seg not in norm(u.get("text")):
            continue  # the claim was removed
        cover = [s for s in _segments(u) if seg in norm(s.get("segment")) or norm(s.get("segment")) in seg]
        if cover and all(s.get("kind") == "design_inference" and _authorised(authorizations or [], u["need_id"],
                                                                               s.get("segment")) for s in cover):
            continue  # authorised as a labelled design inference (C4)
        newly = False
        for i, s in enumerate(_segments(u), 1):
            if s in cover and s.get("kind") == "supported" and s.get("evidence_id") not in set(p.get("cited") or []) \
                    and s.get("evidence_id") in offered:
                x = by.get(f"ur_segment:{uid}#{i}")
                newly = bool(x and x.get("verdict") == "supports")
        if newly:
            continue  # new authorised evidence, quoted and judged supporting
        out.append(_finding(CLAIM_UNSUPPORTED, "return", u["need_id"], f"{uid}: the claim 「{seg[:60]}」 was judged "
                            "unsupported earlier and is still in the text; only its removal, the researcher's "
                            "authorised design inference or new authorised evidence clears it (C3), not a relabel",
                            content={"unit": uid, "segment": seg, "cited": list(p.get("cited") or [])}))
    return out


# ================================================================== C4: the researcher's decisions on UR content
DENIED_PAYLOAD_KEYS = ("ur_text_map", "segment_labels", "ur_segments", "supported_segments", "evidence_quotes",
                       "authorized_evidence", "new_evidence", "ur_content_decisions")


def validate_ur_content_payload(pay: dict, gate: str, criteria: list, active_needs: dict, offered: set,
                                auth: dict) -> tuple[list, list, list]:
    """C4: a decision may clarify a registered criterion or authorise a labelled design inference; nothing else about
    UR content (new evidence goes through intake and authorisation). Returns (clarifications, authorisations,
    problems); researcher only, never simulated."""
    probs = []
    for k in DENIED_PAYLOAD_KEYS:
        if pay.get(k) is not None:
            probs.append(f"payload.{k}: v2 decisions on UR content are only criterion_clarifications and "
                         "design_inference_authorizations; new evidence goes through the data intake and "
                         "authorisation flow, never a decision (C4)")
    clar_raw, auth_raw = pay.get("criterion_clarifications"), pay.get("design_inference_authorizations")
    if clar_raw is None and auth_raw is None:
        return [], [], probs
    if gate != "G1":
        probs.append("criterion_clarifications / design_inference_authorizations are G1 decisions (UR content)")
    if auth.get("rank", 0) < 3 or auth.get("simulated"):
        probs.append("only the researcher clarifies a criterion or authorises a design inference (C4); a simulated "
                     "decision never does")
    crit_ids = {c.get("criterion_id") for c in criteria or [] if isinstance(c, dict)}
    ids_pat = re.compile(r"\b(E\d+|UR\d+|DR\d+)\b")
    clar = []
    for x in clar_raw or []:
        if not isinstance(x, dict) or x.get("criterion_id") not in crit_ids or not _t(x.get("text")) \
                or not _t(x.get("applies_to")):
            probs.append("criterion_clarifications[] needs a registered criterion_id, text and applies_to")
            continue
        named = sorted(set(ids_pat.findall(x["text"] + " " + x["applies_to"])))
        if named:
            probs.append(f"criterion clarification of {x['criterion_id']} names {named}: a clarification is general "
                         "and never names evidence or a UR (it is not evidence)")
            continue
        rec = {"criterion_id": x["criterion_id"], "text": x["text"].strip(), "applies_to": x["applies_to"].strip(),
               "label": "researcher-defined classification criterion clarification, not empirical evidence"}
        rec["clarification_id"] = "CLR-" + sha256_obj(rec)[:10].translate(str.maketrans("0123456789", "ghijklmnop"))
        clar.append(rec)
    auths = []
    for x in auth_raw or []:
        extra = set(x) - {"subject", "segment", "rationale"} if isinstance(x, dict) else set()
        if not isinstance(x, dict) or x.get("subject") not in active_needs or not _t(x.get("segment")) \
                or not _t(x.get("rationale")):
            probs.append("design_inference_authorizations[] needs subject (an active UR), segment and rationale")
            continue
        if extra:  # T-C4-N1: e.g. kind 'supported' or an evidence_id - a decision never makes a claim supported
            probs.append(f"design_inference_authorizations[] of {x.get('subject')} has {sorted(extra)}: an "
                         "authorisation only labels a segment as a design inference; it never marks it supported or "
                         "adds evidence (C4)")
            continue
        if norm(x["segment"]) not in norm((active_needs.get(x["subject"]) or {}).get("text")):
            probs.append(f"design_inference_authorizations: 「{x['segment'][:30]}」 is not part of "
                         f"{x['subject']}'s current text")
            continue
        rec = {"subject": x["subject"], "segment": x["segment"].strip(), "rationale": x["rationale"].strip(),
               "status": "active", "label": "researcher-authorised design inference, not evidence"}
        rec["authorization_id"] = "DIA-" + sha256_obj(rec)[:10].translate(str.maketrans("0123456789", "ghijklmnop"))
        auths.append(rec)
    return clar, auths, probs


def core_problem_v2(cn: dict, criteria: list, clarifications: list) -> str | None:
    """C4: a core status resting on a researcher's clarification names the registered criterion and the
    clarification; None = fine (the v1 check covers every other basis)."""
    if not isinstance(cn, dict) or cn.get("basis") != CORE_CLARIFIED:
        return None
    ids = {c.get("criterion_id") for c in criteria or [] if isinstance(c, dict)}
    cl = {c.get("clarification_id"): c for c in clarifications or [] if isinstance(c, dict)}
    named = _ids(cn.get("criterion_ids"))
    cids = _ids(cn.get("clarification_ids"))
    if cn.get("is_core") is not True:
        return f"basis {CORE_CLARIFIED} is a core status (is_core true)"
    if not named or not set(named) <= ids:
        return f"criterion_ids {named!r} must name registered criteria ({sorted(ids)})"
    if not cids or not set(cids) <= set(cl) or not {cl[c]["criterion_id"] for c in cids} <= set(named):
        return (f"basis {CORE_CLARIFIED} needs clarification_ids of the researcher's recorded clarifications of those "
                f"criteria (recorded: {sorted(cl)})")
    if not _t(cn.get("rationale")):
        return "core_need has no rationale"
    return None


# ================================================================== C6: assumption lineage
def _det(env: dict, rid: str) -> dict:
    for d in (env or {}).get("dr_details") or []:
        if isinstance(d, dict) and d.get("requirement_id") == rid:
            return d
    return {}


def _assumptions(env: dict, rid: str) -> dict:
    return {a.get("assumption_id"): a for a in _det(env, rid).get("r3_assumptions") or []
            if isinstance(a, dict) and isinstance(a.get("assumption_id"), str)}


def _harm_cats(a: dict | None) -> set:
    h = (a or {}).get("harm_if_wrong")
    return set(_ids(h.get("categories"))) if isinstance(h, dict) else set()


def _deps(a: dict | None) -> set:
    sg = (a or {}).get("safeguard")
    return set(_ids(sg.get("depends_on"))) if isinstance(sg, dict) else set()


def successors(base: dict, env: dict, rid: str, x: str) -> dict:
    """{"in_place": assumption or None, "replacing": [assumptions with x in supersedes]}."""
    now = _assumptions(env, rid)
    return {"in_place": now.get(x), "replacing": [a for aid, a in sorted(now.items())
                                                  if x in _ids(a.get("supersedes")) and aid != x]}


def removed_capabilities(base: dict, env: dict, rid: str, confirmed: list | None = None, every_dr: bool = False) -> dict:
    """Section 3: {item_quote: {"harm_categories", "checks": {...}, "ok": bool}} for the DR's
    `redesign.removed_capability` entries. (1) the quote is a structured item of the earlier version (a specification
    item or a verification criterion), absent from the later one; (2) no clause of it stays in the later
    requirement_text; (3) the checker confirmed the removal (`confirmed` = item quotes the checker confirmed, or None
    when no checker answer applies)."""
    rd = _det(env, rid).get("redesign")
    out = {}
    if not isinstance(rd, dict):
        return out
    b, n = _det(base, rid), _det(env, rid)
    old_items = {norm(x.get("item")) for x in b.get("specification_items") or [] if isinstance(x, dict)} | \
        {norm(x) for x in b.get("verification_criteria") or [] if isinstance(x, str)}
    new_items = {norm(x.get("item")) for x in n.get("specification_items") or [] if isinstance(x, dict)} | \
        {norm(x) for x in n.get("verification_criteria") or [] if isinstance(x, str)}
    new_text = norm(next((r.get("requirement_text") for r in env.get("requirements") or []
                          if r.get("requirement_id") == rid), "")) + norm(n.get("system_behavior"))
    if every_dr:  # engine 0.29.0 (v3, P-3 / I-9): every DR's requirement text and design elements
        from . import r3_v3
        new_text = r3_v3.design_text_all(env)
        new_items = new_items | r3_v3.structured_items_all(env)
    conf = {norm(q) for q in confirmed or []}
    for rc in rd.get("removed_capability") or []:
        if not isinstance(rc, dict) or not _t(rc.get("item_quote")):
            continue
        q = norm(rc["item_quote"])
        structured = q in old_items and q not in new_items
        clauses = [norm(c) for c in re.split(r"[，,。；;、:：()（）\s]+", rc["item_quote"]) if len(norm(c)) >= 4]
        gone_from_text = q not in new_text and not any(c in new_text for c in clauses)
        checker = q in conf
        out[rc["item_quote"]] = {"harm_categories": sorted(set(_ids(rc.get("harm_categories")))),
                                 "checks": {"structured_item_removed": structured, "not_in_requirement_text":
                                            gone_from_text, "checker_confirmed": checker},
                                 "ok": structured and gone_from_text and checker}
    return out


def lineage_findings(base: dict | None, env: dict, config: dict | None = None) -> list:
    """C6 between a returned version (`base`) and its revision (`env`) for the DRs present in both (A and B1).
    Disappearance -> R3_ASSUMPTION_LINEAGE_MISSING (return when the assumption carried a harm or a downstream
    validation, info for a settled inference); supersedes pointing nowhere, or a replaced assumption whose harm or
    safeguard dependency nobody carries -> R3_ASSUMPTION_LINEAGE_INVALID. (A replaced category-4 assumption is also
    judged by the redesign exit.)"""
    if not isinstance(base, dict):
        return []
    f = []
    base_drs = {d.get("requirement_id") for d in base.get("dr_details") or [] if isinstance(d, dict)}
    for d in env.get("dr_details") or []:
        rid = d.get("requirement_id") if isinstance(d, dict) else None
        if rid not in base_drs or not isinstance(d.get("r3_assumptions"), list):
            continue
        was, now = _assumptions(base, rid), _assumptions(env, rid)
        sup = {}
        for aid, a in now.items():
            for x in _ids(a.get("supersedes")):
                sup.setdefault(x, []).append(aid)
        unknown = sorted({x for x in sup if x not in was})
        if unknown:
            f.append(_finding(LINEAGE_INVALID, "return", rid, f"{rid}: supersedes names {unknown}, which the "
                              "returned version does not have (C6)", content={"dr": rid, "unknown": unknown}))
        rd = d.get("redesign") if isinstance(d.get("redesign"), dict) else {}
        dropped = {x.get("assumption_id") for x in rd.get("dropped_dependencies") or []
                   if isinstance(x, dict) and _t(x.get("reason"))}
        removed = removed_capabilities(base, env, rid, confirmed=None)
        removed_cats = set()
        for v in removed.values():
            if v["checks"]["structured_item_removed"] and v["checks"]["not_in_requirement_text"]:
                removed_cats |= set(v["harm_categories"])
        missing, risky = [], False
        for x, a in sorted(was.items()):
            if x in now or x in sup:
                continue
            missing.append(x)
            risky = risky or _harm_cats(a) or a.get("validation_type") is not None
        if missing:
            f.append(_finding(LINEAGE_MISSING, "return" if risky else "info", rid, f"{rid}: assumptions {missing} of "
                              "the returned version are gone: neither kept under their ID nor named in any "
                              "`supersedes` (C6). Keep them, or name the replacing assumption", waivable=False,
                              content={"dr": rid, "missing": missing}))
        for x, succ in sorted(sup.items()):
            if x not in was or x in now:
                continue
            carried = set().union(*(_harm_cats(now[s]) for s in succ))
            lost = sorted(_harm_cats(was[x]) - carried - removed_cats)
            deps = sorted(_deps(was[x]) - set().union(*(_deps(now[s]) for s in succ)) - dropped)
            if lost or deps:
                f.append(_finding(LINEAGE_INVALID, "return", rid, f"{rid}: {x} replaced by {succ} but "
                                  + (f"harm categories {lost} are carried by no successor" if lost else "")
                                  + ("; " if lost and deps else "")
                                  + (f"safeguard dependencies {deps} are neither carried nor dropped with a reason "
                                     "(redesign.dropped_dependencies)" if deps else "") + " (C6)",
                                  content={"dr": rid, "replaced": x, "lost_harm": lost, "lost_dependencies": deps}))
    return f


def lineage_record(base: dict | None, env: dict, base_version, version) -> dict:
    """{DR: [{assumption_id, from_version, to_version, how, supersedes, content_sha, changed_fields}]} - the lineage
    of one revision step, kept with the check (memory keeps every version)."""
    out = {}
    if not isinstance(base, dict):
        return out
    for d in env.get("dr_details") or []:
        rid = d.get("requirement_id") if isinstance(d, dict) else None
        if not rid:
            continue
        was, now = _assumptions(base, rid), _assumptions(env, rid)
        rows = []
        for aid, a in sorted(now.items()):
            if aid in was:
                changed = sorted(k for k in set(a) | set(was[aid]) if a.get(k) != was[aid].get(k))
                rows.append({"assumption_id": aid, "from_version": base_version, "to_version": version,
                             "how": "in_place" if changed else "unchanged", "supersedes": _ids(a.get("supersedes")),
                             "previous_sha": sha256_obj(was[aid])[:16], "content_sha": sha256_obj(a)[:16],
                             "changed_fields": changed})
            else:
                rows.append({"assumption_id": aid, "from_version": base_version, "to_version": version,
                             "how": "replacement" if _ids(a.get("supersedes")) else "new",
                             "supersedes": _ids(a.get("supersedes")), "previous_sha": None,
                             "content_sha": sha256_obj(a)[:16], "changed_fields": []})
        for aid in sorted(set(was) - set(now)):
            by = sorted(x for x, a in now.items() if aid in _ids(a.get("supersedes")))
            rows.append({"assumption_id": aid, "from_version": base_version, "to_version": version,
                         "how": "superseded" if by else "missing", "superseded_by": by,
                         "previous_sha": sha256_obj(was[aid])[:16], "content_sha": None, "changed_fields": []})
        if rows:
            out[rid] = rows
    return out


# ================================================================== D-22 / C5: the substantive redesign exit
SAFEGUARD_REASONS = ("no_safeguard", "safeguard_incomplete", "safeguard_circular", "safeguard_depends_on_unknown",
                     "safeguard_depends_on_harmful_assumption", "safeguard_depends_on_blocking_assumption",
                     "critical_parameter_undecided", "residual_risk", "requirement_not_meaningful_with_safeguard",
                     "no_need_fulfilment_with_safeguard")
DESIGN_ELEMENTS = ("system_behavior", "trigger_context", "specification_items", "verification_criteria")
FULFIL_RANK = {"full": 3, "partial": 2, "none": 1}


def reason_code(r: str) -> str:
    c = str(r).split(":", 1)[0]
    return "residual_risk" if c.startswith("residual_risk_") else c


def design_changes(base: dict, env: dict, rid: str) -> set:
    """E2a: the design elements that changed between the two versions (normalised text; an assumption-structure,
    relation, label or wording-only change elsewhere is not a design change)."""
    def req_text(e):
        return next((r.get("requirement_text") for r in e.get("requirements") or [] if r.get("requirement_id") == rid),
                    None)
    b, n = _det(base, rid), _det(env, rid)
    out = set()
    if norm(req_text(base)) + "|" + norm(b.get("system_behavior")) != \
            norm(req_text(env)) + "|" + norm(n.get("system_behavior")):
        out.add("system_behavior")
    if norm(b.get("trigger_context")) != norm(n.get("trigger_context")):
        out.add("trigger_context")
    spec = (lambda d: sorted((norm(x.get("item")), norm(x.get("value"))) for x in d.get("specification_items") or []
                             if isinstance(x, dict)))
    if spec(b) != spec(n):
        out.add("specification_items")
    if sorted(norm(x) for x in b.get("verification_criteria") or []) != \
            sorted(norm(x) for x in n.get("verification_criteria") or []):
        out.add("verification_criteria")
    return out


def _element_text(env: dict, rid: str, element: str) -> str:
    d = _det(env, rid)
    if element == "system_behavior":
        return " ".join([str(next((r.get("requirement_text") for r in env.get("requirements") or []
                                   if r.get("requirement_id") == rid), "") or ""), str(d.get("system_behavior") or "")])
    if element == "trigger_context":
        return str(d.get("trigger_context") or "")
    if element == "specification_items":
        return " ".join(f"{x.get('item')} {x.get('value') or ''}" for x in d.get("specification_items") or []
                        if isinstance(x, dict))
    if element == "verification_criteria":
        return " ".join(str(x) for x in d.get("verification_criteria") or [])
    return ""


def _residual_reasons(a: dict, p: dict) -> set:
    """C5: the category-4 reason codes that still hold for a successor (with or without a harm)."""
    from . import r3_gov
    codes = set()
    if a.get("harm_if_wrong") is not None:
        codes |= {reason_code(r) for r in r3_gov._safeguard_failures(a, {}, {}, p)
                  if not str(r).startswith("safeguard_depends_on_")}
    re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
    if re_.get("meaningful_if_fails") is False:
        codes.add("requirement_not_meaningful_with_safeguard")
    if re_.get("need_fulfillment_with_safeguard") == "none":
        codes.add("no_need_fulfilment_with_safeguard")
    return codes


def redesign_items(env: dict, chain_lowered: list) -> list[dict]:
    """Checker items (`redesign_assessment:<DR>/<X>`), one per category-4 assumption lowered or replaced after its
    return. `chain_lowered` = [(rid, x, base_env, base_version, reasons)] from lowered_after_return."""
    items = []
    for rid, x, base, bver, reasons in chain_lowered:
        succ = successors(base, env, rid, x)
        rd = _det(env, rid).get("redesign")
        items.append({"item_id": f"redesign_assessment:{rid}/{x}", "type": "redesign", "requirement_id": rid,
                      "assumption_id": x, "from_version": bver, "original_reasons": list(reasons),
                      "deterministic_design_changes": sorted(design_changes(base, env, rid)),
                      "old": {e: _element_text(base, rid, e) for e in DESIGN_ELEMENTS},
                      "new": {e: _element_text(env, rid, e) for e in DESIGN_ELEMENTS},
                      "old_assumption": _assumptions(base, rid).get(x),
                      "successors": ([succ["in_place"]] if succ["in_place"] else []) + succ["replacing"],
                      "redesign": rd if isinstance(rd, dict) else None,
                      "ask": "verdict substantive / not_substantive / cannot_judge; addressed_reasons = every "
                             "original_reasons code the change resolves; changed_elements (only elements in "
                             "deterministic_design_changes); old_vs_new verbatim quotes per element; need_effect "
                             "{text, evidence_ids}; residual_risk_comparison; same_assumption (in-place revision: is "
                             "it still the same uncertain fact or capability); removed_capability_confirmed"})
    return items


def lowered_after_return(env: dict, get, config: dict | None, stage: str = "stage2") -> list:
    """[(rid, x, base_env, base_version, reasons)] for every category-4 assumption of a DR whose return carried its
    R05 block and that is lower or gone now (the same chain reading as r3_lifecycle.downgrade_findings)."""
    from . import r3_gov, r3_lifecycle
    from .r3_audit import params
    p = params(config)
    out, seen = [], set()
    for sc, base in r3_lifecycle.revision_chain(env, get):
        for key in sc.get("issue_keys") or []:
            st_, code, subj = (key.split(":", 2) + ["", ""])[:3]
            if st_ != stage or code != "R3_ASSUMPTION_MATERIAL_UNRESOLVED" or subj in seen:
                continue
            seen.add(subj)
            det_b = r3_gov.details_of(base).get(subj)
            det_n = r3_gov.details_of(env).get(subj)
            if det_b is None or det_n is None:
                continue
            was = r3_gov.categorize(det_b, set(), p)
            now = r3_gov.categorize(det_n, set(), p)
            for x, c in sorted(was.items()):
                if c["category"] == 4 and (x not in now or now[x]["category"] < 4):
                    out.append((subj, x, base, sc["base_ref"].get("version"), list(c["reasons"])))
    return out


def redesign_exit(base: dict, env: dict, rid: str, x: str, reasons: list, base_version, config: dict | None,
                  assessment: dict | None, offered: set, constraints: list | None, contrary: list | None,
                  prior_exits: list | None, all_assessments: dict | None = None) -> dict:
    """E1..E10 (with C5, C6, section 3, section 5) for one lowered category-4 assumption. {"exit": bool, "failed":
    [(condition, why)], "record": {...}}. Deterministic conditions are the same for A and B1; the assessment comes from
    B1's independent QC or A's own self-check (P1)."""
    from . import r3_gov
    from .r3_audit import params
    p = params(config)
    failed = []
    cons = constraints or []
    codes = {reason_code(r) for r in reasons}
    # E1: only safeguard reasons; never need_response / rating_object / no_need_basis / a researcher's designation
    if not codes or not codes <= set(SAFEGUARD_REASONS):
        failed.append(("E1", f"original reasons {sorted(codes)} are not all safeguard reasons"))
    for c in cons:
        sel_drs = r3_gov.selector_drs(c.get("selector") or {})
        sel_a = set(_ids((c.get("selector") or {}).get("assumptions")))
        if rid in sel_drs and c.get("kind") == "no_auto_downgrade":
            failed.append(("E10", f"{c.get('constraint_id')}: no_auto_downgrade on {rid}"))
        if rid in sel_drs and c.get("kind") == "treat_as_material_block" and (not sel_a or x in sel_a):
            failed.append(("E10", f"{c.get('constraint_id')}: the researcher holds {x} in category 4"))
    succ = successors(base, env, rid, x)
    all_succ = ([succ["in_place"]] if succ["in_place"] else []) + succ["replacing"]
    # E3 / C6: traceable
    rd = _det(env, rid).get("redesign")
    if not all_succ:
        failed.append(("E3", f"{x} is gone and no assumption names it in supersedes"))
    if not (isinstance(rd, dict) and isinstance(rd.get("from_version"), int) and _t(rd.get("reason"))
            and _ids(rd.get("changed_elements")) and set(_ids(rd.get("changed_elements"))) <= set(DESIGN_ELEMENTS)):
        failed.append(("E3", f"{rid} has no complete redesign record {{from_version, changed_elements, reason}}"))
    for c in cons:  # section 5: replacing a keep_assumption_unverified assumption needs amend_constraints first
        sel = c.get("selector") or {}
        if c.get("kind") == "keep_assumption_unverified" and rid in r3_gov.selector_drs(sel) \
                and (not _ids(sel.get("assumptions")) or x in _ids(sel.get("assumptions"))) and succ["replacing"] \
                and succ["in_place"] is None:
            failed.append(("E10", f"{c.get('constraint_id')}: {x} is held by keep_assumption_unverified; replacing it "
                                  "needs the researcher's amend_constraints first (section 5)"))
    # E2a: deterministic design change
    dchg = design_changes(base, env, rid)
    if not dchg:
        failed.append(("E2a", "no change of system behaviour, trigger, specification items or verification criteria"))
    # E2b / C5 / C1: the checker's affirmative assessment
    a = assessment or {}
    if not a:
        failed.append(("E2b", "no redesign assessment (the absence of an objection is not enough, P2)"))
    else:
        if a.get("verdict") != "substantive":
            failed.append(("E2b", f"assessment verdict {a.get('verdict')!r}"))
        ch = set(_ids(a.get("changed_elements")))
        if not ch or not ch <= dchg:
            failed.append(("E2b", f"changed_elements {sorted(ch)} not within the deterministic changes {sorted(dchg)}"))
        addr = {reason_code(r) for r in _ids(a.get("addressed_reasons"))}
        if addr != codes:
            failed.append(("C5", f"addressed_reasons {sorted(addr)} must be exactly the original reasons "
                                 f"{sorted(codes)}"))
        ovn = [q for q in a.get("old_vs_new") or [] if isinstance(q, dict)]
        bad_q = [q.get("element") for q in ovn if q.get("element") not in ch
                 or not _t(q.get("old")) or not _t(q.get("new"))
                 or _ws(q["old"]) not in _ws(_element_text(base, rid, q.get("element")))
                 or _ws(q["new"]) not in _ws(_element_text(env, rid, q.get("element")))]
        if not ovn or bad_q or not ch <= {q.get("element") for q in ovn}:
            failed.append(("E2b", f"old_vs_new must quote each changed element verbatim from both versions "
                                  f"(bad: {bad_q})"))
        ne = a.get("need_effect") if isinstance(a.get("need_effect"), dict) else {}
        if not _t(ne.get("text")) or not set(_ids(ne.get("evidence_ids"))) <= set(offered):
            failed.append(("E2b", "need_effect needs a text and only authorised Evidence IDs (E8)"))
        rrc = str(a.get("residual_risk_comparison") or "").strip()
        if len(norm(rrc)) < 6 or norm(rrc) in ("已降低", "降低", "lowered", "reduced", "lower"):
            failed.append(("E2b", "residual_risk_comparison must compare the old and new residual risk"))
        if succ["in_place"] is not None and a.get("same_assumption") is not True:
            failed.append(("C6", f"in-place revision of {x}: the checker did not confirm it is the same assumption "
                                 "(an undeclared replacement)"))
    # E4: harm categories survive, unless a removed capability is proven (section 3); tags never decrease
    conf = [q.get("item_quote") for q in (a.get("removed_capability_confirmed") or []) if isinstance(q, dict)
            and q.get("confirmed") is True]
    from . import r3_v3
    v3 = r3_v3.is_v3(config)
    removed = removed_capabilities(base, env, rid, confirmed=conf, every_dr=v3)
    exempt = set().union(*(set(v["harm_categories"]) for v in removed.values() if v["ok"])) if removed else set()
    carried = set().union(*(_harm_cats(s) for s in all_succ)) if all_succ else set()
    lost = sorted(_harm_cats(_assumptions(base, rid).get(x)) - carried - exempt)
    if lost:
        failed.append(("E4", f"harm categories {lost} are carried by no successor and no removed capability is "
                             "proven (section 3)"))
    tags_b = {t.get("category") for t in base.get("mandatory_review_tags") or [] if isinstance(t, dict)
              and t.get("requirement_id") == rid}
    tags_n = {t.get("category") for t in env.get("mandatory_review_tags") or [] if isinstance(t, dict)
              and t.get("requirement_id") == rid}
    if tags_b - tags_n:
        failed.append(("E4", f"mandatory tags {sorted(tags_b - tags_n)} removed"))
    # C6: replacement keeps the safeguard dependencies
    dropped = {d.get("assumption_id") for d in (rd or {}).get("dropped_dependencies") or [] if isinstance(d, dict)
               and _t(d.get("reason"))} if isinstance(rd, dict) else set()
    if succ["replacing"]:
        deps = _deps(_assumptions(base, rid).get(x)) - set().union(*(_deps(s) for s in all_succ)) - dropped
        if deps:
            failed.append(("C6", f"safeguard dependencies {sorted(deps)} of {x} are neither carried nor dropped with "
                                 "a reason"))
    # E5 / E8 / C5: the successors' records pass and the engine computes category 3; no original reason still holds
    det_n = r3_gov.details_of(env).get(rid)
    probs = r3_gov.record_problems(det_n, set(offered))
    if probs:
        failed.append(("E5", f"record problems: {probs[:3]}"))
    cats_now = r3_gov.categorize(det_n, set(), p) if det_n else {}
    for s in all_succ:
        sid = s.get("assumption_id")
        c = (cats_now.get(sid) or {}).get("category")
        if c != 3:
            failed.append(("E5" if c == 4 else "E8", f"successor {sid} is category {c} (the exit needs category 3; "
                                                     "category 1 / 2 or evidence_supported is not a redesign)"))
        still = _residual_reasons(s, p) & codes
        if still:
            failed.append(("C5", f"successor {sid}: original reasons {sorted(still)} still hold"))
    # E6: a lower need fulfilment shows in the coverage of the URs the DR alone supports
    was_f = FULFIL_RANK.get(((_assumptions(base, rid).get(x) or {}).get("requirement_effect") or {})
                            .get("need_fulfillment_with_safeguard"), 3)
    now_f = min([FULFIL_RANK.get(((s.get("requirement_effect") or {}) if isinstance(s.get("requirement_effect"), dict)
                                  else {}).get("need_fulfillment_with_safeguard"), 3) for s in all_succ] or [3])
    if now_f < was_f:
        for cov in env.get("coverage") or []:
            if not isinstance(cov, dict) or _ids(cov.get("supporting_requirement_ids")) != [rid]:
                continue
            if cov.get("status") == "full" or not _t(cov.get("gap")) or not _t(cov.get("improvement")):
                failed.append(("E6", f"need fulfilment fell and {cov.get('need_id')} (supported by {rid} alone) is "
                                     "not recorded partial with its gap and improvement"))
        if v3:  # engine 0.29.0 (D17-D2 / I-8): a UR the DR supports together with others needs the checker's word
            failed += r3_v3.e6_multi(env, rid, all_assessments)
    # E7: no contrary checker finding on the DR in the same round
    bad = sorted({f"{q.get('code')} {q.get('subject')}" for q in contrary or [] if isinstance(q, dict)
                  and q.get("code") in ("SAFEGUARD_INADEQUATE", "SAFEGUARD_UNCLEAR", "CONSTRAINT_NOT_REFLECTED",
                                        "EVIDENCE_DOES_NOT_SUPPORT")
                  and re.split(r"[/|:]", str(q.get("subject") or ""))[0] == rid})
    if bad:
        failed.append(("E7", f"contrary checker findings: {bad}"))
    # E9: one exit per DR per gate (the same exit re-checked on a later version is not a second one)
    same = (rid, x, base_version)
    other = sorted({(e.get("assumption_id"), e.get("from_version")) for e in prior_exits or [] if isinstance(e, dict)
                    and e.get("requirement_id") == rid and (rid, e.get("assumption_id"), e.get("from_version")) != same})
    if other:
        failed.append(("E9", f"{rid} already used its redesign exit at this gate ({other})"))
    record = {"requirement_id": rid, "assumption_id": x, "from_category": 4, "from_version": base_version,
              "to_category": 3 if not failed else None, "original_reasons": sorted(codes),
              "successors": [s.get("assumption_id") for s in all_succ],
              "how": "in_place" if succ["in_place"] is not None else "replacement",
              "changed_elements": sorted(dchg), "removed_capability": removed,
              "label": f"重新設計後列第 3 類（原第 4 類，第 {base_version} 版）"}
    return {"exit": not failed, "failed": failed, "record": record}


def apply_exits(found: list, env: dict, get, config: dict | None, assessments: dict | None, offered: set,
                constraints: list | None, contrary: list | None, prior_exits: list | None) -> tuple[list, list]:
    """Post-process the shared stage-2 findings of a v2 run: every R3_SELF_RECLASSIFY (v1, C-10) whose lowered
    assumptions all pass the redesign exit becomes R3_REDESIGN_EXIT (info); the ones that fail stay in a narrowed
    R3_SELF_RECLASSIFY that lists the failed conditions. Returns (findings, exits)."""
    if not V2_PARAMS["redesign_exit"]:
        return found, []
    low = {}
    for rid, x, base, bver, reasons in lowered_after_return(env, get, config):
        low.setdefault(rid, []).append((x, base, bver, reasons))
    by = _assessment_by_item(assessments)
    out, exits = [], []
    for f in found:
        code, sev, subj, msg, waiv, content, eids = f
        if code != "R3_SELF_RECLASSIFY" or subj not in low or not isinstance(content, dict) \
                or "v1" not in str(content.get("rule") or ""):
            out.append(f)
            continue
        fails, passed = [], []
        for x, base, bver, reasons in low[subj]:
            r = redesign_exit(base, env, subj, x, reasons, bver, config,
                              by.get(f"redesign_assessment:{subj}/{x}"), offered, constraints, contrary,
                              prior_exits, all_assessments=assessments)
            (passed if r["exit"] else fails).append((x, r))
        for x, r in passed:
            exits.append(r["record"])
            out.append(_finding(REDESIGN_EXIT, "info", subj, f"{subj}/{x}: substantive redesign after its return "
                                f"(E1..E10 hold): category 4 -> 3, {r['record']['label']}; the category-3 assumption "
                                "still needs its downstream validation and the named confirmation (B1 C-10c) or the "
                                "mandatory review (A)", content=r["record"]))
        if fails:
            c2 = dict(content, reclassified=[s for s in content.get("reclassified") or []
                                             if s.split(":")[0] in {x for x, _ in fails}],
                      redesign_exit_failed={x: [f"{k}: {w}" for k, w in r["failed"]] for x, r in fails})
            why = "; ".join(f"{x}: " + ", ".join(sorted({k for k, _ in r["failed"]})) for x, r in fails)
            out.append((code, sev, subj, msg + f" [v2: the redesign exit does not hold ({why})]", waiv, c2, eids))
    return out, exits


# ================================================================== scope-expansion decline (researcher, B1)
RISK_CODES = ("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_CONFLICT_HIGH", "R3_CONFLICT_SEVERITY_FLOOR", "ROOF_HIGH_RISK",
              "R3_SAFETY_REVIEW_BLOCK", "R3_HARM_TAG_MISSING")
CORE_GAP_CODES = ("R3_COVERAGE_CORE_GAP", "R3_COVERAGE_CORE_PARTIAL", "R3_CORE_UNDETERMINED")
DECLINE_KEY = "human/scope_declines"


def _item_sides(item: str) -> set:
    if item.startswith("PAIR:"):
        a, _, b = item[5:].partition("~")
        return {a, b} - {""}
    if item.startswith("COV:"):
        return {item[4:]}
    return {item}


def _issue_sides(subject: str) -> set:
    s = str(subject or "")
    if s.startswith("roof:"):
        return set(s[5:].split("~")) - {""}
    if "|" in s:
        return {s.split("|")[0]}
    return _item_sides(s)


def affected_needs(item: str, env: dict, declared: list) -> set:
    """URs a declined expansion could leave unmet: the declared ones, the UR itself, a coverage record's UR, or the URs
    an existing DR relates to (a new DR only by what the researcher declares)."""
    out = set(_ids(declared))
    for s in _item_sides(item):
        if s.startswith("UR"):
            out.add(s)
        for r in env.get("requirements") or []:
            if r.get("requirement_id") == s and not item.startswith("PAIR:"):
                out |= {x.get("need_id") for x in r.get("relations") or [] if isinstance(x, dict)
                        and isinstance(x.get("strength"), int) and x.get("strength") > 0}
    return out


def validate_scope_declines(pay: dict, gate: str, req: dict, open_ids: dict, env: dict, cores: dict,
                            active_needs: set, auth: dict) -> tuple[list, list]:
    """The researcher's decline of optional scope-expansion requests (RD-R3-B12C-TERM-20261203 section 3). Returns
    (records, problems). Deterministic conditions here; the independent QC revalidates them before the decline takes
    effect. Never a revision: no new output version, no budget round."""
    raw = pay.get("scope_declines")
    if raw is None:
        return [], []
    probs = []
    if not V2_PARAMS["scope_decline"]:
        return [], ["scope_decline is off"]
    if auth.get("rank", 0) < 3 or auth.get("simulated"):
        probs.append("only the researcher declines a scope expansion (a simulated decision never does)")
    if not isinstance(raw, list) or not raw:
        return [], probs + ["scope_declines must be a non-empty list"]
    recs = []
    issues = list(open_ids.values())
    for x in raw:
        if not isinstance(x, dict):
            probs.append("scope_declines[] must be objects")
            continue
        iss = open_ids.get(x.get("issue_id"))
        if iss is None or iss["code"] != "R3_SCOPE_EXPANSION_REQUEST":
            probs.append(f"scope_declines: {x.get('issue_id')!r} is not an open R3_SCOPE_EXPANSION_REQUEST issue of "
                         f"{req['request_id']}")
            continue
        item = str(iss["subject"])
        if not _t(x.get("rationale")):
            probs.append(f"{item}: the decline needs a rationale")
        gap = x.get("coverage_gap") if isinstance(x.get("coverage_gap"), dict) else {}
        if not _t(gap.get("gap")) or not isinstance(gap.get("need_ids"), list) \
                or not set(_ids(gap.get("need_ids"))) <= set(active_needs):
            probs.append(f"{item}: coverage_gap {{need_ids (active URs), gap, improvement}} must record the gap the "
                         "decline leaves (condition 2)")
        if not _t(x.get("risk_statement")):
            probs.append(f"{item}: risk_statement must say why the decline adds no unacceptable material risk "
                         "(condition 3)")
        aff = affected_needs(item, env, x.get("affected_need_ids") or []) | set(_ids(gap.get("need_ids")))
        core_hit = sorted(n for n in aff if cores.get(n) is not False and n in cores)
        cov = {c.get("need_id"): c for c in env.get("coverage") or [] if isinstance(c, dict)}
        needed = [n for n in core_hit if (cov.get(n) or {}).get("status") != "full"
                  or any(i["code"] in CORE_GAP_CODES and i["subject"] in (n, f"COV:{n}") for i in issues)]
        if needed:
            probs.append(f"{item}: the expansion concerns core URs {needed} that are not fully covered; it is necessary "
                         "for a core requirement and cannot be declined (condition 1)")
        sides = _item_sides(item)
        risk = sorted({f"{i['code']} {i['subject']}" for i in issues if i["code"] in RISK_CODES
                       and _issue_sides(i["subject"]) & sides})
        if risk:
            probs.append(f"{item}: open material-risk blockers {risk} on the same items (condition 3)")
        rec = {"issue_id": iss["issue_id"], "item_id": item, "request_id": req["request_id"], "gate_id": gate,
               "request_content": {"message": iss.get("message")}, "rationale": str(x.get("rationale") or "").strip(),
               "coverage_gap": {"need_ids": sorted(set(_ids(gap.get("need_ids")))), "gap": gap.get("gap"),
                                "improvement": gap.get("improvement")},
               "risk_statement": str(x.get("risk_statement") or "").strip(),
               "affected_need_ids": sorted(aff), "status": "pending_qc",
               "decided_by": {k: auth.get(k) for k in ("reviewer_id", "reviewer_role", "simulated", "recorded_by")}}
        rec["decline_id"] = "DCL-" + sha256_obj([rec["issue_id"], rec["rationale"], rec["coverage_gap"]])[:10] \
            .translate(str.maketrans("0123456789", "ghijklmnop"))
        recs.append(rec)
    return recs, probs


def decline_item_id(d: dict) -> str:
    """Engine 0.45.1: the QC item of one decline is keyed by its own decline_id, so two declines of the same item
    (a returned one and its correction) never share an item_id (before 0.45.1 the key was the declined item)."""
    return f"scope_decline:{d['decline_id']}"


def decline_qc_key(d: dict, gate_declines, have) -> str | None:
    """The item_id under which the QC answer for decline `d` is stored in `have`, or None when it has none.
    A record made before 0.45.1 keyed its answer by the declined item; that key is read for `d` only when `d` is
    the single decline of that item (then the answer cannot belong to another decline). With two or more declines of
    one item a legacy answer cannot be told apart, so none of them is mapped and each waits for a new QC."""
    new = decline_item_id(d)
    if new in have:
        return new
    old = f"scope_decline:{d['item_id']}"
    n = sum(1 for e in (gate_declines or {}).values()
            if e.get("item_id") == d["item_id"] and e.get("status") not in ("withdrawn",))
    return old if old in have and n == 1 else None


def decline_items(declines: dict, gate: str, issues_now: list | None = None) -> list[dict]:
    """QC items to revalidate the researcher's pending declines of this gate (condition 5)."""
    items = []
    for d in sorted((declines or {}).values(), key=lambda r: r.get("decline_id") or ""):
        if d.get("gate_id") != gate or d.get("status") in ("withdrawn",):
            continue
        items.append({"item_id": decline_item_id(d), "type": "scope_decline",
                      "decline_id": d["decline_id"], "item": d["item_id"], "request": d.get("request_content"),
                      "rationale": d.get("rationale"), "coverage_gap": d.get("coverage_gap"),
                      "risk_statement": d.get("risk_statement"), "affected_need_ids": d.get("affected_need_ids"),
                      "ask": "decline_acceptable only if (1) the expansion is not needed for a core requirement, (2) the "
                             "recorded coverage gap is accurate and complete, (3) declining adds no unacceptable "
                             "material risk, (4) evidence fidelity and every mandatory review stay satisfied; give "
                             "conditions {core_requirement_unaffected, gap_recorded_accurately, "
                             "no_unacceptable_material_risk, evidence_and_reviews_satisfied} and a reason"})
    return items


def decline_effects(declines: dict, gate: str, issues: list, assessments: dict | None, qc_version_ok: bool) -> tuple:
    """(resolved issue IDs, extra findings) for the declines of this gate. A decline takes effect only for its own
    R3_SCOPE_EXPANSION_REQUEST issue and only after the independent QC of the current version found every condition
    held; it never touches another issue.

    Engine 0.45.1: each decline is paired with its QC answer by its own decline_id. A decline of an issue that a LATER
    decline of the same issue resolved (that one passed the independent QC with every condition) is superseded: it
    gives an info finding instead of blocking. The earlier record and its QC result stay stored unchanged; nothing
    here clears another issue."""
    by = _assessment_by_item(assessments)
    have = set(by)
    resolved, extra = set(), []
    open_ids = {i["issue_id"]: i for i in issues if i.get("code") == "R3_SCOPE_EXPANSION_REQUEST"}
    mine = sorted((d for d in (declines or {}).values() if d.get("gate_id") == gate and d["issue_id"] in open_ids),
                  key=lambda r: r.get("decline_id") or "")
    judged = []  # (decline, assessment or None, passed)
    for d in mine:
        key = decline_qc_key(d, declines, have) if qc_version_ok else None
        x = by.get(key) if key else None
        conds = (x or {}).get("conditions") if isinstance((x or {}).get("conditions"), dict) else {}
        ok = bool(x) and x.get("verdict") == "decline_acceptable" and all(
            conds.get(k) is True for k in ("core_requirement_unaffected", "gap_recorded_accurately",
                                           "no_unacceptable_material_risk", "evidence_and_reviews_satisfied"))
        judged.append((d, x, ok))
    for d, x, ok in judged:
        body = {"decline_id": d["decline_id"], "item_id": d["item_id"], "coverage_gap": d["coverage_gap"],
                "rationale": d["rationale"], "risk_statement": d["risk_statement"],
                "decided_by": d.get("decided_by"), "qc": x}
        later_pass = [e for e, _, eok in judged if eok and e["issue_id"] == d["issue_id"]
                      and e["decline_id"] != d["decline_id"] and d.get("decided_at") and e.get("decided_at")
                      and str(e["decided_at"]) > str(d["decided_at"])]
        if not ok and later_pass:
            body["superseded_by"] = sorted(e["decline_id"] for e in later_pass)
            extra.append(_finding(SCOPE_DECLINE_SUPERSEDED, "info", d["item_id"], f"{d['item_id']}: the decline "
                                  f"{d['decline_id']} is superseded by the later decline {body['superseded_by'][0]} of "
                                  "the same request, which passed the independent QC with every condition; the earlier "
                                  "record and its QC result stay unchanged", content=body))
        elif x is None:
            extra.append(_finding(SCOPE_DECLINE_PENDING, "escalate", d["item_id"], f"{d['item_id']}: the researcher's "
                                  f"decline {d['decline_id']} waits for the independent QC revalidation of its "
                                  "conditions (condition 5); the request stays open until then", content=body))
        elif ok:
            resolved.add(d["issue_id"])
            extra.append(_finding(SCOPE_DECLINED, "info", d["item_id"], f"{d['item_id']}: scope expansion declined by "
                                  f"the researcher ({d['decline_id']}); coverage gap recorded: "
                                  f"{str(d['coverage_gap'].get('gap'))[:160]}; QC revalidated the conditions. The "
                                  "item stays outside the revision scope; no other issue is affected",
                                  content=body))
        else:
            extra.append(_finding(SCOPE_DECLINE_CONTESTED, "escalate", d["item_id"], f"{d['item_id']}: the independent "
                                  f"QC did not revalidate the decline {d['decline_id']} ({str(x.get('reason'))[:200]}); "
                                  "the expansion request stays open. Exits: authorise the expansion in a revision, "
                                  "new authorised evidence, explicitly_not_evaluate, or the researcher stops the run",
                                  content=body))
    return resolved, extra
