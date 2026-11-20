# B1：合成案例 F1 端到端（副本內，2026-11-12）

案例 SYN_F_LIBRARY_COMPLETE_V1，條件 B1，引擎 0.4.8（副本，僅多 authority.py、decision_package.py），真子代理（Claude Code，無 API）。人工關卡由腳本審核人（synthetic_test_reviewer／synthetic_script，TEST ONLY）輸入；SOC 權重 1/3 等權、α=β=0.5、最終方法 weighted_additive_step13（資料包 gate draft 所指的 Step 13 P），研究者 2026-11-12 授權。run：`runs_f1/SYN_F_LIBRARY_COMPLETE_V1/B1/RUN-20261112T071820-c325f9`。

| Gate | 檢核次數與結果 | 人工決定 |
|---|---|---|
| G1 | 2（escalate、pass） | 接受 15 項（皆可豁免） |
| G2 | 3（blocked［缺 k_i］、escalate、pass） | 輸入 k_i；接受 17 項 |
| G3 | 4（return［SOC 輸出缺 status，退回 1 次］、blocked［權重］、escalate、pass） | 輸入權重；接受 17 項 |
| G4 | 4（blocked［α／β］、escalate、escalate、pass） | 輸入 α／β、方法決定、接受強制覆核確認 |

- 8 筆人工決定（接受 4、輸入 4）；LLM 任務包 10（情境 1、結構化 2、轉譯 1、QC 4、SOC 2）；waiver 50 筆（人工逐 issue 接受）。
- 日誌雜湊鏈驗證通過；QFD／SOC 計算重放 10／10 相同；三排序同時保留；匯出 PDF 與 xlsx，xlsx 以 pycel 重算 66 個數值格與引擎值一致（11 個文字旗標格不比）。
- 重要度：結構化代理把 7 個線索拆成 11 個 UR，8 個 UR 無一對一評分。依研究者決定（TEST ONLY）拆分 UR 沿用母線索評分，記錄註明「測試限定、非 OD-5 規則」。這與 E 案的 OD-5 缺口同型。
- 觀察（工程）：G3 的語意 QC 先於確定性 schema 檢核執行，對 schema 無效的輸出白跑 1 次 QC。
- 所有決定為腳本輸入，這次驗證的是機制，不代表決定品質；不是研究驗證。
