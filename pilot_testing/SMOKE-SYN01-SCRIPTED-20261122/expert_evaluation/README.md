# 專家評估（尚未施測）

本資料夾只放**實際專家評估**的資料，系統與 Claude 不會填寫任何分數；`pilot collect` 也不會把這裡的內容併入客觀指標。

1. A 與 B1 都完成且 `pilot collect` 的公平檢查未拒絕後，以 `python -m smpf_mas eval blind-export --a <A run> --b1 <B1 run> --experts E01,E02 --seed <預註冊種子> --scheme <independent|balanced> --out expert_evaluation/blind_package` 產生盲評包（08/02）。
2. 專家回傳後以 `eval blind-import --key expert_evaluation/blind_package/researcher_only/blinding_key.json <records>` 匯入並解盲摘要。
3. `EXPERT_SCORES_PENDING.json` 是空白佔位檔；`pilot verify` 會回報它是否仍維持未填狀態。
