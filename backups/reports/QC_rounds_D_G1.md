# G1 逐輪 finding 追蹤 — SYN_D_ACTIVITY_COMPLETE_V2

唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。

| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `escalate_to_human` | stage1/needs v1 | 15 | 0 | 0 | 0 | 0 | 4 | 11 | 0 | 人工接受 1、修訂後消失 14 | 3 | 1（pre-0.4.5） |
| 2 | 2 | `escalate_to_human` | stage1/needs v2 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 未再提出 1 | 0 | 3（pre-0.4.5、pre-0.4.5、pre-0.4.5） |
| 3 | 3 | `escalate_to_human` | stage1/needs v2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 修訂後消失 1 | 2 | 3（pre-0.4.5、pre-0.4.5、pre-0.4.5） |
| 4 | 4 | `pass` | stage1/needs v3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | — | 0 | 1（pre-0.4.5） |

合計：4 輪；有人工決定的輪數 2；人工決定紀錄 5 筆；呈現給人的待決項目 17 項（新增 17、延續 0、重新開啟 0、重複 0）。

## 首輪覆蓋

- 首次完成的語意 QC：第 1 輪（stage1/needs v1），提出 4 項。
- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：0 項。
- 之後新增、主體內容已改變：1 項；無法定位主體：0 項。
- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：1.0

## 逐輪明細

### 第 1 輪（檢核第 1 次；請求 REQ-G1-20261109T054038-4a74bf、REQ-G1ADJ-20261109T060233-353069）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0ec4ff02d50dd990` | CONTEXT_ANALYSIS_NEEDS_REVIEW | stage1/context_analysis | 新增 | review | 人工接受 |
| `bc31a6a6760ef830` | AGENT_REPORTED_CONFLICT | context_analyst | 新增 | review | 修訂後消失 |
| `c41754eb6d57a3eb` | NEED_NEEDS_REVIEW | UR01 | 新增 | review | 修訂後消失 |
| `03448331ce137eb1` | NEED_NEEDS_REVIEW | UR05 | 新增 | review | 修訂後消失 |
| `3a00a1b6e1dd16a3` | NEED_NEEDS_REVIEW | UR06 | 新增 | review | 修訂後消失 |
| `7ace869df19993e4` | NEED_NEEDS_REVIEW | UR07 | 新增 | review | 修訂後消失 |
| `dce2bc9d084287a1` | NEED_NEEDS_REVIEW | UR09 | 新增 | review | 修訂後消失 |
| `2c9f407a32628243` | NEED_NEEDS_REVIEW | UR10 | 新增 | review | 修訂後消失 |
| `24516939d333fbcf` | NEED_NEEDS_REVIEW | UR11 | 新增 | review | 修訂後消失 |
| `dccf70166f6aae7e` | AGENT_REPORTED_CONFLICT | need_structurer | 新增 | review | 修訂後消失 |
| `c045475c025f32c5` | CLASSIFICATION_UNSTABLE | UR04 | 新增 | review | 修訂後消失 |
| `eb07379bf0122209` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | UR01 | 新增 | advisory | 修訂後消失 |
| `bc88a0e1970bf2a8` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | UR05 | 新增 | advisory | 修訂後消失 |
| `245fcb1f8039848b` | SEMANTIC_QC_SOLUTION_AS_NEED | UR07 | 新增 | advisory | 修訂後消失 |
| `42bc61d0baf9b0ba` | SEMANTIC_QC_COMPOUND_NEED | UR09 | 新增 | advisory | 修訂後消失 |

### 第 2 輪（檢核第 2 次；請求 REQ-G1-20261109T065353-40937b）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0ec4ff02d50dd990` | CONTEXT_ANALYSIS_NEEDS_REVIEW | stage1/context_analysis | 已接受（保留） | review | 人工接受 |
| `425879f3077d30eb` | SEMANTIC_QC_NOT_PERFORMED | semantic_qc | 新增 | review | 未再提出 |

### 第 3 輪（檢核第 3 次；請求 REQ-G1-20261109T065847-362eaf、REQ-G1ADJ-20261109T070429-e18294）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0ec4ff02d50dd990` | CONTEXT_ANALYSIS_NEEDS_REVIEW | stage1/context_analysis | 已接受（保留） | review | 人工接受 |
| `11932dc8ccd9a88b` | SEMANTIC_QC_OTHER | UR05 | 新增 | advisory | 修訂後消失 |

### 第 4 輪（檢核第 4 次；請求 —）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0ec4ff02d50dd990` | CONTEXT_ANALYSIS_NEEDS_REVIEW | stage1/context_analysis | 已接受（保留） | review | 人工接受 |
| `bc31a6a6760ef830` | AGENT_REPORTED_CONFLICT | context_analyst | 已接受（保留） | review | 人工接受 |
| `dccf70166f6aae7e` | AGENT_REPORTED_CONFLICT | need_structurer | 已接受（保留） | review | 人工接受 |
