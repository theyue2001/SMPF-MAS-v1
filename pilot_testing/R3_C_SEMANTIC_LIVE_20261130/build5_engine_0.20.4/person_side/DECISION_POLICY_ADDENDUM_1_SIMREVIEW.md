# build5 事前原則補充 1：模擬強制覆核（RD-R3-SIMREVIEW-20261201）

2026-12-01（記錄任何覆核之前登記）｜DEVELOPMENT｜引擎 0.23.4｜執行者：Claude Code（套件外操作工作階段）

**授權**：`AUTHORIZATION_QUOTE_SIMREVIEW.txt`（逐字）。原本的原則寫「強制覆核：**不做**」；研究者 2026-12-01 明確授權改以模擬值處理。這是與 CLAUDE.md 那一行不同的單次例外，只適用這個 run。

**目的**：在實跑中走完「覆核 → G4 → 完成 → 完整發布匯出」這段機制（驗收 T14 的「完整發布的匯出」）。真人具名覆核仍未觀察到，照實記錄。

## 規則（固定，不看 DR 內容）

| 項目 | 模擬值 |
|---|---|
| 對象 | `next-actions` 列出的待審項目，共 6 項：DR06 privacy、DR07 privacy、DR09 accessibility、DR10 accessibility、DR10 safety、DR11 privacy |
| 覆核者 | `SIMULATED-claude-code`，角色 `simulated_safety_reviewer`（不記為廖千岳或任何真人） |
| 結果 | 6 項一律 `conditional` |
| 條件 | 「具名合格覆核者實際覆核本項（安全／隱私／無障礙）之前，本結果不得作 DEVELOPMENT 以外的任何使用」；負責角色 `researcher`；期限「任何 DEVELOPMENT 以外的使用之前」 |
| 理由 | 「SIMULATED 開發測試值，不是任何人的覆核，也不是對本 DR 的安全、隱私或無障礙判斷；依事前原則一律附條件通過。」 |
| 授權 | 每項附上 `--simulated-authorization-file AUTHORIZATION_QUOTE_SIMREVIEW.txt` |

一律選 `conditional` 而不選 `pass`，是為了讓匯出檔上的每一項都寫明「需要真人覆核」；選 `block` 的話，run 會停住，走不到完整發布。這不是對 DR 內容的判斷。

## 之後

- 覆核記錄完畢後 `advance`。G4 若出現人方決定，沿用原本的原則：只剩可豁免議題就 `accept`，有不可豁免議題就 `request_revision`，都是 `simulated_researcher` 的轉錄決定。
- 若出現方法選擇，或其他原則未涵蓋的決定：**不做**，記錄停在哪裡。
- 完成後：快照、`verify-run`、`r3-release`、`export`，再更新 T14 的判定。結果不好也不重跑。

## 不涵蓋

- build9、build10 暫停中的 G2 決定：引擎對強制標籤 DR 的模擬確認一律拒絕（C-2b／C-5b／C-6b）。原本登記的模擬 `pause` 維持不變，不再推進。
- 其他 run、任何正式案例：仍適用 CLAUDE.md 原文。
