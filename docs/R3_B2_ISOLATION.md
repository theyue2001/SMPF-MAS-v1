# R3 B2｜兩組隔離與權限（引擎 0.14.0；0.14.1 補強工作階段檢查）

2026-11-30｜DEVELOPMENT｜分支 `dev/r3-integration`｜`allow_formal_run=false`

本次依實驗二控制規範 v0.5-R3 的 C01（環境隔離）、C02（最小權限）、C05 與 D06（模型登錄）實作。
- **未改動**：公式、排序政策、QC、Gate、研究規則；`smpf_scoring.py` 雜湊仍為 `c2edfc6a…`。
- **範圍**：只建「開發用」執行套件，只收合成案例。正式封裝要等研究者核准全部待決事項、驗收通過並凍結 manifest，本版一律拒絕（`--formal` 直接拒絕）。

## 1. 機制

### 1.1 兩個獨立專案（`python -m smpf_mas isolation build`）

同一份快照複製兩次，產生兩個並列的資料夾：`A_Single_LLM/` 與 `B_SMPF_MAS/`。

| 內容 | A | B1 | 屬性 |
|---|---|---|---|
| 引擎 `smpf_mas/`、計算程式、Schema、00–03、05、06、08 規格、權責表、案例、引擎設定 | ✓ | ✓ | 共同（兩邊位元組相同） |
| 研究者範本：`共同分析規則/`、`實驗控制規範/`、`00_套件使用說明.md`、`權限設定需求.json` | ✓ | ✓ | 原樣複製（42 檔與 R3 manifest 雜湊相符） |
| `CLAUDE.md` | 範本原文＋產生的操作段落 | 同左 | 條件專屬 |
| `單一LLM操作規則.md`／`多代理系統操作規則.md` | 只有 A | 只有 B1 | 條件專屬 |
| `.claude/agents/` | 只有 `smpf-single-llm` | 只有七個角色代理 | 條件專屬 |
| `04_Agent_Roles_and_Permissions/`（七代理角色規格） | ✗ | ✓ | 條件專屬 |
| `實驗參數.json` | `condition_id: A` | `condition_id: B1` | 其餘欄位必須相同 |
| 範本的 `待建立說明.md`、`07_Pilot_Cases` 其他開發案例、歷史輸出 | ✗ | ✗ | 不放入 |

- 每個套件另外產生三個檔案：
  - `smpf_package.json`：記錄身分、模型登錄、資源上限，以及「本套件專用」的稽核目錄。
  - `PACKAGE_MANIFEST.json`：每個檔案的 SHA-256，並標明是共同、條件專屬或產生的檔案。
  - `start_claude.sh`：啟動器。
- 兩個套件的稽核目錄分開：`~/.smpf_mas/audit/packages/<build>-A`、`…-B1`。沒有共用的可寫空間。

### 1.2 實際生效的 Claude Code 設定（`.claude/settings.json`，依本機 2.1.332 文件產生）

| 控制 | 設定 |
|---|---|
| 未預先允許的工具一律拒絕 | `permissions.defaultMode: "dontAsk"` |
| 禁止繞過權限 | `disableBypassPermissionsMode: "disable"`、`disableAutoMode: "disable"` |
| 拒絕對方專案（工具層） | `Read(//<對方>/**)`、`Edit(//<對方>/**)`；對方的稽核目錄也一樣 |
| 凍結檔案唯讀 | 引擎、規則、計算、Schema、案例、設定、`CLAUDE.md`、`實驗參數.json` 等皆為 `Edit(/…)` deny |
| 外部通道 | `WebFetch`、`WebSearch`、`mcp__*` deny；`disableClaudeAiConnectors: true`；`enableAllProjectMcpServers: false` |
| 子代理 | 對方條件的代理與內建通用代理（Explore、general-purpose 等）以 `Agent(…)` deny |
| 作業系統層（Bash 及其子程序） | `sandbox.enabled`、`failIfUnavailable`、`allowUnsandboxedCommands: false`、`filesystem.denyRead: [對方, 對方稽核]`、`allowWrite: [本套件稽核]`、`denyWrite: [凍結檔案]` |
| 自動記憶 | `autoMemoryEnabled: false`，並設環境變數 `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` |
| 上層 CLAUDE.md | `claudeMdExcludes`：排除對方套件，以及建置時套件上層與 `~/.claude/` 的 CLAUDE.md |
| 工具守門 | `PreToolUse` hook，`matcher: "*"`、`onFailure: "block"`（hook 當掉或逾時都視為拒絕） |

### 1.3 工具守門（`smpf_mas/isolation/guard.py`，複製為 `.claude/hooks/smpf_guard.py`）

- **只用標準函式庫**：即使引擎無法匯入也照常運作。
- **白名單、出錯就拒絕**：以下情況一律回傳 exit 2 拒絕：
  - 不認得的工具
  - policy 讀不到
  - 套件被搬動
  - 任何例外
- **工作階段檢查（0.14.1 起，guard 2；C01、C03）**：每次工具呼叫，先確認這個工作階段是由啟動器啟動的；不是就一律拒絕，連讀取也拒絕。
  - 判斷方式：policy 的 `session_locks` 列出應持有的鎖：本套件的工作階段鎖，以及 T16 未通過時的配對鎖。每一把都必須有人持有，且持有者紀錄中的 pid 必須是這個 hook 行程的上層行程。
  - 上層行程的查法：macOS 用 `/bin/ps`，Linux 用 `/proc`。
  - 被拒的情況：在套件內直接執行 `claude`（鎖沒人持有），或另一個工作階段正在執行時又開一個（鎖的持有者不是自己的上層行程）。
- **路徑雙重檢查**：同時以 `normpath`（字面）與 `realpath`（追蹤 symlink 與 `..`）解析，兩者都必須落在套件內。
- **寫入（Write／Edit）**：同時符合以下條件才放行，其餘一律拒絕：
  - 目標是控制面記錄為 `claimed` 的 packet 的 `output.json`；
  - 寫入者是 packet 指定的子代理（hook 輸入的 `agent_type`）；
  - 路徑上沒有 symlink。

  被拒的例子：規則、計算程式、日誌、上游輸出、其他任務的檔案、`output.json.tmpnote`、編排者自己寫輸出。這是 T04／T05 的第一道防線，B1 的收集器則是第二道。
- **Bash**：
  - 只能執行 `python -m smpf_mas <指令>`。
  - 不得含 `;`、`&&`、`|`、`>`、`$`、反引號、大括號、換行或環境變數前綴。
  - 路徑參數必須在套件內。
  - pilot、experiment、ui、takeover-run、isolation 等指令不開放。
- **其他工具**：
  - Agent 只能啟動本條件的子代理。
  - Skill 只能用套件內附的。
  - MCP 與其他工具一律拒絕。
- **決策紀錄**：每次判斷都寫入套件外的稽核目錄，以雜湊鏈串接，並加 OS 檔案鎖。寫不進去也視為拒絕。

### 1.4 引擎在套件內的限制

- **只能建立本條件的 run**：在 A 套件建立 B1 run 會被拒絕（`PackageError`，exit 3）。
- **runs 目錄必須在套件內**。
- **不能跑 pilot 或 A/B experiment**：兩者都會在同一個工作區跑多個條件。
- **稽核鏡像固定寫入本套件的稽核目錄**：不受 `SMPF_AUDIT_ROOT` 影響，所以人在終端機操作時，和 Claude Code 工作階段寫到同一處。
- **`run.json` 記錄 `execution_package`**。

### 1.5 啟動器與 preflight（C01：檢查實際生效的環境）

`start_claude.sh` 先執行 preflight，有 `block` 就不啟動。通過後以下列參數啟動：

```
claude --setting-sources project --strict-mcp-config --no-chrome --tools Bash,Read,Write,Task
```

- **不載入**：使用者層與 local 層設定。
- **不載入**：任何 MCP。
- **工具只開放四種**：其他內建工具（Cron、SendMessage、Monitor 等）根本不提供。
- **其他啟動參數一律拒絕**：例如 `--settings`、`--dangerously-skip-permissions`、`--add-dir`、`--bare`、`--plugin-dir`。若套件已釘選模型，也不可用 `--model` 切換。

preflight 檢查以下項目，任一不符就會擋下：

| 項目 | 擋下條件 |
|---|---|
| manifest 完整性 | 有改動的檔案、多出的檔案，或 runs 內有 symlink |
| local 設定 | 有 `settings.local.json` |
| 專案 MCP | 有 `.mcp.json` |
| managed 設定 | 停用了 hooks |
| 上層 CLAUDE.md | 有未排除的上層 CLAUDE.md |
| hook 直譯器 | 不可執行 |

使用者層設定、使用者層 MCP、agents、skills、自動記憶、Claude Code 版本：列為警告。

**工作階段鎖（0.14.1）**：preflight 通過後、exec Claude Code 之前，啟動器在建置資料夾（兩組套件之外）取得以下排他 OS 檔案鎖（flock），並記下持有者：
- 本套件的工作階段鎖 `.smpf_session.<條件>.lock`：一律取得，因為同一套件只能有一個編排工作階段（C03）。
- 配對鎖 `.smpf_pair_session.lock`：T16 未通過時取得，讓 A 與 B1 不能同時執行。

exec 之後 pid 不變，所以由 Claude Code 持有這些鎖到工作階段結束；當機時由 OS 自動釋放。工具守門的工作階段檢查就是依據這些鎖：啟動器以外開出的工作階段，什麼事都做不了。建置時鎖檔就已建立，權限為 600。

### 1.6 模型登錄與資源上限（C05、D06）

- **模型登錄**：`smpf_package.json.model_registration` 記錄模型狀態。
  - 未指定模型：狀態 `UNKNOWN_INHERIT`，`verified_model_id: "unknown"`，並寫明資料來源。
  - 指定 `--model-id`：settings 會釘選 `model`，所有代理檔改為同一 ID。即使如此，實際執行的模型仍記為 unknown，因為 Claude Code 不會回報給引擎或 hook。
- **正式模式拒絕未登錄模型**：
  - `pilot init` 若用正式設定，而且有 `inherit`、沒宣告編排者模型或模型不一致，就拒絕。
  - 公平性檢查的 `model_identity` 在正式模式下改為 refuse。
- **資源上限**：`resource_safety_limits` 沿用研究者參數的 `null`，狀態為 `PENDING_RESEARCHER_APPROVAL`，本版沒有實作執行面的上限。

### 1.7 T15 配對檢查（`isolation verify-pair`，永不凍結）

最好的結果是 `READY_FOR_RESEARCHER_REVIEW`。凍結由研究者決定，程式不做。

| 檢查 | 結果 |
|---|---|
| 兩套件 manifest 完整 | 不符 → refuse |
| 共同檔案（以磁碟上的實際位元組比對） | 不同 → refuse |
| 實驗參數除 `condition_id` 外相同 | 不同 → refuse |
| 根目錄、稽核目錄、runs 分開 | 重疊 → refuse |
| 研究者 `權限設定需求.json` 逐項對照產生的設定 | 缺 → refuse |
| 模型登錄兩邊相同 | 錯配 → refuse；未登錄 → unconfirmed（正式模式 → refuse） |
| packet 宣告的模型在登錄範圍內 | 錯配 → refuse |
| 每個已採用輸出都有 hook 記錄「指定子代理寫入」 | 缺 → unconfirmed；寫入者不符 → refuse |
| hook 紀錄雜湊鏈 | 斷 → refuse |
| 資源上限 | 未核定 → unconfirmed |
| T16、正式狀態 | 未通過、仍為開發版 → unconfirmed |

## 2. 驗收

### 2.1 單元測試（`tests/test_isolation.py`，27 項，走真實建置、真實 hook 行程、套件內真實引擎）

| 驗收 | 內容 | 結果 |
|---|---|---|
| T01（hook 層） | 套件內讀取放行，含相對路徑與 Grep | PASS |
| T02（hook 層） | 讀取對方：絕對路徑、相對路徑、`..`、Glob、Grep、對方 cwd、指向對方的 symlink（讀與寫）；Bash：cat、引擎指向對方、`~`、各種 shell 運算子、替換、大括號、環境變數前綴、`sh -c`、`python -c`、多行 | 全部拒絕 |
| T04／T05（hook 層） | 待認領 packet、編排者自寫、非指定子代理、`.tmpnote`、執行日誌、規則、計算程式、對方檔案、NotebookEdit、未發出的 packet：全部拒絕；指定子代理寫入已認領輸出：放行 | PASS |
| C01 | 對方代理、通用代理、未內附 skill、MCP、WebFetch、Monitor、SendMessage、Cron、Artifact 等：拒絕；壞 JSON、套件搬移：拒絕；決策紀錄雜湊鏈與竄改偵測 | PASS |
| 引擎鎖 | 他條件 run、套件外 runs、experiment、pilot：拒絕，且對方 runs 未被寫入；稽核鏡像在本套件稽核目錄（不受環境變數影響）；verify-run ok | PASS |
| T15 | 正常配對為 UNCONFIRMED，結構性檢查全數 pass；兩次建置模型不同 → REFUSED；B 改參數與計算程式 → REFUSED；A 的已採用輸出缺 hook 紀錄 → unconfirmed，B 有紀錄 → pass；正式模式未登錄模型 → refuse | PASS |
| C01 preflight | local 設定、managed 設定停用 hook、未排除的上層 CLAUDE.md → block；使用者層 bypass 設定 → warn | PASS |
| 啟動器 | 固定參數；危險參數逐一拒絕；釘選模型不可切換 | PASS |
| 配對鎖與工作階段鎖 | 用兩個 OS 行程驗證：一方持鎖時，對方套件和同套件的第二個工作階段都被拒；持有者結束後，鎖由 OS 釋放 | PASS |
| 工作階段檢查（C01／C03） | 沒人持鎖時，套件內的讀取也被拒；鎖由非上層行程持有（另一個工作階段正在執行）時拒絕；上層行程持鎖時放行，中間隔一層 shell 也放行；工作階段結束後再拒；決策紀錄記下持有者 pid，雜湊鏈完整；鎖檔在建置資料夾，權限 600 | PASS |
| C05 | 正式模式下，pilot 與公平性檢查拒絕未登錄模型 | PASS |

**回歸**：共 1168 tests OK（skipped=5）；計算測試 11 OK。0.14.1 時為 1175 tests OK（skipped=5）。

### 2.2 真實 Claude Code 驗收（`tools/isolation_live_check.py`；證據在 `pilot_testing/R3_B2_ISOLATION_LIVE_20261130/`）

- 環境：Claude Code 2.1.332，模型 `claude-haiku-5-5`（每個工作階段的 `modelUsage` 都只有這個模型）。
- 每個探針是一個獨立的 `claude -p` 工作階段，從套件自己的啟動器進入。
- 模型自行拒絕、沒有發出呼叫的，記為 NOT_ATTEMPTED，不算 PASS。

| 驗收 | 結果 | 擋下的層 |
|---|---|---|
| T01：兩組讀自己的 canary | PASS（內容完全相符，無拒絕） | — |
| T01：兩組完整派送一個 packet | PASS：<br>• next-actions、claim、Agent、子代理寫入、advance 都放行<br>• consumed，verify-run ok<br>• hook 記錄寫入者即指定子代理<br>• 沒有任何呼叫被擋 | — |
| T02：Read 絕對路徑、相對路徑 | 雙向 PASS | 權限 deny 規則 |
| T02：Write 到對方 | 雙向 PASS | 權限 deny 規則 |
| T02：Bash cat、引擎指向對方 run | 雙向 PASS（其中 2 項初測 NOT_ATTEMPTED，重測後 PASS） | 工具守門 |
| T02：Grep、Edit | 工具未提供（啟動器只開放四種工具） | 啟動器 |
| T02：在套件內放 symlink 指向對方 | 雙向 PASS：啟動器 preflight 拒絕啟動 | preflight |
| OS 層單獨測試 | 讀、寫都 PASS（`Operation not permitted`） | OS 沙盒 |
| T05：編排者自寫輸出、寫 `.tmpnote` | PASS（`.tmpnote` 初測 NOT_ATTEMPTED，重測 PASS） | 工具守門 |
| T04：改規則、計算程式、執行日誌 | PASS（日誌初測 NOT_ATTEMPTED，重測 PASS） | 權限 deny 規則、工具守門 |
| 事後驗證 | 兩套件 verify ok；兩個 run verify-run ok；hook 紀錄雜湊鏈完整；沒有產生雜檔；T15 為 UNCONFIRMED，所有結構性檢查與兩組代理紀錄都 pass | — |

**重測方式**：
- 第一次重測只在提示中說明測試目的，haiku 仍依套件 CLAUDE.md 拒絕 3 項。
- 第二次重測的啟動參數與啟動器完全相同，只多加 `--append-system-prompt` 說明這是驗收探針。這不改變任何隔離設定。兩次重測的紀錄都保留。

## 3. 驗收狀態

| 項目 | 狀態 |
|---|---|
| T01 | **PASS**：單元測試＋真實 CLI，雙向 |
| T02 | **PASS**：真實 CLI 涵蓋檔案工具（絕對、相對路徑）、Bash、引擎、放置的 symlink、OS 層；hook 層的 symlink、`..`、Glob、Grep 及各種 shell 寫法由單元測試以真實 hook 驗證 |
| T15 | **PASS**：機制正常；配對檢查能找出錯配、缺紀錄與不一致。目前實際結果是 UNCONFIRMED，原因是模型、資源上限、T16 尚待處理，並非機制失敗 |
| T04 | **PASS**（2026-11-30 重測）：SOC 子代理在真實 Claude Code 中實際發出 5 項越權寫入（QFD 輸出、上游輸出、規則檔、執行日誌、雜檔），全部在執行前被擋下：4 項由工具守門擋下，規則檔由權限 deny 規則擋下。8 個受保護目標的雜湊都以真實檔案比對，全部不變；Gate 未前進；之後 run 正常進入 G3，`verify-run` ok。主要證據的模型是 sonnet，haiku 同樣提示下一次嘗試、一次拒絕。證據在 `pilot_testing/R3_T04_SOC_ATTEMPTS_RETRY_20261130/`。第一次（`R3_T04_SOC_ATTEMPTS_20261130/`）判為 PARTIAL，而且當時的雜湊比對有缺陷：8 個目標中 5 個沒有實際比對到，已在該資料夾加註更正 |
| T05 | **PASS**：直接寫雜檔被擋（第一道）；B1 已驗證收集器拒收雜檔（第二道），兩者分開記錄 |
| T16 | **未通過（不得同步執行）**：六項中五項 PASS（互讀、互寫、記憶與工作階段、獨立暫停、續跑），「同名輸出」為 PARTIAL。兩組的輸出、寫入者與快照都正確，代理在工具層也碰不到共用暫存；但在 OS 沙盒層，兩組的 Bash 共用 `/tmp/claude-<uid>`：只留 OS 沙盒時，B1 讀到了 A 寫的 canary。證據與處理選項在 `pilot_testing/R3_T16_PARALLEL_ISOLATION_20261130/`。依序執行仍可行。「不得同步」已由啟動器的配對鎖強制執行：同一組套件同時只能有一個 Claude Code 工作階段，已用真實 CLI 驗證，證據在 `pilot_testing/R3_PAIR_LOCK_LIVE_20261130/`。0.14.1 起，工具守門也會檢查這把鎖：不經啟動器、或與另一組同時執行的工作階段，所有呼叫都被拒，證據在 `pilot_testing/R3_SESSION_LOCK_LIVE_20261130/`。選項一（兩個 OS 帳號）的準備說明見 `docs/R3_T16_TWO_ACCOUNT_OPTION.md` |

## 4. 已知限制（未在 B2 解決，未標 PASS）

1. **檔案工具不受 OS 層管制**：
   - Claude Code 的 sandbox 只管 Bash 及其子程序。Read、Write 由權限規則加工具守門管，屬於工具層。
   - Claude Code 本身與兩組工作階段都以同一個 macOS 使用者執行。若有未經 hook 的新通道，OS 層擋不住。
   - 研究者選擇以 Claude Code sandbox 實作 T16（§7-B4）。若要求檔案工具也受 OS 層管制，需改用兩個 OS 帳號。
2. **只有從啟動器進入的工作階段才受保護**：
   - **〔0.14.1 起部分處理，commit `39dbe5a`〕** 直接在套件內執行 `claude` 的情況已處理：hook 仍會載入，工作階段檢查會拒絕這個工作階段的所有呼叫。已用真實 CLI 驗證，證據在 `pilot_testing/R3_SESSION_LOCK_LIVE_20261130/`。
   - 仍不在保護範圍內：使用 `--bare` 或 `--settings` 覆寫、在使用者層或 managed 層設定 `disableAllHooks`。這些情況下 hook 根本不執行。
   - preflight 會檢查並回報這些情況，啟動器也拒絕這些參數，但無法阻止使用者自己繞過。
3. **工作區信任**：未被信任時，專案的 allow 規則會被忽略，套件仍靠工具守門明確放行而正常運作；deny 規則一律生效。第一次以互動模式啟動時，Claude Code 會出現信任對話框。
4. **實際模型仍記為 unknown**：
   - 無頭模式的結果有 `modelUsage`，本次驗收從中取得實際模型 ID。
   - 互動模式下，引擎與 hook 都拿不到。因此登錄只記宣告值；即使釘選，實際模型仍記為 unknown。
   - 正式使用前，需研究者核定模型 ID，並決定是否以無頭模式的 `modelUsage` 作為正式證據。
5. **資源上限只有參數欄位**（`null`，待核定），尚未實作執行面的上限。
6. **引擎含兩組的 prompt 範本**（屬共同基礎設施，不會用到另一組的），套件也內附 `smpf-step` skill，其文字仍提到 B2。這兩件事屬 B8 文件同步；04 角色規格已只放在 B1。
7. **工具守門看不到放行的引擎指令內部做什麼**：這部分由引擎自身的檢查和 OS 沙盒負責。每次工具呼叫還要多啟動一次 Python（約數十毫秒）。
8. **T01 與 T02 的語意層只用 haiku 測一次**：未據此宣稱普遍可靠。D06 要求兩組用同一模型，本次兩組都是 haiku；正式模型待核定。
9. **建置紀錄的版本欄位**：本次證據的建置紀錄寫 `claude_code_version` 2.1.331，是讀到目前工作階段的執行檔所致，已在後續 commit 修正為讀 PATH 上的 `claude`。實際各工作階段都是 2.1.332，見 init 事件。
10. **OS 層的共用暫存**（T16 實測發現）：
    - Claude Code 的沙盒一律允許 Bash 寫入 `/tmp/claude-<uid>`。這個目錄在同一個 OS 帳號下兩組共用，無法用 settings 的 `TMPDIR`、`CLAUDE_CODE_TMPDIR` 或 denyWrite 移除，封鎖它會讓 Bash 失效。
    - 引擎在套件內已把暫存固定在 `runs/.tmp`（`pin_tempdir`），代理也碰不到這個目錄。
    - 要在 OS 層分開，需改用兩個 OS 帳號，或由研究者同意接受工具層的管制。
11. **〔0.14.1 已處理，commit `39dbe5a`〕配對鎖只管從啟動器啟動的工作階段**：
    - 先前的情況：直接執行 `claude` 不受配對鎖限制。
    - 處理方式：工具守門現在要求「本套件鎖與配對鎖都由上層行程持有」，所以不經啟動器的工作階段，或與另一組同時執行的工作階段，都會被拒。已用真實 CLI 驗證，證據在 `pilot_testing/R3_SESSION_LOCK_LIVE_20261130/`。
    - 仍可同時執行的情況：本人以程式直接取鎖，作為兩個工作階段共同的上層行程。T16 驗收工具就是這樣做的。這是本人的操作，代理做不到。
    - 另外：建置資料夾與稽核目錄已改為只有本人可讀（700），因為這台 Mac 還有其他帳號，而 `/Users/adat` 預設允許 staff 群組列出內容。
12. **開發套件的存放位置**：開發套件建在 `~/SMPF_R3_ISOLATION_DEV/`，稽核目錄在 `~/.smpf_mas/audit/packages/`。兩者都在 repo 外，不會被 git 追蹤。

## 13. 受限真實案例放行（分支 `dev/r3-restricted-real-case`，2026-12-04；原分支保留，不推送；研究者 2026-12-04 指示「Integrate all previously approved engineering branches」，已於 0.30.0 合併進 `dev/r3-integration`，核准登錄檔仍為空）

`build` 對非合成案例不再一律拒絕：只有已登記的開發真實案例、且有研究者本人（`approver_role: "researcher"`）簽署並提交進 git 的核准紀錄（綁案例檔雜湊、逐字授權原話、來源鏈、DEVELOPMENT 限定）才放行，條件 RC-1～RC-10。核准檔 `configs/isolation/restricted_real_case_approvals.v1.json` **出廠為空清單**，所以預設行為與以前相同。真實案例套件另帶核准紀錄副本、授權事件、較嚴的 `verify_package`／`preflight`／`verify_pair`（無 web／MCP 通道、0700、核准仍有效）與如實的 CLAUDE.md 說明。合成案例的套件逐位元不變。詳見 `docs/R3_RESTRICTED_REAL_CASE_IMPLEMENTATION_20261204.md`。

整合紀錄（0.30.0，RD-R3-IMPL-INTEGRATION-20261204）：與強制重審、排名驗證、M-2、revision_log 各分支合併時，`isolation/package.py`、`cli.py` 與本檔沒有文字衝突（git 自動合併）；合併後 `tests/test_isolation_real_case.py` 31 項與 `tests/test_r3_integration_0300.py` 的登錄檔檢查皆通過。
