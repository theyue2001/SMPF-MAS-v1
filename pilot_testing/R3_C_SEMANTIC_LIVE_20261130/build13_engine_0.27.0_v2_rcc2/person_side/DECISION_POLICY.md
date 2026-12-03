# 模擬決定的事前原則：build13（引擎 0.27.0，R3-CANDIDATE-RULES-v2，案例 SYN_R3_LAUNDRY_RCC2）

2026-12-03（**建套件之前登記**，套件與 run 都尚未建立）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B12C-TERM-20261203 第 4 節

- **引擎：** 0.27.0（commit c7bc87c；案例 commit 211a331）。完整測試 1379 項通過；v0、v1 的封包與提示文字和 0.26.2 逐位元組相同。
- **案例：** `tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC2.json`。CC04 經研究者確認（含涵蓋、不涵蓋例與使用說明），CC01～CC03 不變；其餘輸入與 RCC 相同。
- **設定：** `configs/synthetic_r3_engineering_test_v2.json`（`r3_ruleset: v2`）。
- **模型：** claude-sonnet-5-5（開發用登錄，同 build9～12）。
- **決定者：** Claude Code（套件外操作工作階段），角色 `simulated_researcher`，管道 `claude_code_transcription`，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定不是任何人的決定、核准或評分，也不得作為正式依據。

## 1. 目的

依研究者指示，用 v2 規則和確認後的判準，各跑一次 A 與 B1，而且在合法允許的範圍內跑完整個流程：

- Step 5；
- QFD；
- Step 10 與 SOC；
- 聯合排序；
- 網站對接；
- X05 交換；
- 品質屋匯出。

**不強行完成**，不繞過閘門，不回頭修改先前的 run。

build9～12c 的結果全部保留並列，不挑選。build13 的案例版本（輸入雜湊不同）與規則版本都不同，不與先前的 build 合併比較。

## 2. 種子與順序

| 條件 | Step 5 | Step 10 |
|---|---|---|
| A | 5851 | 5852 |
| B1 | 5841 | 5842 |

- **順序：** 先跑 A，再跑 B1。同一時間只有本工作階段驅動；每次派發前重讀 `next-actions`。
- **D-19：** A 的自動修訂上限維持每階段 2 輪。

## 3. 使用者共識（Step 5、Step 10）與網站對接：A、B1 走同一條路

1. 在 run 內以登記產生器產生評分值：`consensus-simulate --step <5|10> --seed <上表>`。產生器寫出的檔案留在 run 內作對照，**不直接匯入**。
2. 在本機網站 smpf-eval-web（089bc51，測試資料庫 `smpf_eval_test`，程式不改）：
   - 匯入引擎的待評清單（X01／X03）；
   - 把產生器的值**原封不動**逐格輸入；
   - 匯出評分檔（X02／X04）。
3. 以 `consensus-import` 匯入**網站匯出的檔案**，再 `advance`。
4. 網站若拒收某一步的交換檔，就記錄拒收原因，改把產生器的檔案直接匯入（數值相同），並標註「網站未接」。這個退路兩個條件同一步都照做。
5. DEC-11 建議兩個 run 都到暫停點再同場評分；本 build 依序執行，逐 run 開場次（開發模式允許），報告中註明。

## 4. A（單一 LLM）

- 不做任何人方決定；A 沒有閘門，也收不到研究者的判準釐清或設計推論授權。這是登記的 A／B1 權限差異。
- 強制覆核不模擬。A 停在覆核等待、依規則停止或完成時，就結束 A，不重跑。
- A 結束後，在合法範圍內匯出：
  - 引擎依發布狀態只輸出合法成果（`_PARTIAL`／`_BLOCKED`，或完整版）；
  - X05 封存；
  - 品質屋 PDF 與活頁簿。

## 5. B1（完整 MAS）的模擬決定

沿用 build12 的原則，以下是 v2 的補充或修改：

| 情形 | 模擬決定 |
|---|---|
| v2 證據忠實議題（`R3_UR_*`、`R3_CRITERION_WORDING_UNSUPPORTED`、`R3_SUPPORT_TYPE_INCONSISTENT`、`R3_DESIGN_INFERENCE_UNAUTHORIZED`）：引擎在預算內自動退回 | 預算用完才交人時，`pause`。C3 規定任何接受都清不掉；設計推論授權只有研究者能做 |
| 可豁免的 QC 證據忠實發現（`SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT`、`RESEARCHER_INFERENCE_AS_USER_VOICE`、`UNSUPPORTED_NEED`） | **不整批接受**。點名 `request_revision` 一次；仍在就 `pause` |
| R06 判不出核心 | `request_revision` 一次；仍判不出就 `pause` |
| 只剩其他可豁免議題 | 逐項點名 `accept`，理由列出未解決的限制 |
| 第 4 類、R3_SELF_RECLASSIFY、R3_SELF_UNTAG、R08 高衝突、限制違反 | 同 build12（第一次退回；再出現就 `pause`）。v2 的重新設計出口由引擎判定，不代為判讀 |
| C-10c 具名確認 | 不做，`pause` |
| 範圍擴大 | 不授權。**婉拒只有研究者能做**，模擬決定一律被拒，所以交人：`pause` |
| 延長預算 | 不做 |
| 強制覆核 | 不做 |

- 每次決定後 `release-run`。
- G2 若核准，就繼續：
  1. Step 10（第 3 節）；
  2. G3：只剩可豁免議題才 `accept`，有不可豁免議題就 `pause`；
  3. G4：強制覆核等待時停止。
- 停在任何一處，都在合法範圍內匯出（同第 4 節）。

## 6. 網站與 X05

1. 兩個 run 各自封存的 X05，匯入網站測試資料庫，確認網站接受，並列出顯示的紀錄數（同 XT-25 的方法）。
2. 不改網站程式；若網站拒收，記錄原因。

## 7. 事前登記的觀察標準（描述性，不挑選）

1. **封包：** A、B1 的封包帶 `+GOV1+GOV2`：
   - 需求結構化封包有 `r3.v2_text_map`；
   - QC 與自我檢核封包有 `r3_v2.assessment_items`；
   - 只有 B1 可能帶研究者的釐清或授權，A 永遠沒有。
2. **R-8 與 C1～C3：**
   - 各 UR 的片段數，以及 `supported`、`inferred`、`connective`、`design_inference` 各有多少；
   - 引文檢查、檢核者判讀的分布；
   - 是否出現 `R3_UR_CLAIM_UNSUPPORTED`、`R3_CRITERION_WORDING_UNSUPPORTED`；
   - 「找到」「誰移動」「沒有通知就取不回」這類判準用語是否寫進 UR 文字（S-1 指名的三種）。
3. **核心判定：** 各 UR 引用哪一條判準；CC04 的涵蓋與不涵蓋例是否被引用；是否仍有判不出。
4. **D-22 與 C6：** 第 4 類降類是否出現；重新設計出口成立或不成立，以及不成立的條件；沿革議題。
5. **範圍擴大：** 是否出現請求，以及模擬決定是否被拒。
6. **C-8～C-11：** 同 build12。
7. **全流程：** 到達的步驟，包括 Step 5、Step 10、G3、G4、排序、匯出；發布狀態；X05 與網站結果。
8. **不變項：**
   - 上游雜湊；
   - verify-run；
   - 工具守門與權限拒絕次數；
   - A 與 B1 的案例判準雜湊相同。
