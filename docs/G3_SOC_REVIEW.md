# G3 人工 SOC 評分審查（P1，引擎 0.4.4）

- 依據：研究者決議 RD-P1-20261109（`docs/DECISION_REGISTER_SUPPLEMENT.md` §2），指示原文：「D-11: P1 — Implement human SOC rating review, but do not automatically fill missing scores.」
- SOP 依據：`02_SMPF_Method_Rules/03_SOC心理支持評估SOP.md` 評估程序第 4 步：「不足以評估時合法 abstain，保留問題供人工補充，不得任意推估。」
- 核准語境是合成案例驗收。用於正式案例時是否沿用，以及與 D3（OD-3）人工核准政策的關係，仍待決。

## 用法

在 G3 的 `gate_issues` 請求上執行：

```
decide <run> --request <REQ-G3-…> --decision provide_input --payload review.json
```

`review.json` 的格式：

```json
{"soc_rating_review": [
  {"requirement_id": "DR05", "dimension": "meaningfulness", "rating": 3,
   "rationale": "人工評分理由", "evidence_ids": ["E14"]}
]}
```

- **欄位**：`dimension` 只能是 `comprehensibility`、`manageability`、`meaningfulness`；`rating` 必須是 1–7 的整數。
- **理由**：`rationale` 必填。
- **證據**：`evidence_ids` 必須是本案已授權的證據；系統層的判斷可以留空。
- **不補分**：沒有寫到的構面維持原狀，引擎不會補任何值，缺分不得當 0、1 或 4。`rating: null` 會被拒，不會被當成一個值。
- **重複**：同一筆提交裡，同一 DR × 構面只能出現一次。之後再提交時，新的值會取代舊的。

只有在 SOC 相關議題存在時，G3 請求才會開放 `provide_input`，並列出 `required_inputs: soc_rating_review`。相關議題包括 abstain、needs_review、候選核准與缺分。

## 規則

- **綁定 SOC 版本**：審查紀錄存在 `human/G3/soc_review`，只增不改，每筆都綁定當時的 `stage3/soc` 版本。若 Stage 3 之後重評，舊的審查不再套用，要針對新的候選值重新審查，不會自動延續。
- **計算方式**：`stage3/soc_calc` 以候選值為底，疊上人工審查值後計算。
  - 公式模組與 (x−1)/6 都不變。
  - 每個 DR × 構面的來源記錄在 `rating_provenance[rid][dim]`：`{"source": "human_review" | "candidate", "review_ref": {...} | null}`。
  - 代理原本的輸出 `stage3/soc` 不會被修改。
- **G3 議題的變化**：
  - DR 的三個構面都由人工審查後，該 DR 的狀態議題改為資訊性的 `SOC_HUMAN_REVIEWED`。
  - 代理棄權的構面都補齊、但其他構面仍是候選值時，會出現 `SOC_CANDIDATE_APPROVAL`，列出還需核准的構面。
  - 沒有任何審查的 DR，狀態、議題與 issue ID 都和 0.4.3 相同。代理標 abstain 但三構面都有數字時，仍然是 `SOC_ABSTAIN` 並擋下 G3；要有人工審查這個 DR，才會改變狀態。
- **權限**：`human` 角色新增寫入 `human/G3/soc_review` 的權限。計算端與品質檢核代理原本就可以讀 `human/`。
- **測試**：`tests/test_soc_review.py`。

## 重發過時的請求（0.4.5）

- **依據**：研究者指示（2026-11-09 第 9 輪）：「Reissue the G3 human-review request at the same Gate.」
- **問題**：0.4.4 之前建立的 G3 請求，雖然有 SOC 議題，卻沒有 `provide_input`，無法在上面提交人工評分。

```
reissue-request <run> --request <REQ-G3-…> --reason "…" [--instruction-file 指示原文.txt]
```

- **適用範圍**：只適用於 run 目前開放中的 `gate_issues` 請求，而且必須符合以下兩點：
  - 請求的議題中，有現行引擎能以輸入途徑回答的代碼。目前只有 G3 的 SOC_ABSTAIN、SOC_NEEDS_REVIEW、SOC_CANDIDATE_APPROVAL、SOC_RATING_MISSING，對應的途徑是 `soc_rating_review`。
  - 請求沒有提供這個途徑。
  - 其他情況一律拒絕。
- **做法**：
  - 引擎撤回舊請求，記錄 `withdrawn.by = engine`、`kind = reissue`、缺少的途徑、引擎版本，以及指示原文的 SHA-256。
  - 舊請求保留，狀態是 withdrawn，不是 resolved。
  - 接著在同一個 Gate 重新檢核，Execution Log 記錄事件 `request_reissued`。
- **保證**：
  - 不替任何人做決定，不豁免任何議題。
  - 不執行任何 Stage 代理；Stage 3 的 SOC 輸出版本不變。
  - 語意 QC 依 Q-3 規則：舊紀錄只要還有開放的發現，就沿用，不執行 LLM。
  - 已接受的豁免仍綁定原本的 issue ID；重新開出的議題沿用相同 ID。
- **測試**：`tests/test_reissue_request.py`。
