#!/usr/bin/env python
"""Round 46 review helper (read-only: no LLM, no network, no engine import, no live-run access).

STATUS: analysis of the v0.3.2 CANDIDATE. It assigns no rating and approves no evidence. All codings below are the
analyst's reading (not independent) and are proposals for the researcher.

What it computes
- D source-evidence audit: case data vs v0.1 case config vs the D SOC packet (read from the verified R44 backup zip, never
  from the live run);
- a procedure check: the tier (S/L/C) of every DR recomputed from the packet reproduces both case configs;
- an operational rubric for "boundary" evidence applied to Case C and Case D with the same attributes;
- D candidate goal_value records (same procedure and record format as Case C, validated with the v0.3.2 rules);
- accessibility under the existing D coding vs the C-consistent records, and the what-if for unadjudicated items;
- baselines of existing candidate outputs for the T4 comparison indicators.

Writes (only with --write): goal_value_records_D_candidate.json, review_r46.json, t4_plan_r46.json next to this file;
(only with --manifest): MANIFEST_r46.json.

Usage:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B pilot/soc_review_r46/review_r46.py [--write] [--manifest]
"""
import glob
import hashlib
import json
import os
import sys
import zipfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
for _p in (os.path.join(PILOT, "soc_proto_v0.3.2_candidate"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import goal_value_check as G  # noqa: E402  (v0.3.2 candidate checker; imports v0.3.1 helpers and the R43 reach helper)

CV = G.check_v031
D_BACKUP_GLOB = os.path.join(ROOT, "backups", "runs", "*r44-d-live*.zip")
D_PACKET_SUFFIX = "soc_evaluator__evaluate_soc__a2__ad247650/task.json"
D_OUTPUT_SUFFIXES = {"D_a1": "soc_evaluator__evaluate_soc__a1__ad247650/output.json",
                     "D_a2": "soc_evaluator__evaluate_soc__a2__ad247650/output.json"}
OUT_RECORDS_D = os.path.join(HERE, "goal_value_records_D_candidate.json")
OUT_REVIEW = os.path.join(HERE, "review_r46.json")
OUT_PLAN = os.path.join(HERE, "t4_plan_r46.json")
MANIFEST = os.path.join(HERE, "MANIFEST_r46.json")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256(path):
    with open(path, "rb") as fh:
        return sha256_bytes(fh.read())


def jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---- D packet and outputs from the verified backup (read only) -----------------------------------------------------
def _zip():
    hits = sorted(glob.glob(D_BACKUP_GLOB))
    return zipfile.ZipFile(hits[-1]) if hits else None


def _member(zf, suffix):
    names = [n for n in zf.namelist() if n.endswith(suffix)]
    return zf.read(names[0]) if names else None


def d_packet_bytes():
    zf = _zip()
    return _member(zf, D_PACKET_SUFFIX) if zf else None


def d_packet():
    b = d_packet_bytes()
    return json.loads(b) if b else None


def d_outputs():
    zf = _zip()
    if not zf:
        return None
    return {k: json.loads(_member(zf, s)) for k, s in D_OUTPUT_SUFFIXES.items()}


# ---- procedure: tiers from a packet ----------------------------------------------------------------------------------
def reach_from_packet(pk):
    """{DR: {"own": set, "reach": set}} by SOP procedure step 1 (own list plus the source evidence of linked URs), within the packet."""
    pev = {e["evidence_id"]: e for e in pk["inputs"]["evidence"]}
    needs = {n["need_id"]: n for n in pk["inputs"]["linked_needs"]}
    out = {}
    for dr in pk["inputs"]["approved_requirements"]:
        own = {i for i in dr["evidence_ids"] if i in pev}
        reach = set(own)
        for u in dr["linked_need_ids"]:
            reach |= {i for i in (needs[u].get("evidence_ids") or []) if i in pev}
        out[dr["requirement_id"]] = {"own": own, "reach": reach}
    return out, {k: v["context_id"] for k, v in pev.items()}


def tiers(pk, goal_ids):
    reach, ctx = reach_from_packet(pk)
    g = set(goal_ids)
    gctx = {ctx[i] for i in g if i in ctx}
    out = {}
    for dr, r in reach.items():
        rctx = {ctx[i] for i in r["reach"]}
        out[dr] = "S" if g & r["own"] else "L" if g & r["reach"] else "C" if rctx & gctx else None
    return out


def c_packet():
    return G.review_r43.load()["task"]


def accessible(pk, goal_ids):
    """DRs whose reach contains an anchor (tier S or L). Tier C needs a researcher ruling and is not counted here."""
    return sorted(dr for dr, t in tiers(pk, goal_ids).items() if t in ("S", "L"))


def reach_of(pk, ids):
    """DRs whose reach contains at least one of `ids`."""
    reach, _ = reach_from_packet(pk)
    return sorted(dr for dr, r in reach.items() if set(ids) & r["reach"])


# ---- operational rubric for boundary evidence (analyst reading; a proposal, not a rule) --------------------------------
# a2:      the item is a preference, emotion, difficulty, observation or recollection (the A2 wording)
# control: states a wish about controlling, choosing or selecting the system's behaviour or the user's own data
# intent:  implies an intention about the activity itself (sleep, exercise) without stating a goal or value
# explicit: goal | value | importance | reflective_engagement | none   (what the text itself says)
# edge:    the coding is contestable; the researcher should look at it first
RUBRIC = {
    "C": {
        "E01": dict(a2=True, control=True, intent=False, explicit="none", edge=None),
        "E02": dict(a2=True, control=True, intent=False, explicit="none", edge=None),
        "E03": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E04": dict(a2=True, control=True, intent=True, explicit="none", edge=None),
        "E05": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E06": dict(a2=True, control=False, intent=False, explicit="none", edge="有條件的接受（告知理由才接受），可讀成對解釋的偏好或對控制的願望"),
        "E07": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E08": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E09": dict(a2=False, control=False, intent=False, explicit="goal", edge="提及「我自己定的目標」但未述目標內容"),
        "E10": dict(a2=False, control=False, intent=False, explicit="goal", edge=None),
        "E11": dict(a2=True, control=False, intent=False, explicit="none", edge="「一週看一次比較剛好」是頻率偏好，可讀成對系統行為的願望"),
        "E12": dict(a2=True, control=True, intent=False, explicit="none", edge=None),
        "E13": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E14": dict(a2=True, control=False, intent=False, explicit="none", edge="「口氣溫和一點」是語氣偏好，可讀成對系統行為的願望"),
        "E15": dict(a2=False, control=False, intent=False, explicit="value", edge=None),
        "E18": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E19": dict(a2=True, control=False, intent=True, explicit="none", edge=None),
        "E20": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
    },
    "D": {
        "E01": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E02": dict(a2=True, control=True, intent=False, explicit="none",
                    edge="現有 D 編碼（case_config_D、D 第 1、2 次輸出）當作 goal_value（目標加隱私價值）；與 C 的 E01、E02 同型"),
        "E03": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E04": dict(a2=True, control=True, intent=False, explicit="none", edge="問卷題目問「希望能怎麼控制」，是被提示的主題"),
        "E05": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E06": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E07": dict(a2=True, control=False, intent=False, explicit="none", edge="有條件的資訊形式偏好，可讀成願望"),
        "E08": dict(a2=False, control=False, intent=False, explicit="goal", edge=None),
        "E09": dict(a2=False, control=False, intent=False, explicit="goal", edge="提及「我自己設定的目標」但未述目標內容；與 C 的 E09 同型"),
        "E10": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E11": dict(a2=True, control=False, intent=False, explicit="none", edge="「只想知道下一步該做的一件事」是資訊量偏好，可讀成願望"),
        "E12": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E13": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E14": dict(a2=False, control=False, intent=False, explicit="value", edge="題目本身點名「意義」，是被提示的構面（揭露，不設上限）"),
        "E17": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
        "E19": dict(a2=True, control=False, intent=False, explicit="none",
                    edge="「乾脆就不分享了」若被讀成隱私意圖，則與 E02 同型；本文只表述困難與行為"),
        "E20": dict(a2=True, control=False, intent=False, explicit="none", edge=None),
    },
}


def rubric_judgement(f):
    """The documented procedure applied to one item: explicit goal/value/importance/reflective -> goal_value (an A2-listed item
    would still need a researcher ruling, GV-A2-ADJ); an A2-listed item that expresses a control wish or an implied activity
    intent without an explicit statement -> unadjudicated (boundary); everything else -> not_goal_value."""
    if f["explicit"] != "none":
        return "goal_value"
    if f["a2"] and (f["control"] or f["intent"]):
        return "unadjudicated"
    return "not_goal_value"


def rubric_table(case):
    return {e: rubric_judgement(f) for e, f in RUBRIC[case].items()}


def boundary_set(case):
    return sorted(e for e, j in rubric_table(case).items() if j == "unadjudicated")


# ---- D candidate records (same procedure and format as Case C) ---------------------------------------------------------
D_RECORDS = {
    "E01": ("difficulty", "none", "被要求分享時不知道對方會看到哪些資料，是困難與提問；沒有表述目標、價值或重要性，也沒有表達願望或意圖。", None),
    "E02": ("wish_for_mechanism", "none",
            "字面是想分享步數給家人、不想讓家人看到運動地點：對分享範圍的願望與隱私偏好；沒有明確表述目標、價值或重要性。現有 D 編碼把它當作「目標加隱私價值」（goal_value）；依 C 的同一程序，同型的控制願望（C 的 E01、E02）為邊界項目，須研究者裁定（R46 第 3 節）。",
            "對分享範圍的願望與隱私偏好；是否算目標或價值待研究者裁定"),
    "E03": ("observation", "none", "研究者觀察，不是使用者陳述。", None),
    "E04": ("wish_for_mechanism", "none",
            "問卷開放題回答：希望逐項勾選分享資料並可隨時收回，是對控制機制的願望（題目問的是「希望能怎麼控制」，屬被提示的主題）；沒有明確表述目標、價值或重要性；是否算目標須研究者裁定。",
            "對控制機制的願望（被題目提示）；是否算目標待研究者裁定"),
    "E05": ("difficulty", "none", "看不懂 HRV 與英文縮寫，是困難；沒有表述目標、價值、重要性，也沒有願望或意圖。", None),
    "E06": ("observation", "none", "研究者觀察，不是使用者陳述。", None),
    "E07": ("preference", "none", "有條件的資訊形式偏好（一句話就懂）；沒有表述目標、價值或重要性。", None),
    "E08": ("goal", "goal", "明確表述自己的目標：「我的目標是膝蓋復健」；case_config_D 類別為 goal_value。", None),
    "E09": ("goal", "goal",
            "表述「我自己設定的目標」並希望建議依據它；提及自己的目標但未述內容（與 C 的 E09 同型，邊界讀法見 R46）；case_config_D 類別為 goal_value。", None),
    "E10": ("observation", "none", "研究者觀察，不是使用者陳述。", None),
    "E11": ("preference", "none", "資訊量偏好與困難（建議太多）；沒有表述目標、價值或重要性。", None),
    "E12": ("emotion", "none", "分享後被評論的壓力，是情緒；沒有表述目標、價值或重要性。", None),
    "E13": ("preference", "none", "喜歡看詳細圖表是資訊偏好；沒有表述目標、價值或重要性。", None),
    "E14": ("value", "value",
            "表述「看到自己這週比上週進步，會覺得運動是有意義的」：明確的價值表述；但題目本身點名「意義」，這個構面是被提示的（揭露，不設上限；v0.3 evidence_notes）；case_config_D 類別為 goal_value。", None),
    "E17": ("preference", "none", "焦點團體發言：數字旁有一句白話就知道在說什麼；資訊形式偏好。", None),
    "E19": ("recollection", "none",
            "對 E03 觀察片段的回顧：不知道「全部分享」包含哪些而不分享；是困難與行為說明，沒有表述目標或價值；是 E03 的回溯，不獨立。邊界讀法見 R46（若讀成隱私意圖則同 E02 型）。", None),
    "E20": ("preference", "none", "焦點團體發言：縮寫旁寫中文說明就好；資訊形式偏好。", None),
}


def build_d_records():
    fx = G.fixture_evidence("D")
    cfg = CV.load_cfg("D")["evidence"]
    recs = []
    for ev, (stype, states, reason, cand) in D_RECORDS.items():
        j = rubric_judgement(RUBRIC["D"][ev])
        r = {"case": "D", "evidence_id": ev, "quote": fx[ev]["text"], "source_class": cfg[ev]["class"], "statement_type": stype,
             "explicitly_states": states, "judgement": j, "reason": reason, "proposed_by": "analyst", "adjudication": None,
             "a2_listed_category": RUBRIC["D"][ev]["a2"]}
        if cand:
            r["candidate_reading"] = cand
        if RUBRIC["D"][ev]["edge"]:
            r["edge_note"] = RUBRIC["D"][ev]["edge"]
        recs.append(r)
    return {"protocol": "SOC-PROTO v0.3.2-candidate (review round 46 proposal)", "case": "D", "case_id": "SYN_D_ACTIVITY_COMPLETE_V2",
            "status": "candidate proposal; not part of the v0.3.2 package; not validated, not frozen, not applied to any live case",
            "coding_note": "分析者編碼，非獨立；用與 C 相同的程序與格式，沒有轉移 C 的任何決定或評分；是分析者對證據原文的讀法，不是評分，也不是研究者裁定。unadjudicated 項目在研究者的書面裁定記錄出現前不是 goal_value 錨點，意義感依既有 AB-4 棄權。",
            "scope": "涵蓋 D 的 SOC 封包內全部 17 則證據（E01–E14、E17、E19、E20）。E15、E21（研究者推論）、E16（同意已撤回）不在封包內，依 GV-NONUSER 一律不得為 goal_value；E18 是已核准的使用者引文，但不在任何 UR 或 DR 的證據清單內（第 3.1 節）。",
            "records": recs}


# ---- audits ------------------------------------------------------------------------------------------------------------
def d_source_audit():
    fx = G.fixture_evidence("D")
    cfg = CV.load_cfg("D")
    pk = d_packet()
    pk_ids = sorted(e["evidence_id"] for e in pk["inputs"]["evidence"]) if pk else None
    absent = sorted(set(fx) - set(pk_ids)) if pk else None
    why = {}
    for e in absent or []:
        item = fx[e]
        if item["evidence_type"] == "researcher_inference":
            why[e] = "researcher_inference (not a user statement)"
        elif item["consent_status"] != "approved_for_processing":
            why[e] = "consent_status " + item["consent_status"]
        else:
            why[e] = "approved user quote, not in any UR or DR evidence list of the packet"
    pain = jl(G.FIXTURES["D"])["pain_points_need_clues"]
    clue_cites_absent = sorted({c["clue_id"] for c in pain if set(c["evidence_ids"]) & set(absent or [])})
    needs_ev = sorted({i for n in pk["inputs"]["linked_needs"] for i in (n.get("evidence_ids") or [])}) if pk else None
    return {"fixture_evidence": len(fx), "case_config_evidence": len(cfg["evidence"]),
            "packet_evidence": len(pk_ids) if pk else None, "packet_ids": pk_ids,
            "packet_sha256": sha256_bytes(d_packet_bytes()) if pk else None,
            "case_config_source_packet_sha256": cfg["source_packet_sha256"],
            "packet_matches_case_config": bool(pk) and sha256_bytes(d_packet_bytes()) == cfg["source_packet_sha256"],
            "case_config_ids_equal_packet_ids": bool(pk) and sorted(cfg["evidence"]) == pk_ids,
            "absent_from_packet": absent, "absent_reason": why, "clues_citing_absent_evidence": clue_cites_absent,
            "packet_consent_all_approved": bool(pk) and all(fx[i]["consent_status"] == "approved_for_processing" for i in pk_ids),
            "every_packet_item_has_a_record": bool(pk) and sorted(D_RECORDS) == pk_ids,
            "linked_need_evidence_ids": needs_ev,
            "d_adjudication_records": sorted(k for k in CV.load_adjudications() if k[0] == "D"),
            "d_goal_value_in_case_config": sorted(k for k, v in cfg["evidence"].items() if v["me_eligible"])}


def procedure_check():
    """Tier of every DR recomputed from the packet with the case config's own goal_value set equals the config, for both cases."""
    out = {}
    for case, pk in (("C", c_packet()), ("D", d_packet())):
        if pk is None:
            out[case] = None
            continue
        cfg = CV.load_cfg(case)
        gv = {k for k, v in cfg["evidence"].items() if v["me_eligible"]}
        got = tiers(pk, gv)
        want = {d: CV.tier_for(cfg, d) for d in cfg["drs"]}
        out[case] = {"equal": got == want, "tiers": got}
    return out


def c_boundary_review():
    """Rubric applied to Case C: which items it flags vs the v0.3.2 records, and what each item would make accessible."""
    pk = c_packet()
    doc = G.load_records("C")
    recorded = {r["evidence_id"]: r["judgement"] for r in doc["records"]}
    rb = rubric_table("C")
    differs = {e: {"rubric": j, "v032_record": recorded.get(e, "(no record: not goal_value by case_config)")}
               for e, j in rb.items() if (recorded.get(e) or ("goal_value" if CV.load_cfg("C")["evidence"][e]["me_eligible"] else "not_goal_value")) != j}
    bset = boundary_set("C")
    base = G.effective_goal_value(doc, "C")
    now = set(accessible(pk, base))

    def gain(ids):
        return sorted(set(accessible(pk, list(base) + list(ids))) - now)
    per_item = {e: gain([e]) for e in bset}
    return {"rubric_boundary_set": bset, "v032_unadjudicated": sorted(e for e, j in recorded.items() if j == "unadjudicated"),
            "differences_from_v032_records": differs,
            "per_item_newly_accessible": per_item,
            "scenarios": {"v032_set_E01_E04_E19": gain(["E01", "E04", "E19"]), "wishes_only_E01_E04": gain(["E01", "E04"]),
                          "rubric_set_all": gain(bset), "rubric_control_wishes_E01_E02_E04_E12": gain(["E01", "E02", "E04", "E12"])},
            "edge_items": sorted(e for e, f in RUBRIC["C"].items() if f["edge"])}


def d_effect():
    pk = d_packet()
    cfg = CV.load_cfg("D")
    existing = sorted(k for k, v in cfg["evidence"].items() if v["me_eligible"])
    doc = build_d_records()
    cand = sorted(r["evidence_id"] for r in doc["records"] if r["judgement"] == "goal_value")
    t_old, t_new = tiers(pk, existing), tiers(pk, cand)
    acc_old, acc_new = accessible(pk, existing), accessible(pk, cand)
    unadj = sorted(r["evidence_id"] for r in doc["records"] if r["judgement"] == "unadjudicated")
    return {"existing_goal_value": existing, "candidate_goal_value": cand, "candidate_unadjudicated": unadj,
            "tiers_existing": t_old, "tiers_candidate": t_new,
            "accessible_existing": acc_old, "accessible_candidate": acc_new,
            "lose_access": sorted(set(acc_old) - set(acc_new)), "gain_access": sorted(set(acc_new) - set(acc_old)),
            "what_if_unadjudicated_ruled_goal_value": sorted(set(accessible(pk, cand + unadj)) - set(acc_new)),
            "boundary_set_rubric": boundary_set("D"), "edge_items": sorted(e for e, f in RUBRIC["D"].items() if f["edge"])}


def validate_d():
    doc = build_d_records()
    return G.validate(doc, "D")


def dist(ratings):
    c = Counter(v for v in ratings if v is not None)
    return {str(k): c[k] for k in sorted(c)}


def baselines():
    """Existing candidate outputs, descriptive only (single runs, different instructions, non-independent coding)."""
    out = {}
    cls = jl(G.CLASSIFICATION)
    by_dim = {"C": [], "M": [], "Me": []}
    for c in cls["cells"]:
        by_dim[c["dim"]].append(c["rating"])
    allr = [c["rating"] for c in cls["cells"]]
    out["C_D3B"] = {"instruction": "v0.3.1 (D3-B, single run)", "cells": len(allr), "rated": sum(v is not None for v in allr),
                    "abstained": sum(v is None for v in allr), "distribution": dist(allr),
                    "abstained_by_dim": {k: sum(v is None for v in vs) for k, vs in by_dim.items()},
                    "distribution_by_dim": {k: dist(vs) for k, vs in by_dim.items()}}
    outs = d_outputs()
    if outs:
        for k, o in outs.items():
            rs, bd = [], {"C": [], "M": [], "Me": []}
            for a in o["assessments"]:
                for d, v in a["ratings"].items():
                    rs.append(v)
                    bd[SHORT[d]].append(v)
            out[k] = {"instruction": "stored output of the engine run (D attempt %s; no ladder tags)" % k[-1], "cells": len(rs),
                      "rated": sum(v is not None for v in rs), "abstained": sum(v is None for v in rs), "distribution": dist(rs),
                      "abstained_by_dim": {d: sum(v is None for v in vs) for d, vs in bd.items()},
                      "distribution_by_dim": {d: dist(vs) for d, vs in bd.items()}}
    return out


# ---- T4 plan (nothing here is executed) ----------------------------------------------------------------------------------
def t4_plan():
    return {
        "id": "T4-R46-PLAN",
        "status": "PLAN ONLY. Not registered, not authorized, not run. Becomes a pre-registration only after T0 (instruction, criteria and checker hashes registered before execution).",
        "authorization_required": ["T0 hash registration of the v0.3.2 instruction", "execution authorization for exactly one D evaluation", "decision R-D1 (primary D goal_value set)"],
        "design": {
            "question": "Do Cases C and D, evaluated under identical candidate criteria, behave consistently (evidence support, abstention, rating distribution, rule consistency)?",
            "executions": "exactly one isolated evaluator dispatch for Case D; the comparator for Case C is the existing D3-B record (no new C run unless separately authorized)",
            "why_no_new_c_run": "C's 39 cells are unchanged under v0.3.2 (0 cells), so the D3-B record is valid under the same ladder; a second C run would test repeatability, not cross-case consistency (that is T5)",
            "criteria": "identical ladder (ladder_v031.py), anchors, R2-B, R3.3, H1, DR-level rules; only the goal_value evidence set differs (computed from each case's records)",
            "instruction": "a new v0.3.2 instruction derived from D3B_revision_notes_v0.3.1.txt: the meaningfulness block replaces the A2 category sentence with the per-item rule and the case's mandatory-abstain list; nothing else changes (the v0.3.1 text still encodes the A2 category exclusion, so it cannot be reused unchanged)",
            "isolation": ["copy the D packet from the verified backup, never from the live run", "rewrite output_path to the new isolated directory (PRE-1; the directory must not exist yet)", "live C, D, E digests unchanged before and after", "no engine subcommand on a live run", "no scoring promotion, no G3 claim"],
            "primary_goal_value_set_for_D": "decision R-D1: (a) C-consistent records (E02, E04 unadjudicated) or (b) existing D coding (E02 goal_value); the plan assumes (a) because it applies C's procedure unchanged",
            "stop_conditions": ["output missing or invalid: report INCONCLUSIVE, do not re-dispatch", "any live digest changed: stop and report", "checker failure: report, do not repair the output"],
        },
        "indicators": {
            "I1_evidence_support": {
                "definition": "share of rated cells by declared basis (U user evidence, T theory appraisal of the DR text, N documented absence); for meaningfulness the number of rated cells whose cited evidence is a goal_value record",
                "per": ["case", "dimension"], "report": "counts and shares, no test"},
            "I2_abstention_rate": {
                "definition": "abstained cells over all cells, by dimension and by reason (no_goal_value, hypothesis_only, needs_resolution, absence_not_documented); compliance with the case's mandatory-abstain list",
                "per": ["case", "dimension", "reason"], "report": "counts and shares; compare only within the same reason"},
            "I3_rating_distribution": {
                "definition": "counts of levels 2 to 6 per case and dimension; levels 1 and 7 must be zero",
                "report": "histogram; no significance test (one run per case)"},
            "I4_cross_case_rule_consistency": {
                "definition": "(a) same attribute signature gives the same level within and across cases (check_v031.equivalence_groups); (b) zero checker failures; (c) boundary items per case under the same rubric; (d) H1 label density as a covariate (C 12 of 13 DRs, D 1 of 12)",
                "report": "list every signature group with a spread above 0 and every boundary item individually"},
            "I5_difference_from_existing_candidate_outputs": {
                "definition": "cells that differ from D attempt 1, D attempt 2 and the registered human reviews for D, and from the earlier C pilot for C; direction and attribute that explains the difference",
                "report": "cell list with direction; not a reliability estimate"},
        },
        "not_used": ["agreement statistics or kappa (one run per case, non-independent coding)", "pass/fail thresholds on consistency", "any claim of reliability or validity"],
        "baselines_existing_outputs": baselines(),
    }


def build():
    return {"d_source_audit": d_source_audit(), "procedure_check": procedure_check(), "c_boundary_review": c_boundary_review(),
            "d_effect": d_effect(), "d_validation_findings": validate_d(),
            "d_rubric": rubric_table("D"), "c_rubric": rubric_table("C")}


REGISTERED = ("review_r46.py", "goal_value_records_D_candidate.json", "review_r46.json", "t4_plan_r46.json",
              "tests/__init__.py", "tests/test_review_r46.py")


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def build_manifest():
    return {"note": "traceability only; not a pre-registration. Candidate proposals; no rating, no approval.",
            "validated": False, "frozen": False, "applied_to_live_cases": False, "executions_authorized": 0,
            "registered": {f: sha256(os.path.join(HERE, f)) for f in REGISTERED},
            "inputs_read_only": {"pilot/soc_proto_v0.3.2_candidate/MANIFEST_v032.json": sha256(os.path.join(PILOT, "soc_proto_v0.3.2_candidate", "MANIFEST_v032.json")),
                                 "pilot/soc_method_review_r43/classification_r43.json": sha256(G.CLASSIFICATION)}}


def main():
    if "--write" in sys.argv:
        write_json(OUT_RECORDS_D, build_d_records())
        write_json(OUT_REVIEW, build())
        write_json(OUT_PLAN, t4_plan())
    if "--manifest" in sys.argv:
        write_json(MANIFEST, build_manifest())
    b = build()
    print(json.dumps({"d_effect": b["d_effect"], "c_boundary": b["c_boundary_review"]["rubric_boundary_set"],
                      "d_validation": [(f["rule"], f["evidence_id"]) for f in b["d_validation_findings"]],
                      "procedure": {k: (v or {}).get("equal") for k, v in b["procedure_check"].items()}}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
