# 引擎 0.29.2：ENG-P3-01 工程修正（實作說明）

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-ENG-P3-01-20261204（指示逐字：`docs/R3_ENG_P3_01_VERBATIM_20261204.txt`）｜分支 `dev/r3-integration`

只做工程修正：v3 規則內容與代碼、公式（QFD Min–Max、SOC (x−1)/6、Step 12 乘法、Step 13 加權加法）、量表、權重、預算、核心準則、代理權限都沒有改。

## 1. 缺陷

在 R3 規則下（`r3_ruleset` v1、v2、v3 一樣），B1 對某個 DR 做「明確不評估」（`explicitly_not_evaluate`，G2 或 G3 都一樣），決定被接受之後，run 會永遠停在 G2：

- 第二階段輸出仍帶有指向被排除 DR 的 `evidence_links`；
- `r3_audit.link_findings` 把它們判成 `R3_EVIDENCE_LINK_INVALID`（`target 'DR01' is not an active DR`；非可豁免、退回）；
- 修訂範圍（R04）沒有授權任何項目去改它（`allowed_items = []`），所以代理無法修，C-8 在連續 2 輪自動修正無實質進展後停止，並出現 `SEMANTIC_QC_NOT_PERFORMED`。

發現：P3 下游工程驗證（2026-12-04，`parts/P3`）。舊（非 R3）排除測試因沒有 `evidence_links` 而通過，基準套件沒有抓到。

## 2. 根因

`link_findings(env, targets, offered, kind)` 的 `targets` 只含作用中的 DR（或 UR）。被人排除的項目不在 `targets`，卻仍在已儲存的階段輸出裡，於是它的連結一律被當成「指向不存在的目標」。v0.10.7 以來的其餘 G2 檢查都有 `if rid in excluded: continue` 的慣例；R3 B5（0.17.0）新增的連結檢查沒有。

## 3. 修正

| 檔案 | 改動 |
|---|---|
| `smpf_mas/r3_audit.py` | `link_findings(..., historical=frozenset())`：目標在 `historical`（人明確排除的 ID）的連結視為歷史：不報「not an active」，仍檢查其他欄位（證據是否授權、角色、理由）；既不作用中也不是被排除的目標仍為 `R3_EVIDENCE_LINK_INVALID`。`_g2_findings` 傳入 `excluded`；`g1_findings` 新增選用參數 `excluded`（UR 的同一缺陷） |
| `smpf_mas/agents/quality.py` | G1 檢核傳入 `excluded` |
| `smpf_mas/exports/model.py` | 排除表（活頁簿「追溯鏈DR」、PDF 附頁的排除表）在被排除 DR 的列顯示「已排除 DR 的歷史連結（保留為紀錄，不進入任何計算）：DR01←E001（direct_support）；…」。來源是 G2 核准的第二階段輸出（儲存的版本不改） |
| `smpf_mas/__init__.py` | `ENGINE_VERSION = "0.29.2"` 與說明 |

**保留的歷史：** 第二階段輸出（含 DR01 與它的連結）、`human/decisions` 的排除決定、`workflow/exclusions` 都原樣保留，日誌鏈驗證通過。X05 的 `r3_audit.evidence_links` 本來就只輸出作用中的 DR（`audit(... active_dr_ids)`），0.29.2 沒有改 X05 結構，所以 X05 沒有新欄位、也沒有改交換 schema；歷史連結只出現在活頁簿與 PDF 的排除表。

**不進入計算：** 計算本來就只用作用中的 DR；0.29.2 沒有改計算程式。

## 4. 驗證

| 項目 | 結果 |
|---|---|
| 先寫的重現測試在 0.29.1 | G2 與 G3 × v1／v2／v3 共 6 組全部失敗（run 停在 `awaiting_human @ G2`）；`P3.test_v05` 失敗 |
| 0.29.2 | 同樣 6 組全部完成（`completed`），X05 `x05_problems`＋`recompute_problems`（含 V-08、V-11 重算）為空，`verify-calc` verified，`export_check` pass |
| QFD 重新正規化 | 只含作用中 DR：k 全為 3，DR02 h＝33、DR03 h＝30（由案例檔獨立計算），Q＝1.0、0.0（含 DR01 時範圍為 24–33、DR03 的 Q 會是 2/3）；Q、S、M、P、三種排序與五組敏感度由分數（`fractions`）獨立重算，完全一致 |
| SOC 排除 | G2：Step 10 待評清單只有 DR02、DR03（6 格）。G3：SOC 是第三階段，匯入的 9 格含 DR01 的 3 格，保留為歷史；X05 的評分紀錄只有 DR02、DR03；DR01 沒有被補值或當 0 |
| 排名 | 三種排序都只含 DR02、DR03（1、2） |
| 匯出 | PDF、活頁簿、X05 一致；活頁簿與 PDF 排除表呈現排除紀錄與歷史連結 |
| 負向 | 指向從不存在的 DR（`DR99`）的連結仍被擋（B1 流程；單元測試）；歷史連結的其他欄位仍被檢查；A 的呼叫不帶排除集合，A 對未作用中目標的連結仍被擋 |
| A | 不適用：A 沒有人方閘門，沒有任何排除路徑（測試確認 A 的日誌沒有 `human_decision`，且 A 的連結檢查未放寬） |
| 平手 | 見 §5 |

測試：`tests/test_r3_eng_p3_01.py`（9 項）、`tests/test_p3_v3_downstream.py`（P3 的下游驗證，8 項＋網站 1 項，網站部分需 `SMPF_R3_WEB_FIXTURE=1`，預設跳過、不連線）。

## 5. R3 平手排名測試（只驗證現有行為，未改排名規則）

引擎規則：競賽式名次（1,1,3，不是 1,1,2），平手以 `isclose(1e-12)` 判定，並列者依 ID 列出。四個受控合成情境，A 與 B1 各跑一次（k 全為 3；SOC 三個維度同值），名次事先固定：

| 情境 | QFD-only | M | P（α＝1/2） |
|---|---|---|---|
| 底部全平手（DR02＝DR03） | 1,2,2 | 1,2,2 | 1,2,2 |
| 頂部全平手（DR01＝DR02） | 1,1,3 | 1,1,3 | 1,1,3 |
| 只有 M 平手（Q 不同、S 不同） | 1,2,3 | 1,1,3 | 1,2,3 |
| 只有基準 P 平手（α＝1/2） | 1,2,3 | 2,1,3 | 1,1,3 |

每個情境都比對：X05（含 V-11 重算）、活頁簿的 Step 12 名次、五組敏感度各 α 的名次（與獨立 `comp_ranks` 重算一致）、`verify-calc`、唯讀 `sensitivity.analyze`、A 與 B1 的 `scores` 相同。

## 6. 對 v1／v2／v3 與歷史 run 的影響

- v1、v2、v3：同樣修正（同一個檢查函式）；v3 規則內容與代碼不變。
- 歷史 run：沒有影響。build15、build16 的 A 與 B1 run 的複本（原件不動）以 0.29.1 與 0.29.2 唯讀重放：B1 的 Gate 報告（8 與 10 份）決定與開啟議題完全相同、QFD／SOC 計算重放（7 與 11 項）完全相同；A 沒有 Gate 報告與計算項目。原件 4 個 run 目錄（65＋70＋39＋78 個檔案）的雜湊前後相同。這些 run 沒有被排除的 DR，所以本來就不會經過新分支。套件自帶引擎複本，不受 repo 變動影響。

## 7. 未涵蓋與觀察

1. **只用腳本代理驗證**，沒有真實代理。排除後 QFD 轉譯代理不會被再叫用（0.29.1 會因連結退回而再叫）；若之後另有退回而真實代理在該次輸出刪掉被排除 DR 的反證連結，P-4（`R3_COUNTEREVIDENCE_REMOVED`，不可豁免）會依 `counter_items` 的 `keep` 集合（輸出仍含該 DR 才檢查）判定；此交互沒有測試也沒有改，列為觀察。
2. **UR 變體（G1 排除 UR）**：連結檢查已同樣修正並有單元測試；端到端沒有驗證，因為腳本化的第二階段答案（`tests/test_rules_v0107.py` 的 `answer`）對已排除的 UR 會拋 `KeyError`（夾具限制，不是引擎）。匯出的歷史連結列只涵蓋 DR。
3. 排除之後，覆蓋紀錄（X05 `r3_audit.coverage` 的 `dr_ids`、活頁簿「R3 UR覆蓋」）仍列出被排除 DR 為支持（這是第二階段代理當時的陳述，不是計算）；引擎的既有 `COVERAGE_GAP_AFTER_EXCLUSION` 檢查負責要求人記錄覆蓋缺口。0.29.2 沒有改這一點。
4. `r3_gov` 的 C-9 限制條件對被排除 DR 本來就是 `lapsed_by_exclusion`，沒有改動。
5. 平手測試使用受控的合成值寫入 `SIMULATED_USER_CONSENSUS` 檔再匯入（所有 V 規則照常適用），不是任何人的評分，不得用於正式案例。

## 8. 沒有做的事

O-P3-02（強制審查 block→pass 覆蓋）與 O-P3-03（X05 排名不一致紀錄的隔離）只由另一份規格處理，0.29.2 沒有實作；沒有改 CHANGELOG（R3 的 0.2x 修正版沒有逐版記入）。
