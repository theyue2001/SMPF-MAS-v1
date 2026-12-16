# 交接文件：新版 B 組完整開發測試（引擎 0.42.1：COV1＋QFD1＋B1-GEN5＋BUD1＋DR 集中審查呈現）

日期：2026-12-16　模式：DEVELOPMENT（非正式、未版本凍結）　狀態：**程式已提交、手冊提案已備、套件尚未建置；run 尚未建立；沒有 LLM 呼叫**

取代 `docs/HANDOFF_B1_GEN5_QFD1_BUD1_20261216.md`（0.42.0 版）。研究者 2026-12-16 已確認採用 0.42.0 規則與六項決策（見第 3 節）。

## 1. 一句話現況

引擎 0.42.1 在分支 `dev/g2-budget-0420-20261216` 已提交（未推送、未併入 main），全量回歸 2151 項 OK（9 項跳過、3 項預期失敗，皆為原有；手冊套用後的模擬狀態同樣 2151 項 OK）；新增測試 30 項。受保護資料夾的手冊與新套件 `ISO-DEV3-AC-B1-20261216G` **須由研究者在自己的終端機執行一個指令**：

```
bash /Users/adat/SMPF-MAS-v1-ra2/docs/b1_gen5_prep_20261216/finish_in_terminal_0421.sh
```

它依序：套用手冊（逐檔比對雜湊，不是已知版本就拒絕、先備份）→ 只提交六個手冊／模板檔與備份 → 執行 `build_b1_gen5_package.sh`（建置、`isolation verify`、`preflight`、引擎／commit／輸入雜湊／config／Prompt／規則碼逐一比對）。任何一步失敗即停，**不會啟動任何 run**。成功才會印 `PACKAGE READY`。

## 2. 這一版（相對 0.42.0）只加了什麼

**只改呈現，沒有新增治理機制、檢核項、公式、預算或門檻。**

| 項目 | 內容 |
|---|---|
| `smpf_mas/dr_review.py`（新） | 以 DR 為單位的集中審查：每個 DR 一張卡片，含該 DR 的待決議題（各有議題 ID）、強制覆核各類別各一列、「另見」、不屬於 DR 的議題、強制覆核總帳。純函式，不寫 run。 |
| G2 人工審查報告 | 新增 `1B. 以 DR 為單位的集中審查`；工作表新增 `dr_central`（只有 ID 與狀態，無原文）。原有 Q-1 分組與逐項區段不動。 |
| `python -m smpf_mas dr-review <run_dir>` | 唯讀，對每個開啟的請求輸出卡片 md／json。 |
| 審查套件 `decision_package` | 新增 `dr_index`（成員依所屬 DR 索引），分組與選項不變。 |
| `tools/replay/dr_central_replay.py` | 局部重播：唯讀、不呼叫 LLM。 |

### 不解除任何強制阻擋（驗證方式見測試）
- 每個待決議題恰出現一次（不重複詢問、不遺漏）；跨 DR 議題（屋頂、衝突）只在第一個 DR 卡片有決定行，其他卡片只標「另見」。
- 每個議題仍逐項決定：決定一個議題不會連帶決定同 DR 的其他議題（真實 run 測試）。
- 強制覆核每個 DR×類別一列，狀態直接複製自 `safety_review.states`（R3）或 `mandatory_review.states`；不合併類別、不標已審查；接受一個議題後該對仍為 pending。
- 沒有待決議題但有未結案強制覆核的 DR，仍出現在總帳。
- `dr_review` 不被任何決策路徑（workflow、r3_gov、r3_stage_budget、r3_b1_general、quality、safety_review）引用；A 組程式不引用。

## 3. 研究者已確認的決策（2026-12-16）

1. 強制審查事項依 DR 集中呈現，保留各項獨立風險、證據與阻擋條件（本版實作）。
2. 預算 G1 6／G2 6／G3 2／G4 0，全流程 14，不開放額外預算申請。
3. 未納入的 DR 用既有欄位保存（`uncertainties` 的 `NOT_CARRIED_DR｜…` 字串），不新增 Schema。
4. A、B 共同方法規則一致（QFD1）；預算與治理機制各自配置。
5. 正式實驗一律記錄 LLM 呼叫次數、Token、執行時間（`tools/usage/usage_ledger.py`）。
6. 暫不建立新版 A 組套件。

## 4. 套件建置後要核對的事實（建置完成才可引用，不可只引用本文）

| 項目 | 預期值 |
|---|---|
| 引擎 | `0.42.1`；`BUILD_RECORD.json` 的 commit 為手冊提交後的 HEAD、`dirty: false` |
| 分支 | `dev/g2-budget-0420-20261216` |
| 套件 | `/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV3-AC-B1-20261216G/B_SMPF_MAS`，只有 B1，無 A 套件 |
| config | `configs/r3_dev_b1_ac_gen5_20261216.json`（`R3-DEV-B1-GEN5-QFD1-BUD1-20261216`）：`r3_need_rule: COV1`、`r3_qfd_rule: QFD1`、`r3_b1_general_routing: B1-GEN5`、`r3_stage_budget: BUD1`；`frozen: false`；sha256 `ebf94402…3af4`；與 GEN4 config 只差三個鍵與標籤 |
| 輸入 | 案例 `DEV3_AC_INTERVIEW8_ZIPR2`；輸入雜湊 `5587272c…0246`；bundle sha `8f542eee…cf0c`；69 筆 Evidence；核准 `APR-DEV-AC-20261215-02`（與套件 F 相同；建置腳本逐一比對） |
| 手冊雜湊 | B1 操作手冊 `f0683e11…2c33`；人工介入 SOP `8961fc38…01fe`；共同規則 `15dd4735…93e7`（A、B 模板相同，與 0.42.0 提案相同） |
| 套件內檔案 | 與 repo 逐一相同（含 `dr_review.py`、`g2_adjudication.py`、`decision_package.py`、`cli.py`） |
| preflight | 以套件的 `isolation preflight` 為準；用戶層 skills 的 warn 與前次相同屬已知 |

（我在合成案例上建過同設定的 B1 套件：`verify` ok、`preflight` ok；真實案例套件須由研究者終端機建置，因為建置會複製受保護的案例 bundle，本機證據守門不允許 Claude Code 的指令提到該路徑。）

## 5. 規則摘要（這次測試要觀察的東西）

- **QFD1（A、B 共同）**：屋頂不確定、0 分、一般負向影響、未驗證一般技術假設只留紀錄，不單獨開真人請求；9／3／1／0 皆合法；DR>20 由 AI 取捨、未選取者完整保留。
- **B1-GEN5（只 B）**：G2 修訂範圍＝整份輸出；代理判斷差異先走多代理途徑。
- **BUD1（只 B）**：G1 6、G2 6、G3 2、G4 0；全流程 14；不轉移、不延長；QC 不耗預算；每階段最後版本必補一次 QC；強制阻擋不因預算用完放行。
- **DR 集中審查呈現（0.42.1，只改呈現）**：真人在 G2 看到的是 DR 卡片；強制覆核各類別獨立。
- **保留不變**：四階段 13 步驟、七代理、四 Gate、UR 10／DR 20、所有公式、強制安全審查（具名真人，只記錄不等待）。

### 觀察重點
1. G2 第一次請求的真人項目數與卡片數；是否全是強制標籤 DR 的假設確認／技術假設／負向影響（局部重播預測：約 17 項→7 張卡片，實際會不同，照實比較，不要硬湊）。
2. 預算：各階段是否在自己的上限內結束；全流程是否 ≤14；停止時是否補做最後版本 QC。
3. DR 卡片上的強制覆核列是否與引擎狀態一致；人工決定後同 DR 其他議題是否仍保留。
4. 能否走完 G1→G4，產出完整品質屋 PDF 與 Excel，數值核對通過。
5. **LLM 呼叫次數、Token、執行時間**：跑完用 `tools/usage/usage_ledger.py` 取得（見第 8 節）；A 組若無 session 紀錄只能報次數與時間，如實標註。

## 6. 啟動與調度程序（上一輪踩過的坑）

1. **開始前**重新確認：套件版本（引擎 0.42.1、commit）、核准紀錄、輸入雜湊、`isolation verify`／`preflight`；再讀 `pilot next`。一次只有一個工作階段驅動這個 pilot。
2. 啟動套件調度（headless，在套件根目錄）：`./start_claude.sh -p "<提示>" --model claude-sonnet-5-5 --max-turns 150 --output-format stream-json --verbose < /dev/null`；提示直接給 run 目錄；Step 5／10 與 `decide` 在套件外執行。
3. **建立 run 與調度必須在同一個 headless session**；結束前 `release-run`，下一個 session 先 `claim-run --label`。每個 session 上限 25 輪／150 回合。
4. Step 5／10 缺值只用登記產生器 `SIMULATED_USER_CONSENSUS`：先 `consensus-simulate`（種子 **20261215**）、再 `consensus-import --imported-by`；全程 SIMULATED。
5. 守門 hook：指令字面含受保護路徑會被擋；用 `python3 tools/guards/output_gate.py -- <指令>` 或讓腳本檔組路徑；不得複製證據繞過、輸出不印受訪者文字。無 `--stat` 的 `git diff`／`git show` 被擋。
6. 產生人工審查報告：`python -m smpf_mas dr-review <run_dir>`（卡片）與既有 G2 報告（含 1B 區段）。

## 7. 必須停下來等研究者的情況（不得模擬或代決定）

- 任何 Gate 進入 `awaiting_human`：用 DR 卡片集中呈現（涉及項目、原始證據 ID、原因、代理已做的處理、不預選的建議路徑），由研究者實際決定；決定後由原領域代理落實，回**同一個 Gate**。
- 強制安全／隱私／無障礙／法規覆核只能由具名真人以 `safety-review` 登錄；`r3-stop` 需研究者本人指示。
- Gate 決定只有在研究者明確授權使用引擎接受的 `simulated_*` 審查角色時才可代送，並逐字引用原話。
- 預算用盡、停止條件成立時，如實記錄 partial／blocked，不得延長或重設。

## 8. LLM 使用量紀錄（正式實驗一律記錄）

跑完（或停止）後：`python tools/usage/usage_ledger.py --label B1-G --run-dir <run 目錄> --sessions <各 session 的 stream-json 檔> --out ledger.json --md ledger.md`，讀 `execution_log.jsonl` ＋ headless stream-json 工作階段，輸出呼叫次數、依模型的 token、子代理統計與牆鐘時間（只有次數與數字，不含內容）。**headless 的 stream-json 要在啟動時存下來**（重導向到檔案），否則無 token 紀錄——上一輪 A 組就因此只有次數與時間。

## 9. 禁止事項

不修改規則、Prompt、公式、量表、預算；不重跑 A；不覆寫或修改任何舊 run（含 `RUN-20261216T053920-391599`）；不凍結；不開始正式實驗；真實訪談資料不得送外部服務；不用正式案例調整 Prompt。

## 10. 開放事項（交給研究者）

1. 執行第 1 節的指令（手冊套用＋提交＋建置套件）。
2. 套件 `PACKAGE READY` 後，說「開始」才會開新工作階段跑完整 B 組測試。
3. A 組新套件：維持不建；若要比較，A config `configs/r3_dev_ac_cov1_qfd1_20261216.json` 已備（未建置）。

## 11. 起手提示（建置完成且研究者確認後，在獨立 session 貼）

「確認引擎 0.42.1（COV1＋QFD1＋B1-GEN5＋BUD1＋DR 集中審查呈現）。請依 `docs/HANDOFF_B1_GEN5_DRREVIEW_0421_20261216.md`，重新確認套件 ISO-DEV3-AC-B1-20261216G 的版本、核准紀錄、輸入雜湊與隔離環境後，在同一個 headless session 建立並調度 B1 完整開發測試（固定 seed 20261215，不改規則與 Prompt、不重跑 A、不覆寫舊 run、不凍結、不啟動正式實驗），並保存 stream-json 以便統計 token。必要人工介入以 DR 卡片集中呈現，由研究者決定，不得模擬。」
