# 正式 run 當晚執行手冊（準備文件）｜2026-12-09

模式：DEVELOPMENT、`allow_formal_run=false`（旗標未動）。這是**準備文件，不是授權、簽核或放行紀錄**。未改引擎、規則、核准項、案例或設定；未建立任何 run。

## 0. 前提：目前被引擎端缺陷擋住

- 另一個 session 發現 `smpf_mas/schemas/experiment_config.schema.json` 缺 `technical_freeze`，簽好的 FORMAL 設定在 A 第一次 `run` 時被拒。引擎端正在修。
- 修好後 R2 套件必須由研究者重建為 R3；R3 的 manifest 與 ZIP 雜湊都會不同，R2 的簽核須再套用一次（研究者確認「接受 R3 取代 R2」）。
- 在 R3 簽核套用完成前，A 不得啟動。R1、R2 皆不得啟動。

## 1. 順序（不可更動）

1. 等待 R3 重建與簽核套用完成。
2. 研究者以 R3 的 A 套件 `start_claude.sh` 啟動 A（只由一個 session 驅動；派發前重讀 `pilot next`）。
3. A 在 Step 5、Step 10 暫停等待真人共識；研究者匯入後續跑；A 到達發布狀態（complete／partial／blocked）。
4. A 完全結束後，才啟動 B1。A 與 B1 不得同時執行（T16 未通過）。
5. B1 同樣在 Step 5、10 等共識，並有 G1–G4 與條件式研究者覆核。

## 2. Step 5／Step 10 真人共識程序

規則（R09、D03）：每個 UR 一個 1–5 整數、每個 DR 三個 SOC 構面各一個 1–7 整數，由同一批目標使用者討論出單一共識分；研究者只填入並確認；不取個人平均、不用 AI 候選、不補值。

1. run 停在 `waiting_user_rating` 時，引擎於 `<run>/exchange/` 匯出待評清單（X01＝Step 5 的 UR；X03＝Step 10 的 DR）與同名 `.sha256`。可用唯讀指令查看：`python -m smpf_mas consensus-status <run>`。
2. 評分者看到的清單，A 與 B1 格式相同，只附各項目引用的證據原文；不含 AI 分數。
3. 目標使用者討論並得出共識分，研究者記錄。評分表須涵蓋清單上每一格（V-05）；SOC 為每個 DR 三個構面。分數必須是整數，k 為 1–5、SOC 為 1–7；無共識的格子可留 `null`（run 會繼續等，下一份清單只列缺的項目）。
4. 做成 X02（Step 5）／X04（Step 10）回覆檔，`evaluation_mode` 為 `FORMAL`、`contains_simulated` 為 `false`，並附呈現紀錄（V-23）與 `rater_group_id`。
5. 研究者**本人**在套件外執行：`python -m smpf_mas consensus-import <run> <檔案> --imported-by <研究者ID>`。套件內的工作階段不能匯入（引擎與工具守門都拒絕）。
6. 再 `advance`，run 會重新檢查。匯入被拒時不會寫入任何東西，但會留下拒收紀錄；改正後同一 Gate 重檢。
7. 正式模式不接受模擬值；不得用 `consensus-simulate`。

### 2.1 匯入檢查會擋什麼（FORMAL 常見）
- V-02：必須回應本 run 匯出的清單，檔案雜湊相符（清單匯出後被改過會拒收）。
- V-03／V-04：項目版本與 `item_hash` 一致；案例、run、條件、匿名版本一致，不可跨組。
- V-06：FORMAL 不得含模擬值；項目雜湊方法為 `SMPF-ITEMHASH-1`（RD-R3-ITEMHASH-FREEZE-20261209），檔案若仍自稱 `-draft` 拒收。
- V-07／V-13：整數、範圍正確（3.0 拒收）。
- V-23：FORMAL 必須附呈現紀錄，項目順序涵蓋整份清單。
- 已確認的分數不能換成另一個分數；要改只能透過新的項目文字版本，並重新評分。

### 2.2 需要研究者決定的缺口（尚未解）
**網站延後，目前沒有任何東西能產出合格的 X02／X04 檔。** 交換檔的 `source_versions.system` 只允許 `smpf_mas_engine`、`evaluation_website`、`independent_ai_review`，而 V-23 要求的呈現紀錄（`session_id`、`position_in_session`、`order_scheme_id`、`version_order_draw`、`item_order`、`item_order_seed`）原本由網站產生。可選的處理：
- (a) 研究者手工編輯 X02／X04（填入共識分、確認人、時間與呈現紀錄），引擎端只做 schema／V 檢查。這要如實標註來源不是網站。
- (b) 請開發端另寫一個只把研究者填的表格轉成 X02／X04 的小工具（不計算、不產生分數）。這屬新增程式，需研究者核准後才做。
- (c) 把網站驗收納入今晚範圍（與「網站 DEFERRED」的決定相反）。

我沒有選，也沒有動手做；呈現順序、種子與 `rater_group_id` 都應來自真實共識場次，不能由開發端編造。

## 3. B1 啟動檢查表（A 結束後）

- [ ] A 已到發布狀態並已封存（沒有未結束的 run、鎖檔已釋放）。
- [ ] R3 簽核已套用；A 與 B1 兩個 R3 套件的 `verify`、`preflight` 皆無問題。
- [ ] 同一時間只有一個 session 驅動 B1；先讀 `pilot next`。
- [ ] 共識參與者與 X02／X04 的產生方式（見 2.2）已定。
- [ ] 具名真人安全審查人到位（`safety-review`；不得模擬）。
- [ ] 研究者本人到位，處理 G1–G4 條件式覆核（只核證據、裁決、下修訂指示；原代理修訂後回同一 Gate）。

## 4. 停止與例外

- 暫時技術錯誤最多自動重試 2 次，仍失敗交研究者排除；用量等待不計；完整性異常立即停止（D07）。
- 無法取得共識時，run 停在 `waiting_user_rating`，不算修訂或人工覆核；停止 run（`r3-stop`）需研究者本人指示。
- 資源上限：25 session／150 turns／4 小時／重試 2 次（操作端執行）。
- 任何時候：不讀證據文字到對話裡、只輸出計數與雜湊、不上傳真實訪談資料到外部服務、不改核准項、案例、套件或設定。

## 5. run 之後（與今晚執行平行準備）

空白範本已在本資料夾：專家盲評問卷（候選，未核定）、盲評回覆表、客觀指標覆核表、共同需求基準範本、專家招募紀錄。待辦：專家招募 12 位（至少 10 份完整配對）並取得同意；研究者獨立確認並封存共同需求基準（A、B1 不得讀取）；盲評與客觀覆核；B1−A 配對統計與揭盲。
