# 系統完成度與 C／D／E 剩餘決定（R51，2026-11-12）

性質：唯讀盤點。沒有改 live C／D／E、引擎、SOP、公式、Gate；沒有 LLM、沒有 commit／push。

## 1. 工程狀態
- 全套 380 測試：單獨執行各模組全過（匯出 10、UI 6、qc_rounds／backup_runs／integration_fixes 15）。`unittest discover -s tests` 全跑時出現 3 個 import 錯誤（路徑問題，非程式缺陷）與 1 次 UI 失敗（同時另一 session 正在改 UI 檔，單獨重跑通過）。
- 正式交付檔（`SMPF_Quality_House.pdf`、`SMPF_Results.xlsx`）：以合成 fixture（SYN_G34_GARDEN，TEST ONLY 決策）完整跑 G4 後匯出成功，PDF 主頁 1 頁／共 3 頁（A3 橫式），xlsx 通過 pycel 重算測試。樣本：`C:\Users\YueLiao\AppData\Local\Temp\claude\9905ed52388a956f\bd945584-2c46-49e1-8e0b-4e5f0d04d4a3\scratchpad\sample_export\final\`。這是工程驗證，不是研究交付。
- 未提交變更：intake pipeline／UI（另一 session 進行中）、SOC T4-R2（smpf-mas-46 進行中）。

## 2. Live runs（皆由 session 1fa9be18 claim，其他 session 的寫入指令被引擎拒絕）
| 案 | 狀態（log 最後寫入） | 擋住的原因 |
|---|---|---|
| C | G2 已通過；G3 att.1 blocked（2026-11-11 07:41Z，log 653） | 13 個 DR 的 SOC 都不完整，S_j 無法計算；SOC 權重未核准 |
| D | G3 暫停（05:49Z，log 194） | 6 個 Me 棄權格；explicitly_not_evaluate 需完整 G2 重做並使 29 筆 SOC 人工評分作廢 |
| E | G2 att.3（05:49Z，log 69） | UR02/06/07/08 的 importance 與 E-3 值未給（只有研究者能給；不得補造） |

三案自 11-11 起沒有新動作。

## 3. 研究者必須決定的項目（我不代決）
C（詳見 1fa9be18 scratchpad `acceptance/round33_C_G3_decision_table.md`）：
- H1 SOC 權重（三構面，和為 1；沿用 D 的 W1 等權重須明確授權並標 TEST ONLY）。
- H2 27 個空格：路徑 A＝停在 G3（與 D 同為「證據不足，合法停止」）；或逐格給人工值。
- H3 六個被 QC 質疑的格；H4 五個無質疑候選的核准；H5 DR01／DR03／DR05 優先規則（建議接受為已知限制）。

D：Q-b 路徑 A（暫停）已記錄；若要往前，需決定六個 Me 格（DR04–08、DR12）與 DR01 Me 的人工評分，或走完整 G2 重做。

E：UR02、UR06、UR07、UR08 的 importance；E-3 值；之後才能跑 G2 revision。

## 4. 合法的「做完」定義
G3 的設計允許「證據不足即停止」。若研究者選 C 路徑 A、D 暫停，這兩案的正式結論就是停在 G3，不產生 G4 決策與正式 PDF／xlsx。只有 E 補齊 importance 後才可能走到 G3，之後仍受同類 SOC 空格限制。

## 5. 研究者確認（2026-11-12，本 session 收到）
1. C 的 G3＝(a)：維持「SOC 評分證據不足，合法停止」；不補造評分；不進入 G4。**尚未記錄到 run**（C 由 1fa9be18 持有；見 3）。
2. E 的 importance：依原始使用者研究與實際評分資料；不採任意固定曲線；缺依據者標「待補」，不填值。
3. C、D 所有權維持原狀；不 claim、不轉移；待合法持有人確認後繼續。
4. 保留任務 1、2 的 TEST ONLY 成果（PDF、xlsx、測試紀錄）。
5. 未經確認，不修改 C、D、E 的既有設定。

### E importance 的現有依據（唯讀核對）
- 案例檔 `need_importance` 只有 CL01–CL10 的「虛構 1–5 問卷，n=8 中位數」（rater_role＝synthetic survey），沒有題目、等級定義、進位規則。
- 已確認沿用（E-1.0）：UR01、03、04、05、09、10。
- 待補（CL 與 UR 對象不同，沿用需研究者確認，否則標待補）：UR02（CL02＝3，對象差「代表什麼程度」）、UR08（CL08＝3，對象差「趨勢對逐次」）、UR06（CL06 含 E26，UR06 只引 E12）、UR07（CL07 不含 E26，UR07 引 E26）。UR06、UR07 無可沿用的 CL 值，只能待補。
