# G2 逐輪 finding 追蹤 — SYN_D_ACTIVITY_COMPLETE_V2

唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。

| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `blocked` | stage2/requirements v1 | 22 | 0 | 0 | 0 | 11 | 1 | 10 | 0 | 人工補輸入 11 | 1 | 1（pre-0.4.5） |
| 2 | 2 | `escalate_to_human` | stage2/requirements v1 | 0 | 11 | 0 | 0 | 0 | 1 | 10 | 0 | 人工接受 10 | 1 | 1（pre-0.4.5） |
| 3 | 3 | `escalate_to_human` | stage2/requirements v1 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 10 | 修訂後消失 1 | 1 | 1（pre-0.4.5） |
| 4 | 4 | `escalate_to_human` | stage2/requirements v2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 修訂後消失 1 | 1 | 1（pre-0.4.5） |
| 5 | 5 | `escalate_to_human` | stage2/requirements v3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 10 | 人工接受 1 | 1 | 1（pre-0.4.5） |
| 6 | 6 | `pass` | stage2/requirements v3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 11 | — | 0 | 1（pre-0.4.5） |

合計：6 輪；有人工決定的輪數 5；人工決定紀錄 5 筆；呈現給人的待決項目 36 項（新增 24、延續 12、重新開啟 0、重複 0）。

## 首輪覆蓋

- 首次完成的語意 QC：第 1 輪（stage2/requirements v1），提出 1 項。
- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：0 項。
- 之後新增、主體內容已改變：1 項；無法定位主體：1 項。
- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：1.0

## 逐輪明細

### 第 1 輪（檢核第 1 次；請求 REQ-G2-20261109T071820-daf245）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 新增 | review | 仍開啟 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 新增 | review | 仍開啟 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 新增 | review | 仍開啟 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 新增 | review | 仍開啟 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 新增 | review | 仍開啟 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 新增 | review | 仍開啟 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 新增 | review | 仍開啟 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 新增 | review | 仍開啟 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 新增 | review | 仍開啟 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 新增 | review | 仍開啟 |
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
| `c3317acce8c28329` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR09 | 新增 | advisory | 仍開啟 |

### 第 2 輪（檢核第 2 次；請求 REQ-G2-20261109T081510-43cfcd）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 延續 | review | 人工接受 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 延續 | review | 人工接受 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 延續 | review | 人工接受 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 延續 | review | 人工接受 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 延續 | review | 人工接受 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 延續 | review | 人工接受 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 延續 | review | 人工接受 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 延續 | review | 人工接受 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 延續 | review | 人工接受 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 延續 | review | 人工接受 |
| `c3317acce8c28329` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR09 | 延續 | advisory | 仍開啟 |

### 第 3 輪（檢核第 3 次；請求 REQ-G2-20261109T081538-85fca0）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 已接受（保留） | review | 人工接受 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 已接受（保留） | review | 人工接受 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 已接受（保留） | review | 人工接受 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 已接受（保留） | review | 人工接受 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 已接受（保留） | review | 人工接受 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 已接受（保留） | review | 人工接受 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 已接受（保留） | review | 人工接受 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 已接受（保留） | review | 人工接受 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `c3317acce8c28329` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR09 | 延續 | advisory | 修訂後消失 |

### 第 4 輪（檢核第 4 次；請求 REQ-G2-20261109T084648-fe9516）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 已接受（保留） | review | 人工接受 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 已接受（保留） | review | 人工接受 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 已接受（保留） | review | 人工接受 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 已接受（保留） | review | 人工接受 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 已接受（保留） | review | 人工接受 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 已接受（保留） | review | 人工接受 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 已接受（保留） | review | 人工接受 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 已接受（保留） | review | 人工接受 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `5409977b381620a7` | SEMANTIC_QC_OTHER | DR09 | 新增 | advisory | 修訂後消失 |

### 第 5 輪（檢核第 5 次；請求 REQ-G2-20261109T091001-1273b8）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 已接受（保留） | review | 人工接受 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 已接受（保留） | review | 人工接受 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 已接受（保留） | review | 人工接受 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 已接受（保留） | review | 人工接受 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 已接受（保留） | review | 人工接受 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 已接受（保留） | review | 人工接受 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 已接受（保留） | review | 人工接受 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 已接受（保留） | review | 人工接受 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `28d6e6d3602a9d98` | SEMANTIC_QC_RELATION_DOUBT | roof:DR05~DR06 | 新增 | advisory | 人工接受 |

### 第 6 輪（檢核第 6 次；請求 —）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `65b8c8a004f2efa6` | REQUIREMENT_NEEDS_REVIEW | DR03 | 已接受（保留） | review | 人工接受 |
| `0b23a7b380141250` | REQUIREMENT_NEEDS_REVIEW | DR04 | 已接受（保留） | review | 人工接受 |
| `087428d9fcaa44b3` | REQUIREMENT_NEEDS_REVIEW | DR07 | 已接受（保留） | review | 人工接受 |
| `fb523a2459ec1c70` | REQUIREMENT_NEEDS_REVIEW | DR08 | 已接受（保留） | review | 人工接受 |
| `b780d550d5956c22` | REQUIREMENT_NEEDS_REVIEW | DR10 | 已接受（保留） | review | 人工接受 |
| `76e8b19e80079e2a` | REQUIREMENT_NEEDS_REVIEW | DR11 | 已接受（保留） | review | 人工接受 |
| `d7253ec8b9d01926` | ROOF_NEEDS_REVIEW | roof:DR05~DR07 | 已接受（保留） | review | 人工接受 |
| `f4e7f63e08d00e48` | ROOF_NEEDS_REVIEW | roof:DR07~DR08 | 已接受（保留） | review | 人工接受 |
| `3d6a6989181ab491` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `5a07f0e97fa20724` | AGENT_REPORTED_CONFLICT | qfd_translator | 已接受（保留） | review | 人工接受 |
| `28d6e6d3602a9d98` | SEMANTIC_QC_RELATION_DOUBT | roof:DR05~DR06 | 已接受（保留） | advisory | 人工接受 |
