# 交接文件：新版 B 組完整開發測試（引擎 0.41.0，COV1＋B1-GEN4）

日期：2026-12-16　模式：DEVELOPMENT（非正式、未版本凍結）　狀態：**套件已建置並驗證，run 尚未建立，等研究者確認後才開始**

## 1. 一句話現況

引擎 0.41.0 已提交（規則修訂：A、B 共同的需求覆蓋檢查／需求選取，加 B 專屬的 T02 逐項處理與階段 1 修訂權限）；三份手冊已由研究者套用並提交；新 B 套件 `ISO-DEV3-AC-B1-20261216F` 已建好，`isolation verify` 與 `preflight` 皆 ok。**尚未建立任何 run，也沒有 LLM 呼叫。** 下一步是研究者說「開始」。

## 2. 已驗證的事實

| 項目 | 值 |
|---|---|
| 工作樹／分支 | `/Users/adat/SMPF-MAS-v1-ra2`，`dev/cov1-gen4-20261216`（未推送、未合併 main） |
| 提交鏈 | `7eb8bee`（GEN3 手冊）→ `280931b`（引擎 0.41.0）→ `0dbcd61`（手冊套用）→ `13f5985`（備份資料夾）；套件由 `13f5985` 建置，建置時工作樹乾淨 |
| 套件 | `/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV3-AC-B1-20261216F/B_SMPF_MAS`（只有 B1，無 A 套件，320 檔，package_id `ISO-DEV3-AC-B1-20261216F-B1`，manifest `917582dd…504b`） |
| config | `configs/r3_dev_b1_ac_gen4_20261216.json`（`R3-DEV-B1-GEN4-COV1-20261216`）：`r3_need_rule: COV1`、`r3_b1_general_routing: B1-GEN4`；sha256 `9094dca6…1814` |
| 核准 | `APR-DEV-AC-20261215-02`（研究者簽署、未撤銷、有效）；範圍：B1 開發測試、不重跑 A、不做正式 run |
| 案例 | `DEV3_AC_INTERVIEW8_ZIPR2`，輸入雜湊 `5587272c…0246`，bundle sha `8f542eee…cf0c`，69 筆 Evidence |
| 套件內檔案與 repo 一致 | config、`rules_r3_cov1.md`、`rules_r3_gen4.md`、`r3_need_rule.py`、`__init__.py`、B1 操作手冊、共同分析規則（雜湊逐一比對）|
| 測試 | 全量回歸 2071 項 OK；新增 30 項 |
| preflight | 7 ok、1 warn（用戶層 skills `.trash`、`synced` 存在；守門只放行套件自己的 skills，與上次相同） |

## 3. 規則摘要（這次測試要觀察的東西）

- **COV1（A、B 共同）**：不再判定核心／非核心／未定；改檢查證據支持、研究目標與範圍、是否已被涵蓋。有效需求 >10 時 AI 自選至多 10 項，其餘完整保留（內容、Evidence ID、未選取理由）；超過 10 項或有剩餘候選不單獨升真人。重要度仍由使用者獨立評分決定。
- **B1-GEN4（只 B）**：T02 停滯逐項且 sticky；停滯議題維持阻擋、不重複退回，獨立議題繼續修訂；只有「仍在被退回卻停滯」才停整個階段。階段 1 修訂範圍＝整個輸出，代理可新增／刪除／替換／拆分／合併需求並調整證據連結（需原始證據、QC 重檢、完整紀錄；不得改研究範圍、方法、鎖定內容、人工裁決）。
- **保留不變**：四階段 13 步驟、七代理、四 Gate、UR 10／DR 20、所有公式、預算（Gate 6／Run 10／窗口 2／單議題 3）、強制安全審查（具名真人，只記錄不等待）、GEN3 的人工介入原則（代理先處理→集中呈現→回同一 Gate）。

### 觀察重點（對照上一輪 0.40.0／GEN3 的停止點）
1. 是否不再出現核心相關阻擋與「範圍擴充請求」；未選入候選是否只成為紀錄。
2. 停滯議題是否被逐項隔離，不拖累其他議題；T02 是否只在該停才停。
3. 代理是否在預算內自行修正證據支持不足。
4. 修訂預算與停止條件是否正常；必要的人類介入與強制阻擋是否仍保留。
5. 能否走完 G1→G4、產出完整品質屋 PDF 與 Excel，數值核對通過。
6. 上一輪局部重播預測 25 項 → 0 項送真人；實際會不同（代理與 QC 都會重新產生），請照實比較，不要硬湊。

## 4. 啟動與調度程序（照著做，這些是上一輪踩過的坑）

1. **開始前**重新確認：套件版本（引擎 0.41.0、commit `13f5985`）、核准紀錄、輸入雜湊、`isolation verify`／`preflight`。（本文件第 2 節是 12-16 的結果，不可只引用。）
2. 一次只能有一個工作階段驅動這個 pilot；派發前重讀 `pilot next`。**孤兒 run `RUN-20261216T034124-138d96`（套件 E）是舊的，不要用、不要碰。**
3. 啟動套件調度（headless，在套件根目錄）：
   `./start_claude.sh -p "<提示>" --model claude-sonnet-5-5 --max-turns 150 --output-format stream-json --verbose < /dev/null`
   提示要直接給 run 目錄（套件內代理不能 ls runs）；Step 5／10 與 `decide` 在套件外執行。
4. **建立 run 與調度必須在同一個 headless session**：別的 session 建的 run，新 session 無法 `claim-run`（`RUN_OWNED_BY_ANOTHER_SESSION`），只能由研究者在自己的終端機 `takeover-run`。每個 session 結束前 `release-run`，下一個 session 先 `claim-run --label`。
5. 每個 session 上限 25 輪／150 回合；要分階段跑到 G4。
6. Step 5／10 缺值只用登記產生器 `SIMULATED_USER_CONSENSUS`：先 `consensus-simulate`（必須給種子 **20261215**）、再 `consensus-import --imported-by`（寫明 Claude 依研究者授權轉錄）。不用 AI 候選、不改數字；全程標示 SIMULATED，不得用於正式結論。
7. 本機守門 hook：任何指令只要字面含受保護的案例／套件 run 路徑，可能被 R-P1 擋下；用變數組路徑或 `python3 tools/guards/output_gate.py -- <指令>`。不得複製證據去繞過；輸出只放代碼、ID、數量、雜湊，**不印受訪者文字**。
8. 無 `--stat` 的 `git diff`／`git show` 會被擋；要看差異用 `--stat`／`--name-only`，或請研究者在自己的終端機執行。

## 5. 必須停下來等研究者的情況（不得模擬或代決定）

- 任何 Gate 進入 `awaiting_human`：把待決事項**集中呈現**（涉及項目、原始證據 ID、原因、代理已做的處理、不預選的建議路徑），由研究者實際決定；決定後由原領域代理落實，回**同一個 Gate** 重檢。
- 強制安全／隱私／無障礙審查只能由具名真人以 `safety-review` 登錄；`r3-stop` 需研究者本人指示。
- Gate 決定只有在研究者**明確授權**使用引擎接受的 `simulated_*` 審查角色時才可代送，且須逐字引用授權原話；否則一律等研究者。
- 預算用盡、停止條件成立時，如實記錄為 partial／blocked，不得延長預算或重新設定。

## 6. 禁止事項

不修改規則、Prompt、公式、量表、預算；不重跑 A；不覆寫或修改舊 run（含 `RUN-20261216T034343-c2632c`）；不凍結版本；不開始正式實驗；不把真實訪談資料送外部服務（只用 Claude Code subagents）；不用正式案例調整 Prompt。

## 7. 預期交付（完成或停止後）

完整品質屋 PDF、Excel、數值核對結果、代理執行紀錄、品質檢核紀錄、人類介入紀錄、完整測試報告（含與 0.40.0 run 的對照與 25 項預測對照）；放到桌面新資料夾並給完整路徑。若停在人工介入：附集中的待決事項清單，並在記憶中記下 run ID、請求 ID 與所有權狀態。

## 8. 開放事項（交給研究者）

1. 是否開始新的 B 組完整開發測試（本文件的唯一前提）。
2. 是否要另建 A 套件做 COV1 新測試（A config `configs/r3_dev_ac_cov1_20261216.json` 已備，**未建置**；與舊 A 結果規則不同，比較須註明）。
3. 階段 2 的修訂範圍是否也要放寬（GEN4 目前只放寬階段 1）；等 G2 實跑再決定。
4. 「何謂實質進展」（T02 停滯定義）是否調整，屬規則變更。
5. 孤兒 run `RUN-20261216T034124-138d96` 是否由研究者 `takeover-run` 後收掉。

## 9. 檔案索引

- 修訂報告與全部對照：桌面 `SMPF_COV1_GEN4規則修訂與局部重播_引擎0.41.0_20261216/`（及同名 .zip）
- 手冊提案與套用腳本：`docs/r3_cov1_gen4_proposed/`；建置腳本：`docs/b1_gen4_prep_20261216/build_b1_gen4_package.sh`
- 上一輪（0.40.0）報告：桌面 `SMPF_B組完整開發測試_GEN3_停G1待真人決定_引擎0.40.0_20261216/`
- 重播工具：`tools/replay/cov1_gen4_replay.py`；新測試：`tests/test_r3_cov1_gen4_0410.py`

## 10. 給接手 session 的起手提示（可直接貼）

「確認引擎 0.41.0、COV1＋B1-GEN4。請依 `docs/HANDOFF_B1_GEN4_COV1_20261216.md`，重新確認套件 ISO-DEV3-AC-B1-20261216F 的版本、核准紀錄、輸入雜湊與隔離環境後，在同一個 headless session 建立並調度 B1 完整開發測試（固定 seed 20261215，不改規則與 Prompt、不重跑 A、不覆寫舊 run、不凍結、不啟動正式實驗）。必要人工介入集中呈現，由研究者決定，不得模擬。」
