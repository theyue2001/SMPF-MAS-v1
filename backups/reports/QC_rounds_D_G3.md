# G3 逐輪 finding 追蹤 — SYN_D_ACTIVITY_COMPLETE_V2

唯讀統計（RD-Q3-20261109）：不改任何內容、不豁免任何 finding。定義見 docs/QC_ROUNDS.md。

| 輪 | 檢核次 | 結果 | 審查版本 | 新增 | 延續 | 重新開啟 | 重複 | 阻擋 | 建議性 | 其他待覆核 | 已接受（保留） | 下一輪前解決 | 人工決定筆數 | QC 次數（範圍） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `blocked` | stage3/soc v1 | 18 | 0 | 0 | 0 | 9 | 3 | 6 | 0 | 修訂後消失 7 | 1 | 1（pre-0.4.5） |
| 2 | 2 | `blocked` | stage3/soc v2 | 6 | 11 | 0 | 0 | 7 | 2 | 8 | 0 | 人工接受 2 | 1 | 1（pre-0.4.5） |
| 3 | 3 | `blocked` | stage3/soc v2 | 0 | 15 | 0 | 0 | 7 | 2 | 6 | 2 | 人工補輸入 1 | 1 | 1（pre-0.4.5） |
| 4 | 4 | `escalate_to_human` | stage3/soc v2 | 0 | 14 | 0 | 0 | 6 | 2 | 6 | 2 | —（待決 14） | 0 | 1（pre-0.4.5） |

合計：4 輪；有人工決定的輪數 3；人工決定紀錄 3 筆；呈現給人的待決項目 64 項（新增 24、延續 40、重新開啟 0、重複 0）。

## 首輪覆蓋

- 首次完成的語意 QC：第 1 輪（stage3/soc v1），提出 3 項。
- 之後新增、但主體內容與首輪審查版本**完全相同**（首輪本可提出）：0 項。
- 之後新增、主體內容已改變：2 項；無法定位主體：0 項。
- 首輪覆蓋率（代理指標）＝首輪 ÷（首輪＋潛伏）：1.0

## 逐輪明細

### 第 1 輪（檢核第 1 次；請求 REQ-G3-20261109T092936-877cd4）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `2b8e806a4a029a98` | SOC_ABSTAIN | DR01 | 新增 | blocking | 修訂後消失 |
| `510df6d54000084f` | SOC_CANDIDATE_APPROVAL | DR02 | 新增 | review | 仍開啟 |
| `7b931b86e75d2795` | SOC_ABSTAIN | DR03 | 新增 | blocking | 修訂後消失 |
| `eed3f38b7804d57b` | SOC_ABSTAIN | DR04 | 新增 | blocking | 仍開啟 |
| `8a7751cc72f62d2c` | SOC_ABSTAIN | DR05 | 新增 | blocking | 仍開啟 |
| `1a348ec2b7705396` | SOC_ABSTAIN | DR06 | 新增 | blocking | 仍開啟 |
| `665f73f952d08b84` | SOC_ABSTAIN | DR07 | 新增 | blocking | 仍開啟 |
| `031c8bb2ac42b5a0` | SOC_ABSTAIN | DR08 | 新增 | blocking | 仍開啟 |
| `f5ba06f1bb47a1aa` | SOC_NEEDS_REVIEW | DR09 | 新增 | review | 修訂後消失 |
| `1b980b07ef502cbc` | SOC_CANDIDATE_APPROVAL | DR10 | 新增 | review | 仍開啟 |
| `7c1c5ec1f373df88` | SOC_NEEDS_REVIEW | DR11 | 新增 | review | 修訂後消失 |
| `da68ffcc7606529e` | SOC_ABSTAIN | DR12 | 新增 | blocking | 仍開啟 |
| `76b98b0d82216d48` | AGENT_REPORTED_CONFLICT | soc_evaluator | 新增 | review | 仍開啟 |
| `6a60191be6526176` | AGENT_REPORTED_CONFLICT | soc_evaluator | 新增 | review | 仍開啟 |
| `9b4a64a95ad8f13d` | SOC_WEIGHTS_NOT_APPROVED | soc_weights | 新增 | blocking | 仍開啟 |
| `8fb68bd5b0942ee4` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR02 | 新增 | advisory | 修訂後消失 |
| `28f486112e0c0a8f` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR10 | 新增 | advisory | 修訂後消失 |
| `0cd8a1d888c01c1a` | SEMANTIC_QC_OTHER | DR08 | 新增 | advisory | 修訂後消失 |

### 第 2 輪（檢核第 2 次；請求 REQ-G3-20261109T131615-1d2259）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `df449f98365c2a88` | SOC_NEEDS_REVIEW | DR01 | 新增 | review | 仍開啟 |
| `f5c355c605dbf47e` | SOC_CANDIDATE_APPROVAL | DR02 | 延續 | review | 仍開啟 |
| `ea6aa6f83eb932b7` | SOC_NEEDS_REVIEW | DR03 | 新增 | review | 仍開啟 |
| `70d024534701df9e` | SOC_ABSTAIN | DR04 | 延續 | blocking | 仍開啟 |
| `b012baaf5eced8fe` | SOC_ABSTAIN | DR05 | 延續 | blocking | 仍開啟 |
| `e0a98a2ca5def9d8` | SOC_ABSTAIN | DR06 | 延續 | blocking | 仍開啟 |
| `27fc46cc88f96066` | SOC_ABSTAIN | DR07 | 延續 | blocking | 仍開啟 |
| `9b50216bd055f68f` | SOC_ABSTAIN | DR08 | 延續 | blocking | 仍開啟 |
| `e93c751c52fee8fc` | SOC_CANDIDATE_APPROVAL | DR09 | 新增 | review | 仍開啟 |
| `1cbf7388521ecc2b` | SOC_CANDIDATE_APPROVAL | DR10 | 延續 | review | 仍開啟 |
| `ea3474919e146950` | SOC_CANDIDATE_APPROVAL | DR11 | 新增 | review | 仍開啟 |
| `4401fd6e2dd1419d` | SOC_ABSTAIN | DR12 | 延續 | blocking | 仍開啟 |
| `fa7b6806255aea02` | AGENT_REPORTED_CONFLICT | soc_evaluator | 延續 | review | 人工接受 |
| `656b16126903582a` | AGENT_REPORTED_CONFLICT | soc_evaluator | 延續 | review | 人工接受 |
| `9b4a64a95ad8f13d` | SOC_WEIGHTS_NOT_APPROVED | soc_weights | 延續 | blocking | 仍開啟 |
| `95afa424dfbcb549` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR01 | 新增 | advisory | 仍開啟 |
| `5fa18bcbe46b7704` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR09 | 新增 | advisory | 仍開啟 |

### 第 3 輪（檢核第 3 次；請求 REQ-G3-20261109T133221-147a52）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `df449f98365c2a88` | SOC_NEEDS_REVIEW | DR01 | 延續 | review | 仍開啟 |
| `f5c355c605dbf47e` | SOC_CANDIDATE_APPROVAL | DR02 | 延續 | review | 仍開啟 |
| `ea6aa6f83eb932b7` | SOC_NEEDS_REVIEW | DR03 | 延續 | review | 仍開啟 |
| `70d024534701df9e` | SOC_ABSTAIN | DR04 | 延續 | blocking | 仍開啟 |
| `b012baaf5eced8fe` | SOC_ABSTAIN | DR05 | 延續 | blocking | 仍開啟 |
| `e0a98a2ca5def9d8` | SOC_ABSTAIN | DR06 | 延續 | blocking | 仍開啟 |
| `27fc46cc88f96066` | SOC_ABSTAIN | DR07 | 延續 | blocking | 仍開啟 |
| `9b50216bd055f68f` | SOC_ABSTAIN | DR08 | 延續 | blocking | 仍開啟 |
| `e93c751c52fee8fc` | SOC_CANDIDATE_APPROVAL | DR09 | 延續 | review | 仍開啟 |
| `1cbf7388521ecc2b` | SOC_CANDIDATE_APPROVAL | DR10 | 延續 | review | 仍開啟 |
| `ea3474919e146950` | SOC_CANDIDATE_APPROVAL | DR11 | 延續 | review | 仍開啟 |
| `4401fd6e2dd1419d` | SOC_ABSTAIN | DR12 | 延續 | blocking | 仍開啟 |
| `fa7b6806255aea02` | AGENT_REPORTED_CONFLICT | soc_evaluator | 已接受（保留） | review | 人工接受 |
| `656b16126903582a` | AGENT_REPORTED_CONFLICT | soc_evaluator | 已接受（保留） | review | 人工接受 |
| `9b4a64a95ad8f13d` | SOC_WEIGHTS_NOT_APPROVED | soc_weights | 延續 | blocking | 人工補輸入 |
| `95afa424dfbcb549` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR01 | 延續 | advisory | 仍開啟 |
| `5fa18bcbe46b7704` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR09 | 延續 | advisory | 仍開啟 |

### 第 4 輪（檢核第 4 次；請求 REQ-G3-20261109T133228-6834a3）

| issue | 代碼 | 主體 | 狀態 | 類別 | 去向 |
|---|---|---|---|---|---|
| `df449f98365c2a88` | SOC_NEEDS_REVIEW | DR01 | 延續 | review | 待決 |
| `f5c355c605dbf47e` | SOC_CANDIDATE_APPROVAL | DR02 | 延續 | review | 待決 |
| `ea6aa6f83eb932b7` | SOC_NEEDS_REVIEW | DR03 | 延續 | review | 待決 |
| `70d024534701df9e` | SOC_ABSTAIN | DR04 | 延續 | blocking | 待決 |
| `b012baaf5eced8fe` | SOC_ABSTAIN | DR05 | 延續 | blocking | 待決 |
| `e0a98a2ca5def9d8` | SOC_ABSTAIN | DR06 | 延續 | blocking | 待決 |
| `27fc46cc88f96066` | SOC_ABSTAIN | DR07 | 延續 | blocking | 待決 |
| `9b50216bd055f68f` | SOC_ABSTAIN | DR08 | 延續 | blocking | 待決 |
| `e93c751c52fee8fc` | SOC_CANDIDATE_APPROVAL | DR09 | 延續 | review | 待決 |
| `1cbf7388521ecc2b` | SOC_CANDIDATE_APPROVAL | DR10 | 延續 | review | 待決 |
| `ea3474919e146950` | SOC_CANDIDATE_APPROVAL | DR11 | 延續 | review | 待決 |
| `4401fd6e2dd1419d` | SOC_ABSTAIN | DR12 | 延續 | blocking | 待決 |
| `fa7b6806255aea02` | AGENT_REPORTED_CONFLICT | soc_evaluator | 已接受（保留） | review | 人工接受 |
| `656b16126903582a` | AGENT_REPORTED_CONFLICT | soc_evaluator | 已接受（保留） | review | 人工接受 |
| `95afa424dfbcb549` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR01 | 延續 | advisory | 待決 |
| `5fa18bcbe46b7704` | SEMANTIC_QC_SOC_RATIONALE_WEAK | DR09 | 延續 | advisory | 待決 |
