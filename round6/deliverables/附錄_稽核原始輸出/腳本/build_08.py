from build_common import *
a21 = J("audit/a21_integrity.json"); a22 = J("audit/a22_a23.json"); a25 = J("audit/a25_outputs.json")
md = f"""# 交付 8：已驗證的軟體修正與測試（AUDIT 21–25）

> 規則：只自動修復**已確認的軟體缺陷（A）**與**明確授權的決定性不一致**；方法學與分析判斷只出提案。**沒有修改任何研究判斷、k、r、SOC、屋頂或 Gate 決定。**通過測試只證明軟體行為，**不證明方法學有效**。

## 1. 已確認並修復的缺陷（A 類）
| ID | 缺陷 | 位置 | 修復 | 驗證 |
|---|---|---|---|---|
| A-01 | 所有沙盒副本共用母執行 run_id（RUN-20261121T080323-802c96），匯出無法分辨是哪一輪／哪一個沙盒 | `exports/model.py`（新增 `execution_label`）、`pdf.py`／`pdf_v0108.py`／`decision_pages.py` 頁尾 | 匯出識別列與頁尾改用執行標籤（目錄名，含沙盒標記） | `test_every_sandbox_copy_has_its_own_execution_label`；a25 重驗：PDF 頁尾含執行標籤 |
| A-02 | 匯出把 **67 格 SIMULATED SOC 值標為「人工審查」**（把模擬當人工） | `exports/model.py`（`mark_simulated_provenance`、`simulated_dims`）、`xlsx.py`、`pdf.py` | 來源為模擬者一律標「模擬 SIMULATED（非研究結果）」，並加圖例 | `test_simulated_cell_is_never_a_human_review`；R5 重新匯出後 0 格誤標；export_check 通過 |
| A-03 | PDF 第 9 頁頁尾寫「手冊 v0.10.8」——那是建立時規則集，不是目前治理手冊 | `exports/model.py`（`manual_label`）、`pdf_v0108.py` | 顯示現行手冊標籤（v0.10.10-dev），並保留規則集名稱 | `test_manual_label_names_the_governing_manual`；a25：頁面手冊標籤一致 |
| A-04 | 「33／33 k 已審查」把 15 項研究者佔位規則 k=1 算進「證據審查」 | `rules_v01010.k_review_status`、`evaluation_mode.eligibility` | 分開計數：18 項證據導出已審查＋15 項佔位；佔位不計入 `researcher_review` | `test_placeholder_is_not_counted_as_an_evidence_review` |
| A-05 | 依模擬決定通過的 G3／G4 核准沒有旗標，可能被誤讀為真實核准 | `workflow.Coordinator._gate_decided_by_simulation` | 核准 payload 加 `simulated_decision: true` 與說明（向前有效；歷史記錄不改寫） | `test_simulated_decision_on_this_gate_marks_the_approval`、`test_simulated_waiver_marks_the_approval` |
| A-06 | 歷史「Gate 有效」與「G2 放行 BLOCKED」在匯出中並存卻未並排說明 | `xlsx_v0109.py`、`pdf_v0109.py` | 加入「G2 放行（R11）」列 | a25 重驗 |
| A-07 | 母執行 `memory.sqlite` 整檔雜湊會變（稽核式讀取會寫入 `access` 表），無法拿來證明「資料沒變」 | `sandbox.entries_fingerprint` | 新增只比對 entries 內容的指紋（讀取不改變） | `test_reads_change_the_file_hash_but_not_the_entries`；實測：234 筆 entries 指紋前後相同 |
| A-09 | 匯出的「議題治理分類」寫「**已驗證解決 228**」，但嚴格的 R09 生命週期是 VERIFIED_RESOLVED＝0（那 228 項只是 REVISION_APPLIED：已修訂且不再被偵測，尚無肯定的 QC 驗證紀錄） | `issue_registry.relabel_unverified`（新）、`LEGACY_VERIFIED_ZH` | 標籤改為「已修訂且不再被偵測（舊稱已驗證解決；依 R09 尚未達 VERIFIED_RESOLVED）」；**計數與類別鍵不變**；真正 VERIFIED_RESOLVED 的項目維持原標籤 | `test_unverified_closure_is_not_labelled_verified`；R5 重新匯出：Excel 該列已更正 |
| A-10 | 匯出說明列把事後更正寫成「**研究者決定 46 項操作，已驗證 46**」，但這 46 項全是**模擬覆核者（SIM-DEV-01）**決定；且「已驗證」是操作層（已套用＋重驗），易與議題 VERIFIED_RESOLVED 混淆 | `exports/annotate.corrections_text`（新） | 改為「0 項研究者決定、46 項模擬覆核者決定（SIMULATED，不是研究者授權）；操作已套用並通過重驗 46（不等於議題 VERIFIED_RESOLVED）」 | `test_simulated_correction_is_not_a_researcher_decision`；R5 重新匯出已更正 |
| A-08（自造並已修） | 我修 A-02 時在 `exports/model.py` 引入 `UnboundLocalError: _soc_reviews`（條件 A 路徑） | `exports/model.py` | 提前初始化 `_soc_reviews = {{}}` | 全套測試曾有 11 個錯誤（test_evaluation_blind），修後歸零 |

回歸測試：`tests/test_round6.py` 新增 15 項測試；改動的產品檔案共 13 個（`exports/model.py`、`xlsx.py`、`pdf.py`、`pdf_v0108.py`、`pdf_v0109.py`、`xlsx_v0109.py`、`decision_pages.py`、`annotate.py`、`workflow.py`、`rules_v01010.py`、`evaluation_mode.py`、`sandbox.py`、`issue_registry.py`；每檔變更很小）。

## 2. 沒有修復、改交研究者的項目（不是 A 類）
- 15 項佔位 k、k／r／屋頂／SOC 的所有提案（B／D／E 類）。
- 153 項 closure_unverified 的分類規則；G3 指紋是否涵蓋「假設證據欄位」的編輯（目前 DR 內容指紋涵蓋 DR 本文，但假設證據欄位更正是否須使 SOC 過期屬規則詮釋）。
- 歷史 G3 v1／G4 v1 的未標記核准（不改寫歷史；只在報告揭露）。
- PDF 各頁標題仍標示「功能起源版本」（v0.10.8、v0.10.9-dev）——屬沿革標記，不是現行手冊錯誤；是否統一由研究者決定（D 類，未修改）。

## 3. AUDIT 21：Schema 與狀態完整性
**43／43 項檢查通過**：唯一 ID、外鍵（UR／DR／證據／覆蓋／屋頂／強制審查標記／負面影響）、1056 對關係唯一完整無 null、屋頂 496 對唯一已篩、核准版本單調且具指紋、核准參照可解析、六種往返序列化、三個 JSON Schema 驗證、計算器對 null／缺漏／無效 k／無效 r／min=max／空集合／浮點 SOC／權重非 1 皆**拒絕**。
注意：4 列屋頂 `correlation=null`（DR05~DR31、DR06~DR31、DR07~DR31、DR09~DR30，狀態 needs_review）——**未評估≠0，行為正確**。

## 4. AUDIT 22：依賴重算（在副本中注入變更）
| 注入 | 結果 |
|---|---|
| k 變更（{a22['k_change']['target']}） | G1／G2／G3 current，**只有 G4 stale**（G3 保留，R13） |
| r 變更（{a22['r_change']['target']}） | 只有 G4 stale |
| DR 內容變更（{a22['dr_change']['target']}） | G3 stale（只 {a22['dr_change']['changed_items_G3']}），G4 invalid_dependency |
| SOC 單格變更 | 只影響該 DR 的 S |
| 重驗順序 | {a22['order_enforced']} |
| Claude 角色嘗試核准／缺少 run | 皆被拒 |

## 5. AUDIT 23：可重複性與異常輸入
- 同一份輸入連續三次 `verify-calc`：輸出雜湊完全相同。
- 300×200（60,000 格）矩陣 {a22['large_matrix']['seconds']} 秒完成。
- 異常輸入：null 關係、min=max、空集合、負 h、NaN、重複 DR、布林評分——**全數拒絕**。
- 篡改執行紀錄：**被偵測**。
- 直接從 SQLite 刪除 approved/G4 後匯出：仍只產出 DRAFT／部分內容（刻意不在威脅模型內，F／D 類）。

## 6. AUDIT 24：回歸測試
- 最新全套：見 §7（`python -m unittest discover -s tests -t .`）。
- 略過原因（5）：Windows MAX_PATH 測試 1 項（非 Windows）；R44 備份副本不可用 1 項；`pycel` 未安裝 3 項（Excel 公式重算測試）。**本機沒有 LibreOffice，無法重算 Excel 公式 → 該部分為 NOT_TESTABLE**；已改以快取的字面值比對 Excel 與執行資料（UR／DR 集合、k、1056 格矩陣、Q／S／M／P 與排序皆一致）。
- 測試只涵蓋軟體行為；**不能**推論 k、r、SOC、風險判斷的方法學有效性。

## 7. 不變量檢查（本輪結束時）
- 釘選計算模組 SHA-256 與 `PINNED_SHA256`（c2edfc6a…）**相符**。
- v0.10 套件（根 CLAUDE.md、00–08 資料夾、DECISION_REGISTER）**未被修改**（git status 無差異）。
- 沒有 commit、沒有 push。
- 正式母執行（B1/RUN-20261121T080323-802c96）仍停在 G3 awaiting_human；執行紀錄檔 SHA-256 24d35c6d…、run.json SHA-256 a82ca638…（本輪結束時再次核對） 與稽核起點相同。
"""
write("08_軟體修正與測試.md", md)
