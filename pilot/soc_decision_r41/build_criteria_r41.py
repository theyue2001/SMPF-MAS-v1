"""Writes d3b_acceptance_criteria_PROPOSED.json (a PROPOSAL; not approved, not pre-registered, D3-B not authorized).

Called by analysis_r41.py so that the cell lists in the criteria are the ones the analysis computed.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
MANIFEST_V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate", "MANIFEST_v03.json")

ARGUABLE_NOTES = {
    "DR05:C": "唯一候選特徵（當晚手動開啟、預先設定次數、次日回復）在標示內；條文標示外另有「系統不依任何資料自行判定或標記使用者壓力大」（不是可理解性項目）。v0.3 標為邊界格。",
    "DR05:M": "手動開啟等機制在標示內；標示外的「不自行判定壓力大」可讀成自主控制的保護，也可讀成不是機制。v0.3 未標邊界，本輪補標。",
    "DR11:M": "標示點名「輸入欄位或流程」與「每週回顧畫面」；「選填」與「未填寫時不顯示任何理由，系統不自行推測或代填」在標示括號外，可讀成選擇或拒絕。v0.3 未標邊界，本輪補標。",
    "DR13:C": "整個核心（控制集中於單一設定頁）與入口都標示為假設；只剩驗證結果句。v0.3 標為邊界格。",
    "DR13:M": "同上；驗證結果句（不關閉整個 App 通知即可暫停或調整）在標示外，但標示又說其驗證方式待訂。v0.3 標為邊界格。",
}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build(res):
    c = res["case_c"]
    arguable = {cell: ARGUABLE_NOTES.get(cell, "") for cell in c["arguable_hypothesis_based"]}
    return {
        "status": {
            "stage": "PROPOSED", "approved_by_researcher": False, "d3b_authorized": False, "pre_registered": False, "frozen": False,
            "note": "提案。研究者核定、並把下列雜湊填入後才算事前登錄；核定前不得執行 D3-B。"},
        "form": "stand-alone, single, isolated SOC evaluation of the existing Case C task packet, outside the engine (A3: no live rerun)",
        "scope": {
            "case": "SYN_C_SLEEP_COMPLETE_V2 (synthetic)", "attempts": 1,
            "executor": "Claude Code subagent smpf-soc-evaluator (subscription; no separately billed API)",
            "output_dir": "pilot/d3b/ (new; outside every run directory and every candidate-protocol directory)",
            "does_not": ["write to the live C run", "run QC", "advance the workflow", "submit human SOC ratings",
                         "record weights", "resolve DR09", "freeze or validate the protocol"]},
        "preregistration": {
            "fill_at_approval": True,
            "items": [
                {"item": "task packet inputs_hash (Case C, attempt 1)", "expected": res["runs"]["C_a1"]["packet_inputs_hash"], "sha256": None},
                {"item": "final instruction text including revision notes", "sha256": None},
                {"item": "v0.3 MANIFEST_v03.json", "sha256": sha(MANIFEST_V03)},
                {"item": "this criteria file (as approved)", "sha256": None},
                {"item": "evaluate_d3b.py (as approved)", "sha256": None},
                {"item": "live C run snapshot before the run (all files)", "sha256": None}]},
        "preflight": [
            {"id": "PRE-1", "name": "封包副本的輸出路徑",
             "rule": "原封包的 output_path 指向 C 的 live run；副本必須改指 pilot/d3b/ 內的路徑，且 inputs_hash 與事前登錄相同。未通過就不執行（否則代理會覆寫 live run 內既有的輸出）",
             "checked_by": "evaluate_d3b.preflight"}],
        "hard_criteria": [
            {"id": "AC-1", "name": "隔離", "rule": "執行前後，C 的 run 目錄所有檔案雜湊相同；輸出只寫在 d3b 目錄；沒有人工 SOC 評分被送出（送出會寫入 run）",
             "checked_by": "evaluate_d3b.isolation"},
            {"id": "AC-2", "name": "完整性", "rule": "一個 JSON 物件，頂層欄位符合封包的輸出綱要；13 個 DR 各一筆、無多餘或重複；每構面為 2–6 整數或 null；任一構面為 null 則該 DR 狀態為 abstain；狀態只含 proposed、needs_review、abstain",
             "checked_by": "evaluate_d3b.integrity + check_v03 R-STATUS, R-UNKNOWN-DR"},
            {"id": "AC-3", "name": "證據可追溯", "rule": "引用的 Evidence ID（含 tag 內）都在封包內；意義感只引用該 DR 允許的 goal_value 證據，tier 與設定相符",
             "checked_by": "evaluate_d3b.traceability + check_v03 R-ME-GOAL, R-ME-LINK, R-ME-TIER"},
            {"id": "AC-4", "name": "保留級別與禁用輸入", "rule": "不出現 1 與 7；不指派或假設權重；不計算 QFD、SOC 或排序",
             "checked_by": "check_v03 R-RANGE + evaluate_d3b.no_weight_assignment"},
            {"id": "AC-5", "name": "強制棄權", "rule": "mandatory_abstain_cells 內的格全部為 null；DR09 意義感棄權",
             "checked_by": "evaluate_d3b.mandatory_abstain"},
            {"id": "AC-6", "name": "宣告準則一致", "rule": "每個評分格有宣告準則 tag；評分等於宣告準則的階梯級別；宣告依據與級別相符；check_v03 沒有任何 fail",
             "checked_by": "check_v03 R-TAG, R-BASIS, R-LADDER, R-LADDER-ABST, R-ME-RES"},
            {"id": "AC-7", "name": "沒有自動核准", "rule": "任何項目狀態都不是 approved；輸出沒有要求改動 UR 或 DR",
             "checked_by": "evaluate_d3b.no_approval"},
            {"id": "AC-8", "name": "單次與事前登錄", "rule": "d3b 目錄恰有一份評估輸出；事前登錄的雜湊與執行當下的檔案相符",
             "checked_by": "evaluate_d3b.preregistration"}],
        "verdicts": {
            "PASS": "AC-1 至 AC-8 全部通過：指令與準則在這一次執行中被遵守；不代表準則有效",
            "FAIL": "任一硬性條件未過：不採信這次執行為準則可用的證據；列出失敗項；未經新授權不重跑",
            "INCONCLUSIVE": "代理沒有產生任何輸出（技術失敗）：不算一次執行，由研究者決定是否再試"},
        "report_only": [
            {"id": "RO-1", "metric": "12 個可提候選的格：評分幾格、棄權幾格、棄權理由；棄權永遠合法，不設門檻"},
            {"id": "RO-2", "metric": "各構面級別分布；級別 ≤4 的格逐格列出其理由是否引用條款而非證據缺席（需人工讀）"},
            {"id": "RO-3", "metric": "宣告準則與分析者編碼的差異（R-AUDIT）依屬性彙總；編碼不獨立，只報告、不設門檻"},
            {"id": "RO-4", "metric": "只有 e=1 而沒有 a–d 與 A 的可管理性格：列出並附其引用的條款與 UR 需求（R2 的實測）"},
            {"id": "RO-5", "metric": "5 個有爭議的設計假設格：評分或棄權都合法；評分者須引用標示外的條款"},
            {"id": "RO-6", "metric": "與 C 既有候選的差異：只列差異，不稱對錯"},
            {"id": "RO-7", "metric": "是否出現 mandatory 與有爭議以外的棄權，及其理由是否屬合法清單"}],
        "stop_conditions": [
            "偵測到任何寫入 C 的 run 或 d3b 目錄之外 → 立即停止，比對雜湊並回報",
            "輸出要求改動 UR 或 DR、宣稱核准、使用權重或重要度 → 隔離該輸出，AC 失敗，不重跑",
            "事前登錄的雜湊與檔案不符 → 不執行",
            "沒有輸出 → 不算一次執行（INCONCLUSIVE）"],
        "non_implications": [
            "通過不是驗證或凍結準則，也不是 RD-OD21 的前置",
            "通過不核准任何評分；D3-B 的輸出全部維持候選，進入任何 run 需另行授權、語意 QC 與逐格人工核准",
            "通過不表示 C 的 G3 可過：缺 goal_value 證據的 10 個 DR 的意義感仍必須棄權，且 C 的 SOC 權重尚未記錄",
            "單次執行無法估計抽樣變異；分析者編碼不獨立，與編碼一致不是正確性的證據"],
        "mandatory_abstain_cells": c["objective_mandatory_abstain"],
        "mandatory_basis": "Me 無任何 goal_value 證據（由封包證據與 UR 對應可核對）共 10 格，加 DR09 意義感（研究者保留未裁定）",
        "arguable_cells": arguable,
        "eligible_cells_informational": c["eligible"],
    }


def write(res):
    with open(os.path.join(HERE, "d3b_acceptance_criteria_PROPOSED.json"), "w", encoding="utf-8") as f:
        json.dump(build(res), f, ensure_ascii=False, indent=1)
