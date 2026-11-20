# 規則修正案 CSI-0.2（草案）｜引用歸屬與 SOC 意義感

- 版本：`CSI-0.2-DRAFT-20261120`（引擎 0.9.7）｜狀態：**提議，未核定**｜日期：2026-11-20
- 來源：`runs/DEV2_AC_INTERVIEW8/AUDIT_G1G3_RUN-20261120T055101-834433_20261120.md` 的 R-A 到 R-G，與研究者 2026-11-20 的實作指示
- 修改對象：CSI-0.1（`docs/OPERATIONS_MANUAL_CSI_20261118.md`）。v0.10 資料包任何檔案都沒有改。
- 啟用方式：執行設定 `rule_amendment: "CSI-0.2-DRAFT-20261120"`（需要 `csi_rules: CSI-0.1-20261118`），可選 `soc_human_review_drs: [DR…]`。
  沒有這個設定的執行，判定、提示文字與封包逐字不變（已用 DEV2 執行的 11 份封包驗證）。
- 目前只用在**分支副本（pilot sandbox）**；`pilot-amend` 拒絕套用在正式執行。

## 0. 需要研究者逐項確認的事

指示說 R-A 到 R-F「已核准」，但對話沒有寫明 R-C 到 R-F 選哪個解讀。下表是**我依稽核報告建議方案實作的解讀**。請逐項回覆「同意／改成…」；改了才需要改程式與提示。

| 項目 | 實作的解讀（稽核報告的建議方案） | 若不同意 |
|---|---|---|
| R-A | 引文歸屬看它自己的引用，不用字元範圍 | — |
| R-B | 明文 1–7 錨點（第 2 節），仍屬候選、未驗證 | 改錨點文字 |
| R-C | 意義感依據 `design_mechanism` 一律不給分，改為棄權 | 改成允許，但必須註明 |
| R-D | 受訪者自己說出的目的或價值，與**他說已發生的具體負面後果**（例：因而出過問題）算「陳述的重要性」；單純抱怨、願望、方便評價、感受意象、沒有理由的「不想做某事」不算 | 調整分類 |
| R-E | QFD 關係強度 < 5 的連結只能當背景，不能當意義感的受訪者證據；QFD 關係是設計假設 | 改門檻 |
| R-F | 「不知道實際效用」只是評價，不是明確表述的反思參與（稽核報告 R-F 選項 A） | 改選項 B |

## 1. R-A：引用歸屬（`csi.attributed_ids`、`quote_findings(attribution="evidence_aware")`）

CSI-0.1 只在引文前後 24 字元內找證據編號。這個案例的編號 16 字元長，第二個編號或句尾編號就落到範圍外，前一句的編號反而被抓進來，造成 6 筆誤判。

兩層規則（不使用字元範圍）：
1. **編號緊貼在引文前面**（中間只有空白、冒號、括號）：視為明確宣告，引文必須在該編號的證據裡，否則判錯植。例：`E-…0034「…」`。
2. **其他寫法**（「P08 說「…」（E1）」、「…」（E1、E2）、「E1 說「…」」、「（E1）與「…」（E2）」、多句引文共用一組編號）：看**同一句**（以 。！？；; 或換行為界）引用的所有編號，引文在其中任一項證據裡就算有歸屬。鄰句的編號不借用。
3. 句內沒有編號 → 沿用 CSI-0.1 的處理（記錄為「引號無編號」，不是錯誤）。引文在證據中不存在而旁邊有編號 → 照舊 `QUOTE_NOT_IN_EVIDENCE`（退回，不可接受）。

已知限制：第 2 層不能分辨同一句內兩個編號被互換（例如「說「甲」（E2）與「乙」（E1）」）。緊貼前方寫法的互換仍抓得到。

## 2. R-B：明文 1–7 錨點（候選，未驗證）

寫在 `smpf_mas/prompts/rules_amendment.md`，只進 SOC 評估與品質檢核任務的提示，不改公式、權重、門檻。判斷依據是使用者實際會經驗到的 DR 機制。
- 評分 1 或 7：不自動接受，必須由人檢視案例證據（`SOC_ENDPOINT_REVIEW`，可由人接受）。這延續 SOP 03「1 與 7 需要案例證據檢視」。
- 棄權（`null` ＋ `abstain_diagnoses`）完全保留；證據不足時不給數字，也不用 4 之類的中間值。

## 3. R-C 到 R-F：意義感的規則

確定性檢查（`csi.soc_amendment_findings`，G3 品質檢核）：

| 代碼 | 觸發 | 嚴重度／可否接受 |
|---|---|---|
| `SOC_MEANINGFULNESS_BASIS` | 意義感有分數但依據是 `design_mechanism`（R-C） | 退回，不可接受 |
| `SOC_MEANINGFULNESS_EVIDENCE_WEAK` | 意義感引用的證據只能經強度 < 5 的連結取得（R-E） | 退回，不可接受 |
| `SOC_MEANINGFULNESS_EVIDENCE_OFFCHAIN` | 意義感引用的證據不在該 DR 的鏈上 | 退回，不可接受 |
| `SOC_ENDPOINT_REVIEW` | 任一構面評 1 或 7（R-B） | 上報，可由人接受 |
| `SOC_HUMAN_REVIEW_FLAG` | DR 列在 `soc_human_review_drs` | 上報，可由人接受；代理不因此加減分 |

提示規則（R-D、R-F）寫進代理指令；R-E 另外把每個 DR 的 `goal_evidence_ids`（強連結）與 `context_only_evidence_ids`（弱連結，只供背景）放進封包 `inputs.soc_amendment`。引擎不替代理評分、不填任何格子，檢查只讀不寫。

## 4. 一致性與範圍

- 受影響程式：`csi.py`、`agents/quality.py`、`agents/backends.py`、`agents/domain.py`、`integrity.py`、`csi_reporting.py`、`workflow.py`（設定檢查）、`sandbox.py`、`cli.py`（`pilot-amend`）、`schemas/experiment_config.schema.json`、`prompts/rules_amendment.md`。
- 封包內只用標籤 `CSI-0.2-DRAFT`，不放含 8 位連續數字的完整版號（個資防護會把它當識別碼擋掉，整合測試曾因此失敗）。
- 修正案不改歷史輸出：已存的閘門報告、決策、問題登錄都不動。`integrity`／匯出對**沒有開修正案**的執行維持原判定。
