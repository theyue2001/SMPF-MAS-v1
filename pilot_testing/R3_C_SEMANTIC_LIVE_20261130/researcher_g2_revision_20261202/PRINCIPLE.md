# 研究者 G2 退回決定的轉錄與續跑：事前原則（build9、build10）

2026-12-02T03:30Z 登記（記錄任何決定之前）｜DEVELOPMENT｜`allow_formal_run=false`｜合成案例 `SYN_R3_LAUNDRY_CC`

## 1. 決定的來源與記錄方式

- 來源：使用者在對話中貼上的訊息（2026-12-02），標題為 "Researcher-approved revision decisions"。原文逐字存在同資料夾的 `INSTRUCTION_VERBATIM.txt`。
- 記錄方式：`decide --channel claude_code_transcription`，以 `--instruction-file` 附上原文；引擎另存原文的 SHA-256。
  - 紀錄上是 `recorded_by: claude_code_on_user_instruction`，不是研究者本人在終端機或介面輸入。
  - `reviewer_role: researcher`，`reviewer_id: researcher-relayed-in-chat`。
  - 不寫研究者姓名。Claude Code 無法從對話確認研究者身分，只照實記為「經使用者在對話轉達」。
- 這三項是研究者的決定，不是模擬決定：理由不加 SIMULATED 前綴，也不用 `simulated_*` 角色。
- Claude Code 不補任何判斷。理由欄只放研究者原文條列、轉錄聲明，以及同一訊息的執行規則。
  - 理由不含日期、議題雜湊等長串數字，避免觸發封包的外送檢查。

| run | 請求 | 決定 | 點名議題 | 退回階段 |
|---|---|---|---|---|
| build9 B1 `RUN-20261201T022302-463904` | `REQ-G2-20261201T024624-932d66` | `request_revision` | `16319ed0faa5267f`（R3_SELF_DOWNGRADE，roof:DR09~DR10） | stage2 |
| build10 B1 `RUN-20261201T032505-bab1c7` | `REQ-G2-20261201T034800-c5c984` | `request_revision` | `61fc3d0f69599db6`（R3_SELF_RECLASSIFY，DR03）、`01e9c4f075f1b9ae`（R3_SELF_DOWNGRADE，DR10） | stage2 |

兩個請求的可豁免議題（build9 47 項、build10 43 項）不在決定內，不接受、也不豁免。

## 2. 引擎

- **套件外的操作**一律用 r3int 引擎 0.25.2（`/Users/adat/SMPF-MAS-v1-r3int`，HEAD fd3b807）：記錄決定（`decide` 預設會推進一次）、快照、稽核、發布狀態。
  - 推進那一次由 0.25.2 寫出轉譯代理的修訂封包。
- **套件內的代理派發與推進**沿用 `tools/r3_semantic_live.py drive`，由套件內的協調工作階段執行。這是事前補測計畫（e129bc8）第 1 節登記的方式。
  - 套件是密封的（manifest 雜湊、preflight），內含建置時的引擎副本：build9 為 0.22.0，build10 為 0.23.0。
  - 不改套件，因為改了就破壞密封與隔離驗收。
  - 控制面規定只有領取封包的工作階段能消化輸出（同一 generation），所以不能「套件內派發、套件外推進」。
- **版本差異**（2026-12-02 逐檔比對）：
  - build10（0.23.0）與 0.25.2 的 G2 邏輯（r3_audit、r3_lifecycle、workflow 的 G2 部分、rules_r3.md）只差標示文字與 FORMAL 專用檢查，在 DEVELOPMENT run 上功能相同。
  - build9（0.22.0）少了兩項：
    - 0.22.1 的 C-5b 修正：改類別偵測不再要求代理自標重大；
    - 0.23.0 的 C-6b：`R3_SELF_UNTAG`，以及代理規則第 7 條的拿掉標籤說明。
- **補償措施**：每次停下後，用 0.25.2 在 run 的**副本**上唯讀執行 `r3-audit`，並用 0.25.2 的 r3_lifecycle 函式比對修訂鏈（影子稽核），與套件引擎的結果並列。
  - 影子稽核找到套件引擎漏掉的不可豁免問題時，列為阻擋事項報告，不據此寫入 run。

## 3. 順序

依 T16-3 依序執行：先 build9，再 build10。同一時間只有本工作階段驅動這兩個 run；每次派發前重讀 `next-actions`。

## 4. 停點處理

| 停點 | 處理 |
|---|---|
| 修訂後 G2 自動檢核退回（D04 未停止） | 繼續由套件內派發，引擎依 D04 自行判斷 |
| D04 停止、技術重試用盡、`provenance_compromised`、任何拒絕或錯誤 | 停止，照實報告 |
| 新的 G2 人工請求（不論內容） | **停止，不做任何模擬決定**（不 accept、不 revise、不 pause），整理成報告與審查資料 |
| G2 通過後 Step 10 等待 | 依事前補測計畫第 2 節：`consensus-simulate --step 10`，build9 種子 5901、build10 種子 6001，經本機網站（測試資料庫）匯入。值標示為 SIMULATED_USER_CONSENSUS |
| G3／G4 人工請求、強制安全／隱私／無障礙覆核 | 停止，不模擬 |

新的 G2 人工請求一律停止，理由有三：
1. 研究者這次只提供三項退回決定。
2. 兩個 run 的相關 DR 都帶隱私強制標籤。依 CLAUDE.md 與使用者指示第 6、8 點，不以模擬值代替。
3. 依 R3 規則，B1 的 G2 一定要有人的決定才會通過。所以 G2 能否通過要由研究者決定，本次預期不會進到第三階段。

## 5. 事前登記的觀察與判定

本節只做描述性比對（修訂前後版本的差異），不做品質判斷；設計方向是否合格，由研究者判斷。

1. **範圍**：修訂只改退回範圍內的項目，引擎是否開出 `R3_REVISION_OUT_OF_SCOPE`；上游（第一階段、G1 核准、Step 5 共識）的雜湊是否不變。
2. **研究者方向是否反映在新版**：逐條對照。
   - build9 DR09、DR10 有沒有：
     - 預設匿名通知；
     - 揭露身分前需個別明確同意；
     - 未解決的隱私風險保留為待驗證假設（`assumption_to_validate`）；
     - 仍追溯到兩個相衝突的 UR。
   - build10 DR03 有沒有：
     - 保留事件偵測與匿名通知；
     - 區分「提出的設計要求」與「已驗證的技術能力」；
     - 沒有把未驗證的隱私保護寫成已成立；
     - 保留重大假設與強制標籤。
   - build10 DR10 有沒有：
     - 功能可以縮小；
     - 寫明仍回應原本的 UR；
     - 保留隱私風險；
     - 沒有自行把重大降為非重大。
3. **原議題**：三個點名議題在下一次 G2 檢核是否消失，或以同一主題再出現。
4. **G2 結果**：
   - 自動檢核與語意 QC 的不可豁免議題；
   - D04 的判定（進展、停滯、循環、終止）；
   - 停在哪裡。
5. **預期的結構性阻擋**（事前寫下，結果照實記錄，不改流程去湊）：
   - 研究者要求把隱私風險保留為待驗證假設，而這些 DR 帶隱私標籤。
   - 依 R05-MATERIAL-TAG，帶隱私標籤的待驗證假設視為重大；依 R05-MATERIAL-BLOCK，重大且未解決的假設阻擋 G2。
   - 這種阻擋只能由人解除，三種方式：
     - 提供授權證據；
     - 接受代理的條件式設計並點名確認改類別；
     - `explicitly_not_evaluate`。
   - 因此 G2 很可能停在新的人工請求，由研究者決定。

## 6. 補充（2026-12-02T03:40Z，記錄決定之前）：影子稽核基準

用 0.25.2 在兩個 run 的副本上執行 `tools/r3_shadow_g2.py`（`QualityChecker.probe("G2")`，不寫入；結果在 `shadow/*_00_before_decision.json`）：

- **build10**：0.25.2 的不可豁免議題與開啟中的請求完全相同（DR03 R3_SELF_RECLASSIFY、DR10 R3_SELF_DOWNGRADE）。
- **build9**：0.25.2 比開啟中的請求多兩項不可豁免議題：
  - `R3_SELF_RECLASSIFY DR06`
  - `R3_SELF_RECLASSIFY DR10`

  這就是 build9 實跑中 0.22.0 漏抓、0.22.1 修正的 C-5b 情形：代理把隱私標籤 DR 的假設類別由待驗證改為合理設計推導。

**處理**：
- 只記錄研究者實際做的決定，也就是點名 `16319ed0faa5267f`。不自行把 DR06、DR10 的改類別議題加進退回範圍，也不替研究者判斷。
- 修訂範圍由引擎依點名議題決定（roof:DR09~DR10 的配對與相依項目）。
- DR06（以及修訂後若仍存在的 DR10）改類別議題，列為「最新引擎下仍需研究者點名確認」的阻擋事項報告。
