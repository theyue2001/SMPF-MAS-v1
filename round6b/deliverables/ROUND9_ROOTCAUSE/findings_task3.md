# Task 3｜品質檢核一致性（唯讀調查；已由我逐項回查程式碼與執行紀錄）

| 項目 | 發生了什麼 | 根因（程式碼） | 分類 | 最小修正 | 已實作 |
|---|---|---|---|---|---|
| a. 代理標 7 個高影響衝突、引擎阻擋 0 | 「7 個」是 **QFD 轉譯稽核代理**自己標的 `high_impact`（B1′ 13 組中 7 組；B2 6 組中 2 組），不是品質檢核代理；品質檢核對 13 組中 11 組同意、2 組不確定。引擎的高影響只有「屋頂關係為強負相關」（`conflicts.py:132`）；B1′ 的 13 個屋頂配對全是弱負相關，所以 0 阻擋；B2 的 DR07~DR08 是強負相關，所以 1 阻擋，兩邊一致。 | `g2_audit.py` 組封包時把引擎的 `high_impact`、`state` 欄位剔除，提示卻寫「封包標示高影響」；代理無從得知引擎口徑，用的是語意判斷。 | 提示／結構缺陷＋方法決定（語意高影響是否升級阻擋） | 封包帶 `engine_high_impact`／`engine_state`；提示定義兩種旗標；合併結果加唯讀清單 `conflict_flag_gap` | **是**（不改阻擋規則） |
| b. UR20 的 k 爭議（現值 5、檢核提案 4） | 檢核代理在摘要寫「阻擋性問題」，但匯出沒有此阻擋。 | 檢核 verdict 結構只有 agree／disagree／uncertain，沒有嚴重度欄位；`importance` 類 verdict 沒有任何程式讀取去影響 G2 放行；k 的人工覆核觸發規則在 `importance.py` 明載未核定。 | 方法決定＋合法限制（證據只有稱讚現況） | 不改程式；研究者決定「檢核不同意 k」是否成為 G2 議題，以及「僅稱讚現況」是否一律棄權 | 否（需決定） |
| c. DR03 缺睡眠安全審查項 | 風險篩查把 DR03 判為 material，類別含 privacy、safety；強制審查表只有 privacy。B1′ 因此漏列 8 個類別（DR03 safety、DR04 security、DR05 security、DR12 other_significant、DR15 security、DR19 regulatory、DR22 safety、DR22 regulatory）；B2 漏列 4 個（DR18 security、DR19 accessibility、DR31 safety、DR31 regulatory）。（逐項由風險篩查與強制審查表比對得出。） | `mandatory_review.py`：動態風險只對「沒有歷史標籤的 DR」加列；且動態列只取 `cats[0]`。（`review_id` 是 `MR-<DR>`，一個 DR 一個覆核，這是設計；碰撞不是缺陷。） | **確認的軟體缺陷** | 把篩查的 material／serious 類別併入該 DR 的 `categories`，不新增列、不改 review_id 與主類別 | **是** |
| d. 「應該會」引文歸因 | **不是殘留缺陷**：該引文只在 G1 第 4 版情境摘要；第 4 版被 Gate 退回（執行紀錄 seq 62–63），第 5 版（最後放行）不含此引文。 | `attribution_audit.py` 只用「議題首次提出時的輸出版本」檢查，不看最新版本與 Gate 最新報告，所以把已修正的歷史議題標成「須更正」。引文守門本身運作正常。 | **確認的軟體（報告）缺陷**；我的 Round 8 報告因此寫錯 | 加狀態 `superseded_corrected_by_gate_return`（最新輸出已不含引文且 Gate 最新報告不再列該議題） | **是**；Round 8 報告已更正 |

## 查證方式與限制
- 調查分支代理無法寫檔，結論由其回報；我自行回查了 d（G1 各版本內容與 Gate 報告）、c（程式碼與 B1′／B2 的風險篩查對照）、a（封包建構與 `conflicts.py`）、b（verdict 結構與是否被放行邏輯讀取）。
- a 中「檢核代理對 13 組同意 11 組、不確定 2 組」來自調查代理回報，我沒有逐組重算。
