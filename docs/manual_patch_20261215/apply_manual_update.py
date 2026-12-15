#!/usr/bin/env python3
"""Apply the manual / README / CLAUDE.md wording updates for engine 0.37.0 (researcher instruction of 2026-12-15).

Run it yourself in a terminal; Claude's editing permission for these files is denied, so Claude does not run it.

  dry run (changes nothing, shows what would change):
      /opt/miniconda3/bin/python3 docs/manual_patch_20261215/apply_manual_update.py --root /Users/adat/SMPF-MAS-v1
  apply (copies each file to ~/SMPF_manual_backup_20261215/ first, outside the repository):
      /opt/miniconda3/bin/python3 docs/manual_patch_20261215/apply_manual_update.py --root /Users/adat/SMPF-MAS-v1 --apply

Safe by design: every old text must appear exactly once in its file or the script stops before changing anything; a file that already
contains the new text is skipped (so running it twice is harmless). Nothing but these wording replacements is done.
"""
import argparse
import shutil
import sys
from pathlib import Path

RULES = "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md"
R302 = "02_SMPF_Method_Rules/R3_02_單一LLM操作規則.md"
R303 = "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"

EDITS = [
    (RULES, "line 76: high-severity conflict, no more 'escalate for mandatory review'",
     "無法解決或強制覆核時 B1 升級適格真人，A只適用共同必要安全覆核，不接受語意修訂指示。",
     "無法解決時 B1 依 D05 升級研究者；安全、隱私、無障礙項目標示為未解決或隔離並保留紀錄，不因真人覆核未完成而阻擋研究用輸出（引擎 0.36.0）；A 不接受任何分析決策的真人介入，也不接受語意修訂指示。"),
    (RULES, "line 77: mandatory review is recorded, never waited for; placeholder reviews are not valid",
     "安全/隱私/無障礙/合規風險的具名適格獨立真人覆核與條件追蹤兩組共同適用，不代替評分或產品驗證。",
     "安全／隱私／無障礙／合規風險只做辨識、判定、自我修訂、隔離與未解決紀錄；具名真人覆核「只記錄、不等待」，覆核狀態（待覆核／通過／阻擋）逐項標示，兩組共同適用，不代替評分或產品驗證。覆核紀錄的審查者代號、角色或理由若為範本佔位文字，不算有效覆核；更正採追加式紀錄（safety-review-invalidate），不覆寫、不刪除原紀錄。"),
    (RULES, "line 86: the mandatory review cannot be waived, but it no longer blocks the research output",
     "必要證據/核心需求/完整評分/矩陣/合法權重/計算/完整性/強制安全覆核不可豁免。待定風險相關規格若未滿足必要覆核不可放行。",
     "必要證據/核心需求/完整評分/矩陣/合法權重/計算/完整性不可豁免；強制安全覆核不得以豁免代替，未完成者於輸出中標示為未解決，不隱藏、不視為通過，也不阻擋研究用輸出。待定風險相關規格若未滿足必要覆核，於輸出中標示未解決，不得宣稱通過安全審查或具備部署資格。"),
    (RULES, "line 87: complete no longer needs the human safety review",
     "G1–G4 必要條件全部通過方可標 complete；G4必要安全等真人覆核通過或有可執行且不影響當前分析的核准條件，須記責任與時機，必要安全條件不可延後規避。D04 終止則",
     "G1–G4 的分析必要條件（含獨立驗算）全部通過方可標 complete；強制安全覆核狀態（待覆核／通過／阻擋）另行逐項記錄與標示，不作為 complete 或研究用 PDF／Excel／排序輸出的條件（引擎 0.36.0 研究用輸出規則，2026-12-15 研究者指示；A、B 共同）。D04 終止則"),
    (RULES, "line 34: freeze status stated once, consistently with engine 0.37.0",
     "細部操作判準為本次整合所定的待驗收規格，尚未凍結或經驗證。",
     "細部操作判準：R3 判準規則集已於 2026-12-09 凍結（RD-R3-RULESET-FREEZE-20261209）；2026-12-15 的開發修訂（R-A2、CAP1 上限、研究用輸出規則、文字生成規則、品質屋輸出修訂）為 DEVELOPMENT 開發版本（引擎 0.37.0），未重新凍結；引擎版本尚未版本凍結；正式實驗尚未啟動，須研究者本人另行授權。"),
    (R302, "line 11 (condition A)",
     "必要真人安全覆核兩組共同適用，僅處理安全/授權，不提供分析答案。",
     "安全覆核兩組共同適用，只記錄、不等待（引擎 0.36.0）：未完成或被隔離的項目於輸出中逐項標示，不隱藏、不視為通過；覆核僅處理安全/授權，不提供分析答案。"),
    (R303, "line 13 (condition B1)",
     "必要真人安全覆核兩組共同適用。",
     "安全覆核兩組共同適用，只記錄、不等待（引擎 0.36.0）。"),
    (R303, "line 7 (condition B1, G4)",
     "G4 安全、隱私、可近性等依既有規格做真人獨立審查。",
     "G4 安全、隱私、可近性等依既有規格辨識與判定；具名真人獨立審查只記錄、不等待，未完成者於輸出中標示為未解決（引擎 0.36.0）。"),
    ("README.md", "line 8: freeze status",
     "未凍結，不啟動正式案例。",
     "R3 判準規則集已於 2026-12-09 凍結；引擎版本（目前 0.37.0 開發版）尚未版本凍結；正式實驗尚未啟動，不啟動正式案例。"),
    ("CLAUDE.md", "line 1: freeze status",
     "# Claude Code developer instructions — v0.11 / R3 (NOT FROZEN)",
     "# Claude Code developer instructions — v0.11 / R3 (engine version NOT FROZEN; R3 rule set frozen 2026-12-09)"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="repository root whose manuals are updated")
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    a = ap.parse_args()
    root = Path(a.root)
    texts, plan = {}, []
    for rel, what, old, new in EDITS:
        p = root / rel
        if not p.exists():
            print(f"STOP: {rel} not found under {root}")
            return 2
        t = texts.setdefault(rel, p.read_text(encoding="utf-8"))
        if new in t:
            plan.append((rel, what, "already updated"))
            continue
        n = t.count(old)
        if n != 1:
            print(f"STOP: {rel} ({what}): the old text appears {n} times, expected exactly 1. Nothing was changed.")
            return 3
        texts[rel] = t.replace(old, new)
        plan.append((rel, what, "will change"))
    for rel, what, st in plan:
        print(f"{st:16s} {rel}  [{what}]")
    if not a.apply:
        print("dry run only; add --apply to write.")
        return 0
    for rel in sorted(texts):
        p = root / rel
        if texts[rel] != p.read_text(encoding="utf-8"):
            bak = Path.home() / "SMPF_manual_backup_20261215" / root.name / rel  # outside the repository: keeps the checkout clean
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, bak)
            p.write_text(texts[rel], encoding="utf-8")
            print("backup:", bak)
            print("written:", rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
