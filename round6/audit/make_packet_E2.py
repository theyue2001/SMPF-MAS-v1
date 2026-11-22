"""Round 6 follow-up: corrected independent re-check packet for the roof items only (replaces the mislabelled R6-E roof items).
The original R6-E packet and output are kept unchanged (audit trail); R6-E2 re-asks only the roof questions."""
import json, sys
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1"); sys.path.insert(0, str(Path(__file__).parent))
from smpf_mas.agents.backends import transfer_problems
from smpf_mas.util import sha256_obj, now_iso
import packet_builders as pb
b = Path("/Users/adat/SMPF-MAS-v1/round6/agent_tasks")
C = json.load(open(b / "r6_C_matrix_roof_audit/output.json"))
pc = json.load(open(b / "r6_C_matrix_roof_audit/task.json"))["inputs"]
cur = pb.current_roof_map(pc["roof_pairs"])
items = [pb.roof_item(x, cur) for x in C["roof_review"] if (not x["agree_with_current"]) or x["pair"] in ("DR05~DR17", "DR06~DR08", "DR11~DR16", "DR16~DR26")]
probs = pb.check_roof_items(items, cur)
assert not probs, probs
instr = ("你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是第六輪稽核後的『屋頂矩陣獨立覆核（R6-E2）』。"
         "先前的覆核封包把審查者的『提案值』誤標為現行值，所以這是更正封包重做：每項都有 current_correlation（本執行已儲存的現行值；null＝尚未評估，不是 0、不是無關）與 proposed_correlation（審查者提案，尚未採用）。"
         "請回到封包的 evidence 與 drs 判斷：審查者提出的『提案值』是否有證據或 DR 內容支持；現行值應否維持；是否把工程推論當成使用者證據；null 項是否應在沒有證據時賦值。"
         "只給判定（agree＝同意審查者提案；disagree＝不同意提案、維持現行或另有看法；uncertain），不改任何答案、不核准任何值、不決定屋頂強度。"
         "每個 item 一筆 verdict，ref 必須完全一致；reason 要明說你比較的是 current 與 proposed 的哪一個。"
         "引號內只放證據原文逐字（連同 Evidence ID 在同句）；不得出現連續 8 位以上數字；只寫 output_path 這一個檔案，不要寫其他檔案、不要執行指令。\n"
         "輸出 JSON：{\"verdicts\":[{\"ref\",\"kind\":\"roof\",\"verdict\":\"agree|disagree|uncertain\",\"reason\",\"evidence_ids\":[...]}],\"summary\",\"uncertainties\":[...]}。回覆只寫輸出路徑與判定筆數。")
pa = json.load(open(b / "r6_A_need_audit/task.json"))["inputs"]
inputs = {"evidence": pa["evidence"], "urs": pa["urs"], "drs": pc["drs"], "items": items}
from smpf_mas import integrity as integ
_v = integ.ReadOnlyView("/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02")
problems = transfer_problems(inputs, _v.get("input/evidence"), (_v.get("input/case_meta") or {}).get("authorization")); _v.close()
d = b / "r6_E2_roof_recheck"; d.mkdir(exist_ok=True)
pk = {"task_id": "r6_E2_roof_recheck", "subagent": "smpf-quality-checker", "agent_id": "quality_checker", "task": "r6_E2", "audit_version": "ROUND6-FOLLOWUP", "created_at": now_iso(),
      "instructions": instr, "inputs": inputs, "inputs_hash": sha256_obj(inputs), "output_path": str((d / "output.json").resolve()), "proposal_only": True}
(d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(items), "roof items; transfer problems:", problems[:3])
for it in items: print(it["ref"], "current=", it["current_correlation"], "proposed=", it["proposed_correlation"])
