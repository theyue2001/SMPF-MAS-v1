# SMPF–MAS 操作手冊增補：CSI-0.1（引擎 0.8.0）

適用：手冊 v0.10.7 的開發試行 Run，實驗設定加 `"csi_rules": "CSI-0.1-20261118"`。
地位：研究者 2026-11-18 整合改善指示（RD-CSI-20261118）的開發試行實作；**尚未核准為正式規則，未做實證驗證**。
不變：七代理、四階段、G1–G4（G1 四大項、G2 五大項）、QFD／SOC 公式與釘選計算模組、三種排序、乘法 M 為主要排序。
本檔為增補，研究者的 v0.10.7 手冊（docx）與 v0.10 資料包未修改。

## 1. 建立 Run

```
python -m smpf_mas run --case <bundle.json> --condition B1 --backend claude_code --config configs/csi_scenarioB_TEST_G_INTERVIEW15.json
```

設定重點：

| 鍵 | 說明 |
|---|---|
| `handbook_rules: "v0.10.7"` | 必要；CSI 只用於 v0.10.7 |
| `csi_rules: "CSI-0.1-20261118"` | 啟用本增補的檢核、提示詞與報表版型 |
| `ur_limit_policy` | 不寫＝`strict_20`（0.8.0 起寫入 run.json）。用試行分級規則時必須同時寫 `ur_limit_policy_decision_id`（個案決議）與 `ur_limit_policy_case_ids`（適用案例）；其他案例建立時即被拒絕 |
| `sensitivity_alphas` | 選填；報表 α 設定比較用的明確 α 清單（不設預設格點） |

## 2. 資料匯入（P0-1）

Google 表單提交是唯一入口，研究附件可有可無。

```
python -m smpf_mas intake run --form <表單匯出.csv> --mapping <對應設定.json> --identity-map <身分對照> --data-classification research_data
```

沒有附件時：工作檔或指令必須寫明資料分類；匯入結果出現 `FORM_ONLY_NO_ATTACHMENTS`、`NO_EVIDENCE_INCLUDED`（警告，非阻擋）。表單有填寫上傳檔卻沒提供附件時仍會阻擋（`FORM_ATTACHMENT_REF_UNRESOLVED`）。研究者確認（`intake confirm`）後才能開 Run。

CSI Run 會把表單的「需求線索」轉成可引用的證據 `E-FORM-…`，類型標為研究團隊綜整；文字原樣保留，不增刪。

## 3. 證據三分類與引文（P0-2、P0-3）

| 分類 | 來源 | 用途限制 |
|---|---|---|
| 受訪者原始證據 | 訪談、觀察、問卷回答 | 可支持 direct 需求 |
| 研究團隊綜整 | 表單需求線索、`researcher_inference` | 最多支持 inferred；標 direct 會被退回（`UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE`） |
| AI 推論 | 代理寫的摘要、理由 | 不進證據庫；不得當成受訪者說法 |

引號（「」“”『』）緊鄰證據編號＝宣稱是受訪者原話，必須逐字出現在該證據中：
- 找不到 → `QUOTE_NOT_IN_EVIDENCE`（退回代理，不可豁免）
- 出現在其他證據 → `QUOTE_SOURCE_MISATTRIBUTED`（交人工）
- 沒標編號且找不到 → `QUOTE_UNATTRIBUTED_NOT_FOUND`（只記錄）
- 重複系統自己的 UR／DR 措辭 → 視為引用 UR／DR，不檢查

## 4. Gate 新增檢核（全部歸入既有大項）

| 代碼 | Gate／大項 | 嚴重度 | 可否 accept |
|---|---|---|---|
| QUOTE_NOT_IN_EVIDENCE | G1-01／G2-03／G3 | 退回 | 否 |
| QUOTE_SOURCE_MISATTRIBUTED | G1-01／G2-03／G3 | 交人工 | 可（記為核准例外） |
| UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE | G1-01 | 退回 | 否 |
| DR_REFERENCE_INVALID、DR_DEPENDS_ON_INVALID | G2-02 | 交人工 | 否：修訂 DR 文字或恢復被引用項目 |
| COVERAGE_RECHECK_REQUIRED | G2-03 | 交人工 | 可（核准例外，不算解決） |
| UR_UNADDRESSED_AFTER_DR_CHANGE | G2-03 | 交人工 | 可（核准例外，不算解決） |
| RELATION_EVIDENCE_NOT_FROM_UR | G2-03 | 交人工 | 可 |
| SPEC_VALUE_WITHOUT_BASIS | G2-02 | 交人工 | 可（記為設計假設） |
| DR_TYPE_MISSING | G2-02 | 退回 | 否 |
| IMPORTANCE_ANCHOR_MISMATCH、IMPORTANCE_STALE_AFTER_MERGE | G2-01 | 交人工（重要度審查） | 否：以 importance_review 給分後消失 |
| SOC_RATIONALE_INCOMPLETE、SOC_ABSTAIN_DIAGNOSIS_MISSING | G3 | 退回 | 否 |
| DR_RELATION_PROFILE_DUPLICATE、DR_NO_PRIMARY_RESPONSE、QUOTE_UNATTRIBUTED_NOT_FOUND | — | 資訊 | — |

每份 Gate 報告摘要多兩項：
- `summary.csi.issue_states`：未解決／核准的非阻擋例外／資訊；`resolved_since_previous_check` 列出重檢時已消失的議題；`non_waivable_open` 列出仍開放的不可豁免議題。
- `summary.csi.recheck_ledger`：上一次人工決定的每一項議題在本次重檢的狀態（仍開放、核准例外、已解決、內容改變後仍在），`complete: true` 表示 100% 有紀錄（P0-8）。

G2 摘要另有 `dr_change_impact`：被排除的 DR、受影響的 UR（失去哪些 DR、剩下哪些）、排除前後的 Min–Max 錨點、Q 值有變動的 DR（P0-5）。

## 5. G3：SOC 資訊不足（P0-4、P1-7）

- SOC 代理逐構面寫 `dimension_rationales`（機制、依據類型、證據、理由）；受訪者不必說出 SOC 術語。
- 無法評分的構面寫 `abstain_diagnoses`：`missing_evidence`（證據不足）、`inadequate_reasoning`（推理不足，可重評）、`evaluation_limitation`（評估本身的限制）。
- 該 DR 留在 G2 有效集合、標為「SOC 未評估」，G3 請求保持開放；**不得以 SOC 資訊不足為由排除**。
- 前進方式：`request_revision` 退回 stage3 重評；本 Run 允許時做人工 SOC 評分；補充授權證據（新匯入）；或研究者以設計範圍理由排除：

```
python -m smpf_mas decide <run_dir> --request <REQ-G3-…> --decision explicitly_not_evaluate --subjects DR12 \
  --reviewer-id <代號> --reviewer-role researcher --rationale "<設計範圍理由>" --payload exclusion_basis.json
```
`exclusion_basis.json` 內容：`{"exclusion_basis": "design_scope"}`。

`exclusion_basis` 只接受 `design_scope`、`project_constraint`、`duplicate_or_invalid`；沒有或其他值會被拒絕。排除後 G2 重檢會自動跑第 4 節的影響與相依檢核。
OD-4（M／P 需每個有效 DR 都有 S）未變。

## 6. G2：DR 類型、相依、設計假設（P1-3、P1-10、P1-12、P2-5）

QFD 轉譯代理在 `dr_details` 加：
- `dr_type`：設計解方／跨功能要求／專案限制（排序方法不變，所有 DR 照常排序）
- `depends_on`：依賴的 DR（只能是本輸出中的 DR）
- `design_assumptions`：解方背後的假設＋支持證據＋狀態（supported／partly_supported／needs_evidence）
- 規格項目 `basis`：設計推導或團隊決策值的依據

## 7. 報表（P2-6、P2-7、P2-8）

```
python -m smpf_mas export <run_dir>                      # CSI Run 預設決策版型
python -m smpf_mas export <run_dir> --layout decision    # 任一 Run 指定版型（legacy＝舊附頁）
```
注意：匯出會在 Run 目錄寫入匯出檔、匯出檢查與執行紀錄事件；要保留原 Run 不動時，先複製 Run 再匯出副本。

PDF 頁序：1 整合式品質屋 → 2 設計決策摘要 → 3 優先設計要求與說明 → 4 未滿足需求與關鍵設計風險 → 5 完整有效 DR 優先清單 → 6 QFD／SOC 排序與敏感度 → 7 實作相依與跨功能要求 → 8 證據與稽核索引（摘要）。每頁右上標示結果狀態。

結果狀態＝資料性質（正式評估／開發測試／合成工程測試）×決策（設計團隊已決策／暫定）×完整性（完整／部分）。「部分」的原因：有 UR 沒有任何有效 DR、覆蓋待重判、不可豁免的錯誤被豁免、G3 排除未記錄設計範圍依據、仍有未解決議題。部分覆蓋（partial）屬設計缺口，列在第 4 頁，不使結果變成「部分」。

Excel 新增工作表：結果狀態、議題帳、覆蓋重算、屋頂狀態、相依與跨功能、設計假設與規格、引文檢核、證據來源類型、敏感度補充。既有工作表全部保留。

匯出檢查（非 Gate）新增：PDF 每頁狀態標示、八部分齊全、Excel 結果狀態一致、完整紀錄工作表齊全。

## 8. 補充敏感度（P2-2、P2-3）

只讀、只呼叫釘選函式：Min–Max 錨點與相對零說明、逐一移除 DR 後的名次一致性（Kendall τ-b、最大名次變動）、放回被排除 DR 的 QFD-only 名次、明確 α 清單下的 P 名次。不改任何核准值，不提供建議，不設門檻。

## 9. Claude Code 操作界線（不變）

Claude 不代送 `decide`、不代為 `intake confirm`、不寫子代理的輸出檔、不改 v0.10 資料包。
