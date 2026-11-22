from b6_common import *
rows = [
 ["smpf_mas/exports/identifiers.py（新增）", "E", "單一識別碼集合：執行性質（新執行／沙盒分支共用母 run_id）、此執行第幾次匯出、評估模式；PDF 與 Excel 共用", "tests/test_round6b.py::TestE_Identifiers"],
 ["smpf_mas/exports/model.py", "E", "model.ids 加入 execution_kind／export_seq／mode（呼叫 identifiers.enrich）", "同上"],
 ["smpf_mas/exports/pdf.py", "E", "每頁頁尾加手冊版本、引擎版本、新執行／沙盒分支", "export_check IDENTIFIERS_BOTH_FILES"],
 ["smpf_mas/exports/pdf_v0108.py、decision_pages.py", "E", "版本列改用 identifiers.text：case_id、run_id、執行標籤、執行性質、export_id、匯出序號、revision_id、方法／手冊／引擎版本、計算模組雜湊、模式", "同上"],
 ["smpf_mas/exports/xlsx.py", "D、E", "說明頁加執行標籤、執行性質、匯出序號、手冊版本、評估模式；k 欄註解改為依實際來源（證據導出／模擬審查／研究者佔位），不再寫「研究者核准紀錄」", "TestD（原始碼斷言）；IDENTIFIERS_BOTH_FILES"],
 ["smpf_mas/exports/v01010.py", "B、C、D、F", "新增 effective_gate_states、mandatory_summary、decision_source_category／lifecycle_decision_sources、coverage_reconciliation；collect 加入四組資料", "TestB／C／D／F（純函式 16 項）"],
 ["smpf_mas/exports/pdf_v0109.py、xlsx_v0109.py", "A、B、C、D", "Gate 表加第三欄「目前有效狀態（綜合）」（歷史核准不覆蓋阻擋；G3／G4 在 G2 BLOCKED 時為 PROVISIONAL）；強制審查表加名單來源與『歷史＋新增＝現行』；『已驗證解決』標題改為舊稱說明；模擬決定統計加註（Gate 決定 vs 含更正與重驗紀錄）", "export 實測；GATE_EFFECTIVE_NOT_OVERRIDDEN；MANDATORY_LIST_SOURCES；LEGACY_VERIFIED_LABEL"],
 ["smpf_mas/exports/v0109.py", "D", "加 simulated_records（與評估模式頁同一統計），消除『9 筆』與『5 筆』兩個數字的歧義", "export 實測"],
 ["smpf_mas/exports/pdf_v01010.py、xlsx_v01010.py", "D、F", "議題生命週期加『決定來源』（研究者／模擬／研究者＋模擬／無人工決定）；新增 PDF 附頁 R3 與 Excel『UR覆蓋狀態對照』", "COVERAGE_RECON_PRESENT；TestExportOfRound5Copy"],
 ["smpf_mas/exports/check.py", "A–F", "新增 _round6b_checks：識別碼兩份檔案一致、執行性質、Gate 有效狀態不被歷史核准覆蓋、強制審查名單來源、舊稱『已驗證解決』只作舊稱、覆蓋對照存在", "既有 995 項測試全數通過"],
 ["tests/test_round6b.py（新增）", "A–F", "22 項回歸測試（純函式 18 項＋R5 沙盒副本匯出 4 項；沙盒不在本機時略過）", "—"],
 ["round6b/audit/*.py、validate_r6b.py、make_packets_6b.py", "稽核工具", "k／r 獨立重評封包（k 盲評）、決定性驗證、敏感度情境；不在 smpf_mas 內，不影響產品行為", "validate_r6b.py：k、r 輸出皆通過"],
]
md = ["# 交付 2｜原始碼修改日誌（第六輪B）",
      "> 沒有改任何公式、R01–R14 規則、釘選計算模組（c2edfc6a…）、代理角色、Gate 規則或 k／r／SOC 數值；只改呈現（匯出）與其一致性檢查。引擎版本維持 0.12.1（未再升版；本輪的程式改動使程式指紋改變，pilot 清單已記錄新指紋）。**沒有 commit、沒有 push。**",
      "## 1. 變更清單", table(["檔案", "對應缺陷", "變更", "測試／驗證"], rows),
      "## 2. 缺陷對照（使用者指出的 A–F）",
      table(["項目", "調查結果", "處置"], [
       ["A 歷史 228 vs 嚴格 VERIFIED_RESOLVED＝0", "兩者定義不同：228＝舊分類 resolved_verified（已修訂且不再被偵測）；嚴格狀態需肯定的 QC 驗證紀錄。第六輪已把 PDF／Excel 的計數改為舊稱說明，本輪發現 Excel『議題治理分類』頁首仍用舊標題", "改標題；新增檢查 LEGACY_VERIFIED_LABEL"],
       ["B 歷史 G2 核准 vs 現行 BLOCKED", "第六輪已加『G2 放行』列，但 G2 的『目前有效』欄仍可被誤讀為有效", "新增第三欄『目前有效狀態（綜合）』；歷史核准保留；G3／G4 顯示 PROVISIONAL"],
       ["C 強制審查 8 vs 10", "權威清單＝mandatory_review.states（歷史 8＋R12 動態新增 DR10、DR17＝10）；匯出沒有顯示來源", "表格加名單來源與總數句；DR10、DR17 未被移除"],
       ["D 人工核准標示", "142 項『已接受的限制（實際人工決定）』逐項核對決策者皆為研究者；30 項 SIMULATED_RESOLUTION 的解決決定皆為模擬覆核者（其中 15 項先前另有研究者決定）；『已修訂且不再被偵測 228』含 7 項涉及模擬決定、48 項無人工決定，原計數看不出；k 欄註解寫死『研究者核准紀錄』；『9 筆』與『5 筆』模擬決定兩個數字未說明差異", "生命週期加決定來源；k 註解依實際來源；模擬決定統計加註"],
       ["E 識別碼", "PDF 頁尾缺手冊／引擎／執行性質；Excel 說明頁缺執行標籤、性質、匯出序號、手冊版本、模式", "identifiers 單一來源；新增檢查"],
       ["F 覆蓋狀態矛盾", "四個來源（現行核准／獨立重算／代理四軌提案／品質檢核）原本分散在不同分頁；八個 UR 中 UR26、UR28、UR30 四源一致；UR07、UR13、UR14、UR27、UR31 有真實歧見", "新增對照頁，歧見標為未解決，不以單一狀態取代"]])]
write("02_原始碼修改日誌.md", "\n".join(md))
