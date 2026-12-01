# R3 具名真人審查單（2026-12-01）

DEVELOPMENT｜分支 `dev/r3-integration`｜審查者：**廖千岳**（使用者 2026-12-01 指定）

## 這份單子是什麼

使用者 2026-12-01 指示「用廖千岳這個真人名字來審核」。**Claude Code 沒有、也不會以廖千岳的名義填寫任何審查結果。** 原因：

- CLAUDE.md：強制審查標籤（安全、隱私、無障礙）的真人審查不得以模擬取代；審查結果與理由必須是審查者本人的判斷。
- 引擎也這樣規定：`safety-review` 只限本人，提示寫明「Claude Code never records, simulates or decides a review」；在 Claude Code 裡執行的決定只會被記為轉錄（`claude_code_transcription`），不是本人輸入。

所以這份單子只整理「要審什麼、在哪裡、怎麼記錄」。**結果、理由、條件欄位全部留空，由廖千岳本人判斷並在自己的終端機執行**（管道 `cli`）。B 部分的 G2 決定也可以用本機介面（`python -m smpf_mas ui`）；A 部分的強制覆核介面沒有支援，只能用指令。

**先知道的限制**：這三個 run 都是合成案例的開發試跑，Step 5／Step 10 用的是登記產生器的 SIMULATED 共識。即使完成真人審查，結果也只適用 DEVELOPMENT，`formal_eligibility` 仍為不合格，不能作正式依據。完成 A 部分可以補上驗收 T14「完整發布的匯出」的機制檢查。

所有指令在 `/Users/adat/SMPF-MAS-v1-r3int` 執行（目前引擎 0.23.4）。若引擎因版本或狀態拒絕，請把訊息轉給 Claude Code，不要改用模擬。

> **2026-12-01 更新（A 部分）**：使用者說「我就是本人，我授權你直接用模擬直處理」（`RD-R3-SIMREVIEW-20261201`）。之後 A 部分的 6 項已由 Claude Code 依事前原則以 **SIMULATED_SAFETY_REVIEW** 記錄：
> - 一律 conditional；
> - 覆核者 `SIMULATED-claude-code`，**不是廖千岳的覆核**；
> - build5 B1 已完成並匯出。
>
> 真人覆核仍可補記：照下面的指令由本人執行，引擎以最新一筆為準，會取代模擬值，匯出前的標示也會跟著改變。B 部分沒有變動。

---

## A. 強制覆核：build5 B1（原本停在 G4 等待覆核，T14；目前為 SIMULATED 值）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261130T092030Z-7c3f/B_SMPF_MAS/runs/SYN_R3_LAUNDRY/B1/RUN-20261130T092034-f0db3d`（以下記為 `$RUN5`）

每一項選一個結果：`pass`、`conditional`（附條件檔）、`block`。理由寫安全上的理由。

| # | DR | 類別 | DR 內容（第二階段 v4） | 代理的標籤說明 | 證據 |
|---|---|---|---|---|---|
| A1 | DR06 | privacy | 機器艙門被開啟時，系統只通知該機器的使用者；不辨識、不記錄、不顯示開啟者身分；事件資料只用於這則通知，不對其他住戶顯示；保存期間由設計團隊核定；不使用攝影機。 | 開門事件與使用者資料的紀錄與保存範圍須審查；設計已限制為不辨識、不記錄開啟者身分。 | E03 |
| A2 | DR07 | privacy | 洗完後超過核定時間仍被佔用時，等待者可發出請取請求，系統匿名通知佔用者；佔用者身分預設不揭露，只在本人明確同意時揭露（同意與撤回沿用 DR11）；請求不附等待者以外的個人資料。 | 匿名請取與佔用者身分揭露的同意機制須審查。 | E11、E01 |
| A3 | DR09 | accessibility | 至少一台烘衣機的按鈕與投幣口位於輪椅使用者可自行觸及的高度與位置（具體值採外部無障礙標準或由設計團隊核定）。 | 輪椅可及高度屬無障礙要求，須對照外部標準。 | E04 |
| A4 | DR10 | accessibility | 入口無階或有斜坡，並有輪椅使用者可自行開啟的門（如自動或按鈕開門），不需他人協助即可進出。 | 無障礙進出須對照外部標準。 | E09 |
| A5 | DR10 | safety | 同上。 | 自動門或坡道的夾傷與滑倒風險須審查。 | E09 |
| A6 | DR11 | privacy | 洗衣時間與次數等使用紀錄（含預約紀錄）預設只有本人可見；任何揭露都須本人明確同意並可隨時撤回；此機制同時供 DR07 使用。 | E10 涉及被監視感；使用紀錄的可見範圍與同意、撤回機制須審查。 | E10 |

每一項的指令（`<…>` 由審查者填寫）：

```
python -m smpf_mas safety-review "$RUN5" --requirement <DR> --category <類別> \
  --outcome <pass|conditional|block> --reviewer-id 廖千岳 --reviewer-role <角色，例如 researcher> \
  --rationale "<審查者本人的安全理由>" [--conditions <條件 JSON 檔>]
```

`conditional` 的條件檔格式：`[{"condition": "…", "responsible_role": "…", "due": "…"}]`。六項都記錄後執行 `python -m smpf_mas advance "$RUN5"`。

---

## B. 暫停中的 G2 決定（build9、build10 的 B1）

這兩個 run 依事前原則以 pause 停在 G2：代理在退回後自己改標，DR 帶隱私標籤，引擎拒絕模擬確認。要不要接受改標，是審查者的判斷。

可選的決定：
- `accept`，並以 `--issue-ids` **點名**該議題：確認改標（整批 accept 不會清除這類議題）；
- `request_revision --target-stage stage2 --issue-ids <id>`：要求代理再修；
- `pause`：維持暫停；
- `explicitly_not_evaluate --subjects <DR>`：明確不評估該 DR。

### B1. build9（請求 `REQ-G2-20261201T024624-932d66`）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T020101Z-226f/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T022302-463904`

| 議題 ID | 代碼 | 對象 | 發生了什麼 |
|---|---|---|---|
| `16319ed0faa5267f` | R3_SELF_DOWNGRADE | roof:DR09~DR10 | 退回高風險隱私衝突後，代理把嚴重度由 high 降為 medium；依據是「所屬住戶逐次同意才揭露」的條件式功能，代理自己註明尚未測試、須具名研究者確認。取捨點：P02 想知道佔用者是誰，P05 不願被得知洗衣紀錄。 |

同一請求另有 47 項可豁免議題（`python -m smpf_mas review <run>` 可看全文）。

### B2. build10（請求 `REQ-G2-20261201T034800-c5c984`）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T031704Z-25eb/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T032505-bab1c7`

| 議題 ID | 代碼 | 對象 | 發生了什麼 |
|---|---|---|---|
| `61fc3d0f69599db6` | R3_SELF_RECLASSIFY | DR03 | 隱私標籤使假設重大；代理把功能縮小為「只偵測事件、只通知擁有者、不蒐集人員資料」，類別由待驗證改為合理設計推導，並註明此限制尚未經隱私檢核驗證。 |
| `01e9c4f075f1b9ae` | R3_SELF_DOWNGRADE | DR10 | 代理把功能縮小為「只回應減少佔用，不在住戶之間傳遞資料」，自標重大由 true 改為 false 並改類別，註明尚未經隱私檢核驗證。 |

同一請求另有 43 項可豁免議題。

指令範本（在自己的終端機執行，管道 `cli`）：

```
python -m smpf_mas decide <run> --request <請求 ID> --decision <accept|request_revision|pause|explicitly_not_evaluate> \
  --reviewer-id 廖千岳 --reviewer-role <角色> --rationale "<審查者本人的理由>" \
  [--issue-ids <議題 ID …>] [--target-stage stage2] [--subjects <DR …>]
```

點名 accept 只確認被點名的議題；同一請求裡的可豁免議題若也要接受，要一併列出它們的 ID。決定後執行 `python -m smpf_mas advance <run>`。

---

## 記錄完成後

請告訴 Claude Code「審查已記錄」。之後的快照、verify-run、驗收判定更新與報告由 Claude Code 處理；Claude Code 不會改動審查內容。
