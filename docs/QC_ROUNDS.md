# 語意 QC：逐項清單、變更影響審查與逐輪追蹤（引擎 0.4.5）

依據：RD-Q1、RD-Q2、RD-Q3-20261109（[DECISION_REGISTER_SUPPLEMENT.md](DECISION_REGISTER_SUPPLEMENT.md) §2）。提案與動機見 [QC_EFFICIENCY_PROPOSAL.md](QC_EFFICIENCY_PROPOSAL.md)。

## 1. 不變的規則
- Gate 門檻、阻擋條件與可接受（waivable）與否，都沒有改。
- 語意 QC 的 finding 一律升級給人；引擎不自動接受、不自動核准。
- QC 代理只讀、只寫 `gate/<G>/semantic_qc`，權限不變。
- `semantic_qc: false` 的設定照舊不跑語意 QC。

**RD-QC4-20261110（研究者確認「Human approval cannot bypass required QC」）**
- `SEMANTIC_QC_NOT_PERFORMED` 不可被人工接受，包括 QC 未執行、逐項清單不完整，以及放行前的完整審查還沒做。
- 解決方式只有兩種：`retry-semantic-qc`，或修改內容。
- G3 的審查對象包含綁定該 SOC 版本的人工評分（P1）。
  - `subject_ref` 會多一個 `soc_review: {key, version}`，只在有人工評分時才有。
  - 研究者輸入新的評分後，G3 會先對「候選值加上人工評分」做 QC，才能放行。QC 封包附 `human_soc_reviews`。
  - 沒有新評分時，沿用原本的 QC 紀錄，不重跑代理。

## 2. Q-2：各階段逐項清單（prompt v4）
- 引擎依階段產生逐項清單（`smpf_mas/qc_scope.py`，清單版本 `qc-checklist-1`）：

| Gate | 項目 | item ID |
|---|---|---|
| G1 | 每個 UR（abstain 除外） | `UR01` |
| G2 | 每個 DR、每個非零關係格、每條屋頂 | `DR01`、`DR01\|UR05`、`roof:DR01~DR13` |
| G3 | 每個 DR × 三構面 | `DR01:meaningfulness` |

- 每類項目的檢查要點寫在 `prompts/tasks.md` 的 semantic_qc 段落。prompt 標籤是 `quality_checker/semantic_qc@v4+<hash>`，其他任務仍是 v3。
- QC 必須對每個項目回一個 `checklist_results`：`ok`、`finding` 或 `not_applicable`。
- 漏項、重複、未列的項目，或 `finding` 沒有對應的 finding，都算「覆蓋不完整」：
  - 紀錄狀態為 `incomplete`，Gate 視同未執行 QC（`SEMANTIC_QC_NOT_PERFORMED`）。
  - 由人決定是否 `retry-semantic-qc`；重做時會發新的任務封包（`review_run` 遞增）。

## 3. Q-3：變更影響審查與放行前完整審查
- **影響範圍**：同一 Gate 上，若較舊版本已有完整的全範圍審查，修訂後的新版本只審「變更項目＋受影響項目」。
  - G2：
    - DR 變更 → 該 DR 的所有格與屋頂；
    - 格變更 → 該 DR、同一 UR 欄的非零格、該 DR 的屋頂；
    - 屋頂變更 → 兩個 DR。
  - G1：UR 變更 → 共用 Evidence 的 UR。
  - G3：評分變更 → 同 DR 其他構面，以及所有 DR 的同一構面（錨點一致性）。
  - 各 Gate 都另加：基準審查中沒有判 `ok` 的項目。
  - 變更涵蓋全部項目，或沒有任何變更時，直接做全範圍審查。
- **放行前完整審查**：Gate 只能在「目前版本有自己的完整全範圍審查」時通過（`QualityChecker.qualifies_for_approval`）。
  - 影響範圍審查有 finding：先交人決定。
  - 影響範圍審查乾淨，或人已決定其 finding：立刻對同一版本做一次全範圍審查。
  - 全範圍審查是獨立的：看不到先前 QC 的結果或逐項結論，只帶人已明確接受的 finding（避免重提）與人的裁決。
- **0.4.5 以前的 QC 紀錄**（沒有逐項清單）不能當放行前審查。它若還有未決 finding，照舊交人決定；決定後，放行前會再跑一次 v4 全範圍審查，可能出現新的 finding。

## 4. 逐輪追蹤與負擔（`qc-rounds`，唯讀）
```powershell
python -B -m smpf_mas qc-rounds <run_dir> [--gate G2|all] [--out DIR]   # 寫 QC_rounds_<G>.md/.json
python -B -m smpf_mas issue-groups <run_dir> [--out DIR]               # Q-1 分組（任一 Gate 的開啟請求）
```
一輪＝一次 Gate 檢核（`gate/<G>/report` 的一個版本）。

**finding 的同一性**：
- 確定性議題：（代碼、主體）。
- 語意 QC：（代碼、主體、引用 Evidence ID）。

這是確定性的近似判斷，不代表兩則意思相同。

**開啟中議題的狀態**：

| 狀態 | 定義 |
|---|---|
| 新增 | 本 Gate 前幾輪沒出現過 |
| 延續 | 上一輪同一個 issue 仍開啟 |
| 重新開啟 | 先前被人接受；接受綁定的內容改變後，又出現 |
| 重複 | 先前已解決（修訂、排除、未再提出）但未經接受，又出現 |

**解決去向**（到下一輪為止）：人工接受、修訂後消失、人工補輸入、排除、未再提出、仍開啟、待決。

**類別**：

| 類別 | 定義 |
|---|---|
| 阻擋 | 不可接受，只有改內容或補輸入能解決 |
| 建議性 | 語意 QC finding，人可接受 |
| 其他待覆核 | 其餘人可接受的議題 |

三類都會擋住 Gate，直到人處理。

**首輪覆蓋（代理指標）**：
- 首輪覆蓋率＝首輪 finding ÷（首輪 finding＋潛伏 finding）。
- 潛伏 finding：之後才首次出現，但主體內容與首輪審查版本完全相同的 finding，也就是首輪本可提出的。
- 有 v4 清單時，另列清單的應檢、已檢與缺項。

**負擔**：每輪呈現給人的待決項目、不同主體數、人工決定紀錄筆數、該版本的 QC 次數與範圍。

## 5. Q-1：分組（報告層）
- G2 報告第 1A 節，以及 `issue-groups` 指令，依共同的 DR、UR 或 Evidence ID 把相關議題放在一起。
- 每個議題保留自己的 issue ID，逐項決定。
- 另列三項，都只供定位：
  - 決定歷程：同一 finding 的逐輪路徑與先前的 issue ID；
  - 重新開啟預告：修訂某 DR 會讓哪些已接受項目重新開啟；
  - 同欄掃描：同一 UR 欄的其他非零格。

## 6. qc-checklist-2（prompt v5，引擎 0.4.8，RD-QCA-20261111）

- **項目不變**：項目、item ID、finding 代碼、輸出結構都和 checklist-1 相同。以前的 v4 紀錄照樣可以作為放行前審查，Gate 規則不變。
- **新增檢查**：每次審查（完整與部分範圍，含首輪）都要檢查下列文字點名的具體元素：
  - DR 條文與驗證條款、屋頂理由、UR 文字（G1）、SOC 理由（G3）；
  - 具體元素指畫面、頁面、卡片、按鈕等介面元素，通知、首頁、設定頁等入口，以及暫停、恢復時間等狀態或模式。
- **每個點名的元素必須符合以下其一**：
  - 有所引證據支持；
  - 標為暫定設計假設，且有驗證方式；
  - 取自已聲明依賴的另一個 DR。
- **不符合時的回報代碼**：
  - 一般用 `EVIDENCE_DOES_NOT_SUPPORT`；
  - 已標示但無法驗證，用 `VAGUE_REQUIREMENT`；
  - G1 用 `SOLUTION_AS_NEED`；
  - G3 用 `SOC_RATIONALE_WEAK`。
- **`attention` 提示**：
  - 引擎依固定詞表在逐項清單中加上提示，列出點名這類元素的子句，以及文字中是否已有假設標示（`qc_scope.design_detail_hints`）。
  - 提示不是 finding，也不決定任何事；沒有提示的項目仍可能有 finding。
- **首輪評估**：見 `docs/QC_CONSISTENCY_20261111.md` §7。
