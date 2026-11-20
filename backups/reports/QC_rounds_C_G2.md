# G2 逐輪 finding 追蹤 — SYN_C_SLEEP_COMPLETE_V2

唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。

| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `blocked` | stage2/requirements v1 | 22 | 0 | 0 | 0 | 14 | 2 | 6 | 0 | 人工補輸入 13 | 1 | 1（pre-0.4.5） |
| 2 | 2 | `escalate_to_human` | stage2/requirements v1 | 0 | 9 | 0 | 0 | 1 | 2 | 6 | 0 | 人工接受 6 | 1 | 1（pre-0.4.5） |
| 3 | 3 | `escalate_to_human` | stage2/requirements v1 | 0 | 3 | 0 | 0 | 1 | 2 | 0 | 6 | 修訂後消失 3 | 1 | 1（pre-0.4.5） |
| 4 | 4 | `escalate_to_human` | stage2/requirements v2 | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 6 | 人工接受 1 | 1 | 1（pre-0.4.5） |
| 5 | 5 | `escalate_to_human` | stage2/requirements v2 | 0 | 4 | 0 | 0 | 0 | 4 | 0 | 7 | 修訂後消失 4 | 1 | 1（pre-0.4.5） |
| 6 | 6 | `escalate_to_human` | stage2/requirements v3 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 6 | 修訂後消失 3 | 1 | 1（pre-0.4.5） |
| 7 | 7 | `escalate_to_human` | stage2/requirements v4 | 3 | 0 | 1 | 0 | 0 | 3 | 1 | 5 | 人工接受 2 | 1 | 1（pre-0.4.5） |
| 8 | 8 | `escalate_to_human` | stage2/requirements v4 | 0 | 2 | 0 | 0 | 0 | 2 | 0 | 7 | 修訂後消失 2 | 1 | 1（pre-0.4.5） |
| 9 | 9 | `escalate_to_human` | stage2/requirements v5 | 1 | 0 | 1 | 0 | 0 | 1 | 1 | 5 | 人工接受 1 | 1 | 1（pre-0.4.5） |
| 10 | 10 | `escalate_to_human` | stage2/requirements v5 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 6 | 修訂後消失 1 | 1 | 1（pre-0.4.5） |
| 11 | 11 | `escalate_to_human` | stage2/requirements v6 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 6 | —（待決 2） | 0 | 1（pre-0.4.5） |

合計：11 輪；有人工決定的輪數 10；人工決定紀錄 10 筆；呈現給人的待決項目 57 項（新增 36、延續 19、重新開啟 2、重複 0）。

## 首輪覆蓋

- 首次完成的語意 QC：第 1 輪（stage2/requirements v1），提出 2 項。
- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：11 項。
- 之後新增、主體內容已改變：3 項；無法定位主體：0 項。
- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：0.154
  - 潛伏：第 4 輪 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT` DR13（`578d22be77684c27`）
  - 潛伏：第 4 輪 `SEMANTIC_QC_RELATION_DOUBT` DR02（`6a0d9ac4c521a3af`）
  - 潛伏：第 4 輪 `SEMANTIC_QC_VAGUE_REQUIREMENT` DR04（`c3efc783499be477`）
  - 潛伏：第 4 輪 `SEMANTIC_QC_OTHER` DR12（`11398c5c8ed4f6da`）
  - 潛伏：第 6 輪 `SEMANTIC_QC_RELATION_DOUBT` DR05（`33ad5fe7d4af36dc`）
  - 潛伏：第 6 輪 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT` roof:DR01~DR13（`ea3aeb2fb90cf3a8`）
  - 潛伏：第 6 輪 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT` roof:DR02~DR13（`291650ce38d7f90f`）
  - 潛伏：第 7 輪 `SEMANTIC_QC_RELATION_DOUBT` DR13（`143d88eb34386d5d`）
  - 潛伏：第 7 輪 `SEMANTIC_QC_OTHER` DR13（`5d289d2df14139f2`）
  - 潛伏：第 9 輪 `SEMANTIC_QC_RELATION_DOUBT` DR09（`f56fc793dfdc642d`）
  - 潛伏：第 11 輪 `SEMANTIC_QC_OTHER` roof:DR06~DR07（`1cbc49224a6045e4`）

## 逐輪明細

### 第 1 輪（檢核第 1 次；請求 REQ-G2-20261109T072030-36c29d）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 新增 | review | 仍開啟 |
| `219fc6babf12e6ba` | RELATION_NOT_EVALUATED | DR10|UR05 | 新增 | blocking | 仍開啟 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 新增 | review | 仍開啟 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 新增 | review | 仍開啟 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 新增 | review | 仍開啟 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 新增 | review | 仍開啟 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 新增 | review | 仍開啟 |
| `5027cdb23538e9d9` | IMPORTANCE_MISSING | UR01 | 新增 | blocking | 人工補輸入 |
| `71360a41f6e84136` | IMPORTANCE_MISSING | UR02 | 新增 | blocking | 人工補輸入 |
| `96025d313bb23d03` | IMPORTANCE_MISSING | UR03 | 新增 | blocking | 人工補輸入 |
| `fdae1c7a66545412` | IMPORTANCE_MISSING | UR04 | 新增 | blocking | 人工補輸入 |
| `0d4def6689446114` | IMPORTANCE_MISSING | UR05 | 新增 | blocking | 人工補輸入 |
| `d84a36cdc8f3aaa8` | IMPORTANCE_MISSING | UR06 | 新增 | blocking | 人工補輸入 |
| `3af25b9822aec8bc` | IMPORTANCE_MISSING | UR07 | 新增 | blocking | 人工補輸入 |
| `57b51b3af2217452` | IMPORTANCE_MISSING | UR08 | 新增 | blocking | 人工補輸入 |
| `a69e095f6a2440b3` | IMPORTANCE_MISSING | UR09 | 新增 | blocking | 人工補輸入 |
| `67f626009365cd47` | IMPORTANCE_MISSING | UR10 | 新增 | blocking | 人工補輸入 |
| `60cd2e615c44d8bf` | IMPORTANCE_MISSING | UR11 | 新增 | blocking | 人工補輸入 |
| `97cb7b238c5e3076` | IMPORTANCE_MISSING | UR12 | 新增 | blocking | 人工補輸入 |
| `e67b56efc162feee` | IMPORTANCE_MISSING | UR13 | 新增 | blocking | 人工補輸入 |
| `385098babdd33926` | SEMANTIC_QC_RELATION_DOUBT | DR01 | 新增 | advisory | 仍開啟 |
| `345d5037353aa60e` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | DR10 | 新增 | advisory | 仍開啟 |

### 第 2 輪（檢核第 2 次；請求 REQ-G2-20261109T081509-e3ef9a）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 延續 | review | 人工接受 |
| `219fc6babf12e6ba` | RELATION_NOT_EVALUATED | DR10|UR05 | 延續 | blocking | 仍開啟 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 延續 | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 延續 | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 延續 | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 延續 | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 延續 | review | 人工接受 |
| `385098babdd33926` | SEMANTIC_QC_RELATION_DOUBT | DR01 | 延續 | advisory | 仍開啟 |
| `345d5037353aa60e` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | DR10 | 延續 | advisory | 仍開啟 |

### 第 3 輪（檢核第 3 次；請求 REQ-G2-20261109T081536-210eb1）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `219fc6babf12e6ba` | RELATION_NOT_EVALUATED | DR10|UR05 | 延續 | blocking | 修訂後消失 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `385098babdd33926` | SEMANTIC_QC_RELATION_DOUBT | DR01 | 延續 | advisory | 修訂後消失 |
| `345d5037353aa60e` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | DR10 | 延續 | advisory | 修訂後消失 |

### 第 4 輪（檢核第 4 次；請求 REQ-G2-20261109T084759-dfc0ea）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `578d22be77684c27` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | DR13 | 新增 | advisory | 仍開啟 |
| `cdefdc83e7d3cc45` | SEMANTIC_QC_RELATION_DOUBT | DR01 | 新增 | advisory | 仍開啟 |
| `6a0d9ac4c521a3af` | SEMANTIC_QC_RELATION_DOUBT | DR02 | 新增 | advisory | 仍開啟 |
| `c3efc783499be477` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR04 | 新增 | advisory | 仍開啟 |
| `11398c5c8ed4f6da` | SEMANTIC_QC_OTHER | DR12 | 新增 | advisory | 人工接受 |

### 第 5 輪（檢核第 5 次；請求 REQ-G2-20261109T090548-e909fb）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `578d22be77684c27` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | DR13 | 延續 | advisory | 修訂後消失 |
| `cdefdc83e7d3cc45` | SEMANTIC_QC_RELATION_DOUBT | DR01 | 延續 | advisory | 修訂後消失 |
| `6a0d9ac4c521a3af` | SEMANTIC_QC_RELATION_DOUBT | DR02 | 延續 | advisory | 修訂後消失 |
| `c3efc783499be477` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR04 | 延續 | advisory | 修訂後消失 |
| `11398c5c8ed4f6da` | SEMANTIC_QC_OTHER | DR12 | 已接受（保留） | advisory | 人工接受 |

### 第 6 輪（檢核第 6 次；請求 REQ-G2-20261109T091019-851998）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `0677014363531701` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `33ad5fe7d4af36dc` | SEMANTIC_QC_RELATION_DOUBT | DR05 | 新增 | advisory | 修訂後消失 |
| `ea3aeb2fb90cf3a8` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR01~DR13 | 新增 | advisory | 修訂後消失 |
| `291650ce38d7f90f` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR02~DR13 | 新增 | advisory | 修訂後消失 |

### 第 7 輪（檢核第 7 次；請求 REQ-G2-20261109T092707-e8661c）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `b917e8522dc72be6` | REQUIREMENT_NEEDS_REVIEW | DR05 | 重新開啟 | review | 人工接受 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `dd16d773cbd13582` | SEMANTIC_QC_RELATION_DOUBT | DR04 | 新增 | advisory | 仍開啟 |
| `143d88eb34386d5d` | SEMANTIC_QC_RELATION_DOUBT | DR13 | 新增 | advisory | 仍開啟 |
| `5d289d2df14139f2` | SEMANTIC_QC_OTHER | DR13 | 新增 | advisory | 人工接受 |

### 第 8 輪（檢核第 8 次；請求 REQ-G2-20261109T130331-b1ba7f）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `b917e8522dc72be6` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `96e871d952ff1e0d` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `dd16d773cbd13582` | SEMANTIC_QC_RELATION_DOUBT | DR04 | 延續 | advisory | 修訂後消失 |
| `143d88eb34386d5d` | SEMANTIC_QC_RELATION_DOUBT | DR13 | 延續 | advisory | 修訂後消失 |
| `5d289d2df14139f2` | SEMANTIC_QC_OTHER | DR13 | 已接受（保留） | advisory | 人工接受 |

### 第 9 輪（檢核第 9 次；請求 REQ-G2-20261109T130903-95e9e7）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `b917e8522dc72be6` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `75e052a31835c27e` | REQUIREMENT_NEEDS_REVIEW | DR13 | 重新開啟 | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `f56fc793dfdc642d` | SEMANTIC_QC_RELATION_DOUBT | DR09 | 新增 | advisory | 仍開啟 |

### 第 10 輪（檢核第 10 次；請求 REQ-G2-20261109T133158-5d7ff1）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `b917e8522dc72be6` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `75e052a31835c27e` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `f56fc793dfdc642d` | SEMANTIC_QC_RELATION_DOUBT | DR09 | 延續 | advisory | 修訂後消失 |

### 第 11 輪（檢核第 11 次；請求 REQ-G2-20261109T133726-ad3ecf）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `b917e8522dc72be6` | REQUIREMENT_NEEDS_REVIEW | DR05 | 已接受（保留） | review | 人工接受 |
| `75e052a31835c27e` | REQUIREMENT_NEEDS_REVIEW | DR13 | 已接受（保留） | review | 人工接受 |
| `b01b541d26596a3a` | ROOF_NEEDS_REVIEW | roof:DR01~DR05 | 已接受（保留） | review | 人工接受 |
| `085a4a5caa367dda` | ROOF_NEEDS_REVIEW | roof:DR03~DR05 | 已接受（保留） | review | 人工接受 |
| `b126fd073ad07217` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `cbb326b2059337e7` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `f577ea8c5e1d4a12` | SEMANTIC_QC_RELATION_DOUBT | DR05 | 新增 | advisory | 待決 |
| `1cbc49224a6045e4` | SEMANTIC_QC_OTHER | roof:DR06~DR07 | 新增 | advisory | 待決 |
