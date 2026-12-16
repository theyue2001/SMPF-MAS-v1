"""R3 candidate rules v3 (engine 0.29.0): R3-CANDIDATE-RULES-v3, DEVELOPMENT, opt-in per run (`r3_ruleset: "v3"`).

v3 = v2 (every v1 and v2 rule unchanged, r3_v2.py) plus the D-17 consolidated review as the researcher decided it
(RD-R3-B14-REVIEW-20261203 section 3; the reply 'OTHER 選 (a)，D-17 照建議' recorded as RD-R3-D17-20261203).
Review: docs/R3_D17_V2_RULES_CONSOLIDATED_REVIEW_20261203.md. A v2 run, its packets and its prompts stay as they were.

  D17-D1 / I-5   an earlier unsupported claim whose text is gone is asked again (`prior_claim:<unit>#<key>`): the
                 checker answers still_asserted (in any wording) / removed / now_supported; still_asserted keeps it
                 open whatever the wording or segment kind (C3: rewording clears nothing either).
  P-1            every `inferred` segment is judged (`inference:<unit>#<i>`, reasonable / not_reasonable);
                 not_reasonable is handled as partial support (narrow the text).
  D17-D2 / I-8   a lower need fulfilment of a DR that is not a UR's only support is judged (`coverage_effect:<UR>`):
                 still full / partial; partial (or no answer) with the coverage recorded full fails E6.
  P-2            between two stage-2 versions, a core UR whose supporting DRs shrink or whose supporting DR's need
                 fulfilment falls gets the same `coverage_effect:<UR>` item; partial or no answer while recorded full
                 -> R3_COVERAGE_CORE_PARTIAL (the existing code and escalation).
  P-3 / I-9      a removed capability is checked against every DR's requirement text, system behaviour, trigger,
                 specification items and verification criteria (r3_v2.removed_capabilities with every_dr=True), and
                 the checker confirms only when no DR, in any wording, still provides it.
  P-4            counterevidence present in version n and gone in version n+1 (UR links, DR links / justification /
                 assumptions, DR conflicts) needs a reason in the revision log and the checker's judgement
                 (`counterevidence_removed:<subject>/<E>`, justified / not_justified); otherwise
                 R3_COUNTEREVIDENCE_REMOVED (evidence fidelity, return, never waived or confirmed by a person).
  OTHER (a)      the agent rules forbid OTHER for evidence-fidelity, core, safety or privacy problems; in R-A1, OTHER
                 is tier T6 in a v3 run (r3_a_handover.tier).

The items are the same for B1's QC and A's self-check (A judges itself, P1). Pure functions; nothing here changes a
formula, a scale, a weight, a ranking policy or an agent permission, and no record enters k, r, SOC or a ranking.
"""
from __future__ import annotations

import re

from .util import sha256_obj

RULESET_V3 = "R3-CANDIDATE-RULES-v3"
DECISION_IDS = ("RD-R3-B14-REVIEW-20261203", "RD-R3-CC05-20261203", "RD-R3-D17-20261203")
COUNTER_REMOVED = "R3_COUNTEREVIDENCE_REMOVED"
NON_WAIVABLE = frozenset({COUNTER_REMOVED})
NOT_CONFIRMABLE = frozenset({COUNTER_REMOVED})
PRIOR_VERDICTS = ("still_asserted", "removed", "now_supported")
INFERENCE_VERDICTS = ("reasonable", "not_reasonable")
COVERAGE_VERDICTS = ("full", "partial")
COUNTER_VERDICTS = ("justified", "not_justified")
ITEM_TYPES = ("prior_claim", "inference", "coverage_effect", "counterevidence_removed")
ASSESSMENT_KEYS = {"prior_claim": "prior_claim_assessments", "inference": "inference_assessments",
                   "coverage_effect": "coverage_effect_assessments",
                   "counterevidence_removed": "counterevidence_removal_assessments"}
RULE_OF_CODE = {COUNTER_REMOVED: "P4-V3-COUNTEREVIDENCE"}
RULES_V3 = {
    "D17-V3-PRIOR-CLAIM": ("D-17 D17-D1 (C3, I-5)", "先前判為無證據支持的主張，文字消失後由檢核者判讀是否仍以其他說法存在；仍存在即不清除（換句話說、改標籤都清不掉）", ()),
    "P1-V3-INFERENCE": ("D-17 P-1", "inferred 片段由檢核者判讀推論是否合理；不合理比照部分支持處理（縮窄文字）", ()),
    "D17-V3-COVERAGE": ("D-17 D17-D2 (E6, I-8), P-2", "多個 DR 支撐的 UR 在需求滿足下降、或跨版本核心 UR 支撐 DR 減少／滿足下降時，由檢核者判讀覆蓋是否仍完整；判為部分或未判讀而紀錄為 full：出口不成立（E6）或記 R3_COVERAGE_CORE_PARTIAL", ()),
    "P3-V3-REMOVED-CAPABILITY": ("D-17 P-3 (I-9)", "移除能力的檢查擴大到全部 DR 的需求文字、系統行為、觸發情境、規格項目與驗證條件，檢核者只在沒有任何 DR 以任何說法仍提供該能力時確認", ()),
    "P4-V3-COUNTEREVIDENCE": ("D-17 P-4", "跨版本移除的反面證據要在修訂紀錄寫理由並經檢核者判讀；沒有理由或判為不成立：退回，證據忠實類，不可豁免", ()),
}


def is_v3(config: dict | None) -> bool:
    return (config or {}).get("r3_ruleset") == "v3"


def _t(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _ids(x) -> list:
    return [i for i in x if isinstance(i, str)] if isinstance(x, list) else []


_NO_DIGITS = str.maketrans("0123456789", "ghijklmnop")


def _key(obj) -> str:
    """A short item key without digits (item IDs travel in packets; the outbound check refuses long digit runs)."""
    return sha256_obj(obj)[:8].translate(_NO_DIGITS)


def _finding(code, sev, subj, msg, waivable=False, content=None, eids=()):
    return (code, sev, subj, msg, waivable, content, list(eids))


def by_item(assessments: dict | None) -> dict:
    out = {}
    for key in ASSESSMENT_KEYS.values():
        for x in (assessments or {}).get(key) or []:
            if isinstance(x, dict) and isinstance(x.get("item_id"), str):
                out.setdefault(x["item_id"], x)
    return out


def valid(item: dict, x: dict) -> bool:
    t = item["type"]
    if t == "prior_claim":
        return x.get("verdict") in PRIOR_VERDICTS and _t(x.get("reason"))
    if t == "inference":
        return x.get("verdict") in INFERENCE_VERDICTS and _t(x.get("reason"))
    if t == "coverage_effect":
        return x.get("verdict") in COVERAGE_VERDICTS and _t(x.get("reason"))
    if t == "counterevidence_removed":
        return x.get("verdict") in COUNTER_VERDICTS and _t(x.get("reason"))
    return False


def base_of(env: dict | None, get) -> dict | None:
    """The version a revision was made from (r3_revision_scope.base_ref, A and B1 alike); None for a first output."""
    sc = (env or {}).get("r3_revision_scope")
    ref = sc.get("base_ref") if isinstance(sc, dict) else None
    if not isinstance(ref, dict) or get is None:
        return None
    b = get(ref.get("key"), ref.get("version"))
    return b if isinstance(b, dict) else None


def validation_base(env: dict | None, get, reviewed=None) -> dict:
    """Engine 0.29.1 (ENG-B15-02): the QC-validation baseline P-2 and P-4 compare with, kept apart from the R04 scope
    base. From the version this output was revised from, walk back the revision chain (r3_revision_scope.base_ref) to
    the latest version a check reviewed (`reviewed(key, version)`: B1 a completed independent QC of that version, A
    its complete self-check); with none reviewed, the chain's first version. An intermediate version nobody reviewed
    (build15 G2 v3: returned by the engine before any QC) is never the baseline, so the obligations it raised stay
    until a check answers them. `reviewed=None` keeps the scope base (engine 0.29.0, for callers without records).
    -> {env, version, kind (qc_reviewed / chain_root / scope_base / none), intermediate_versions, intermediate_envs}"""
    out = {"env": None, "version": None, "kind": "none", "intermediate_versions": [], "intermediate_envs": []}
    sc = (env or {}).get("r3_revision_scope")
    ref = sc.get("base_ref") if isinstance(sc, dict) else None
    if not isinstance(ref, dict) or get is None:
        return out
    if reviewed is None:
        b = get(ref.get("key"), ref.get("version"))
        return dict(out, env=b, version=ref.get("version"), kind="scope_base") if isinstance(b, dict) else out
    seen, inter = set(), []
    last = None
    while isinstance(ref, dict) and (ref.get("key"), ref.get("version")) not in seen:
        seen.add((ref.get("key"), ref.get("version")))
        b = get(ref.get("key"), ref.get("version"))
        if not isinstance(b, dict):
            break
        last = (b, ref.get("version"))
        if reviewed(ref.get("key"), ref.get("version")):
            return dict(out, env=b, version=ref.get("version"), kind="qc_reviewed",
                        intermediate_versions=[v for _, v in inter], intermediate_envs=[e for e, _ in inter])
        nsc = b.get("r3_revision_scope")
        nref = nsc.get("base_ref") if isinstance(nsc, dict) else None
        if not isinstance(nref, dict):
            break
        inter.append((b, ref.get("version")))
        ref = nref
    if last is None:
        return out
    return dict(out, env=last[0], version=last[1], kind="chain_root",
                intermediate_versions=[v for _, v in inter], intermediate_envs=[e for e, _ in inter])


def qc_reviewed(records: list):
    """B1 (engine 0.29.1): a version counts as reviewed when an independent semantic QC of exactly that version
    completed (status 'completed': checklist and v2 / v3 assessments complete; full or impact review alike)."""
    # ENG-S2-01 (engine version set at integration): a version whose removed counterevidence the checker judged NOT justified is not a
    # validated baseline: its removal stays an open P-4 obligation for the next revision (before the governed revision_log
    # channel such a version was never reviewed - P-4 returned it first - so no earlier record is affected)
    def rejected(r):
        asm = ((r.get("r3_v2") or {}).get("assessments") or {}).get("counterevidence_removal_assessments")
        return any(isinstance(a, dict) and a.get("verdict") == "not_justified" for a in asm or [])
    done = {((r.get("subject_ref") or {}).get("key"), (r.get("subject_ref") or {}).get("version"))
            for r in records or [] if isinstance(r, dict) and r.get("status") == "completed" and not rejected(r)}
    return lambda key, version: (key, version) in done


def versions_reviewed(key: str, versions):
    """A predicate for an explicit list of reviewed versions of one output (A: its self-check history)."""
    done = {v for v in versions or [] if v is not None}
    return lambda k, version: k == key and version in done


def selfcheck_reviewed(records: list):
    """A (engine 0.29.1): a version counts as reviewed when A's own self-check of it is complete."""
    done = {((r.get("output_ref") or {}).get("key"), (r.get("output_ref") or {}).get("version"))
            for r in records or [] if isinstance(r, dict) and (r.get("checklist_coverage") or {}).get("complete")}
    return lambda key, version: (key, version) in done


# ================================================================== stage 1: D17-D1 and P-1
def prior_items(prior: list, env: dict, active_ids: set) -> list[dict]:
    """D17-D1: one `prior_claim` item per earlier unsupported claim whose (normalised) text is no longer in its unit's
    text. A claim still in the text stays open by the v2 check alone, so it is not asked."""
    from . import r3_v2
    us = {u["unit_id"]: u for u in r3_v2.units(env, set(active_ids))}
    items, seen = [], set()
    for p in prior or []:
        uid, seg = (p or {}).get("unit"), (p or {}).get("segment")
        if not uid or not seg or (uid, seg) in seen or uid not in us:
            continue
        seen.add((uid, seg))
        u = us[uid]
        if seg in r3_v2.norm(u.get("text")):
            continue
        items.append({"item_id": f"prior_claim:{uid}#{_key([uid, seg])}", "type": "prior_claim",
                      "need_id": u["need_id"], "unit": uid, "earlier_claim": seg,
                      "earlier_cited": list(p.get("cited") or []), "current_text": u.get("text"),
                      "current_segments": [{"segment": s.get("segment"), "kind": s.get("kind"),
                                            "evidence_id": s.get("evidence_id")} for s in r3_v2._segments(u)],
                      "ask": "this claim was judged unsupported earlier and its words are gone. Is it still asserted "
                             "in the current text in any wording (a paraphrase, a synonym, a relabelled segment)? "
                             "still_asserted (name current_segment) / removed / now_supported (only when a current "
                             "supported segment cites new authorised evidence that supports it; name current_segment), "
                             "with a reason"})
    return items


def inference_items(env: dict, active_ids: set) -> list[dict]:
    """P-1: one `inference` item per `inferred` segment (the index matches the `ur_segment` items)."""
    from . import r3_v2
    items = []
    for u in r3_v2.units(env, set(active_ids)):
        for i, s in enumerate(r3_v2._segments(u), 1):
            if s.get("kind") == "inferred":
                items.append({"item_id": f"inference:{u['unit_id']}#{i}", "type": "inference",
                              "need_id": u["need_id"], "unit": u["unit_id"], "segment": s.get("segment"),
                              "basis": s.get("basis"), "basis_evidence_ids": _ids(s.get("basis_evidence_ids")),
                              "ask": "is this inference a reasonable reading of the evidence it starts from, without "
                                     "adding a claim the evidence does not carry: reasonable / not_reasonable, with a "
                                     "reason"})
    return items


def carried_claims(prior: list, env: dict, active_ids: set, authorizations: list | None, offered: dict,
                   assessments: dict | None, items: list) -> list:
    """C3 with D17-D1: the v2 check for claims still in the text, plus the checker's `prior_claim` verdict for claims
    whose words are gone. still_asserted (or no answer yet) keeps the claim open; removed clears it; now_supported
    clears it only when the named current segment is supported by new authorised evidence judged `supports`, or is the
    researcher's authorised design inference."""
    from . import r3_v2
    out = r3_v2.carried_claims(prior, env, active_ids, authorizations, offered, assessments, items)
    v2by = r3_v2._assessment_by_item(assessments)
    by = by_item(assessments)
    us = {u["unit_id"]: u for u in r3_v2.units(env, set(active_ids))}
    for it in prior_items(prior, env, active_ids):
        uid, seg = it["unit"], it["earlier_claim"]
        u = us[uid]
        x = by.get(it["item_id"])
        verdict = (x or {}).get("verdict")
        if verdict == "removed":
            continue
        named = r3_v2.norm((x or {}).get("current_segment"))
        hit = next(((i, s) for i, s in enumerate(r3_v2._segments(u), 1) if named and
                    (named in r3_v2.norm(s.get("segment")) or r3_v2.norm(s.get("segment")) in named)), None)
        if hit and hit[1].get("kind") == "design_inference" and \
                r3_v2._authorised(authorizations or [], u["need_id"], hit[1].get("segment")):
            continue  # authorised as a labelled design inference (C4)
        if verdict == "now_supported" and hit and hit[1].get("kind") == "supported" \
                and hit[1].get("evidence_id") not in set(it["earlier_cited"]) and hit[1].get("evidence_id") in offered \
                and (v2by.get(f"ur_segment:{uid}#{hit[0]}") or {}).get("verdict") == "supports":
            continue  # new authorised evidence, quoted and judged supporting
        why = {None: "the checker has not judged yet whether it is still asserted",
               "still_asserted": "the checker judged it still asserted in other words",
               "now_supported": "the checker said now supported, but no current segment cites new authorised evidence "
                                "judged supporting"}.get(verdict, f"verdict {verdict!r}")
        out.append(r3_v2._finding(r3_v2.CLAIM_UNSUPPORTED, "return", u["need_id"], f"{uid}: the claim 「{seg[:60]}」 "
                                  f"was judged unsupported earlier; its words are gone but {why} "
                                  f"({str((x or {}).get('reason') or '')[:200]}). Rewording or relabelling does not "
                                  "clear it; only its removal, the researcher's authorised design inference or new "
                                  "authorised evidence does (C3, D17-D1)",
                                  content={"unit": uid, "segment": seg, "cited": list(it["earlier_cited"])}))
    return out


def inference_findings(items: list, assessments: dict | None) -> list:
    """P-1: an inference the checker judged not reasonable is handled as partial support (narrow the text)."""
    from . import r3_v2
    by = by_item(assessments)
    out = []
    for it in items:
        if it["type"] != "inference":
            continue
        x = by.get(it["item_id"])
        if (x or {}).get("verdict") == "not_reasonable":
            out.append(r3_v2._finding(r3_v2.CLAIM_PARTIAL, "return", it["need_id"], f"{it['unit']}: the checker judged "
                                      f"the inference 「{str(it.get('segment'))[:60]}」 not reasonable "
                                      f"({str(x.get('reason') or '')[:200]}); narrow the text to what the evidence "
                                      "carries (P-1)", content={"unit": it["unit"],
                                                                "segment": r3_v2.norm(it.get("segment")),
                                                                "inference": True}))
    return out


# ================================================================== stage 2: D17-D2, P-2, P-3
def dr_fulfilment(env: dict, rid: str) -> int:
    """The lowest need fulfilment rank (full 3, partial 2, none 1) a DR's assumptions declare; 3 when none does."""
    from . import r3_v2
    ranks = []
    for a in r3_v2._assumptions(env, rid).values():
        re_ = a.get("requirement_effect") if isinstance(a.get("requirement_effect"), dict) else {}
        if re_.get("need_fulfillment_with_safeguard") in r3_v2.FULFIL_RANK:
            ranks.append(r3_v2.FULFIL_RANK[re_["need_fulfillment_with_safeguard"]])
    return min(ranks or [3])


def _coverage(env: dict) -> dict:
    return {c.get("need_id"): c for c in (env or {}).get("coverage") or [] if isinstance(c, dict)}


def _exit_falls(env: dict, get, config: dict | None) -> list:
    """[(rid, x)] of lowered category-4 assumptions whose successors declare a lower need fulfilment (E6's trigger)."""
    from . import r3_v2
    out = []
    for rid, x, base, _bver, _reasons in r3_v2.lowered_after_return(env, get, config):
        succ = r3_v2.successors(base, env, rid, x)
        all_succ = ([succ["in_place"]] if succ["in_place"] else []) + succ["replacing"]
        was = r3_v2.FULFIL_RANK.get(((r3_v2._assumptions(base, rid).get(x) or {}).get("requirement_effect") or {})
                                    .get("need_fulfillment_with_safeguard"), 3)
        now = min([r3_v2.FULFIL_RANK.get(((s.get("requirement_effect") or {}) if isinstance(s.get("requirement_effect"),
                                                                                             dict) else {})
                                         .get("need_fulfillment_with_safeguard"), 3) for s in all_succ] or [3])
        if now < was:
            out.append((rid, x))
    return out


def coverage_items(env: dict, get, config: dict | None, cores: dict | None, reviewed=None,
                   vbase: dict | None = None) -> list[dict]:
    """D17-D2 and P-2: one `coverage_effect:<UR>` item per UR recorded `full` whose coverage may have changed:
    (a) a redesign-exit DR with a lower need fulfilment is one of several supporting DRs (D2); (b) for a core UR
    between the QC-validation baseline and this version, a supporting DR left the set or declares a lower need
    fulfilment (P-2). Engine 0.29.1 (ENG-B15-02): the baseline is validation_base(), no longer the scope base."""
    cov = _coverage(env)
    vb = vbase if vbase is not None else validation_base(env, get, reviewed)
    base = vb["env"]
    bcov = _coverage(base) if base else {}
    why: dict = {}
    for rid, x in _exit_falls(env, get, config):
        for nid, c in cov.items():
            sup = _ids(c.get("supporting_requirement_ids"))
            if rid in sup and len(sup) > 1 and c.get("status") == "full":
                why.setdefault(nid, set()).add(f"d2:{rid}/{x}")
    if base:
        for nid, c in cov.items():
            if (cores or {}).get(nid) is not True or c.get("status") != "full" or nid not in bcov:
                continue
            before, after = set(_ids(bcov[nid].get("supporting_requirement_ids"))), set(_ids(c.get(
                "supporting_requirement_ids")))
            if before - after:
                why.setdefault(nid, set()).add("p2:supporting_drs_reduced")
            for rid in sorted(before & after):
                if dr_fulfilment(env, rid) < dr_fulfilment(base, rid):
                    why.setdefault(nid, set()).add(f"p2:fulfilment_lowered:{rid}")
    items = []
    for nid in sorted(why):
        c = cov[nid]
        b = bcov.get(nid) or {}
        sup = _ids(c.get("supporting_requirement_ids"))
        items.append({"item_id": f"coverage_effect:{nid}", "type": "coverage_effect", "need_id": nid,
                      "core": (cores or {}).get(nid), "triggers": sorted(why[nid]), "recorded_status": c.get("status"),
                      "baseline_version": vb["version"] if base else None,
                      "supporting_before": _ids(b.get("supporting_requirement_ids")), "supporting_now": sup,
                      "fulfilment_now": {r: dr_fulfilment(env, r) for r in sup},
                      "fulfilment_before": {r: dr_fulfilment(base, r) for r in _ids(b.get(
                          "supporting_requirement_ids"))} if base else {},
                      "ask": "with the DRs that support it now (and their declared need fulfilment), is this UR still "
                             "fully covered: full / partial, with a reason (rank 3 full, 2 partial, 1 none)"})
    return items


def coverage_findings(items: list, assessments: dict | None, env: dict, config: dict | None = None) -> list:
    """P-2: a core UR recorded full whose supporting DRs shrank or lowered their fulfilment, judged partial or not yet
    judged -> R3_COVERAGE_CORE_PARTIAL (escalate, as the existing R06 rule). D2 items act through E6 alone."""
    by = by_item(assessments)
    cov = _coverage(env)
    out = []
    for it in items:
        if it["type"] != "coverage_effect" or not any(t.startswith("p2:") for t in it["triggers"]):
            continue
        x = by.get(it["item_id"])
        if (x or {}).get("verdict") == "full":
            continue
        c = cov.get(it["need_id"]) or {}
        why = "judged partial" if x else "not confirmed by the checker"
        from . import r3_need_rule  # engine 0.41.0 (COV1): no core UR; the agent records the real coverage, no person
        cov1 = r3_need_rule.enabled(config)
        out.append(_finding("R3_COVERAGE_CORE_PARTIAL", "return" if cov1 else "escalate", it["need_id"],
                            f"{it['need_id']} ({'need' if cov1 else 'core'}) is recorded "
                            f"full, but its supporting DRs changed since the earlier version ({', '.join(it['triggers'])})"
                            f" and the coverage is {why} ({str((x or {}).get('reason') or '')[:200]}). Record it "
                            "partial with its gap and improvement, or restore the coverage (P-2)", waivable=True,
                            content=dict(c, v3_coverage_effect=it["triggers"])))
    return out


def e6_multi(env: dict, rid: str, assessments: dict | None) -> list:
    """D17-D2 (E6 / I-8): for every UR recorded full that `rid` supports together with other DRs, the checker's
    `coverage_effect` must say full; partial or no answer fails E6. [(condition, why)]."""
    by = by_item(assessments)
    failed = []
    for nid, c in sorted(_coverage(env).items()):
        sup = _ids(c.get("supporting_requirement_ids"))
        if rid not in sup or len(sup) < 2 or c.get("status") != "full":
            continue
        x = by.get(f"coverage_effect:{nid}")
        if (x or {}).get("verdict") != "full":
            failed.append(("E6", f"need fulfilment fell and {nid} (supported by {', '.join(sup)}) is recorded full, but "
                                 f"the checker's coverage_effect is {(x or {}).get('verdict') or 'missing'} (D17-D2)"))
    return failed


def design_text_all(env: dict) -> str:
    """P-3: every DR's requirement text and design elements, normalised (one string)."""
    from . import r3_v2
    parts = []
    for r in env.get("requirements") or []:
        rid = r.get("requirement_id")
        parts.append(r3_v2.norm(r.get("requirement_text")))
        for e in r3_v2.DESIGN_ELEMENTS:
            parts.append(r3_v2.norm(r3_v2._element_text(env, rid, e)))
    return "|".join(parts)


def structured_items_all(env: dict) -> set:
    from . import r3_v2
    out = set()
    for d in env.get("dr_details") or []:
        if isinstance(d, dict):
            out |= {r3_v2.norm(x.get("item")) for x in d.get("specification_items") or [] if isinstance(x, dict)}
            out |= {r3_v2.norm(x) for x in d.get("verification_criteria") or [] if isinstance(x, str)}
    return out


# ================================================================== P-4: counterevidence across versions
def counter_pairs(env: dict | None, stage: str) -> dict:
    """{(subject, E): where} of the counterevidence an output carries. Stage 1: UR evidence links. Stage 2: DR
    evidence links, justification and assumption counterevidence, DR conflict records (subject 'DRa~DRb')."""
    out: dict = {}
    if not isinstance(env, dict):
        return out
    for x in env.get("evidence_links") or []:
        if isinstance(x, dict) and x.get("role") == "counterevidence" and isinstance(x.get("evidence_id"), str):
            out.setdefault((x.get("target_id"), x["evidence_id"]), "evidence_links")
    if stage == "stage2":
        for d in env.get("dr_details") or []:
            if not isinstance(d, dict):
                continue
            rid = d.get("requirement_id")
            for e in _ids((d.get("r3_justification") or {}).get("counterevidence_ids")
                          if isinstance(d.get("r3_justification"), dict) else []):
                out.setdefault((rid, e), "r3_justification")
            for a in d.get("r3_assumptions") or []:
                if isinstance(a, dict) and isinstance(a.get("evidence"), dict):
                    for e in _ids(a["evidence"].get("counterevidence_ids")):
                        out.setdefault((rid, e), f"r3_assumptions/{a.get('assumption_id')}")
        for c in env.get("dr_conflicts") or []:
            if isinstance(c, dict) and c.get("requirement_a") and c.get("requirement_b"):
                subj = "~".join(sorted((c["requirement_a"], c["requirement_b"])))
                for e in _ids(c.get("counterevidence_ids")):
                    out.setdefault((subj, e), "dr_conflicts")
    return out


def _subjects(env: dict, stage: str) -> set:
    if stage == "stage1":
        return {n.get("need_id") for n in env.get("needs") or [] if isinstance(n, dict)}
    drs = {r.get("requirement_id") for r in env.get("requirements") or [] if isinstance(r, dict)}
    return drs | {"~".join(sorted((a, b))) for a in drs for b in drs if a and b and a != b}


def revision_log(env: dict) -> list:
    """The revision log of a revised output: A's self-revision (`revision_log`) or B1's targeted revision."""
    # ENG-S2-01 (engine version set at integration): an entry the engine REJECTED (r3_revlog: outside the revision scope, no reason, ...) is kept
    # in the output for the record but never counts as a reason; A's own entries and every older log have no status
    out = [r for r in env.get("revision_log") or [] if isinstance(r, dict) and r.get("engine_status") != "rejected"]
    tr = env.get("targeted_revision")
    if isinstance(tr, dict):
        out += [r for r in tr.get("revision_log") or [] if isinstance(r, dict)]
    return out


def _reason_for(log: list, subject: str, eid: str) -> str | None:
    names = set(subject.split("~"))
    for r in log:
        text = " ".join(str(v) for v in r.values() if isinstance(v, str))
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(eid)}(?![0-9])", text) and any(n and n in text for n in names):
            return str(r.get("note") or r.get("reason") or text)[:500]
    return None


def counter_items(env: dict, base: dict | None, stage: str, extra_logs: list | None = None,
                  base_version=None) -> list[dict]:
    """P-4: one `counterevidence_removed:<subject>/<E>` item per counterevidence of the base version that the revision
    no longer carries for a subject it still has. Engine 0.29.1 (ENG-B15-02): `base` is the QC-validation baseline and
    `extra_logs` the revision logs of the unreviewed versions in between (a reason given there is kept)."""
    if not isinstance(base, dict):
        return []
    now = counter_pairs(env, stage)
    keep = _subjects(env, stage)
    log = revision_log(env)
    for e in extra_logs or []:
        log += revision_log(e) if isinstance(e, dict) else []
    items = []
    for (subj, e), where in sorted(counter_pairs(base, stage).items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        if (subj, e) in now or subj not in keep:
            continue
        items.append({"item_id": f"counterevidence_removed:{subj}/{e}", "type": "counterevidence_removed",
                      "subject": subj, "evidence_id": e, "was_in": where, "revision_log_reason": _reason_for(log, subj, e),
                      "baseline_version": base_version,
                      "ask": "this counterevidence was in the earlier version and is gone now. Is its removal "
                             "justified by the evidence itself (for example it never opposed this subject): justified / "
                             "not_justified, with a reason; a missing reason in the revision log is not_justified"})
    return items


def counter_findings(items: list, assessments: dict | None) -> list:
    """P-4: no reason in the revision log, no judgement, or not_justified -> R3_COUNTEREVIDENCE_REMOVED (return,
    evidence fidelity, never waived)."""
    by = by_item(assessments)
    out = []
    for it in items:
        if it["type"] != "counterevidence_removed":
            continue
        x = by.get(it["item_id"])
        if it.get("revision_log_reason") and (x or {}).get("verdict") == "justified":
            continue
        why = ("no reason in the revision log" if not it.get("revision_log_reason") else
               "not judged yet" if not x else f"judged not justified ({str(x.get('reason') or '')[:200]})")
        out.append(_finding(COUNTER_REMOVED, "return", it["subject"], f"{it['evidence_id']} was counterevidence of "
                            f"{it['subject']} ({it['was_in']}) in the earlier version and is gone now: {why}. Restore "
                            "it, or give the reason in the revision log for the checker to judge (P-4)",
                            content={"subject": it["subject"], "evidence_id": it["evidence_id"],
                                     "was_in": it["was_in"]}, eids=[it["evidence_id"]]))
    return out


# ================================================================== the item sets (B1's QC and A's self-check alike)
def g1_items(env: dict, active_ids: set, criteria: list | None, prior: list | None, get, reviewed=None) -> list[dict]:
    from . import r3_v2
    vb = validation_base(env, get, reviewed)  # engine 0.29.1 (ENG-B15-02)
    return (r3_v2.g1_items(env, active_ids, criteria) + prior_items(prior or [], env, active_ids)
            + inference_items(env, active_ids) + counter_items(env, vb["env"], "stage1", vb["intermediate_envs"],
                                                               vb["version"]))


def g2_items(env: dict, get, config: dict | None, cores: dict | None, reviewed=None) -> list[dict]:
    from . import r3_v2
    vb = validation_base(env, get, reviewed)  # engine 0.29.1 (ENG-B15-02)
    return (r3_v2.redesign_items(env, r3_v2.lowered_after_return(env, get, config))
            + coverage_items(env, get, config, cores, vbase=vb)
            + counter_items(env, vb["env"], "stage2", vb["intermediate_envs"], vb["version"]))


def g1_extra_findings(items: list, assessments: dict | None) -> list:
    return inference_findings(items, assessments) + counter_findings(items, assessments)


def g2_extra_findings(items: list, assessments: dict | None, env: dict, config: dict | None = None) -> list:
    return coverage_findings(items, assessments, env, config) + counter_findings(items, assessments)
