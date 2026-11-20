# G1 逐輪 finding 追蹤 — SYN_C_SLEEP_COMPLETE_V2

唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。

| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `escalate_to_human` | stage1/needs v1 | 18 | 0 | 0 | 0 | 0 | 4 | 14 | 0 | 修訂後消失 18 | 3 | 1（pre-0.4.5） |
| 2 | 2 | `escalate_to_human` | stage1/needs v2 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 未再提出 1 | 0 | 3（pre-0.4.5、pre-0.4.5、pre-0.4.5） |
| 3 | 3 | `escalate_to_human` | stage1/needs v2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 修訂後消失 1 | 2 | 3（pre-0.4.5、pre-0.4.5、pre-0.4.5） |
| 4 | 4 | `pass` | stage1/needs v3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — | 0 | 1（pre-0.4.5） |

合計：4 輪；有人工決定的輪數 2；人工決定紀錄 5 筆；呈現給人的待決項目 20 項（新增 20、延續 0、重新開啟 0、重複 0）。

## 首輪覆蓋

- 首次完成的語意 QC：第 1 輪（stage1/needs v1），提出 4 項。
- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：0 項。
- 之後新增、主體內容已改變：0 項；無法定位主體：1 項。
- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：1.0

## 逐輪明細

### 第 1 輪（檢核第 1 次；請求 REQ-G1-20261109T054121-d5ad67、REQ-G1ADJ-20261109T060231-7ae747）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `88101de098e4baae` | NEED_NEEDS_REVIEW | UR05 | 新增 | review | 修訂後消失 |
| `80f952f71d16dc8a` | NEED_NEEDS_REVIEW | UR06 | 新增 | review | 修訂後消失 |
| `925c775111f859cf` | NEED_NEEDS_REVIEW | UR07 | 新增 | review | 修訂後消失 |
| `6c55900b9ec90fb6` | NEED_NEEDS_REVIEW | UR08 | 新增 | review | 修訂後消失 |
| `9a2af2fc140a5716` | NEED_NEEDS_REVIEW | UR09 | 新增 | review | 修訂後消失 |
| `8daab5f451ad38af` | NEED_NEEDS_REVIEW | UR10 | 新增 | review | 修訂後消失 |
| `bafc3cae498d0b39` | NEED_NEEDS_REVIEW | UR11 | 新增 | review | 修訂後消失 |
| `05d2d45b7578df4c` | AGENT_REPORTED_CONFLICT | need_structurer | 新增 | review | 修訂後消失 |
| `45b8f6f425fcd773` | AGENT_REPORTED_CONFLICT | need_structurer | 新增 | review | 修訂後消失 |
| `9c5808d25d1a8bdf` | CLASSIFICATION_UNSTABLE | UR02 | 新增 | review | 修訂後消失 |
| `14b8a902b2744e6f` | CLASSIFICATION_UNSTABLE | UR04 | 新增 | review | 修訂後消失 |
| `21bc4443c5c21254` | CLASSIFICATION_UNSTABLE | UR07 | 新增 | review | 修訂後消失 |
| `09d66810b5a44f2c` | CLASSIFICATION_UNSTABLE | UR09 | 新增 | review | 修訂後消失 |
| `9bbb72eec07f6f2d` | CLASSIFICATION_UNSTABLE | UR11 | 新增 | review | 修訂後消失 |
| `fbd52f337bcba362` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | UR03 | 新增 | advisory | 修訂後消失 |
| `699a472cb05296b4` | SEMANTIC_QC_CLASSIFICATION_DOUBT | UR05 | 新增 | advisory | 修訂後消失 |
| `fc4c410de16682a1` | SEMANTIC_QC_CLASSIFICATION_DOUBT | UR09 | 新增 | advisory | 修訂後消失 |
| `e88bed29892f5308` | SEMANTIC_QC_CLASSIFICATION_DOUBT | UR11 | 新增 | advisory | 修訂後消失 |

### 第 2 輪（檢核第 2 次；請求 REQ-G1-20261109T065351-0152b6）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `425879f3077d30eb` | SEMANTIC_QC_NOT_PERFORMED | semantic_qc | 新增 | review | 未再提出 |

### 第 3 輪（檢核第 3 次；請求 REQ-G1-20261109T065844-8d83d9、REQ-G1ADJ-20261109T070426-60ac10）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `50246f7e08dc1354` | SEMANTIC_QC_CLASSIFICATION_DOUBT | UR13 | 新增 | advisory | 修訂後消失 |
