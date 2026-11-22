"""Round 6: build the task packets for the semantic audits (Claude Code subagents; no API). Proposals only."""
import json, sys, collections
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, g2_audit, rules_v0107, rules_v0108
from smpf_mas.agents.backends import transfer_problems
from smpf_mas.util import sha256_obj, now_iso
from smpf_mas.views import current_approval, slim_evidence

R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
OUT = Path("/Users/adat/SMPF-MAS-v1/round6/agent_tasks"); OUT.mkdir(parents=True, exist_ok=True)
v = integ.ReadOnlyView(R5)
ev_all = {e["evidence_id"]: e for e in v.get("input/evidence")}
ap1, ap2, ap3 = current_approval(v, "G1"), current_approval(v, "G2"), current_approval(v, "G3")
env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]); env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); soc = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"])
approved = set(ap1["approved_need_ids"]); active = list(ap2["active_requirement_ids"])
needs = [n for n in env1["needs"] if n["need_id"] in approved]
ud = {d["need_id"]: d for d in env1["ur_details"]}
det = {d["requirement_id"]: d for d in env2["dr_details"]}
reqs = {r["requirement_id"]: r for r in env2["requirements"]}
notes = {(n["requirement_id"], n["need_id"]): n for n in env2.get("relation_notes") or []}
kinfo = g2_audit._k_sources(v, c2)
evidence = []
for eid, e in sorted(ev_all.items()):
    s = slim_evidence(e); q, _, a = e["text"].partition("\n回答：")
    evidence.append(s)
urs = [{"need_id": n["need_id"], "text": n["text"], "evidence_ids": n["evidence_ids"], "experience_level": n["experience_level"],
        "design_category": n["design_category"], "ambiguity_note": n.get("ambiguity_note"),
        "classification_rationale": (ud.get(n["need_id"]) or {}).get("classification_rationale"),
        "sub_aspects": [{k: a.get(k) for k in ("aspect_id", "text", "evidence_ids")} for a in (ud.get(n["need_id"]) or {}).get("sub_aspects") or []],
        "justification": (ud.get(n["need_id"]) or {}).get("justification")} for n in needs]
k_cards = [{"need_id": n["need_id"], "current_k": kinfo[n["need_id"]]["k"], "k_source": kinfo[n["need_id"]]["source"],
            "review_note": kinfo[n["need_id"]]["note"][:200]} for n in needs]
drs = []
for rid in active:
    d = det[rid]
    drs.append({"requirement_id": rid, "requirement_text": reqs[rid]["requirement_text"], "core_name": d.get("core_name"),
                "design_objective": d.get("design_objective"), "functional_objective": d.get("functional_objective"),
                "principal_requirement": d.get("principal_requirement"), "trigger_context": d.get("trigger_context"),
                "system_behavior": d.get("system_behavior"), "verification_criteria": d.get("verification_criteria"),
                "observable_result": d.get("observable_result"), "primary_need_ids": d.get("primary_need_ids"),
                "secondary_need_ids": d.get("secondary_need_ids"), "design_assumptions": d.get("design_assumptions"),
                "design_inference": (d.get("evidence_basis") or {}).get("design_inference"),
                "technical_assumptions": (d.get("evidence_basis") or {}).get("technical_assumptions"),
                "user_evidence_ids": (d.get("evidence_basis") or {}).get("user_evidence_ids"),
                "open_points": d.get("open_points"), "specification_items": d.get("specification_items")})
rel = {(r["requirement_id"], x["need_id"]): x.get("strength") for r in env2["requirements"] if r["requirement_id"] in active for x in r.get("relations") or []}
nonzero = [{"requirement_id": a, "need_id": b, "strength": s, "note": {k: (notes.get((a, b)) or {}).get(k) for k in ("ur_objective", "dr_mechanism", "strength_rationale", "evidence_ids")}}
           for (a, b), s in sorted(rel.items()) if s]
det_audit = g2_audit.deterministic(v, {"config": {}, "run_id": "x", "_run_dir": R5, **json.load(open(R5 + "/run.json"))})
stage_b = det_audit["rules_v01010"]["stage_ab"]["stage_b"]["pairs"]
zero_all = [{"requirement_id": a, "need_id": b} for (a, b), s in sorted(rel.items()) if s == 0]
roof = [{k: r.get(k) for k in ("requirement_a", "requirement_b", "correlation", "rationale", "evidence_ids", "status")} for r in env2["roof"]]
roof_screen = collections.Counter(x["screen"] for x in env2["roof_screening"])
soc_cells = []
for a in soc["assessments"]:
    soc_cells.append({"requirement_id": a["requirement_id"], "ai_candidate_ratings": a.get("ratings"), "status": a.get("status"),
                      "evidence_ids": a.get("evidence_ids"), "system_level_rationale": a.get("system_level_rationale")})
sim = {f"{r}:{d}" for r, d in __import__("smpf_mas.soc_provenance", fromlist=["x"]).for_view(v)["simulated"]}
risk = (v.get("audit/g2/proposals") or {}).get("risk_screen") or []
meta = v.get("input/case_meta") or {}
source = [ev_all[e] for e in ev_all]
v.close()

COMMON = ("你是 SMPF–MAS 的子代理，本任務是第六輪（ROUND 6）全流程研究品質稽核的一部分。這是 DEVELOPMENT／試行稽核，不是正式實證驗證。"
          "只依封包內的授權證據（evidence）；每個判斷附 Evidence ID；引號內只放證據原文逐字（連同 Evidence ID 在同句），自己的轉述、標籤與結論不要加引號；"
          "不得捏造證據、技術規格、受訪者評分或人工核准；所有輸出都是提案，不改任何已核准資料。任何文字欄位不得出現連續 8 位以上數字。"
          "輸出單一 JSON 物件寫到 output_path，不要寫其他檔案，也不要執行指令。回覆時只寫輸出路徑與各區塊筆數。\n")
T1 = COMMON + """
【任務 R6-A：G1 使用者研究與 UR 品質（AUDIT 02–06）】需求結構化代理角色。以 evidence（69 則，8 位受訪者的問答原文）獨立審查 urs（33 個已核准 UR）與 k_cards。
輸出 JSON：
{"completeness":{"uncited_evidence_review":[{"evidence_id","verdict":"context_only_correct|contains_unrepresented_need|ambiguous","reason"}]（對封包 uncited_evidence_ids 的每一則，24 則全答）,
  "missing_ur_candidates":[{"objective","evidence_ids":[...],"minority":true|false,"why_not_covered","note"}]（只有證據確實支持的才列；沒有就空陣列並說明）,
  "misread_or_overgeneralized":[{"need_id","issue":"misinterpreted|overgeneralized|unjustified_inference","evidence_ids":[...],"reason"}],
  "minority_needs_overlooked":[{"evidence_ids":[...],"participant","reason"}]},
 "split_merge":[{"need_id","verdict":"keep|split_candidate|merge_candidate","independent_objectives":[{"objective","evidence_ids":[...]}],"semantic_duplicate_of":[UR編號...],"evidence_reuse_concern":text|null,"reason"}]（33 個 UR 全答；UR13 與其他複合需求優先）,
 "classification":[{"need_id","current":{"experience_level","design_category"},"audit":{"experience_level":"visceral|behavioral|reflective","design_category":"form|function|use|emotion"},"agree":true|false,"reason"}]（33 全答；依 02_SMPF_Method_Rules 的定義與 UR 自己的證據）,
 "contradictions":[{"need_ids":[UR,UR],"nature":"different_users|different_scenarios|genuine_contradiction|coexistable","evidence_ids_by_need":{UR:[...]},"keep_both":true,"reason"}]（含封包 known_tensions 與你另外發現的；少數需求不得自動捨棄）,
 "k_audit":[{"need_id","current_k","k_source","evidence_ids":[該 UR 自己的證據],"unmet_consequences":{"functional":text|null,"operational":text|null,"psychological_support":text|null},"proposed_k":1-5|null,"uncertainty":"low|medium|high","note"}]（33 全答；k 依未滿足後果，頻率只是佐證，不得人為分散；證據不足就 proposed_k 為 null；佔位規則 k=1 不是證據推出的判斷，必須回到證據重判；你要獨立判斷，不要因為現值而維持）,
 "uncertainties":[...]}"""
T2A = COMMON + """
【任務 R6-B：G2 的 DR 品質與 UR 覆蓋（AUDIT 07、08）】QFD 轉譯代理角色。審查 drs（32 個）與 urs（33 個）。
輸出 JSON：
{"dr_quality":[{"requirement_id","core_objective_ok":true|false,"trigger_context_ok":true|false,"system_behavior_ok":true|false,"acceptance_criteria_ok":true|false,"evidence_ok":true|false,"assumptions_labeled":true|false,"implementable_as_proposition":true|false,"issues":["vague|redundant|contradictory|unnecessarily_technical|none"],"redundant_with":[DR編號...],"detail"}]（32 全答；不得替 DR 發明實作規格，只指出問題）,
 "coverage":[{"need_id","requirement_coverage":"FULL|PARTIAL|UNADDRESSED|UNCERTAIN","technical_feasibility":"untested|documented_assumption|supported|unknown","specification_completeness":"complete|partial|incomplete","product_effectiveness":"not_tested|supported|unknown","supporting_requirement_ids":[...],"reason","evidence_ids":[...]}]（33 個 UR 全答；封包 focus_urs 的 8 個 UR 優先、要寫得最仔細）。
  規則：一個合理且夠具體的 DR，在實作測試前就可以讓 UR 的核心需求 FULL，不得只因產品效果尚未驗證就標 PARTIAL；但籠統、沒有具體系統行為、或沒有證據支持的方案不得標 FULL；使用者需求本身不明時標 UNCERTAIN。四條軌分開寫。,
 "uncertainties":[...]}"""
T2B = COMMON + """
【任務 R6-C：QFD 矩陣、關係強度與屋頂（AUDIT 09、10、11）】QFD 轉譯代理角色。r 錨點：0 已評估無正向支持；1 邊際；3 弱或部分；5 中等實質支持、有清楚機制但非主要解法；7 強，DR 主要功能有效回應 UR；9 非常強，直接且實質回應核心目標；r=9 是設計對應強度，不是實測效果。
輸出 JSON：
{"under_detection":{"assessment":text,"systematic_pattern":text|null},
 "stage_b_verdicts":[{"requirement_id","need_id","current","verdict":"keep|raise|lower","proposed_strength":0|1|3|5|7|9,"basis":"direct_user_need|indirect_reasonable_design_relationship|unsupported_assumption","rationale","evidence_ids":[...]}]（封包 stage_b_pairs 的每一格都要答；不得為了加密矩陣而加分，也不設非零配額；沒有支持的關係保持 0）,
 "additional_candidates":[{"requirement_id","need_id","current":0,"proposed_strength","basis","dr_mechanism","ur_objective","rationale","evidence_ids":[...]}]（你在審查中另外發現、應再議的零值格；沒有就空陣列）,
 "nonzero_review":[{"requirement_id","need_id","current","anchor_ok":true|false,"mechanism_ok":true|false,"evidence_sufficient":true|false,"direct_or_indirect":"direct|indirect","double_count_risk":true|false,"duplicated_with":[...],"alternative_strength":0|1|3|5|7|9|null,"rationale"}]（封包 nonzero_relations 的 47 格全答；特別審查 DR17×UR26、DR32×UR13、DR17×UR14，以及對排名影響大的間接關係；alternative_strength 是合理的另一個評估，用於情境分析，不是建議立即更改）,
 "roof_review":[{"pair":"DRa~DRb","correlation":"strong_negative|weak_negative|weak_positive|none","agree_with_current":true|false,"cause","applicable_scenarios":[...],"alternative_solutions":[...],"trigger_rules":[...],"decision_authority","remaining_risks":[...],"evidence_vs_inference","reason"}]（封包 roof_pairs 每一組；優先 DR05~DR17、DR06~DR08、DR11~DR16、DR16~DR26）,
 "roof_screen_uncertain":[{"pair","why"}]（從 roof_screen_summary 之外你認為被遺漏的 DR–DR 交互；沒有就空陣列）,
 "uncertainties":[...]}"""
T3 = COMMON + """
【任務 R6-D：SOC 概念一致性與風險分類（AUDIT 12、17）】品質檢核代理角色，只給判定，不改任何答案。
(1) soc_review：對 soc_ai_candidates 中每一個 DR 的每個有理由說明（dimension_rationales）的構面，判斷評分與該構面概念是否一致（comprehensibility＝明白它做什麼與為什麼；manageability＝覺得自己能掌控與運用；meaningfulness＝值得投入、與自己的目標與價值相關），輸出 {"requirement_id","dimension","verdict":"consistent|inconsistent|uncertain","reason","evidence_ids":[...]}；標為 simulated 的格（封包 simulated_cells）沒有理由說明，不要替它們評分，只在 simulated_note 說明它們不是心理支持結果。
(2) risk_classification：對封包 risk_screen 的 32 個 DR 逐一判斷風險的證據性質：{"requirement_id","agent_level","your_class":"supported_current_risk|plausible_conditional_risk|unverified_technical_concern|unsupported_speculation|no_material_risk","over_or_under_detection":"over|under|ok","categories":[...],"reason","evidence_ids":[...]}；特別審視 DR10 與 DR17 被動態偵測加入強制審查是否有正當理由，以及歷史 8 項清單（historical_mr_list）有沒有過度偵測（例如 DR27）或遺漏。
輸出 JSON：{"soc_review":[...],"simulated_note":text,"risk_classification":[...],"mr_list_comparison":{"historical":[...],"current":[...],"justified_additions":[...],"questionable_items":[...],"missed_risks":[...]},"uncertainties":[...]}"""

common_inputs = {"evidence": evidence, "urs": urs}
packs = {
    "r6_A_need_audit": ("need_structurer", "smpf-need-structurer", T1,
                        {**common_inputs, "k_cards": k_cards, "uncited_evidence_ids": sorted(set(ev_all) - {e for n in needs for e in n["evidence_ids"]}),
                         "known_tensions": [["UR13", "UR29"], ["UR13", "UR30"], ["UR13", "UR28"], ["UR06", "UR07"]],
                         "classification_levels": {"experience_level": ["visceral", "behavioral", "reflective"], "design_category": ["form", "function", "use", "emotion"]},
                         "k_rubric": rules_v0107.K_RUBRIC}),
    "r6_B_dr_coverage_audit": ("qfd_translator", "smpf-qfd-translator", T2A,
                               {**common_inputs, "drs": drs, "focus_urs": ["UR07", "UR13", "UR14", "UR26", "UR27", "UR28", "UR30", "UR31"],
                                "current_coverage": {c["need_id"]: c["status"] for c in env2["coverage"]}}),
    "r6_C_matrix_roof_audit": ("qfd_translator", "smpf-qfd-translator", T2B,
                               {**common_inputs, "drs": drs, "k_current": {c["need_id"]: c["current_k"] for c in k_cards},
                                "nonzero_relations": nonzero, "stage_b_pairs": stage_b, "zero_cells_total": len(zero_all),
                                "roof_pairs": roof, "roof_screen_summary": dict(roof_screen),
                                "negative_impacts": env2["negative_impacts"], "relation_scale": [0, 1, 3, 5, 7, 9]}),
    "r6_D_soc_risk_audit": ("quality_checker", "smpf-quality-checker", T3,
                            {**common_inputs, "drs": [{k: d[k] for k in ("requirement_id", "requirement_text", "core_name", "system_behavior", "trigger_context", "technical_assumptions")} for d in drs],
                                "soc_ai_candidates": [c for c in soc_cells], "simulated_cells": sorted(sim), "risk_screen": risk,
                                "historical_mr_list": ["DR05", "DR06", "DR07", "DR16", "DR19", "DR23", "DR27", "DR31"],
                                "current_mr_list": ["DR05", "DR06", "DR07", "DR16", "DR19", "DR23", "DR27", "DR31", "DR10", "DR17"],
                                "soc_dimension_definitions": {"comprehensibility": "明白它做什麼、為什麼", "manageability": "覺得自己能掌控與運用", "meaningfulness": "值得投入、與自己的目標與價值相關"}}),
}
def _safe(o):
    if isinstance(o, float): return round(o, 6)
    if isinstance(o, dict): return {k: _safe(x) for k, x in o.items()}
    if isinstance(o, list): return [_safe(x) for x in o]
    return o
T3b = COMMON + """
【任務 R6-D2：SOC 概念一致性（AUDIT 12）】品質檢核代理角色，只給判定，不改任何答案。
封包 soc_ai_candidates 每個 DR 有 ai_candidate_ratings（SOC 評估代理的候選值；null＝棄權）與 system_level_rationale（代理對評分與棄權的理由）。
對每個「有數值」的構面（29 格；其餘為棄權），判斷評分與該構面概念是否一致（見 soc_dimension_definitions），理由是否引用該 DR 鏈上的證據、有沒有用中間值補不確定、同類證據在不同 DR 是否同樣處理。
標為 simulated 的格（simulated_cells）不是代理候選，也沒有證據評分：不要替它們評分，只在 simulated_note 說明它們不是心理支持結果，以及它們與 AI 候選的區別。
輸出 JSON：{"soc_review":[{"requirement_id","dimension","ai_value","verdict":"consistent|inconsistent|uncertain","reason","evidence_ids":[...],"consistency_with_other_drs":text|null}],
"simulated_note":text,"cross_dr_inconsistencies":[{"requirement_ids":[...],"dimension","issue"}],"uncertainties":[...]}"""
packs["r6_D2_soc_audit"] = ("quality_checker", "smpf-quality-checker", T3b,
                            {**common_inputs, "drs": [{k: d[k] for k in ("requirement_id", "requirement_text", "core_name", "system_behavior", "trigger_context")} for d in drs],
                             "soc_ai_candidates": soc_cells, "simulated_cells": sorted(sim),
                             "soc_dimension_definitions": {"comprehensibility": "明白它做什麼、為什麼", "manageability": "覺得自己能掌控與運用", "meaningfulness": "值得投入、與自己的目標與價值相關"}})
import os
_only = os.environ.get("ONLY")
for name, (agent, sub, instr, inputs) in packs.items():
    if _only and name != _only:
        continue
    inputs = _safe(inputs)
    src = [ev_all[e] for e in ev_all]
    problems = transfer_problems(inputs, src, meta.get("authorization"))
    d = OUT / name; d.mkdir(parents=True, exist_ok=True)
    pk = {"task_id": name, "subagent": sub, "agent_id": agent, "task": name, "audit_version": "ROUND6", "created_at": now_iso(), "instructions": instr,
          "inputs": inputs, "inputs_hash": sha256_obj(inputs), "output_path": str((d / "output.json").resolve()), "proposal_only": True}
    (d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, sub, len(json.dumps(inputs, ensure_ascii=False)), "transfer problems:", problems[:2])
