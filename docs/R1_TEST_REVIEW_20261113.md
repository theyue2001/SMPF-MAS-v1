# 第一輪測試審查與系統改善（R1，2026-11-13，引擎 0.5.2 候選）

對象：`TEST_G_INTERVIEW15`（15 位**模擬**受訪者）第一輪完成的 Run `RUN-20261113T054951-36305f`（B1，32 UR／22 DR）
及其兩份輸出 `SMPF_Results.xlsx`、`SMPF_Quality_House.pdf`。
性質：開發測試。所有結果來自模擬資料，**不是實證研究驗證**；k_i 為 AI 候選經整批接受、SOC 權重與 α/β、方法決策均為開發測試參數。

v0.10 資料包未修改（前後逐位元組比對一致，見 §7）。改動已 commit 為 648c0d8 並 push；commit 不等於採用，§8 各項仍待研究者決定。

---

## 1. 結論

1. **QFD 正規化演算法沒有錯。** 期刊稿（`完整版peer review修正版本拷貝2.docx`）§3.4.1 接受修訂後的版本是 Min–Max；
   `h_j / max(h)` 只存在於**追蹤修訂的刪除內容**（§2）。系統與稿件、v0.10 資料包、六組工作表稽核紀錄一致。不改公式。
2. 第一輪的 Q/S/M/P 與三種排序經獨立精確重算全部一致（最大差 2.2×10⁻¹⁶）。正規化集合只含 22 個有效 DR；G2 排除的 DR14 不在 min/max 內。
3. 主要問題不在計算，而在**語意品質未被檢核**：此 Run 的設定 `semantic_qc: false`（OD-16 預設），G1–G3 只有確定性檢核。
   兩個獨立唯讀審查找出 30 項需求轉譯問題與 17 項 SOC／屋頂問題（§4），全部屬「需人工審查」，系統未自行改動任何 UR/DR/評分。
4. 本輪已完成：確定性追溯檢核（4 項，可設定嚴重度）、交付檔的排序摘要／QFD-only vs M vs P 比較／α 補充比較（選用）／
   追溯鏈與審查狀態、prompt v6 候選規則、數值回歸測試。

---

## 2. Priority 1：正規化公式查核

### 2.1 期刊稿（追蹤修訂）

以 XML 逐段檢查 §3.4.1（Step 9）：

| 內容 | 修訂狀態 |
|---|---|
| `h_j,norm = h_j / max(h)` 公式 | `w:del`（刪除；Eviannn WU，2026-10-22T13:55） |
| 「max(h) is the highest QFD-based requirement importance score among all design requirements…」 | `w:del`（刪除；2026-11-03T15:23） |
| `h_j,norm = (h_j − min h)/(max h − min h)` 公式 | `w:ins`（插入；2026-10-22T13:55） |
| 「min h 與 max h 為**已評估**設計要求中的最小／最大值；未使用或未評估欄位不納入正規化參考範圍；max = min 時正規化無定義、須審查」 | `w:ins`（2026-11-03） |

接受修訂後的 §3.4.1 全文：「At Step 9, QFD importance is normalized using the min–max method: h_j,norm = (h_j − min h)/(max h − min h) where min h and max h represent the minimum and maximum QFD importance scores among the assessed design requirements. Unused or unassessed columns are excluded from the normalization reference range. When the maximum and minimum QFD importance scores are equal, normalization is undefined…」

其他段落也一致：§3.2「within-case min–max normalization (Step 9)」；§4 睡眠案例「transformed … using min–max normalization」；
DR16 範例 `(79 − 23)/(107 − 23) = 0.67`、SOC 0.90、M 0.60、P 0.78。

**第一輪審查稱「稿件規定 h/max」的原因判斷：** 稿件仍有 1,076 處未接受的刪除與 2,273 處插入。以「所有標記」檢視，或用不處理
`w:del` 的工具抽文字（刪除的數學式存成 `m:t`，不是 `w:delText`），兩個公式會同時出現。

### 2.2 系統

- `smpf_mas/scoring.py` 載入資料包 `03_QFD_SOC_Scoring/smpf_scoring.py`，SHA-256 釘選；其標頭註明「Source: peer review修正版本拷貝(10).docx, accepted tracked changes, §3.4」。
- `minmax_qfd`：只收已評估有效 DR；max = min 拋錯（G2 `MINMAX_UNDEFINED` 升級人工）；缺值不當 0。
- 資料包 `03_QFD_SOC_Scoring/01` 明文「不可改為 h/max」；`02_歷史資料與測試限制.md` 記載論文 §3.4 與第二至六組工作表共同確認 Min–Max。
- 六組原始工作表不在本機，未逐格比對；比對依據為資料包的稽核紀錄。

### 2.3 若改用 h/max 會怎樣（**僅對照，非權威、未採用**）

| 項目 | Min–Max（現行） | h/max（稿件已刪除） |
|---|---|---|
| QFD-only 排序 | — | **完全相同**（單調轉換） |
| 乘法 M 名次變動 | — | DR06 17→19、DR13 15→16、DR15 16→15、DR22 19→17 |
| 加權加法 P 名次變動 | — | DR07↔DR08（2/3 互換）、DR02 13→12、DR20 12→13 等 8 項 |
| 前 5 名（M、P） | DR01、DR03、DR07、DR08、DR19 | 相同 |
| DR21 的 M_j | 0（Q=0，h 最小值） | 0.0375 |

### 2.4 新增數值測試（`tests/test_r1_review_numeric.py`，11 項）

- 稿件 DR16 範例由釘選計算器逐值重現（Q=2/3、S=0.9、M=0.6、P=0.7833），並斷言不是 h/max（0.738）。
- 第一輪 Run 由紀錄輸入（`tests/fixtures/r1_review/`，只有 ID 與數字）以精確分數獨立重算，Q/S/M/P 與三種名次全部相符；h 範圍 18–160；唯一並列 DR01=DR04（h=107，QFD-only 第 7 名，無第 8 名）。
- 排除的 DR 不進 min/max；未評估關係、缺 k、max=min 都停止計算而不是補 0。

---

## 3. 確認的缺陷與改善（依優先序）

| # | 嚴重度 | 缺陷（已確認） | 證據 | 處理 |
|---|---|---|---|---|
| D1 | 高 | 第一輪未執行獨立語意 QC | `run.json` `semantic_qc: false`；OD-16 預設關閉 | **未改預設**（OD-16 屬研究者決策）。提供 `configs/examples/round2_quality_checks.EXAMPLE.json`（semantic_qc 開啟） |
| D2 | 中 | DR23 文字仍要求「DR04 與 DR14 的無責備用語檢核」，DR14 已於 G2 排除，無任何檢核攔截 | DR23 文字；`workflow/exclusions` G2=DR14 | 新增 `TRACE_TEXT_REFERENCES_INACTIVE_ID`（已檢出）。DR23 文字須經 G2 人工修訂 |
| D3 | 中 | DR15（3 筆）、DR23（1 筆）引用的證據不屬於任何對應 UR | E-SRC-INT-S05-0017、S11-0017、S14-0017 | 新增 `TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR`（已檢出） |
| D4 | 中 | 交付檔無追溯鏈與審查狀態，也未區分原始證據與代理詮釋 | 原 XLSX／PDF | 新增 XLSX「追溯鏈DR」「追溯鏈UR」、PDF 附頁 D、證據「證據性質」欄；【原始證據】／【代理詮釋】標示 |
| D5 | 中 | 交付檔缺精簡排序摘要、QFD-only→M／P 名次差、敏感度補充比較 | 原 XLSX／PDF | 新增「排序摘要」工作表與附頁 C；α 補充比較為選用（`--sensitivity-step`／`--sensitivity-alphas`） |
| D6 | 中 | 追溯類檢核無法逐項設定閘門嚴重度 | — | `trace_check_severity`（experiment config）；預設 `info`，可設 `escalate` |
| D7 | 低 | PDF 附頁 B 屋頂清單逐對 231 列，其中 214 列「未評估」，佔 3 頁 | 原 PDF p.9–11 | 已評估 17 對逐列；未評估改為「每個 DR 一列、逐一列出配對」，仍明示未評估、不計入 h_j。完整逐對清單留在 XLSX |
| D8 | 中 | 代理 prompt 缺少能防止 §4 系統性問題的規則 | §4 | prompt v6 候選規則（§5.3） |

**不是缺陷：** 正規化公式（§2）；SOC 證據鏈（22 項 0 筆越界）；黑方塊為顯示問題（依指示未處理字型）；DR21 狀態 "approved" 是 G3 核准快照，代理原輸出為 v1 abstain → v2 needs_review。

---

## 4. 需求轉譯與 SOC 品質（獨立唯讀審查，需人工判斷）

兩個獨立代理只讀資料與 SOP，每項都附逐字引文（已用程式比對原文）。完整清單：
`docs/r1_review/findings_translation.json`（T-01～T-30）、`docs/r1_review/findings_soc.json`（S-01～S-17）。
抽查 10 項對照 Run 資料：9 項屬實（T-01、T-02、T-10、T-11、T-14、T-17、S-06、S-12、Me 低於 C/M 的 19/22）；
S-07 的「狀態寫 approved」是 G3 核准快照造成的誤判（代理原輸出為 needs_review），其「C=3 的費用標示無證據」部分仍成立。
其餘項目未逐一驗證，皆列為待人工審查。

### 4.1 需求轉譯（30 項：心理支持缺口 7、重複／重疊 6、關係 5、DR 範圍 3、無證據支持 3、分類 3、無依據數值 2、交叉引用 1）

- **心理支持被吸收進功能型 UR**：S13-0025「容易陷入憂鬱情緒」等情緒內容只被功能型 UR 引用（T-04）。UR15 對 13 個 DR 有關係，最高只有 3（T-02）；
  UR15、UR26、UR28、UR31 沒有任何 DR 達 7（「主要回應此 UR」，SOP 02）。
- **分類幾乎全部依預設配對**：32 項中 30 項是 本能→造形、行為→功能／使用、反思→情感；SOP 01 禁止預設配對（T-28～T-30）。
- **驗收只測「有產出／格式」**：DR20 對 UR29（正確性）r=9，但驗收無正確性條件（T-12）。
- **無證據數值未交設計團隊核定**：DR04「前後 1 分鐘」、DR23「至少兩組／三種」（T-14、T-15）。
- **DR 綁多項功能**：DR10/11/12/16/17（T-24）；無責備用語重複於 DR04/19/23，依據標示重複於 DR01/07/11/20（T-22、T-23）。
- **關係不一致**：UR04×DR05=0 但 DR05 直接回應 UR04 一半內容（T-10）；UR28×DR17=5 而 DR17 幾乎逐字重述 UR28 證據（T-11）。
- **衝突未記錄**：S05-0017 要「情緒勒索」式提醒，與 UR16／DR04 的不施壓預設相反（T-05）。

### 4.2 SOC 與屋頂（17 項）

- 66 個分數都在 2–6；Me 在 19/22 個 DR 低於 C 與 M；5 組 DR 三構面完全相同（S-06、S-12）。
- 同一理由給不同分數（C：「不涉及 AI 理由」給 3/4/5；M：「無調整／復原」給 3–5）（S-01、S-02）。
- Me「故偏低」同時用於 2 與 3（S-03）；證據人數少被拿來降分，且套用不一致（S-04）。
- 驗收條件、後台抽查被當成使用者可感受的支持（S-05）；不確定性被寫成中點 4（S-08、S-09）。
- 屋頂：DR03–DR22 標 weak_positive，但截止日與休息上限可能衝突（S-14）；DR04–DR22、DR15–DR09、DR05–DR09/17 依據偏推測（S-15～S-17）。

---

## 5. 程式與設定變更（commit 648c0d8）

### 5.1 確定性追溯檢核 — `smpf_mas/trace_checks.py`（新）、`smpf_mas/agents/quality.py`

| 代碼 | Gate | 內容 |
|---|---|---|
| `TRACE_TEXT_REFERENCES_INACTIVE_ID` | G2 | DR 文字或屋頂理由引用已排除／不存在的 DR、UR 編號 |
| `TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR` | G2 | DR 引用的證據不在任何對應 UR 的證據中 |
| `TRACE_UR_NOT_ADDRESSED` | G2 | 已核准 UR 對所有有效 DR 皆為 0（null 不算 0） |
| `TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN` | G3 | SOC 引用 DR 證據鏈（DR＋對應 UR）以外的證據 |

- 只檢 ID 結構事實；沒有數值門檻、沒有 LLM，不改任何 domain 輸出。
- 嚴重度由 `trace_check_severity` 設定（`smpf_mas/schemas/experiment_config.schema.json`）。**預設 `info`**：寫進閘門報告、不擋閘門，既有 Run 行為不變。
  設 `escalate`：升級人工（可豁免），決定後**回同一 Gate 重檢**（測試驗證）。

### 5.2 交付檔 — `smpf_mas/exports/{model,review(新),xlsx,pdf,runner}.py`、`smpf_mas/cli.py`

- XLSX 新增：「排序摘要」（第 2 張）、「追溯鏈DR」「追溯鏈UR」（三種排序之後）、選用「α敏感度（補充）」；證據表加「證據性質」欄。既有欄位順序不變。
- PDF 新增：附頁 C（排序摘要、QFD-only／M／P 名次差、前 5 名重疊）、附頁 D（追溯與審查狀態、排除項目與理由）、選用附頁 E（α 補充比較）。主頁品質屋不變；屋頂矩陣與 h_j 計算分開。
- 敏感度只在明確給 α 清單時加入（OD-21：無預設格點）。標示「補充比較、非正式結果、不提供建議」。
- 名次差、S_j 名次只是已保存值的相減與排序（釘選計算器的並列規則），不重算分數。

### 5.3 Prompt v6 候選 — `smpf_mas/prompts/tasks.md`（附加式，CRLF）

在 `structure_needs`、`translate_qfd`、`evaluate_soc`、`semantic_qc` 各附加一段「Round-1 rules (prompt v6)」：
心理支持內容、參與者偏好衝突、原子化、分類依 SOP；DR 證據鏈、數值與預設須有證據或標「由設計團隊核定」、只引用同輸出的 DR、一 DR 一功能、驗收測試被評定要交付的性質、7/9 一致性；
SOC 不以驗收／後台流程評分、證據量不是分數、不確定性不寫成 4、Me 依 SOP 定義、同理由同分；QC 對應檢查（只用既有代碼）。

- 寫在共用 `tasks.md`，條件 A（單一 LLM）與 B 使用同一份，A/B 一致性不變。
- 這四個段落在 `tools/methodology_manifest.py` 屬受保護內容（semantic_qc 除外），`check_g2`／`check_g3` 也是。改動屬本次研究者要求的範圍，但**正式案例使用前需研究者確認**（§8 R3）。
- prompt_version 由組合文字雜湊產生，新 Run 會自動記錄新版本。

### 5.4 其他

- `smpf_mas/__init__.py`：引擎 0.5.2。
- `configs/examples/round2_quality_checks.EXAMPLE.json`：第二輪設定範例（semantic_qc 開、四項追溯檢核 escalate），只是範例。
- 測試：`tests/test_r1_review_numeric.py`（11）、`tests/test_r1_trace_checks.py`（9）、`tests/test_g34_exports.py`（工作表清單與屋頂分組斷言更新）。

---

## 6. 原始 vs 修正後

| 項目 | 原始（engine 0.5.0 匯出） | 修正後（engine 0.5.2） |
|---|---|---|
| h_j、Q_j、S_j、M_j、P_j、三種名次、最終順序 | — | **逐項相同**（公式未改，資料未改） |
| 追溯檢核檢出 | 無此檢核 | 3 筆：DR23→DR14；DR15、DR23 證據越界 |
| XLSX 工作表 | 10 | 14（含選用 α 表） |
| PDF 頁數 | 11（屋頂逐對 3 頁） | 12＝主頁 1＋A 2＋B 5＋C 1＋D 2＋E 1 |
| 前 5 名重疊 | — | QFD∩M = 3、QFD∩P = 3、M∩P = 5（描述） |

排序變化原因（QFD-only → M）：M = Q × S，名次變動只來自 S_j。例：DR08 QFD-only 第 5 → M 第 2（S_j 並列第 1 名）；DR09 第 4 → 第 11（S_j 第 18 名）；
DR21 Q=0（h 最小值）→ M=0，依 03/01 第 12 步不表示無必要。

**未做：** 用同一資料集以 prompt v6 重跑完整 G1→G4。需 LLM 子代理重新產出並由研究者在每個 Gate 親自決定（Claude 不代為 decide），所以本輪只重新產生同一 Run 的確定性輸出。重跑方式見 §9。

---

## 7. 驗證

- 全套測試：`python -m unittest discover -s tests -t .` → **582 項通過**（1 項既有 skip），含新增 20 項。
- 新舊交付檔比對：「三種排序」系統值、三種名次、最終位置與「設計要求DR」的 h/Q/QFD-only 名次逐格相同；原 Run 的 `execution_log.jsonl`、`memory.sqlite` 未被寫入（從副本匯出）。
- 新 PDF 不含證據摘錄（摘錄只在 XLSX，`--include-excerpts`）。
- v0.10 資料包：修改前後各逐位元組比對一次，74 個檔案中 72 個相同；差異只有資料包內兩個 `__pycache__/*.cpython-313.pyc`（專案副本沒有），屬快取檔、非內容差異。

---

## 8. 需研究者決定的事項

| # | 事項 | 選項 |
|---|---|---|
| R1 | 第二輪是否開語意 QC（OD-16） | **已決定：開**（研究者 2026-11-13 回覆「開」；只適用第二輪，引擎預設不變） |
| R2 | 四項追溯檢核哪些升級人工 | **已決定：四項都交人工（escalate）**（研究者 2026-11-13「第二項也照建議」；只適用第二輪） |
| R3 | prompt v6 是否採用（正式案例前） | **已決定：修改後採用，只用於第二輪模擬測試**（研究者 2026-11-13「照建議」）。刪除兩處：意義感「成就感／輕鬆歸 C 或 M」（超出 SOP、屬理論判斷）與「理由須用錨點詞」（錨點為未核定草案）；QC 段同步改為「同理由不同分」「意義感不符 SOP 定義」。第二輪比較後再決定是否定版；正式案例前必須定版 |
| R4 | SOC 錨點 1、7「需要案例證據檢視」的意思（S-06） | 給分後須檢視／暫不得給 |
| R5 | SOC 判準：C 是否只認 AI 理由（S-01）；M 的低門檻 vs 拒絕／復原（S-02）；Me 2 與 3 的區分（S-03） | 研究者定義 |
| R6 | DR23 文字（引用 DR14）與 DR14 的安全／隱私內容去向（T-01） | G2 定向修訂 |
| R7 | UR15、UR16、UR26、UR28 無主要回應 DR（T-02、T-03、T-09、T-11） | 新增 DR／接受間接回應／重評關係 |
| R8 | 分類預設配對（30/32）與 UR26、UR32、UR11、UR25、UR24 分類（T-28～T-30） | G1 重審 |
| R9 | 多功能 DR 拆分（T-24）、跨 DR 重複條款（T-22、T-23） | 拆／保留 |
| R10 | DR04 ±1 分鐘、DR23 數量與預設（T-14、T-15） | 設計團隊核定 |
| R11 | 屋頂 DR03–DR22 等 5 對（S-14～S-17）；214 對未評估 | 重評／維持 |
| R12 | k_i 全為 AI 候選整批接受；權重與方法決策為開發測試值 | 正式案例須人工評定 |
| R13 | 稿件寫 Step 13 加權加法為「最終排序」（Table 1、§3.4.3）；v0.10 資料包規定兩者都算、由團隊選；本 Run 選了乘法 | 對齊稿件用語或系統說明 |
| R14 | 稿件仍有大量未接受修訂，h/max 舊式在「所有標記」檢視下可見 | 投稿／分享前接受修訂 |

---

## 9. 第二輪怎麼跑（研究者本人執行決定）

1. 設定檔已依 R1–R3 寫好：`configs/round2_TEST_G_INTERVIEW15.json`（語意 QC 開、四項追溯檢核交人工）。
2. 以同一案例 `data/intake/TEST_G_INTERVIEW15/TEST_G_INTERVIEW15.bundle.json` 與該設定新開 Run（`/smpf-run`）。
3. 每個 Gate 由研究者在 UI 或自己的終端機決定；追溯檢核升級時決定後回同一 Gate 重檢。
4. 匯出：`python -m smpf_mas export <run_dir> --include-excerpts --sensitivity-step 0.1`（α 格點由研究者指定）。
5. 與本文件 §6 對照。
