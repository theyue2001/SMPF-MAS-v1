# 提案：UR 子面向結構化欄位（Stage 1 → Stage 2 → G2）

日期：2026-11-19｜狀態：**研究者選擇選項 A，已以引擎 0.9.1 實作最小範圍（開發試行，規則尚未核准）**｜起因：研究者對 G1 草稿 v2 的第 4 點指示；實作依研究者對草稿 v3 的指示

## 0. 實作紀錄（引擎 0.9.1）

研究者指定的最小範圍有五項，都已實作：
- 子面向 ID；
- 描述；
- 支持證據 ID；
- direct／inferred／insufficient 支持類型；
- 每個子面向的 G2 覆蓋狀態。

| 提案項目 | 狀態 | 位置 |
|---|---|---|
| `ur_details[].sub_aspects`（第 2.1 節） | 已實作 | `smpf_mas/schemas/stage1_output.schema.json` |
| `context_only_evidence_ids`（第 2.1 節） | **未實作**：不在研究者列的最小範圍內 | — |
| 交接 `approved_needs()`（第 2.2 節） | 已實作 | `smpf_mas/views.py` |
| `coverage[].aspect_coverage`（第 2.3 節） | 已實作 | `smpf_mas/schemas/stage2_output.schema.json` |
| `relation_notes[].aspect_ids`（第 2.3 節） | **未實作**：不在最小範圍內 | — |
| G1 決定 `correct_details.sub_aspects`、split 部分的 `correct_details`（第 2.4 節） | 已實作 | `smpf_mas/adjudication.py` |
| G1 檢核 | 已實作，合併為 `UR_SUBASPECT_INVALID`（return） | `smpf_mas/rules_v0107.py` |
| G1 推論子面向提示 | 已實作，沿用 `UR_SUPPORT_INFERRED`（info） | 同上 |
| G2 檢核 | 已實作：`COVERAGE_ASPECT_MISSING`、`COVERAGE_ASPECT_INCONSISTENT`（return），`COVERAGE_ASPECT_GAP`（escalate）；未完整覆蓋的 UR，其 `COVERAGE_GAP` 逐項列出子面向 | 同上 |
| `RELATION_ASPECT_MISSING`、`RELATION_EVIDENCE_OFF_ASPECT`、`RELATION_CONTEXT_ONLY_EVIDENCE` | **未實作**：依賴上面兩個未實作欄位 | — |
| 有效覆蓋重算、目前完整性 | 已實作：逐子面向重算，任一子面向不是 full 時 UR 不會是 full | `smpf_mas/csi.py`、`smpf_mas/integrity.py` |
| 議題登錄關聯 | 已實作 | `smpf_mas/issue_registry.py` |
| 決策權限表 | 已登錄新代碼 | `configs/decision_authority.v1.json` |
| 提示詞 | 已更新，凍結段落不動；提示詞版本由雜湊自動區分 | `smpf_mas/prompts/rules_v0107.md` |
| 匯出（第 5 節第 6 項） | **未實作**：子面向目前出現在 G2 議題訊息與目前完整性中，還沒有出現在 Excel／PDF 的獨立欄位 | — |
| 測試 | 新增 24 項 | `tests/test_subaspects.py` |

UR18 的 S05-0008 因此仍要在 G2 人工確認。

以下第 1–7 節是原提案，保留作為對照。

目的：讓 G2 能對每個子面向分別判斷兩件事：
- 證據支持是 direct 還是推論；
- QFD 覆蓋程度。

同時讓「情境不明、只保留在紀錄中」的證據（例如 S05-0008）不被當成確認過的支持。

## 1. 現況（已檢查的程式與 Schema）

| 位置 | 現況 | 對子面向的影響 |
|---|---|---|
| `smpf_mas/schemas/stage1_output.schema.json` `needs[]` | 項目 schema 是開放的 `{"type": "object"}` | 可以加欄位，但需求文字、匯出與保真檢查都會讀它 |
| 同上 `ur_details[]` | 封閉：只有 `need_id`、`support_type`、`support_note`、`integration_note` | 支持類型只能以 UR 為單位；子面向只能寫在自由文字裡 |
| `smpf_mas/adjudication.py:49` `DETAIL_FIELDS` | 研究者只能逐字指定上面三個欄位 | G1 決定無法傳入結構化的子面向 |
| `smpf_mas/views.py:30` `approved_needs()` | 只回傳 `needs[]` 項目，不含 `ur_details` | **Stage 2 看不到 `support_note`、`integration_note`** |
| `smpf_mas/agents/domain.py:438` QFD 轉譯代理輸入 | `approved_needs` 加上精簡後的證據 | 子面向只能從需求文字推斷 |
| `smpf_mas/agents/quality.py:233` G2／G3 語意 QC 輸入 | `approved_needs` | 同上 |
| `smpf_mas/schemas/stage2_output.schema.json` `coverage[]` | 封閉：`need_id`、`status`、`supporting_requirement_ids`、`gap`、`disposition_proposal` | 覆蓋只能以 UR 為單位 |
| 同上 `relation_notes[]` | 封閉：`requirement_id`、`need_id`、`reason`、`evidence_ids` | 無法說明一個 UR×DR 關係回應的是哪個子面向 |
| `smpf_mas/rules_v0107.py:392–450` G2 確定性檢核 | 關係理由引用的證據只要屬於 UR 或 DR 就算合格；覆蓋逐 UR 檢查 | S05-0008 這類情境不明的證據也會被當成合格支持 |
| `smpf_mas/prompts/rules_csi.md:31` | 文字規則：只回應 UR 的一部分時，覆蓋為 `partial` | 只靠代理遵守，沒有確定性檢查 |
| `smpf_mas/integrity.py:243` | 目前完整性的覆蓋分類以 UR 為單位 | 紅黃標記無法指到子面向 |

結論：**目前 G2 沒有辦法以確定性的方式逐子面向檢查證據支持或覆蓋。** UR09、UR11、UR14 的子面向，以及 UR18 的情境不明證據，現在只存在於 `support_note`、`integration_note` 的文字中，而這些文字不會交給 Stage 2。

## 2. 最小必要欄位

### 2.1 Stage 1：`ur_details[]` 新增兩個選填欄位

```json
{
  "need_id": "UR09",
  "support_type": "direct",
  "support_note": "...",
  "integration_note": "...",
  "sub_aspects": [
    {"aspect_id": "UR09-A", "text": "完成小步驟的成就感與獎勵", "support_type": "direct",
     "evidence_ids": ["E-SRC-INT-S02-0015", "E-SRC-INT-S02-0016", "E-SRC-INT-S02-0017"]},
    {"aspect_id": "UR09-C", "text": "比較時不陷入自我懷疑", "support_type": "inferred",
     "evidence_ids": ["E-SRC-INT-S02-0005", "E-SRC-INT-S02-0008", "E-SRC-INT-S03-0014"]}
  ],
  "context_only_evidence_ids": []
}
```

- **`sub_aspects`**：只在一項 UR 有兩個以上、需要分別檢查的部分時填寫，由研究者決定或由需求結構化代理提出。
  - 每項只有四個欄位：`aspect_id`（格式 `URnn-X`）、`text`、`support_type`（direct／inferred／insufficient）、`evidence_ids`。
  - `evidence_ids` 必須是該 UR 證據的子集。
- **`context_only_evidence_ids`**：保留在 UR 紀錄中，但**不算作任何支持**的證據，例如 UR18 的 S05-0008。必須是該 UR 證據的子集。
- 這兩個欄位放在 `ur_details`，不放在 `needs[]`。`ur_details` 本來就是支持類型的紀錄；放在 `needs[]` 會牽動需求文字的保真檢查與各種匯出。

### 2.2 交接：`approved_needs()` 帶出子面向

`views.approved_needs()` 從已核准的 Stage 1 紀錄，把 `sub_aspects` 與 `context_only_evidence_ids` 附到對應的需求上。只改一個函式，QFD 轉譯代理、G2／G3 語意 QC 與匯出都會自動拿到。沒有子面向的 UR，資料內容不變。

### 2.3 Stage 2：兩個選填欄位

- **`coverage[].aspect_coverage`**：`[{aspect_id, status, supporting_requirement_ids, gap}]`。
  - UR 有子面向時必填。
  - `status` 沿用 full／partial／unaddressed／uncertain。
- **`relation_notes[].aspect_ids`**：這個 UR×DR 關係回應哪些子面向。UR 有子面向時必填。

### 2.4 G1 決定：研究者可以直接指定

`DETAIL_FIELDS` 加入 `sub_aspects` 與 `context_only_evidence_ids`。研究者在 `revise` 的 `correct_details` 中指定後，代理逐字寫入，用法和現有的三個欄位相同。

## 3. 新增的確定性檢核（只在欄位存在時啟動）

| Gate | 代碼 | 處理 | 條件 |
|---|---|---|---|
| G1-01／02 | `SUBASPECT_INVALID` | return | 少於 2 項；`aspect_id` 重複或前綴不是該 UR；證據不屬於該 UR；證據為空；`support_type` 不合法 |
| G1-02 | `SUBASPECT_EVIDENCE_UNASSIGNED` | return | 該 UR 有證據既不在任何子面向，也不在 `context_only_evidence_ids` |
| G1-01 | `SUBASPECT_SUPPORT_MISMATCH` | return | UR 標 direct，卻沒有任何子面向是 direct；或 UR 標 inferred，卻有子面向是 direct（UR 層級取最強的子面向） |
| G1-01 | `SUBASPECT_CONTEXT_ONLY_AS_SUPPORT` | return | 某個子面向的證據全部都是「只保留在紀錄中」的證據 |
| G1-01 | `UR_SUPPORT_INFERRED`（沿用） | info | 每個推論型子面向各列一筆，對象為 `URnn-X` |
| G2-03 | `COVERAGE_ASPECT_MISSING` | return | 子面向沒有對應的 `aspect_coverage`，或出現不存在的 `aspect_id` |
| G2-03 | `COVERAGE_ASPECT_INCONSISTENT` | return | UR 標 full，但有子面向不是 full；UR 標 unaddressed，但有子面向是 full 或 partial；子面向列出的支撐 DR，其關係理由沒有指向該子面向 |
| G2-03 | `COVERAGE_GAP`（沿用） | escalate | 每個未完整覆蓋的子面向各列一筆，由研究者決定處置 |
| G2-03 | `RELATION_ASPECT_MISSING` | return | UR 有子面向，但關係理由沒有填 `aspect_ids` |
| G2-03 | `RELATION_EVIDENCE_OFF_ASPECT` | escalate | 關係理由引用的證據，都不屬於它所指的子面向 |
| G2-03 | `RELATION_CONTEXT_ONLY_EVIDENCE` | escalate | 關係理由只引用「只保留在紀錄中」的證據，例如 UR18 只引用 S05-0008 |

目前完整性與議題登錄也要配合：
- `IC_UR_PARTIAL`、`IC_UR_UNADDRESSED` 可以指到 `URnn-X`；
- 議題登錄的對象內容要能辨識子面向，Excel／PDF 的紅黃標記才能落在子面向那一列。

## 4. 不改變的部分

- **公式與計算**：子面向沒有重要度，不進 QFD 矩陣，也不影響 h、Q、SOC 與三種排序。矩陣仍是 UR×DR。
- **UR 數量**：子面向不計入 UR 數量，也不影響 21–25 的試行審查。
- **架構**：七代理、四階段、G1–G4 與各大項都不變，也不新增代理。
- **資料包**：v0.10 資料包不動。
- **相容性**：欄位都是選填，沒有子面向的 Run 行為完全不變，既有測試不受影響。

## 5. 修改範圍（預估）

1. Schema：stage1 `ur_details` 與 stage2 `coverage`、`relation_notes`。
2. 交接：`views.approved_needs()`。
3. G1 決定：`adjudication.py` 的 `DETAIL_FIELDS` 與驗證。
4. 檢核：`rules_v0107.py` 的 G1、G2 檢核，以及 `integrity.py`、`issue_registry.py` 的對象處理。
5. 提示詞：`rules_v0107.md`（需求結構化代理）、`rules_csi.md`（QFD 轉譯代理），以及 G2 語意 QC 的檢查範圍。凍結段落不動，提示詞版本號遞增。
6. 匯出：UR 工作表列出子面向；覆蓋按子面向顯示並加上標記。
7. 測試：約 10 項，涵蓋每個新代碼、沒有子面向時行為不變，以及 S05-0008 只被引用時的情況。

## 6. 套用到本 Run（RUN-20261119T014433-72601b）的內容

這些內容依 G1 草稿 v3 整理。只有在提案核准、實作完成並通過測試後，才能放進 G1 決定。

| UR | 子面向 | support_type | evidence_ids（省略前綴 E-SRC-INT-） |
|---|---|---|---|
| UR09 | A 完成小步驟的成就感與獎勵 | direct | S02-0015、S02-0016、S02-0017 |
| | B 看見長期累積的進展而建立信心 | direct | S13-0018、S13-0024、S02-0018、S10-0021、S12-0018、S13-0013 |
| | C 與同儕或過去的自己比較時不陷入自我懷疑 | inferred | S02-0005、S02-0008、S03-0014 |
| UR11 | A 看見同學朋友的狀態、互動與分享進度 | direct | S07-0017、S07-0015、S07-0018、S02-0018 |
| | B 知道別人也在承受壓力而不覺得孤單 | inferred | S02-0021、S03-0021 |
| UR14 | A 建模與實體模型製作 | direct | S08-0015、S09-0015、S09-0017、S09-0018、S07-0014、S12-0003、S01-0014、S03-0008、S04-0014、S15-0014、S07-0022、S08-0018、S08-0014、S14-0003 |
| | B 渲染、場景修圖與展板排版 | direct | S09-0015、S04-0014、S14-0003 |
| UR18 | 不分子面向；`context_only_evidence_ids` = S05-0008 | direct | — |

UR24（睡眠與疲累）與 UR26（手腕痛）已拆成兩項，不需要子面向。

## 7. 需要研究者決定：本 Run 是否採用

| 選項 | 做法 | 優點 | 代價 |
|---|---|---|---|
| **A（建議）** | 先實作並測試（引擎 0.9.1）；把第 6 節的內容加入 G1 決定的 `correct_details`；再由研究者送出 | 本 Run 的 G2 可以逐子面向檢查，直接驗證這次的修改 | Run 進行中更換引擎與提示詞版本。執行紀錄會留下版本變更，但 Stage 1 第一次輸出與修訂版的版本不同 |
| B | 先依草稿 v3 送出 G1；欄位留給下一個 Run | 本 Run 只用一個版本，比較單純 | 本 Run 的 G2 仍只能靠需求文字，以及研究者對照第 6 節逐項人工檢查 |

注意：不能先送出 G1、等 G2 前才補欄位。G1 的修訂版一旦寫好，子面向就要再開一輪 Stage 1 修訂才能補進去。
