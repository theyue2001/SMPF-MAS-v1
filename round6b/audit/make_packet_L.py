"""Round 6B (section 7): independent semantic verification SAMPLE of REVISION_APPLIED issues that came from the semantic QC.
Deterministic selection (first 4 per gate by issue id). Proposals only; no lifecycle status is changed by this."""
import json, sys, os
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from pathlib import Path
from smpf_mas import integrity as integ, issue_registry as ir
from smpf_mas.agents.backends import transfer_problems
from smpf_mas.util import read_json, sha256_obj, now_iso
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
info = dict(read_json(R5 + "/run.json"), _run_dir=R5); v = integ.ReadOnlyView(R5); ic = integ.current_integrity(v, info); reg = ir.build_registry(v, ic)
ev0 = v.get("input/evidence"); auth = (v.get("input/case_meta") or {}).get("authorization"); v.close()
cand = [i for i in reg["items"] if i["lifecycle_state"] == "REVISION_APPLIED" and str(i["code"]).startswith("SEMANTIC_QC_") and (i.get("change_record") or {}).get("changed")]
pick = []
for g in ("G1", "G2", "G3"):
    pick += sorted([i for i in cand if i["gate"] == g], key=lambda i: i["issue_id"])[:4]
items = [{"ref": f"ISSUE-{i['issue_id']}", "gate": i["gate"], "code": i["code"], "subject": i["subject"], "problem_as_reported": str(i.get("latest_message") or i.get("problem"))[:600],
          "before_excerpt": (i["change_record"].get("before_excerpt") or "")[:900], "after_excerpt": (i["change_record"].get("after_excerpt") or "")[:900],
          "recorded_revalidation": (i.get("revalidation") or {}).get("result")} for i in pick]
import re
ev = [{"evidence_id": e["evidence_id"], "participant_id": e.get("participant_id"), "text": e["text"]} for e in ev0]
inputs = {"evidence": ev, "items": items, "n_semantic_revision_applied_total": len(cand)}
instr = ("你是 SMPF–MAS 的品質檢核代理（smpf-quality-checker），本任務是第六輪後續（ROUND 6B）議題生命週期的獨立抽樣驗證。這是 DEVELOPMENT／試行評估。"
 "封包 items 是已記錄『已修訂』的議題（原本由語意品質檢核提出）：problem_as_reported 是當時的問題，before_excerpt／after_excerpt 是修訂前後的內容摘錄。"
 "請依 evidence 判斷：修訂後內容是否真的處理了原問題（不是只是換了說法或移除了被檢核的字句）。每項輸出 verdict：verified（修訂後內容已處理問題，且仍受證據支持）／not_verified（問題仍在或修訂不足）／cannot_determine（摘錄不足以判斷，需看完整輸出）。"
 "不得因為『目前不再被偵測』就判 verified；摘錄不足時必須判 cannot_determine，不得猜測。只依封包內的授權證據；引號內只放證據原文逐字（連同 Evidence ID 在同句），自己的轉述不加引號；不得出現連續 8 位以上數字；"
 "所有輸出都是提案，不改任何狀態；只寫 output_path 一個檔案，不要執行指令。\n輸出 JSON：{\"verdicts\":[{\"ref\",\"verdict\":\"verified|not_verified|cannot_determine\",\"reason\",\"evidence_ids\":[...]}],\"summary\",\"uncertainties\":[...]}，每個 item 一筆，ref 必須完全一致。回覆只寫輸出路徑與筆數。")
d = Path("/Users/adat/SMPF-MAS-v1/round6b/agent_tasks/r6b_L_lifecycle_sample"); d.mkdir(exist_ok=True)
probs = transfer_problems(inputs, ev0, auth)
pk = {"task_id": "r6b_L_lifecycle_sample", "subagent": "smpf-quality-checker", "agent_id": "quality_checker", "task": "r6b_L", "audit_version": "ROUND6B", "created_at": now_iso(),
      "instructions": instr, "inputs": inputs, "inputs_hash": sha256_obj(inputs), "output_path": str((d / "output.json").resolve()), "proposal_only": True}
(d / "task.json").write_text(json.dumps(pk, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(items), "items of", len(cand), "semantic REVISION_APPLIED; transfer problems:", probs[:3])
