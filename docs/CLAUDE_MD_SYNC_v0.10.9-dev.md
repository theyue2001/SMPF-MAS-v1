# CLAUDE.md 同步提案（v0.10.9-dev，待研究者決定是否併入）

根目錄 `CLAUDE.md` 是 v0.10 資料包檔案，不直接修改。以下段落是建議併入 `.claude/CLAUDE.md`（或研究者指定位置）的文字，**未經研究者同意不生效**。

---

## v0.10.9-dev 開發版（引擎 0.11.0，RD-V0109-20261122，尚待研究者核定）

- **評估模式**：建立 Run 時在設定寫 `evaluation_mode: "DEVELOPMENT"` 或 `"FORMAL"`，寫入後不變。試行沙盒一律是 DEVELOPMENT。未宣告的舊 Run 依正式模式最嚴格的規則判定，但不具正式資格。
- **開發模式（DEVELOPMENT）**：
  - 可用標示 SIMULATED 的模擬 SOC 值（`python -m smpf_mas simulate-soc`）。
  - 可用 `simulated_*` 角色的模擬開發決定，測試審查流程。
  - 技術流程完成不代表實證有效。輸出一律標 DEVELOPMENT（含模擬值時加 SIMULATED）。
- **正式模式（FORMAL）**：
  - 需 `formal_evaluation: true`。
  - SOC 來自受測者評分，依匯入原樣保存，缺值不補，多人時只能用已核准的彙總程序。
  - 模擬值與模擬決定在輸入、Gate 與計算三層都拒絕。
- **四項概念分開**：歷史 Gate 核准、目前版本有效性、開發技術流程完成、正式評估資格（依資料來源判定，改標籤無效）。
- **G2 稽核**（`python -m smpf_mas g2-audit facts|packets|ingest|show|to-prc`）：
  - QFD 轉譯代理與需求結構化代理提出提案，品質檢核代理獨立覆核。
  - 已核准值只能經記錄的決定，透過 `post-run-correction`（在副本上）變更。
- **依序重新驗證**：上游變更後，下游 Gate 標為過期，用 `python -m smpf_mas revalidate <run> --gate G3|G4` 依序重新驗證；歷史核准不涵蓋新內容。
- **衝突**：確認存在不等於解決。
- **強制審查**：確認清單不等於審查；只有實際具名覆核者的結果符合正式資格。
- 不得把模擬值或模擬決定呈現為實證結果或人的決定。Claude 不得以自己的名義核准任何 Gate。
