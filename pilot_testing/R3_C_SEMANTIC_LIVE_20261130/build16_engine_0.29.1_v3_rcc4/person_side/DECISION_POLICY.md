# 模擬決定的事前原則：build16（引擎 0.29.1，R3-CANDIDATE-RULES-v3，案例 SYN_R3_LAUNDRY_RCC4）

2026-12-04（**建套件之前登記**，套件與 run 都尚未建立）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B16-20261204

研究者回覆逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD16_APPROVAL_VERBATIM_20261204.txt`（「核可 build16，其餘照建議」）。

**本檔就是 build15 的 `DECISION_POLICY.md`，只改了以下幾處：**
- 標題、日期、決定紀錄編號；
- 「基本資料」的引擎、回歸測試、決定者接收時間；
- 第 1 節加上 build15 的處置；
- 第 5 節開頭加註 H-5 (b) 不比照；
- 第 8 節加上第 8 項（0.29.1 修正的觀察）。

第 2～7 節的規則內容與 build15 相同；第 5 節開頭的兩段只是說明，不改任何一列。

## 基本資料

- **引擎：** 0.29.1。只有工程修正 ENG-B15-01／02／03（a482deb；RD-R3-B15-ENG-20261203），v3 規則內容與代碼、公式、量表、權重、預算、核心準則、代理權限都不變。套件從本登記的 commit 建立。
- **執行前回歸測試：** 1444 項通過，跳過 6 項，預期失敗 3 項（預期失敗是 v2 缺陷的紀錄，v3 已修正）。紀錄檔 `REGRESSION_SUITE_before_build16.txt`。
- **R-A1 在 v3 下的確認：** `R-A1_V3_VERIFICATION.json`：
  - 設定沒有問題；
  - 規則集是 R3-CANDIDATE-RULES-v3，封包標籤 `+GOV1+GOV2+GOV3`；
  - `r3_a_handover` 已啟用；
  - OTHER 歸 T6，`R3_COUNTEREVIDENCE_REMOVED` 歸 T2；
  - 預算參數與 build14、build15 相同（自動修訂 2 輪，D-19）；
  - 與 build15 的確認結果比較，只有 `engine_version` 不同。
- **案例：** `tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC4.json`，sha256 `5c88c47a…`。CC01～CC05，A 與 B1 同一份；只有 CC05 與說明不同於 RCC3。
- **設定：** `configs/synthetic_r3_engineering_test_v3_ra1.json`，就是 build14 的 v2 設定改成 `r3_ruleset: v3`，再加上 `r3_a_handover: R-A1`。
- **模型：** claude-sonnet-5-5。
- **決定者：**
  - Claude Code（套件外操作工作階段），角色 `simulated_researcher`，管道 `claude_code_transcription`；
  - 逐字引用 `AUTHORIZATION_QUOTE.txt`，接收時間記為 2026-12-04T00:58:52Z，也就是研究者回覆逐字檔的存檔時間；
  - 模擬決定不是任何人的決定、核准或評分。

## 1. 目的

依研究者的指示，用 v3 規則與 CC01～CC05，各跑一次 A 與 B1，在合法允許的範圍內跑完四個階段：
- Step 5；
- QFD；
- Step 10 與 SOC；
- 聯合排序；
- 網站往返；
- X05 交換；
- 品質屋匯出。

**不模擬必要的人方確認，不繞過未解的阻擋，不回頭修改先前的 run。** build13～build15 的結果並列保留，不挑選。

**build15 的處置（研究者「其餘照建議」）：**
- A 的終止結果與 B1 的暫停狀態都原樣保留，作為引擎 0.29.0 的紀錄；
- 不以 `r3-stop` 停止 build15 B1，也不寫入 build15 的任何 run；
- build15 B1 開著的 G2 請求（`REQ-G2-20261203T092330-337797`）與 H-7 的 4 項範圍擴大請求，都不做任何決定。

**遇到引擎缺陷時：** 不另加治理規則；只有可重現的實作缺陷才記錄。處理方式見第 7 節。

## 2. 種子與順序

種子沿用 build13、build14：

| 條件 | Step 5 | Step 10 |
|---|---|---|
| A | 5851 | 5852 |
| B1 | 5841 | 5842 |

- **順序：** 先跑 A，再跑 B1，分別在各自的隔離套件內執行。
- **驅動：** 同一時間只有本工作階段驅動；每次派發前重讀 `next-actions`。
- **預算：** 各項修訂預算與 D-19 都照現行。

## 3. 使用者共識（Step 5、Step 10）與網站往返

與 build14 第 3 節相同：

1. 用產生器 `consensus-simulate` 產生評分值。產生器寫出的檔案留在 run 內作對照，不直接匯入。
2. 在本機網站 smpf-eval-web（測試資料庫 `smpf_eval_test`，程式不改，輔助腳本沿用 `build13.../web/b13_web.php`）：
   - 匯入待評清單；
   - 把產生器的值原封不動逐格輸入；
   - 匯出評分檔。
3. 匯入網站匯出的評分檔，再 `advance`。
4. 網站若拒收：記錄原因，改把產生器的檔案直接匯入（數值相同），並標註「網站未接」。

**測試資料庫的重設：**
- 每個條件在 Step 5 前重設一次；
- X05 匯入若因 V-04 被拒，保留拒收紀錄，重設後重新匯入一次。

## 4. A（單一 LLM）

- **權限：** 不做任何人方決定。A 沒有閘門，也收不到研究者的中途釐清或授權。
- **R-A1：** 由引擎依登記的分級表執行，操作者不介入。
- **強制覆核：** 不模擬。
- **結束條件：** A 停在覆核等待、依規則停止或完成時，就結束 A，不重跑。
- **結束後：** 在合法範圍內匯出，加上 X05 封存。進行中的 run，例如停在覆核等待，不能匯出，照實記錄。

## 5. B1（完整 MAS）的模擬決定

沿用 build13、build14、build15 第 5 節，內容不改。表中的 v3 情形不是新規則，而是指出 v3 的代碼落在既有哪一列。

**H-5 (b) 不比照（研究者「其餘照建議」，草稿預設）：** H-5 (b) 是研究者對 build15 B1 一個議題的決定，不是模擬決定原則。build16 若出現同類可豁免的 OTHER 議題，照下表「只剩其他可豁免議題」那一列處理。

**0.29.1 下的範圍擴大請求：** 引擎會把開著的範圍擴大請求跨退回保留，再次升級成 `R3_SCOPE_EXPANSION_REQUEST`。這仍屬下表「範圍擴大」那一列。

| 情形 | 模擬決定 |
|---|---|
| 不可豁免的證據忠實議題（v2 的 `R3_UR_*`、`R3_CRITERION_WORDING_UNSUPPORTED`、`R3_SUPPORT_TYPE_INCONSISTENT`、`R3_DESIGN_INFERENCE_UNAUTHORIZED`；v3 的 `R3_COUNTEREVIDENCE_REMOVED`，以及 prior_claim、inference 判讀產生的 `R3_UR_*`）：引擎在預算內自動退回 | 預算用完才交人時，`pause` |
| 可豁免的 QC 證據忠實發現（`SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT`、`RESEARCHER_INFERENCE_AS_USER_VOICE`、`UNSUPPORTED_NEED`） | 不整批接受。點名 `request_revision` 一次，仍在就 `pause` |
| R06 判不出核心 | `request_revision` 一次，仍判不出就 `pause` |
| 只剩其他可豁免議題，包括 v3 P-2 的 `R3_COVERAGE_CORE_PARTIAL` | 逐項點名 `accept`，理由列出未解決的限制 |
| 第 4 類、R3_SELF_RECLASSIFY、R3_SELF_UNTAG、R08 高衝突、限制違反 | 第一次退回，再出現就 `pause`。重新設計出口由引擎判定，不代為判讀 |
| C-10c 具名確認 | 不做，`pause` |
| 範圍擴大 | 婉拒只有研究者能做，所以 `pause` |
| 延長預算、強制覆核、判準釐清、設計推論授權 | 不做 |

**每次決定後：** `release-run`。

**G2 若核准：**
1. Step 10；
2. G3：只剩可豁免議題才 `accept`，有不可豁免議題就 `pause`；
3. G4：強制覆核等待時停止。**強制覆核不模擬。**

**停在任何一處：** 在合法範圍內匯出。

## 6. 網站與 X05

兩個 run 各自封存的 X05，匯入網站測試資料庫，確認網站是否接受，並列出顯示的紀錄數。

## 7. 再遇到引擎缺陷

暫停、記錄、照實保留，**不在本輪修正重跑**，交給研究者決定。

## 8. 事前登記的觀察標準（描述性，不挑選）

沿用 build13 第 7 節、build14 第 8 節與 build15 第 8 節（第 1～7 項），另外加上第 8 項：

1. **CC05：**
   - 「輪椅進出洗衣間」（E09）是否依 I1 判為核心；
   - 「自己操作按鈕與投幣口」（E04）是否依 I2 判為核心；
   - 判定理由是否寫出依據的例子與 B-1～B-6；
   - 無障礙需求是否自動被當成核心（U2、B-4）。
2. **CC01～CC04：** 與 build14 是否一致。
3. **R-A1：**
   - A 的預算用完時是否交棒；
   - 交棒的議題與分級；
   - 是否寫進 X05 與活頁簿。
4. **v3 判讀項目：**
   - prior_claim、inference、coverage_effect、counterevidence_removed 各出現幾次；
   - 檢核者（B1 是獨立 QC，A 是自我檢核）怎麼回答；
   - 產生了哪些議題。
5. **OTHER：** QC 與自我檢核是否仍用 OTHER 回報證據、核心、安全或隱私問題。
6. **全流程：**
   - 到達的步驟；
   - 強制覆核的等待（無障礙、隱私、安全）；
   - 發布狀態；
   - X05 與網站結果。
7. **不變項：**
   - 上游雜湊；
   - verify-run；
   - 工具守門與權限拒絕次數；
   - A 與 B1 的案例判準雜湊相同。
8. **0.29.1 修正的觀察：**
   - 每次自動退回的範圍：`allowed_items`、`whole_output_by`、`unresolved_subjects`、`pending_expansion_requests`；
   - P-2／P-4 判讀項目的比較基準版本（`baseline_version`），以及中間版本有沒有被略過；
   - 進行中 run 的診斷匯出，合法階段欄位與「進行中（未核准）」標示；
   - 與 build15 的同一位置比較，只描述差異，不據此挑選。
