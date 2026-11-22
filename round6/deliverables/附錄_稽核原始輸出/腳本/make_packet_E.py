import json, sys
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas.agents.backends import transfer_problems
from smpf_mas.util import sha256_obj, now_iso
b = Path("/Users/adat/SMPF-MAS-v1/round6/agent_tasks")
A = json.load(open(b / "r6_A_need_audit/output.json")); B = json.load(open(b / "r6_B_dr_coverage_audit/output.json")); C = json.load(open(b / "r6_C_matrix_roof_audit/output.json"))
pa = json.load(open(b / "r6_A_need_audit/task.json"))["inputs"]; pc = json.load(open(b / "r6_C_matrix_roof_audit/task.json"))["inputs"]; pb = json.load(open(b / "r6_B_dr_coverage_audit/task.json"))["inputs"]
cur_k = {k["need_id"]: k for k in pa["k_cards"]}
items = []
for x in A["k_audit"]:
    c = cur_k[x["need_id"]]
    if x["proposed_k"] != c["current_k"]:
        items.append({"ref": f"K-{x['need_id']}", "kind": "k", "current": c["current_k"], "k_source": c["k_source"], "proposed": x["proposed_k"], "evidence_ids": x["evidence_ids"],
                      "consequences": x["unmet_consequences"], "uncertainty": x["uncertainty"], "note": x["note"][:300]})
for x in A["classification"]:
    if not x["agree"]: items.append({"ref": f"CLS-{x['need_id']}", "kind": "classification", "current": x["current"], "proposed": x["audit"], "reason": x["reason"][:300]})
for x in A["split_merge"]:
    if x["verdict"] != "keep": items.append({"ref": f"SPLITR6-{x['need_id']}", "kind": "split", "objectives": x["independent_objectives"], "duplicate_of": x.get("semantic_duplicate_of"), "reason": x["reason"][:400]})
for i, x in enumerate(A["completeness"]["missing_ur_candidates"]): items.append({"ref": f"MISSING-{i+1}", "kind": "missing_ur", **{k: x[k] for k in ("objective", "evidence_ids", "why_not_covered")}})
for x in A["completeness"]["misread_or_overgeneralized"]: items.append({"ref": f"MISREAD-{x['need_id']}", "kind": "misread", "issue": x["issue"], "evidence_ids": x["evidence_ids"], "reason": x["reason"][:300]})
cov_now = pb["current_coverage"]
for x in B["coverage"]:
    if cov_now[x["need_id"]].upper() != x["requirement_coverage"] or x["need_id"] in pb["focus_urs"]:
        items.append({"ref": f"COV-{x['need_id']}", "kind": "coverage", "current": cov_now[x["need_id"]], "proposed": {k: x[k] for k in ("requirement_coverage", "technical_feasibility", "specification_completeness", "product_effectiveness")},
                      "supporting": x["supporting_requirement_ids"], "reason": x["reason"][:300]})
for x in B["dr_quality"]:
    if x["issues"] not in (["none"], []): items.append({"ref": f"DRQ-{x['requirement_id']}", "kind": "dr_quality", "issues": x["issues"], "redundant_with": x.get("redundant_with"), "detail": x["detail"][:300]})
spec = {("DR17", "UR26"), ("DR32", "UR13"), ("DR17", "UR14"), ("DR01", "UR26"), ("DR14", "UR17")}
for x in C["stage_b_verdicts"]:
    if x["verdict"] != "keep": items.append({"ref": f"REL-{x['requirement_id']}|{x['need_id']}", "kind": "relation", "current": x["current"], "proposed": x["proposed_strength"], "basis": x["basis"], "rationale": x["rationale"][:300], "evidence_ids": x["evidence_ids"]})
for x in C["additional_candidates"]: items.append({"ref": f"REL-{x['requirement_id']}|{x['need_id']}", "kind": "relation", "current": 0, "proposed": x["proposed_strength"], "basis": x["basis"], "rationale": x["rationale"][:300], "evidence_ids": x["evidence_ids"]})
for x in C["nonzero_review"]:
    if (x["requirement_id"], x["need_id"]) in spec or x["double_count_risk"] or not x["evidence_sufficient"] or not x["anchor_ok"]:
        items.append({"ref": f"REL-{x['requirement_id']}|{x['need_id']}", "kind": "relation", "current": x["current"], "alternative": x["alternative_strength"], "anchor_ok": x["anchor_ok"],
                      "double_count_risk": x["double_count_risk"], "duplicated_with": x.get("duplicated_with"), "evidence_sufficient": x["evidence_sufficient"], "rationale": x["rationale"][:300]})
seen = set(); uniq = []
for it in items:
    if it["ref"] in seen: continue
    seen.add(it["ref"]); uniq.append(it)
for x in C["roof_review"]:
    if not x["agree_with_current"] or x["pair"] in ("DR05~DR17", "DR06~DR08", "DR11~DR16", "DR16~DR26"):
        uniq.append({"ref": f"ROOF-{x['pair']}", "kind": "roof", "current_correlation": x["correlation"], "agree_with_current": x["agree_with_current"], "cause": x["cause"][:250], "alternatives": x["alternative_solutions"], "trigger_rules": x["trigger_rules"], "decision_authority": x["decision_authority"], "remaining_risks": x["remaining_risks"], "reason": x["reason"][:250]})
for x in C["roof_screen_uncertain"]: uniq.append({"ref": f"ROOFQ-{x['pair']}", "kind": "roof_unscreened", "why": x["why"][:250]})
instr = ("你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是第六輪稽核的獨立覆核（R6-E）。三個領域代理（需求結構化、QFD 轉譯）獨立審查後提出了 items 所列的提案。"
         "你只給判定（agree / disagree / uncertain），不改任何答案、不核准任何值；要回到封包的 evidence 檢查每項提案：證據是否真的支持、是否把技術推論當成使用者證據、是否為了分散或加密矩陣而改值、k 是否依未滿足後果、r 是否落在正確錨點（0 無支持；1 邊際；3 弱或部分；5 中等實質、有機制但非主要解法；7 強，DR 主要功能有效回應；9 非常強，直接且實質回應核心目標）、分類是否符合定義。"
         "對每個 item 都要給一筆 verdict，ref 必須與 item 的 ref 完全一致。對 k 變更為 null 的佔位 UR（k_source 是 researcher_rule_placeholder），判斷『證據是否真的只有現有優點或願望、沒有未滿足後果』。"
         "引號內只放證據原文逐字（連同 Evidence ID 在同句），其他不要加引號；不得出現連續 8 位以上數字；只寫 output_path 這一個檔案，不要寫其他檔案、不要執行指令。\n"
         "輸出 JSON：{\"verdicts\":[{\"ref\",\"kind\",\"verdict\":\"agree|disagree|uncertain\",\"reason\",\"evidence_ids\":[...]}],\"summary\",\"uncertainties\":[...]}。回覆只寫輸出路徑與判定筆數。")
inputs = {"evidence": pa["evidence"], "urs": pa["urs"], "drs": pc["drs"], "items": uniq}
from smpf_mas import integrity as integ
_v = integ.ReadOnlyView("/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02")
problems = transfer_problems(inputs, _v.get("input/evidence"), (_v.get("input/case_meta") or {}).get("authorization")); _v.close()
d = b / "r6_E_independent_recheck"; d.mkdir(exist_ok=True)
pk = {"task_id": "r6_E_independent_recheck", "subagent": "smpf-quality-checker", "agent_id": "quality_checker", "task": "r6_E", "audit_version": "ROUND6", "created_at": now_iso(),
      "instructions": instr, "inputs": inputs, "inputs_hash": sha256_obj(inputs), "output_path": str((d / "output.json").resolve()), "proposal_only": True}
(d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(uniq), "items; transfer problems:", problems[:2])
import collections; print(collections.Counter(i["kind"] for i in uniq))
