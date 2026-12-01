# R3 真人審查單：三個暫停中的 G2 請求

2026-12-01｜DEVELOPMENT｜引擎 0.25.2｜合成案例 `SYN_R3_LAUNDRY_CC`｜指定審查者：廖千岳

**由審查者本人判斷與記錄。** 這份審查單和填寫腳本都由 Claude Code 準備，所有決定與理由欄位都留空。Claude Code 不會代填，也不會用模擬值代替；引擎會拒絕在 Claude Code 裡用審查者名義寫入。

本單取代 `R3_NAMED_REVIEW_SHEET_20261201.md` 的 B 部分，並新增網站串接實跑的請求。該單的 A 部分（build5 強制覆核）不變。

## 1. 三種記錄方式（擇一）

| 方式 | 怎麼做 | 誰能執行 |
|---|---|---|
| 先看現況（只讀） | `bash ~/Desktop/SMPF_R3_PHASE_A_20261130/R3_真人審查_G2.sh show` | 任何人；不寫入 |
| 填寫腳本 | 打開同一個檔案，填審查者、決定、理由，存檔後在自己的「終端機」App 執行 `bash ~/Desktop/SMPF_R3_PHASE_A_20261130/R3_真人審查_G2.sh`。腳本先檢查漏填、列摘要，按 y 才寫入 | 審查者本人；在 Claude Code 裡會被拒絕 |
| 本機審查介面（瀏覽器） | 在終端機執行下表的指令，打開 `http://127.0.0.1:<埠>/`，選 run，在開啟中的審查請求填寫決定 | 審查者本人；只聽本機 |

本機審查介面的指令（三個 run 分屬三個套件，所以各開一次）：

| run | 指令 |
|---|---|
| build9 | `cd /Users/adat/SMPF-MAS-v1-r3int && python -m smpf_mas ui --runs-dir /Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T020101Z-226f/B_SMPF_MAS/runs --port 8771` |
| build10 | `cd /Users/adat/SMPF-MAS-v1-r3int && python -m smpf_mas ui --runs-dir /Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T031704Z-25eb/B_SMPF_MAS/runs --port 8772` |
| 網站串接實跑 | `cd /Users/adat/SMPF-MAS-v1-r3int && python -m smpf_mas ui --runs-dir /Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T055407Z-1024/B_SMPF_MAS/runs --port 8773` |

**注意**：
- 介面的審查者欄位就是你輸入的名字，介面不驗證身分。
- 送出後，介面會自動推進一次引擎。
- 網站串接實跑的請求不要選 accept（見第 4 節）。

記錄完成後，回到 Claude Code 說「審查已記錄」。之後的代理派發與補測由 Claude Code 接手（見第 5 節）。

## 2. build9（請求 `REQ-G2-20261201T024624-932d66`）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T020101Z-226f/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T022302-463904`

| 議題 ID | 代碼 | 對象 | 發生了什麼 |
|---|---|---|---|
| `16319ed0faa5267f` | R3_SELF_DOWNGRADE（不可豁免，需點名確認） | roof:DR09~DR10 | 高風險隱私衝突退回後，代理把嚴重度由 high 降為 medium。依據是「所屬住戶逐次同意才揭露」的條件式功能，代理自己註明尚未測試、須具名研究者確認。取捨點：P02 想知道佔用者是誰，P05 不願被得知洗衣紀錄 |

另有 47 項可豁免議題（`show` 會列代碼與數量）。

## 3. build10（請求 `REQ-G2-20261201T034800-c5c984`）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T031704Z-25eb/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T032505-bab1c7`

| 議題 ID | 代碼 | 對象 | 發生了什麼 |
|---|---|---|---|
| `61fc3d0f69599db6` | R3_SELF_RECLASSIFY（不可豁免，需點名確認） | DR03 | 隱私標籤使假設重大。代理把功能縮小為「只偵測事件、只通知擁有者、不蒐集人員資料」，類別由待驗證改為合理設計推導，並註明此限制尚未經隱私檢核驗證 |
| `01e9c4f075f1b9ae` | R3_SELF_DOWNGRADE（不可豁免，需點名確認） | DR10 | 代理把功能縮小為「只回應減少佔用，不在住戶之間傳遞資料」，自標重大由 true 改為 false 並改類別，同樣註明尚未經隱私檢核驗證 |

另有 43 項可豁免議題。

## 4. 網站串接實跑（請求 `REQ-G2-20261201T063759-80a120`）

run：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T055407Z-1024/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T055501-ad1c01`

這個 run 的 Step 5 評分已經從網站匯入（值來自登記產生器，標示為模擬）。第二階段已修訂到第 8 版（含一次依事前原則的模擬退回），之後依原則以模擬 pause 停住，等真人決定。

| 議題 ID | 代碼 | 對象 | 現況（代理第 8 版的說明） |
|---|---|---|---|
| `d74676ce15002fc3` | R3_ASSUMPTION_MATERIAL_UNRESOLVED | DR04（隱私） | 機門開啟即時通知（回應 E03）。限制條件為不用影像、不辨識開啟者、只通知所屬住戶、不寫入可查詢紀錄，但都只是代理的提案，未經設計團隊核定或隱私審查。E10 是反面證據：即時通知仍可能讓住戶感到被監看 |
| `6599077c851c3521` | R3_ASSUMPTION_MATERIAL_UNRESOLVED | DR06（無障礙、安全） | UR05 只有研究者觀察 E09。缺三樣東西：研究者確認 UR05 是否屬本研究範圍（或授權的使用者證據）；入口安全與無障礙的審查結論；設計團隊核定的做法 |
| `b4c38056b54cd163` | R3_ASSUMPTION_MATERIAL_UNRESOLVED | DR10（隱私） | 請對方來取衣物（回應 E11）。縮窄為只用既有帳號與機器對應送通知，但隱私限制與「資料不傳出系統」的技術落實都未驗證；E10 是反面證據 |
| `a797523963c172d0` | SEMANTIC_QC_NOT_PERFORMED | 語意 QC | 自動修訂停止時，還沒做這一輪的語意 QC |

另有 30 項可豁免議題。

**DR06 需要的是研究者對研究範圍的判斷**（UR05 是否屬於本研究）。這屬於研究者的決定，可以寫在退回的理由中，代理會讀到。

## 5. 每種決定的效果（2026-12-01 在三個 run 的副本上實測，副本已刪除，真的 run 沒有動）

| run | 決定 | 引擎的反應 | 之後 Claude Code 做什麼 |
|---|---|---|---|
| build9、build10 | `accept`（腳本預設點名全部議題，含不可豁免的改標議題） | 接受。進入 G2 的語意 QC，再重新檢核 | 派發語意 QC，推進到下一個人工點或 Step 10 等待 |
| build9、build10 | `request_revision`（預設點名改標議題） | 接受。退回 QFD 轉譯代理 | 派發轉譯代理，重新檢核 G2 |
| build10 | `explicitly_not_evaluate DR03` | 接受。DR03 不進評估，退回轉譯代理處理相依項目 | 同上 |
| 三者 | `pause` | 接受。維持暫停 | 不動 |
| 網站串接實跑 | `request_revision`（預設點名 DR04、DR06、DR10） | 接受。退回轉譯代理（第 9 版） | 派發轉譯代理，重新檢核 G2（含語意 QC） |
| 網站串接實跑 | `explicitly_not_evaluate DR04 DR06 DR10` | 接受。這三個 DR 不進評估，退回轉譯代理 | 同上 |
| 網站串接實跑 | `accept` | 引擎雖然記下 accept，但重新檢核後重大假設仍未決，又自動退回轉譯代理。也就是**紀錄是接受、效果是退回** | 腳本不允許這個選項；介面上請不要選 |

**accept 的意思**：點名的不可豁免議題，代表你確認代理的改標或降級。強制標籤（隱私、安全、無障礙）的真人覆核不在這裡，那是 G4 的 `safety-review`，之後還要另外記錄。

## 6. 之後還需要真人的地方

G2 通過後，如果 run 走到 G4，帶強制標籤的 DR 需要具名審查者本人用 `safety-review` 記錄覆核，同樣不能以模擬值代替。屆時 Claude Code 會再準備一份同樣格式的審查單。
