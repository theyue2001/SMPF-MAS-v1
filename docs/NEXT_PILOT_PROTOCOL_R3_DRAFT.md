# 下一次受控 pilot（R3）程序草案（DRAFT，待研究者確認；不執行）

性質：DEVELOPMENT。引擎 0.11.4（開發分支 `dev/rootcause-testg15-20261123`，需先合併或明確指定使用該分支的程式）。**這份文件不會啟動任何 pilot。**

## 前置
1. 研究者確認使用開發分支程式（新的程式指紋與輸入雜湊 `bb2ca87e…`，因為描述更正層會改變輸入描述）。
2. 同一份凍結設定檔，只由本 session 編排；派發前一律重讀 `pilot next`（R2 事故教訓）。
3. 至少 2 個 replicate（A、B1、B2 各 2），否則無法談穩定性或記憶消融。

## 審查者決定（模擬決定仍須標 `simulated_*`，不是研究者核准）
- **G1／G2 至少各走一次目標式修訂**（`request_revision` 加每個被選 UR／DR 的處置），讓 QC→修正→再檢查迴圈被測到；其餘發現才可豁免，且在理由逐項列出（P7）。
- **G2：專案限制型 DR**（`dr_type = project_constraint`，例如「免費使用」）用 `explicitly_not_evaluate` 排除，`exclusion_basis` 標設計範圍（P2(1)、P6）。排除是設計範圍決定，不是因為 SOC 不足。
- G3：棄權格仍用引擎登記的模擬機制（種子固定），所有含模擬格的 S／M／P 排序在報告標示為開發固定件；只有 QFD-only 排序可視為不含模擬值。
- 強制審查標籤（安全／隱私／無障礙）的模擬 `accept` 不算真人審查。

## 觀察項（報告必列）
各執行的 UR／DR 數、G1／G2 退回次數與原因、重派次數（預期情境分析不再重派）、`UR_SUPPORT_REPEATED_TEXT`、`OUTPUT_LANGUAGE_DIFFERS`、`psychological_support_only_in_non_emotion_urs`、SOC 棄權與意義感有評分比例。

## 不做
DEV2、正式評估案例、改公式或排序、替研究者填專家分數／權重／重要度。
