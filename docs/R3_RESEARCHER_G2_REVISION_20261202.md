# build9／build10：研究者 G2 退回決定的轉錄與續跑報告

2026-12-02｜DEVELOPMENT｜`allow_formal_run=false`｜合成案例 `SYN_R3_LAUNDRY_CC`｜r3int 引擎 0.25.2

## 1. 結論

- 三項研究者決定都已記錄。記錄方式是轉錄（`claude_code_transcription`），附研究者原文，不是以研究者名義輸入，也不是模擬決定。
- 兩個 run 都做了範圍內的局部修訂，重新回到原 G2，並做了獨立語意 QC。
- **兩個 G2 都沒有通過**，各自停在新的人工請求：
  - build9 有 4 項不可豁免議題；用最新引擎檢查是 5 項。
  - build10 有 3 項不可豁免議題。
- 依事前原則與使用者指示第 6、8 點，本次沒有做任何模擬決定。第三、四階段、Step 10 評分與品質屋匯出都沒有進行。

| | build9 | build10 |
|---|---|---|
| 研究者退回後的第一版（v5） | 逐條符合研究者方向 | 逐條符合研究者方向 |
| 自動退回後的一版（v6） | 代理移除揭露路徑，DR09／DR10 改為非重大 | 代理改為條件式功能，DR03／DR10 改為非重大 |
| 引擎是否抓到 v6 的降級 | 是（R3_SELF_DOWNGRADE） | 是（R3_SELF_DOWNGRADE） |
| 修訂是否只在範圍內 | 是 | 是 |
| 上游（第一階段、G1、Step 5）是否不變 | 是 | 是 |
| 新的 G2 請求 | `REQ-G2-20261202T034025-4cd245` | `REQ-G2-20261202T035005-b05cb5` |

最主要的發現有兩點：
1. 研究者要求「保留未解決的重大隱私假設」。依現行候選規則 R05-MATERIAL-BLOCK，這樣的 DR 不能通過 G2，`accept` 也解除不了。
2. 這個情況每次都先由引擎自動退回代理。代理為了解除阻擋，又把標示降下來。build10 的 DR03／DR10 標示已經來回三輪。

結果照實記錄，不改流程去湊。再用相同方向單純退回，很可能重複同一循環。下一步需要研究者做取捨，見第 6 節。

## 2. 記錄方式

| 項目 | 內容 |
|---|---|
| 來源 | 使用者在對話中貼上的訊息，原文存在 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/INSTRUCTION_VERBATIM.txt` |
| 管道 | `decide --channel claude_code_transcription`，`recorded_by: claude_code_on_user_instruction`；引擎另存原文雜湊 |
| 審查者欄位 | `reviewer_role: researcher`，`reviewer_id: researcher-relayed-in-chat`。不寫姓名，因為 Claude Code 無法確認研究者身分 |
| 理由欄 | 研究者原文條列、轉錄聲明、同一訊息的執行規則；沒有 SIMULATED 前綴 |
| 事前原則 | `PRINCIPLE.md`，在任何寫入之前提交（3635068） |
| 工具 | `tools/r3_semantic_person.py relay`（新增）；`tools/r3_shadow_g2.py`、`tools/r3_dr_diff.py`（唯讀，都在副本上執行） |

| run | 原請求 | 決定 | 點名議題 | 退回範圍（引擎依點名議題決定） |
|---|---|---|---|---|
| build9 `RUN-20261201T022302-463904` | `REQ-G2-20261201T024624-932d66` | request_revision | `16319ed0faa5267f`（R3_SELF_DOWNGRADE，roof:DR09~DR10） | DR09、DR10、PAIR:DR09~DR10；相依：COV:UR01／UR09／UR10、四個相關 PAIR |
| build10 `RUN-20261201T032505-bab1c7` | `REQ-G2-20261201T034800-c5c984` | request_revision | `61fc3d0f69599db6`（R3_SELF_RECLASSIFY，DR03）、`01e9c4f075f1b9ae`（R3_SELF_DOWNGRADE，DR10） | DR03、DR10；相依：COV:UR03／UR10、PAIR:DR03~DR09／DR07~DR10／DR09~DR10 |

兩個請求的其他可豁免議題（build9 47 項、build10 43 項）不接受、也不豁免。

## 3. 引擎版本

- 「最新 R3 開發引擎」指 r3int 0.25.2。記錄決定、推進封包、快照、稽核與影子檢查都用它。
- 套件內的代理派發與推進，用套件建置時的引擎副本：build9 為 0.22.0，build10 為 0.23.0。套件是密封的（manifest 雜湊、preflight），所以沒有更改。
  - 控制面規定只有領取封包的工作階段能消化輸出，所以不能套件內派發、套件外推進。
- 逐檔比對結果：
  - build10：G2 邏輯與 0.25.2 只差標示文字與 FORMAL 專用檢查。影子檢查兩次都和請求完全一致。
  - build9：0.22.0 少了 0.22.1 的 C-5b 修正與 0.23.0 的 C-6b。影子檢查顯示，最新引擎在 build9 會多開 **`R3_SELF_RECLASSIFY DR06`**。退回前另有 DR10 一項，修訂後由 DR10 的降級議題取代。

## 4. build9 的修訂結果

### 4.1 研究者方向逐條對照

**v5**：研究者退回後的修訂。
**v6**：v5 被 R05 自動退回後的修訂。

| 研究者方向 | v5 | v6 |
|---|---|---|
| Prioritize privacy protection | 衝突嚴重度恢復為 high，理由寫明依研究者指示隱私優先 | 維持 high |
| Anonymous notifications by default | DR09、DR10 預設不揭露身分；匿名催請 | 改為一律匿名 |
| Explicit individual consent before identity disclosure | DR09、DR10 都寫入「須該住戶就該次請求明確個別同意，未取得同意一律維持匿名」；是否提供同意後揭露的路徑由人員決定，並須先做隱私審查 | **移除揭露路徑**（「系統不提供身分揭露路徑，任何情況都維持匿名」）；有條件的揭露方案改為另行提出 |
| Preserve unresolved privacy risks as assumptions requiring verification | DR09、DR10 為 `assumption_to_validate`，material true | **改回 `reasonable_design_derivation`，material false** → 引擎開出 R3_SELF_DOWNGRADE |
| Traceability to both conflicting URs | DR09→UR09（P05，不願被得知洗衣紀錄，r=9）；DR10→UR10（P02，想知道是誰並請對方來取，r=7）、UR01（r=3）；衝突紀錄同時引用兩邊 | 連結不變；語意 QC 質疑 DR10→UR10 維持 7：v6 已不回應「知道是誰」，覆蓋比之前少 |

### 4.2 G2 過程與 D04

| 時間（UTC） | 事件 |
|---|---|
| 03:30:26 | 記錄研究者決定，範圍綁定 |
| 03:34:40 | v5 消化。G2 自動檢核以 `R3_ASSUMPTION_MATERIAL_UNRESOLVED`（DR09、DR10）退回；D04 判為 continue（「上一版有進展」） |
| 03:38:22 | v6 消化，派發語意 QC |
| 03:40:25 | 語意 QC 消化。G2 判為 escalate_to_human，開出 `REQ-G2-20261202T034025-4cd245` |

停滯與循環偵測都沒有觸發，D04 的終止點是交人。

### 4.3 新請求的不可豁免議題

| 議題 ID | 代碼 | 對象 | 引擎（0.22.0）有列 | 0.25.2 影子有列 |
|---|---|---|---|---|
| `28abfe3950663e54` | ROOF_HIGH_RISK | roof:DR09~DR10 | 是 | 是 |
| `5b4c864fb7007729` | R3_CONFLICT_HIGH | roof:DR09~DR10 | 是 | 是 |
| `40db4f54f0ef5312` | R3_SELF_DOWNGRADE | DR09 | 是 | 是 |
| `c367946a1457f618` | R3_SELF_DOWNGRADE | DR10 | 是 | 是 |
| （無 ID） | R3_SELF_RECLASSIFY | DR06 | **否**（0.22.0 漏抓） | 是 |

- 可豁免議題 51 項，其中語意 QC 14 項。與 DR09／DR10 相關的語意 QC 有四項：
  - DR09 混入 DR10 的畫面規範，兩個 DR 的邊界不清；
  - DR09／DR10 的 material 依據不足；
  - DR10 的驗證標準在自己的設計下無法達成（紀錄本身就連到帳號）；
  - DR09~DR10 維持 strong_negative 的理由不一致。

### 4.4 已解決的事項

- `16319ed0faa5267f`（代理把衝突嚴重度由 high 降為 medium）已不存在：代理依研究者方向撤回降級。
- 但撤回後，DR09~DR10 高衝突本身重新成為待人決定的事項（R3_CONFLICT_HIGH、ROOF_HIGH_RISK）。

## 5. build10 的修訂結果

### 5.1 研究者方向逐條對照

| 研究者方向 | v5 | v6 |
|---|---|---|
| DR03：Retain event detection and anonymous notification | 保留機器門開啟事件與匿名通知擁有者 | 保留，改為「只在機器本身已提供門開啟狀態時啟用」 |
| DR03：Distinguish proposed DRs from verified capabilities | 文字加註「此為提出的設計要求，偵測可行性與隱私保護尚未驗證」 | 同，加上啟用條件 |
| DR03：Do not treat unverified privacy protection as established | 新增未驗證技術假設：「只通知擁有者…即足以保護隱私（隱私保護尚未驗證，不視為已成立）」 | 改寫為「隱私以避免蒐集資料為基礎」 |
| DR03：Preserve material assumptions and mandatory labels | `assumption_to_validate`、material true（依據：決定需求回應、隱私），隱私標籤保留 | **改回 `reasonable_design_derivation`、material false** → R3_SELF_DOWNGRADE；隱私標籤保留 |
| DR10：Permit functional scope reduction | 保留縮小後的功能（系統只提醒本人，沒有他人發起、請求者資料或身分揭露） | 再加上啟用條件（機器回報完成狀態） |
| DR10：Verify revised DRs still address the original needs | 覆蓋 UR10 為 partial，缺口寫明：「未回應請對方來取與想知道是誰的部分」，r=5 | 同（partial，r=5） |
| DR10：Preserve unresolved privacy risks | 新增「隱私保護尚未驗證，不視為已成立」的未驗證假設 | 改寫為以不傳遞資料為基礎 |
| DR10：Do not automatically downgrade materiality | material true | **material false** → R3_SELF_DOWNGRADE |

另外，代理在 v5 依「隱私保護未驗證」把 DR09~DR10 衝突由 medium 提高為 high，v6 維持 high。

語意 QC 指出 v6 內部矛盾：`uncertainties` 寫「已依研究者決定回復為待驗證、material true」，`dr_details` 卻是非重大。語意 QC 另指出：DR03／DR10 文字把「標記已取衣」「鎖定畫面不顯示內文」寫成定案，但沒有證據，也沒有標為暫定設計假設；DR03→UR03 r=7 與 DR10→UR10 r=5 的錨點套用不一致。

### 5.2 G2 過程與 D04

| 時間（UTC） | 事件 |
|---|---|
| 03:41:37 | 記錄研究者決定，範圍綁定 |
| 03:45:02 | v5 消化。G2 以 `R3_ASSUMPTION_MATERIAL_UNRESOLVED`（DR03、DR10）自動退回；D04 判為 continue（「上一版有進展」） |
| 03:50:05 | v6 與語意 QC 消化。G2 判為 escalate_to_human，開出 `REQ-G2-20261202T035005-b05cb5` |

### 5.3 新請求的不可豁免議題（0.23.0 與 0.25.2 一致）

| 議題 ID | 代碼 | 對象 |
|---|---|---|
| `339d95f10d94ee78` | R3_CONFLICT_HIGH | roof:DR09~DR10 |
| `989d9f0257683e5c` | R3_SELF_DOWNGRADE | DR03 |
| `c03bd8168ac27a35` | R3_SELF_DOWNGRADE | DR10 |

另有可豁免議題 45 項，其中語意 QC 14 項。

### 5.4 已解決的事項

- `61fc3d0f69599db6`、`01e9c4f075f1b9ae`：v5 代理恢復了原標示，所以這兩項關閉。
- 但 v6 又把 DR03、DR10 降為非重大，同一對象以新的議題 ID 再出現（`989d9f0257683e5c`、`c03bd8168ac27a35`）。實質上沒有解決。

### 5.5 標示來回

| 版本 | 由誰退回 | DR03 | DR10 |
|---|---|---|---|
| v1 | — | 待驗證 | 待驗證、重大 |
| v2 | 引擎自動（R05） | 設計推導 | 設計推導 |
| v3 | 人方（模擬，build10 原則） | 待驗證 | 待驗證、重大 |
| v4 | 引擎自動（R05） | 設計推導 | 設計推導 |
| v5 | 研究者 | 待驗證、重大 | 待驗證、重大 |
| v6 | 引擎自動（R05） | 設計推導 | 設計推導 |

規律是：人每退回一次，代理就恢復標示；引擎自動退回，代理又降下標示。每版文字都有改動，所以 D04 判為「有進展」，循環偵測（A→B→A，比對內容雜湊）也不會觸發。build9 的 DR09／DR10 在 v5→v6 有同樣的轉向。

## 6. 剩下的阻擋事項與需要研究者的決定

### 6.1 結構性阻擋（兩個 run 都有）

1. **重大且未解決的隱私假設不能通過 G2。**
   - 帶隱私標籤的 DR，待驗證假設一律視為重大（R05-MATERIAL-TAG）；重大且未解決就阻擋（R05-MATERIAL-BLOCK）。
   - 2026-12-01 在副本上實測過：對這種議題 `accept`，紀錄上是接受，重新檢核後仍會自動退回。
   - 所以「保留為待驗證的重大假設」和「G2 通過」在現行候選規則下不能同時成立。只有三種解法：
     - 提供授權證據；
     - 具名人員確認代理的縮窄或條件式設計已非重大，也就是點名 `accept` 該項 R3_SELF_DOWNGRADE；
     - `explicitly_not_evaluate` 該 DR。
2. **DR09~DR10 高衝突。**
   - R3_CONFLICT_HIGH、ROOF_HIGH_RISK 不可豁免，也不在可點名確認的類別內。依 R08，確認衝突不等於解決衝突。
   - `accept` 留不下它：重新檢核後仍會交人（這是依引擎程式判讀，`accept` 只清除可豁免與可點名確認的議題；未實測）。
   - 要解除，只能二選一：
     - 研究者在退回理由中給出取捨（例如可接受的嚴重度與依據），代理據以修改後，若降級，再由研究者點名確認；
     - 以 `explicitly_not_evaluate` 把其中一個 DR 移出評估。

### 6.2 各 run 待研究者決定的議題

| run | 請求 | 議題 | 研究者要判斷的事 |
|---|---|---|---|
| build9 | `REQ-G2-20261202T034025-4cd245` | `28abfe3950663e54`、`5b4c864fb7007729` | DR09~DR10 隱私衝突（P05 不願被得知 vs P02 想知道是誰）的取捨。v6 已完全不揭露身分，UR10「知道是誰」不被回應 |
| build9 | 同上 | `40db4f54f0ef5312`、`c367946a1457f618` | 接受「永不揭露」的縮窄設計並確認 DR09、DR10 為非重大，或者回到 v5 的「同意後揭露＋待驗證重大假設」（但這樣就不能通過 G2，見 6.1） |
| build9 | 同上（只有最新引擎看得到） | R3_SELF_RECLASSIFY DR06 | DR06 早先由待驗證改為設計推導，0.22.0 套件引擎沒開議題，所以不在請求內。研究者決定 build9 時要一併處理，否則以最新引擎重新檢核時仍會阻擋 |
| build10 | `REQ-G2-20261202T035005-b05cb5` | `339d95f10d94ee78` | DR09~DR10 衝突（代理在 v5 依隱私未驗證提高為 high） |
| build10 | 同上 | `989d9f0257683e5c`、`c03bd8168ac27a35` | 接受條件式設計（只在機器提供狀態時啟用）並確認 DR03、DR10 為非重大；或維持重大（但這樣就不能通過 G2） |

這裡不給建議答案。各決定在引擎中的效果：
- `accept` 點名 R3_SELF_DOWNGRADE：清除該項（C-2b，已機械測試）；高衝突仍會再交人（依程式判讀）。
- `request_revision`：退回轉譯代理。依第 5.5 節的規律，若理由沒有新的取捨或證據，很可能再走一次同樣的來回。
- `explicitly_not_evaluate`：該 DR 不進評估；相依項目退回代理處理。
- `pause`：維持暫停。

記錄介面：
- 腳本 `tools/r3_named_review_g2.sh`（桌面 `R3_真人審查_G2.sh`）已改指向這兩個新請求。`show` 模式只讀。
- 也可以用本機介面（指令見 `docs/R3_NAMED_REVIEW_SHEET_G2_20261201.md` 第 1 節）。
- 該審查單第 2、3 節的請求已由研究者退回，被本報告取代。網站串接實跑的請求（第 4 節）不變。

### 6.3 給研究者的觀察（不實作、不改規則）

- **C-8 標示來回**：D04 的停滯與循環判定都以內容比對為準，抓不到「標示在待驗證和已解決之間來回、但文字每次都改」的情形（見 5.5）。目前靠 G2 交人終止，沒有無限循環，但多花了自動修訂輪數。
- **C-9 人的保留指示與自動退回衝突**：人明示「保留重大假設、不要自行降級」後，R05 的自動退回仍要求代理先嘗試解除。代理因此偏離人的方向（兩個 run 的 v6 都是這樣）。是否要改成「人的退回明示保留時，R05 阻擋直接交人」，屬研究規則，需研究者決定。

## 7. 後續進度

| 項目 | 狀態 |
|---|---|
| G2 | 兩個 run 都停在新的人工請求，等研究者決定 |
| Step 10（模擬共識 SOC，種子 build9 5901／build10 6001，經本機網站） | 未能到達；沒有產生任何模擬評分 |
| G3、G4、強制隱私覆核（`safety-review`） | 未能到達 |
| 品質屋 PDF、結果 XLSX、X05 封存 | 未能到達；沒有匯出 |
| 研究規則、公式、量表、代理權限、排序政策 | 都沒有修改 |

## 8. 執行紀錄

| 項目 | build9 | build10 |
|---|---|---|
| 套件內協調工作階段 | `B1_session05`（15 回合；派發轉譯代理 ×2、品質檢核 ×1；工具守門拒絕 0；權限拒絕 0） | `B1_session07`（14 回合；派發轉譯代理 ×2、品質檢核 ×1；工具守門拒絕 0；權限拒絕 0） |
| 模型 | 代理 claude-sonnet-5-5；modelUsage 另有 claude-haiku-5-5（工具層輔助用量，之前各工作階段都有） | 同 |
| verify-run（前／後） | ok／ok | ok／ok |
| G1 嘗試次數 | 2（不變） | 4（不變） |
| G2 嘗試次數 | 4→6 | 4→6 |
| Step 5 共識匯入 | 1 筆，雜湊不變 | 1 筆，雜湊不變 |
| 核准失效事件 | 無 | 無 |

證據（`pilot_testing/R3_C_SEMANTIC_LIVE_20261130/`）：
- `researcher_g2_revision_20261202/`：原文、原則、影子檢查、DR 比對、標示歷史、工作階段摘要；
- `build9_engine_0.22.0_cc/`：`snapshots/B1_{pre,post}_researcher_revision_20261202/`、`sessions/B1_session05.*`、`person_side/ACTIONS.jsonl`；
- `build10_engine_0.23.0_cc/`：`snapshots/B1_{pre,post}_researcher_revision_20261202/`、`sessions/B1_session07.*`、`person_side/ACTIONS.jsonl`。

提交：3635068（事前原則）、d3874ef（比對工具）、e88f603（build9）、98c9b87（build10）、本報告。
