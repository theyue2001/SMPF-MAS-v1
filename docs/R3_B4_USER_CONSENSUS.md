# R3 B4｜使用者共識評分（引擎 0.16.0）

2026-11-30｜DEVELOPMENT｜分支 `dev/r3-integration`｜依據 `RD-R3-SHEET-20261130`（B4、A3、A4、A7）

**規格**：
- 共同分析規則 R09、Step 5／Step 10 與 D03（v0.5-R3）。
- A 組規則：「Step5 UR、Step10 SOC 暫停等待使用者共識評分」。
- 驗收 T10、T11、RG09。
- 交換格式 R3-ext-0.2-draft（DEC-01）的 X01–X04 與程式層規則。
- 項目雜湊 `SMPF-ITEMHASH-1-draft`（DEC-04）。

**沒有改動**：公式（`smpf_scoring.py` 雜湊仍為 `c2edfc6a…`）、量尺、SOC 權重值。只適用 R3 的 run（`rule_revision: "R3"`），舊規則集的 run 不受影響。

## 1. 規則怎麼落實

| 規則 | 引擎的做法 |
|---|---|
| k 與 SOC 只來自使用者共識，研究者只填入確認；不用 AI 候選分、不取個人平均、不代填 | R3 的 run 完全不派送 `assess_importance`（k 候選）與 `evaluate_soc`（SOC 評分）任務，A 與 B1 都一樣。執行中提交 `importance_review`、`importance_records`、`soc_rating_review`、`participant_soc_ratings`，一律拒絕 |
| 缺值時為 WAITING_USER_RATING，不算修訂、技術重試或 MAS 人工覆核 | run 的狀態變為 `waiting_user_rating`：不開人工請求，不動任何計數器。匯入後再 `advance` 就會重新檢查 |
| A 與 B1 共用同一套暫停與續跑 | 兩組呼叫同一個模組（`smpf_mas/consensus.py`），用同一個匯入指令與同一套檢查 |
| A3：等待 k 共識時，DR 與關聯可以先形成 | B1 在 stage 2 一開始、A 在 stage 1 之後，就匯出 Step 5 待評清單；QFD 轉譯照常進行；只有 Step 8 計算會等 k |
| Step 10 SOC | 等 DR 經 G2 核准（A 為計算出有效 DR）後，匯出 Step 10 待評清單，stage 3 等待 SOC 共識 |
| 評分綁定項目文字（R04、D03、DEC-04） | 每筆分數綁定該項目文字的 `item_hash`。文字改變後，舊分數不再採用，該項目重新列入待評：實質變更要求重新評分；純格式變更要求網站改綁原分 |
| A7：開發模式的模擬共識 | 登記的產生器 `SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1`，必須給定種子；產出與網站相同格式的回覆檔，再走同一個匯入檢查。FORMAL 一律拒絕 |

**SOC 評估代理在 R3 的角色**：規格寫的是「管理三構面評估資料、證據脈絡及使用者共識分數的合法匯入，不代評」。這個匯入由引擎以固定程式執行（記錄者 `consensus_import`），A 與 B1 用同一段程式。共識分數寫入 `stage3/soc` 之後，G3、計算、核准都沿用原本的路徑。

**為什麼不讓 B1 的 SOC 代理另外寫「證據脈絡」**：評分者看到的待評清單必須兩組格式相同；若只有 B1 附 AI 寫的說明，就破壞公平比較。因此兩組的清單都只附該項目引用的證據原文。這屬工程設計選擇，請研究者知悉。

## 2. 交換檔與指令

| 檔案 | 方向 | 存放位置 |
|---|---|---|
| X01 待評 UR（Step 5）、X03 待評 DR（Step 10） | 引擎 → 網站 | `<run>/exchange/<交換ID>.json`，旁邊另有 `.sha256` 檔 |
| X02 UR 共識、X04 SOC 共識 | 網站 → 同一個 run | 匯入後保存原始位元組：`<run>/exchange/imported/<交換ID>.json` |
| 模擬回覆（只限開發） | 引擎產生 | `<run>/exchange/simulated/` |

**清單內容**：
- 每個項目附版本與 `item_hash`、引用的證據原文（只供 R09 中立確認時展示一次）、評分請求類型（新項目、實質變更重評、純格式改綁）。
- 不含任何 AI 分數。
- 匿名版本 ID（`AV-…`）由引擎隨機產生，同一個 run 的兩個步驟共用；對照表由研究者保管（X09）。

**指令**：

| 指令 | 誰可以執行 | 用途 |
|---|---|---|
| `python -m smpf_mas consensus-status <run>` | 任何人（唯讀） | 查看匯出清單與匯入紀錄 |
| `python -m smpf_mas consensus-import <run> <檔案> --imported-by <研究者ID>` | **只限本人** | 匯入共識檔 |
| `python -m smpf_mas consensus-simulate <run> --step 5\|10 --seed <N>` | 只限 DEVELOPMENT；執行套件內不可用 | 寫出模擬回覆檔，之後仍要用 `consensus-import` 匯入 |

**執行套件內**：工具守門與引擎都拒絕 `consensus-import` 與 `consensus-simulate`。理由是評分要由研究者填入及確認，受試的 Claude Code 工作階段不能匯入或模擬分數。

**其他配合的地方**：`next-actions` 會列出 `waiting_user_rating` 動作，寫明 STOP，並給出待評清單路徑與本人要執行的指令；`smpf-step` skill 遇到這個狀態也會停下。

## 3. 匯入檢查（任一不符就拒收，什麼都不寫入，但會記錄拒收事件）

| 代號 | 檢查 |
|---|---|
| schema | 必須符合 X02／X04 schema。例如 AI 欄位、平均分來源、有分數卻標待評、3.5、6 分、0 分、呈現位置 3，都會被拒 |
| V-01 | 同一個交換 ID 再次匯入：內容完全相同就略過；內容不同就拒收 |
| V-02 | 必須回應本 run 匯出的清單，而且檔案雜湊相符。清單在匯出後被改過也會拒收 |
| V-03 | 每筆紀錄的版本與 `item_hash` 必須和清單一致。0.25.2 起，所有模式下 `hash_conventions.item_hash_method` 也必須和清單相同（P4-9，`pilot_testing/R3_SIMSHEET2_REHEARSAL_20261201/`；網站至今的匯出都同名） |
| V-04 | 案例、run、條件、匿名版本、模式都必須一致，不能跨組或跨 run 匯入 |
| V-05 | 清單上每一格恰好一筆。SOC 為每個 DR 三個構面 |
| V-06 | FORMAL 不得含模擬值，項目雜湊方法也不得是草案版。0.25.2 起，這一條看引擎自己的方法（`itemhash.METHOD_ID`），不看檔案自稱的名稱；引擎仍是 `SMPF-ITEMHASH-1-draft`，所以在 RG04 凍結前，FORMAL 匯入一律拒收。**2026-12-09 更新（RD-R3-ITEMHASH-FREEZE-20261209）**：方法版本已確立為 `SMPF-ITEMHASH-1`（演算法、類別與雜湊值不變，只拿掉 `-draft`），引擎自身不再是草案；V-06 邏輯未改，檔案若仍自稱 `-draft` 一律拒收，舊 run 與交換檔保留舊識別碼 |
| V-07、V-13 | 分數必須是整數（3.0 會拒收），k 為 1–5，SOC 為 1–7 |
| V-18 | 中立確認：必須使用共同模板（`R09-NEUTRAL-v1`，文字的 SHA-256 固定，兩組相同）；最終分要等於共識分；結果「維持」或「修改」要和原分、最終分一致；同一個項目版本最多確認一次 |
| V-19 | 改綁原分：清單必須事先註明是純格式改綁，舊雜湊相符，分數等於原本確認的分數 |
| V-23 | FORMAL 必須附呈現紀錄，而且項目順序必須涵蓋整份清單 |
| 不改分 | 同一個項目版本一旦確認，之後不能換成其他分數；要改只能透過新的文字版本 |

**部分匯入**：可以先匯入一部分，未達共識的項目留 null。run 會繼續等，下一份清單只列尚缺的項目。

## 4. 驗收（`tests/test_r3_b4.py` 9 項、`tests/test_r3_itemhash.py` 3 項；`tests/test_r3_b3.py` 已改為經共識匯入）

| 驗收 | 內容 | 結果 |
|---|---|---|
| 項目雜湊 | 22 個分類向量與 1 個錯誤向量，和網站端參考演算法完全一致 | PASS |
| 交換規則 | 網站端草案的合成 fixture：合法檔通過；8 個違反 schema 的檔案被拒；V-02、03、04、05、06、07、18、19、23 及「不改分」逐條拒收；V-20、V-21 的變更證據可以重現；產生器只限 DEVELOPMENT、必須給種子，同一種子產出相同結果 | PASS |
| B1 流程（T11、RG09） | 進入 stage 2 時就匯出 Step 5 清單，早於 QFD 轉譯答完（A3）；從未出現 `assess_importance` 或 `evaluate_soc` 任務；在 G2 進入等待，沒有人工請求；`next-actions` 顯示 STOP；執行中提交 k 或 SOC 被拒；分數 9 的檔案被拒且什麼都沒寫入；部分匯入後仍等待，新清單只列缺的那一項，匿名版本 ID 不變；重複匯入被略過，同 ID 不同內容被拒；Step 10 在 stage 3 等待，匯入後 run 完成；計算用的 k、`stage3/soc` 的評分都等於匯入的共識；Gate 沒有出現候選審核或 k 缺漏問題；`verify-run` ok | PASS |
| A 流程（T10） | 與 B1 同一套暫停與匯入：在 `stage2_calc` 等 k、在 `stage3` 等 SOC；Step 5 清單早於 QFD 轉譯任務；沒有 AI k 或 SOC 任務；k 全部來自共識；兩次匯出共用同一個匿名版本 ID | PASS |
| 文字變更 | 相同文字不需重評；只改標點屬純格式改綁；刪字屬實質變更、要重評；已確認的分數只對自己那個版本的文字有效 | PASS |
| 執行套件 | 工具守門拒絕工作階段執行 `consensus-import` 與 `consensus-simulate`；`consensus-status` 放行 | PASS |

**回歸**：共 1197 tests OK（skipped=5）。

## 5. 尚未做（後續工作包或待決）

| 項目 | 說明 |
|---|---|
| 兩組是否同一批評分者、模板是否相同（D03、V-18 跨組部分） | 每份匯入都保存 `rater_group_id` 與模板雜湊，但 A 與 B1 之間的比對要放進公平比較檢查（驗收階段 C） |
| 「無法取得共識就保存部分成果並停止」 | 發布狀態 complete、partial、blocked 屬 B6；目前 run 會一直停在等待 |
| 匯出與報告中的評分來源、模擬標示 | 屬 B7。目前 `stage3/soc` 的說明欄與 k 紀錄已標出 `SIMULATED_USER_CONSENSUS` |
| 真實網站對接 | 網站原始碼還沒提供（XT-25）。交換格式仍是草案，凍結前需要兩端驗收並由研究者核准 |
| 中立確認的觸發判準 | 仍待驗收（A5：做成候選規則）。引擎只檢查紀錄格式與「最多一次」，不判斷何時應該觸發 |
| 正式模型（M） | 仍待研究者決定 |
