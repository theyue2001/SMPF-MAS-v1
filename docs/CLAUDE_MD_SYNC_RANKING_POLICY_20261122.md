# 階段別排序政策：受保護檔案的建議修訂（RD-RANKING-STAGE-20261122）

以下檔案受保護（規格資料夾、`CLAUDE.md`、`README.md`、`DECISION_REGISTER.md`），我不能修改。這份文件列出與階段別排序政策不一致的文字與建議修訂，由研究者決定是否套用、何時套用。沒有任何項目已被修改。

| 檔案 | 現行文字（摘要） | 與政策的差異 | 建議修訂 |
|---|---|---|---|
| `CLAUDE.md`（禁止事項） | 「必須同時計算三種排序，由設計團隊選擇最終方法；不得替團隊選擇。」 | SMPF–MAS 試行與正式評估的最終排序為 M，設計團隊不再於 M 與 P 之間選擇 | 保留「三種全算」「不得替團隊選擇**其他**事項」；加：「SMPF–MAS 試行與正式評估：M 為主要且最終排序，P 為補充敏感度分析，QFD-only 為比較排序；歷史六組案例的原始主要排序為 P，不重算」 |
| `CLAUDE.md`（兩條實驗模式） | 「單一 LLM 和完整 SMPF–MAS 必須使用相同版本…」 | 無衝突 | 可加註 A、B1、B2 採同一核准方法 |
| `README.md` 第 39 行 | 「QFD-only、M、P 三種排序全保留；由設計團隊事後選擇最終排序方法」 | 同上 | 改寫為階段別政策（見 `docs/RANKING_POLICY_STAGE_SPECIFIC_20261122.md` 第 1 節） |
| `03_QFD_SOC_Scoring/01_計算公式與資料條件.md` 第 13 步 | 「設計團隊…從乘法式或加權加法式中選擇最後採用的方法」 | 同上 | 改為階段別：歷史 P、既定 SMPF 與 SMPF–MAS 評估 M；公式與正規化文字不動 |
| `08_Evaluation_Protocol/04_公平比較與記憶查詢消融.md` | 「正式實驗前…固定要比較的最終排序方法」；「四個正式案例」 | 方法已固定為 M；案例數量已改為未定 | 註明方法為 M；「四個」改為待定（見 `docs/PRE_PILOT_AUDIT_20261122.md` 第四節草案） |
| `08_Evaluation_Protocol/03_客觀指標與消融實驗.md` | 指標對三種排序並列 | 主要結果排序應為 M | 註明主要結果為 M，P 與 QFD-only 為次要（OD-22 其餘預註冊項目仍待決） |
| `DECISION_REGISTER.md` 待確認 #6 | 「共同預設排序模式…需於實驗前確定並凍結」 | 排序方法已確定；權重仍待核准 | 以增補檔的 RD-RANKING-STAGE-20261122 為準（原檔不改，增補檔已登錄） |
| `05_Workflow_and_Stage_Gates/stage_gates_v06_draft.json` G4 | 「Python program computes step13 P final ranking」 | v0.6 舊規則，與政策及 v0.7 以後衝突 | 標示為被取代，或移除該句 |
| `01_Project_Brief/SMPF_Quality_House_reference.png` | 「Final Design Requirement Ranking (by P_j)」「Weighted-Addition Final Score (P_j)」 | 最終列應為 M（SMPF–MAS 評估）；歷史六組圖可保留 P | 研究者提供更新的參考圖。引擎的 PDF 主頁標籤本來就依選定方法動態產生，不寫死 P；0.11.1 起正式評估設定下也標示 M 為主要 |
| `06_Data_Schemas_and_Evidence/schemas/prioritization_output.schema.json` | 列舉兩種方法 | 無需改列舉（歷史紀錄仍有效） | 僅可在說明文字加註政策 |

引擎已經做到的部分（不需等待這些文件修訂）：設定驗證、G4 決策與檢核、試行初始化、公平性檢查與報告標籤都已依政策執行（見 `docs/RANKING_POLICY_STAGE_SPECIFIC_20261122.md` 第 3 節）。
