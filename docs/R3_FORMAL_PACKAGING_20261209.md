# 正式套件放行（RD-R3-FORMAL-PACKAGING-20261209）

引擎 0.30.0 之上的一次受控變更（分支 `closeout/formal-packaging-20261209`）。依研究者 2026-12-09 的明確指示（選項 A）。

## 為什麼要改
`isolation build --formal` 原本對**任何**案例一律拒絕；真實案例唯一的路徑是「受限真實案例放行」，但它要求設定檔為 DEVELOPMENT、案例須登記為開發案例。這兩者和「正式案例從未用於開發」（D09）互相矛盾，所以正式 A/B1 套件在引擎上無法建立。

## 改了什麼
在既有的受限放行閘門（`smpf_mas/isolation/real_case_approval.py`）加一個 `formal` 變體，其餘機制（核准紀錄複製進套件、撤銷與到期檢查、驗證、配對檢查）全部沿用：

| 檢查 | DEVELOPMENT（不變） | FORMAL（新） |
|---|---|---|
| RC-1 | `--formal` 拒絕 | 合成案例仍拒絕；真實案例交由下列閘門判斷；**核准檔隨版本仍是空的，預設一律拒絕** |
| RC-3 設定檔 | `evaluation_mode == DEVELOPMENT`，無 `formal_evaluation` | 完整簽署的 FORMAL 設定：`evaluation_mode FORMAL`、`formal_evaluation true`、`technical_freeze` 已記錄、`rules_r3.config_problems` 無問題、引擎建立 FORMAL run 時的 `_check_formal_config`（frozen、非合成、人類核准的 SOC 權重）全過 |
| RC-4 登記 | 必須在開發案例登記 | **不得**在開發案例登記（D09），且指紋重疊檢查須為 `NO_OVERLAP_FOUND` |
| RC-5 核准 | scope DEVELOPMENT、`not_formal` true | scope `evaluation_mode` FORMAL、`not_formal` false、`never_used_in_development` true、`baseline_seal_sha256`（共同需求基準的雜湊，檔案本身不讀）、其餘同（researcher 角色、具名、逐字授權原話與雜湊、`answers_ref`、未過期未撤銷） |
| RC-6 來源鏈 | `derived_from` 或 `intake_provenance` | 同左；另外，**未經 intake 工具、由本機轉出的案例檔**可用核准自帶的 `provenance {kind: researcher_confirmed_conversion, source_file_sha256}`，核准本身已綁定案例檔位元組雜湊與證據則數 |
| RC-7～RC-10 | 三個授權旗標與 `verified_by`、輸入雜湊、核准已提交且 git 工作樹乾淨、標示檢查 | 不變 |

DEVELOPMENT 的建置不接受 FORMAL 核准項，FORMAL 的建置不接受 DEVELOPMENT 核准項。FORMAL 套件的狀態為 `FORMAL_PACKAGE_NOT_SIGNED_OFF`，`formal_evaluation` 為 true；**研究者對 manifest 的簽核與 `formal_start_authorized` 仍須由人另行完成**，`verify-pair` 與凍結草稿照舊列為未確認。

## 沒有改的
公式、量表、權重、排序政策、Gate、QC、項目雜湊與候選規則；核准檔 `configs/isolation/restricted_real_case_approvals.v1.json` 仍是空的（本變更不放行任何案例）；A/B1 依序執行（T16-3）。

## 研究者要做的（引擎不替它做）
核准項寫入 `restricted_real_case_approvals.v1.json` 並提交進 git，之後才能 `isolation build --formal --approval-id <id> --config <簽署的 FORMAL 設定>`。欄位見 `tests/test_formal_packaging.py` 的 `formal_entry`。

## 測試
`tests/test_formal_packaging.py`（13 項，全為合成夾具）：正向建置與驗證、DEVELOPMENT 路徑不變、空核准檔、合成案例拒絕、設定檔各缺項、案例在開發登記、核准項各缺項、來源鏈、授權旗標、位元組與 git 狀態、DEVELOPMENT／FORMAL 互斥、建置後撤銷。既有 `tests/test_isolation_real_case.py` 的 RC-1 斷言隨語意更新。
