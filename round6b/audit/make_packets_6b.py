"""Round 6B: two BLIND-ish audit packets (Claude Code subagents, no API). Proposals only; nothing is applied.
 R6B-K: k reassessment of the 15 placeholder URs (+UR26). Blind: no current k, no earlier proposals.
 R6B-R: r reassessment of 13 high-sensitivity cells. Shows the current r (needed for the double-counting check) but no earlier proposals."""
import json, sys
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas.agents.backends import transfer_problems
from smpf_mas.util import sha256_obj, now_iso
from smpf_mas import integrity as integ
b = Path("/Users/adat/SMPF-MAS-v1/round6/agent_tasks"); out = Path("/Users/adat/SMPF-MAS-v1/round6b/agent_tasks"); out.mkdir(exist_ok=True)
pa = json.load(open(b / "r6_A_need_audit/task.json"))["inputs"]; pc = json.load(open(b / "r6_C_matrix_roof_audit/task.json"))["inputs"]
S = json.load(open("state.json")); rel = S["relations"]
URS = {u["need_id"]: u for u in pa["urs"]}; DRS = {d["requirement_id"]: d for d in pc["drs"]}
PH = [u["need_id"] for u in S["urs"] if u["k_source"] == "researcher_rule_placeholder"]; assert len(PH) == 15
k_urs = PH + ["UR26"]
COMMON = ("你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是第六輪後續（ROUND 6B）的獨立重新評估。這是 DEVELOPMENT／試行評估，不是正式實證驗證。"
          "只依封包內的授權證據（evidence）；每個判斷附 Evidence ID；引號內只放證據原文逐字（連同 Evidence ID 在同句），自己的轉述、標籤與結論一律不加引號；"
          "不得捏造證據、受訪者原話、技術規格、評分或人工核准；所有輸出都是提案，不改任何已核准資料。任何文字欄位不得出現連續 8 位以上數字。"
          "輸出單一 JSON 物件寫到 output_path，不要寫其他檔案，也不要執行指令。回覆只寫輸出路徑與各區塊筆數。\n")
K_INSTR = COMMON + ("【任務 R6B-K：UR 重要度 k 的獨立重新評估】依封包 k_rubric 的 1–5 錨點，只看『該需求未被滿足時，對核心任務、流程障礙與心理支持的後果』；提及頻率只是輔助證據，不可直接換算。"
 "對 items 的每個 UR（共 16 個）逐一判斷，輸出：{\"need_id\",\"evidence_ids\",\"excerpts\":[\"Evidence ID 與逐字原文\"…],\"unmet_consequence\":{\"task\":text|null,\"burden\":text|null,\"psychological_support\":text|null},"
 "\"evidence_type\":\"states_consequence|states_minor_preference|only_current_strength|only_future_wish|conflicting|no_information\",\"proposed_k\":1|2|3|4|5|null,\"confidence\":\"high|medium|low\",\"uncertainty\":text,\"reasoning\":text,\"what_would_change_it\":text,\"supplementary_question\":text|null}。"
 "重要規則：(1) proposed_k=null（棄權）代表證據不足以判斷重要度；**缺乏證據不等於重要度為 1**。(2) 只有當證據『正面顯示』缺少該需求只造成次要影響（例如受訪者明說可有可無）才可給 1。"
 "(3) 不得因為整批都棄權或整批都給同一值而放棄逐項判斷；也不要把所有項目都設成 3。(4) 證據彼此衝突時依 rubric 棄權並說明衝突。(5) supplementary_question 只在你認為補訪談可解決不確定時填，內容是問受訪者的問題，不得預設答案。"
 "另輸出 \"summary\"（各 evidence_type 與 proposed_k 的筆數）與 \"uncertainties\"。")
R_INSTR = COMMON + ("【任務 R6B-R：高影響 UR×DR 關係強度 r 的獨立重新評估】r 錨點：0 已評估無正向支持；1 邊際；3 弱或部分；5 中等實質支持、有清楚機制但非主要解法；7 強，DR 主要功能有效回應 UR；9 非常強，直接且實質回應核心目標；"
 "**r 是設計對應強度，不是實測效果，也不是證據強度**。對 items 的每一格（共 13 格）依序做：(1) 核對原始訪談證據；(2) 說出該 UR 的核心目標；(3) 說出該 DR 的實際支持機制；(4) 判斷直接或間接支持；"
 "(5) 檢查重複計入（同一個效果是否已由同一 UR 的其他 DR 格、或該 DR 的其他 UR 格承擔；封包 ur_rows 列出同一 UR 對所有 DR 的現行非零值）；(6) 套用錨點；(7) 比較相鄰等級（說明為何不是較高或較低一級）。"
 "輸出：{\"cells\":[{\"requirement_id\",\"need_id\",\"current\",\"core_ur_objective\",\"dr_mechanism\",\"support_type\":\"direct|indirect|none\",\"double_counting\":{\"risk\":true|false,\"with\":[\"DRxx×URyy\"…],\"explanation\":text},"
 "\"evidence_ids\",\"excerpts\":[\"Evidence ID 與逐字原文\"…],\"recommended_r\":0|1|3|5|7|9,\"neighbor_comparison\":{\"why_not_higher\":text|null,\"why_not_lower\":text|null},\"confidence\":\"high|medium|low\",\"keep_current\":true|false,\"reasoning\":text}],\"summary\",\"uncertainties\"}。"
 "規則：不要為了降低排名敏感度或維持現值而選值；若合理的相鄰兩級都站得住腳，就 confidence=low 並如實說明，recommended_r 取你認為證據較能支持的一級。")
k_inputs = {"evidence": pa["evidence"], "k_rubric": pa["k_rubric"], "items": [{"need_id": n, "text": URS[n]["text"], "evidence_ids": URS[n]["evidence_ids"], "sub_aspects": URS[n].get("sub_aspects") or [],
            "ambiguity_note": URS[n].get("ambiguity_note")} for n in k_urs]}
CELLS = [("DR17", "UR26"), ("DR17", "UR14"), ("DR32", "UR13"), ("DR15", "UR10"), ("DR02", "UR12"), ("DR16", "UR14"), ("DR14", "UR17"), ("DR18", "UR20"), ("DR22", "UR20"), ("DR18", "UR21"), ("DR22", "UR21"), ("DR01", "UR26"), ("DR31", "UR28")]
need_urs = sorted({u for _, u in CELLS}); need_drs = sorted({d for d, _ in CELLS})
ur_rows = {u: {k.split("|")[0]: v for k, v in rel.items() if k.endswith("|" + u) and v} for u in need_urs}
r_inputs = {"evidence": pa["evidence"], "urs": [{k_: URS[u].get(k_) for k_ in ("need_id", "text", "evidence_ids", "sub_aspects", "ambiguity_note")} for u in need_urs],
            "drs": [DRS[d] for d in need_drs], "ur_rows": ur_rows,
            "items": [{"requirement_id": d, "need_id": u, "current": rel[f"{d}|{u}"]} for d, u in CELLS], "relation_scale": [0, 1, 3, 5, 7, 9]}
v = integ.ReadOnlyView("/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02")
ev0 = v.get("input/evidence"); auth = (v.get("input/case_meta") or {}).get("authorization"); v.close()
for name, instr, inputs in (("r6b_K_k_reassessment", K_INSTR, k_inputs), ("r6b_R_r_reassessment", R_INSTR, r_inputs)):
    probs = transfer_problems(inputs, ev0, auth)
    d = out / name; d.mkdir(exist_ok=True)
    pk = {"task_id": name, "subagent": "smpf-quality-checker", "agent_id": "quality_checker", "task": name, "audit_version": "ROUND6B", "created_at": now_iso(), "instructions": instr,
          "inputs": inputs, "inputs_hash": sha256_obj(inputs), "output_path": str((d / "output.json").resolve()), "proposal_only": True}
    (d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, "items", len(inputs["items"]), "transfer problems:", probs[:3])
