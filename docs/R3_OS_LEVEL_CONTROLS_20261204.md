# 作業系統層預防控制（決定 #16；RD-R3-OSCTL-20261204）

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜引擎 0.30.0（不變）｜候選規則 v3 不變

依據：INC-20261204-01 的防再發控制 R-P1／R-P2／R-P5（`docs/R3_PREVENTIVE_CONTROLS_20261204.md`）留下殘餘缺口 G-1～G-3，只有作業系統層能可靠擋住。研究者核准（附限制）：「Strengthen operating-system-level preventive controls. Implement and verify appropriate filesystem permissions and sandbox read restrictions. Verify subagent permission inheritance. Test Grep, Glob, Bash, and alternative file-access paths. Use synthetic fixtures exclusively. Do not relocate participant data or implement R-P3 without separate approval.」

**全部驗證只用合成金絲雀檔；沒有讀取、列印或傳送任何受訪者證據文字；沒有搬移資料；沒有實作 R-P3。**

## 1. Claude Code 沙盒語法（已查證）

版本 `claude 2.1.336`。來源：官方文件 `code.claude.com/docs/en/sandboxing.md` 與 `settings-reference.md`（2026-12-04 抓取）。

- macOS 使用內建 Seatbelt；預設關閉，`sandbox.enabled: true` 啟用；設定寫在 `.claude/settings.local.json` 即可，編輯後立即套用到執行中的工作階段。
- `sandbox.filesystem.denyRead` / `allowRead` / `allowWrite` / `denyWrite`：路徑慣例是 `/絕對`、`~/`；macOS 支援 `*`、`?`、`**`；較窄的規則優先。
- `sandbox.excludedCommands`：命令樣式與 `Bash(...)` 權限規則相同；**沒有萬用字元就是精確比對**；一個 Bash 呼叫中每個命令都要符合；含 `cd`、命令替換、重新導向、`sudo`／`eval`／`xargs` 等的呼叫維持在沙盒內。
- `sandbox.allowUnsandboxedCommands: false`（嚴格模式）：Claude 無法用 `dangerouslyDisableSandbox` 在被擋後重試。
- **沙盒只包住 Bash 指令與它啟動的行程。** 內建 Read／Edit／Write／Grep／Glob 工具、hooks、本機 MCP 伺服器、被 `excludedCommands` 比中的指令都不在沙盒內；Read 工具由權限 deny 規則與 PreToolUse hook 負責。
- 沙盒預設網路無直連出口；預設只能寫工作目錄與每人暫存目錄。

## 2. 設計

| 層 | 措施 | 擋什麼 |
|---|---|---|
| 工具層（既有） | 權限 deny 規則＋PreToolUse hook（R-P1） | Read、Edit／Write、Bash 字串層 |
| **作業系統層（新）** | 沙盒 `denyRead`：`<repo>/data/intake`、`<repo>/runs/TEST_G_INTERVIEW15`、`<repo>/pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*`、`<repo>/pilot_testing/**/*TEST_G_INTERVIEW15*`、`<repo>/guard_canary`（repo＝`/Users/adat/SMPF-MAS-v1` 與 `-r3int`）、`SMPF_R3_ISOLATION_DEV/*/cases/*TEST_G*` 與其 bundle | Bash 子行程，包含 python 腳本、執行時才組路徑（G-1）、指令替換（G-2）、base64 管道（G-3） |
| 嚴格模式 | `allowUnsandboxedCommands: false` | 被擋後以 `dangerouslyDisableSandbox` 重試 |
| 檔案系統權限 | `fs_permissions.py`：證據檔 0600、目錄 0700（只去掉 group／other） | 其他本機帳號與 group／other 行程 |
| 輸出層（R-P2） | 輸出閘門 `--auto-protected` | 測試輸出意外帶出 bundle 的文字片段 |

### 2.1 為什麼不對證據檔做「擁有者也不能讀」的權限

在合成目錄實測（`scratchpad/os16/exp_fs.py`，結果存於報告）：

| 措施 | 同一使用者讀取 | git status |
|---|---|---|
| 0600／0700（已套用） | 可讀 | 乾淨 |
| `chmod 000` | **不可讀** | 顯示 `M`（git 讀不到內容而判為修改） |
| ACL `deny read`（擁有者） | **不可讀** | 顯示 `M` |
| `chflags uchg` | 可讀，**不可寫** | 乾淨；`git checkout --`（內容相同）成功 |

結論：擁有者也不能讀的權限會讓約 7 個讀取 `data/intake` 的回歸測試與 git 失敗，因此**不採用**；唯一能同時保護又不破壞回歸的做法是把證據移出專案樹或改由另一個作業系統使用者持有，那就是 R-P3，**未核准、未實作**。`uchg`（不可變旗標）可保全證據不被誤改或誤刪，**已驗證可行但未套用在證據檔**（會使日後依機構要求搬移或刪除時多一個步驟；可隨時用 `chflags nouchg` 復原）；只套用在控制腳本（見 §4）。

### 2.2 回歸測試與沙盒的衝突，以及解法

約 7 個測試檔會讀 `data/intake` 的真實檔案，在沙盒內會失敗。解法：把回歸改由一條**精確命令列**在沙盒外執行：

```
/opt/miniconda3/bin/python3 -B /Users/adat/SMPF-MAS-v1-r3int/tools/guards/output_gate.py --mode length --max-line 600 --auto-protected -- bash /Users/adat/SMPF-MAS-v1-r3int/tools/guards/run_regression.sh
```

（`--max-line` 設 600：完整回歸輸出有兩行 ResourceWarning／測試標題超過 400 字、最長 487 字，內容無證據；證據片段由雜湊比對攔截，長度只是安全網。閘門第一次因此中止、第二次因 metadata 字串造成誤報，兩次都已修正並記錄於下方 §5.1。）

- 這整行是 `excludedCommands` 的一個**精確條目**（無萬用字元）：多一個參數、串接其他指令、改任何旗標，都維持在沙盒內（已用獨立的 Claude Code 工作階段實測，見 §5）。
- 輸出閘門是外層行程，先把證據檔載入記憶體（只存雜湊），輸出有任何一行過長或含證據片段就整批中止、不輸出（結束碼 3）。
- `run_regression.sh`：不接受參數；根目錄固定；若 `tests/`、`smpf_mas/`、`tools/` 與 HEAD 不同（含未追蹤檔）就拒絕執行（結束碼 67），所以可能印出證據的測試程式必須先**提交**才能被這個入口執行（可稽核）。
- **殘餘風險（誠實）：** 這個入口在沙盒外執行，讀得到證據；它只防「任意指令」，不防「已提交的惡意測試程式」。輸出閘門只比對 `data/intake` 底下 bundle／research_intake 檔案的文字片段，不涵蓋其他受保護檔案。

## 3. 設定內容

`python3 tools/guards/os_sandbox_settings.py --project-dir <dir> --print` 會印出完整區塊。摘要：

```json
"sandbox": {
  "enabled": true,
  "allowUnsandboxedCommands": false,
  "failIfUnavailable": false,
  "filesystem": {
    "denyRead": ["…（§2 的路徑）…"],
    "allowWrite": ["/Users/adat/SMPF-MAS-v1-r3int", "/Users/adat/smpf-eval-web", "/Users/adat/Desktop",
                   "/Users/adat/.claude/projects/-Users-adat-SMPF-MAS-v1/memory", "/private/tmp/claude-501"]
  },
  "excludedCommands": ["<上述精確回歸命令列>", "docker *"]
}
```

- `failIfUnavailable` 設 `false`：沙盒無法啟動時回退為未沙盒（不阻擋啟動）；改 `true` 會在無法啟動時讓 Claude Code 退出（較嚴，但可能讓你無法啟動，需自行用編輯器修設定）。
- `docker *`：本機網站測試需要；Docker 守護行程在沙盒外，**`docker run -v`／`docker cp` 仍可由守護行程讀主機檔案（殘餘缺口 G-9）**，沙盒擋不住，只有守門 hook 的字串層規則。
- 寫入：預設只能寫工作目錄；`allowWrite` 加了 r3int、網站 repo、桌面、記憶資料夾、暫存區。其他路徑的寫入會被擋，錯誤為 `Operation not permitted`，需要時請加進 `allowWrite`。

## 4. 控制腳本的完整性（`chflags uchg`）

**建議但未套用。** 對 `tools/guards/` 內的守門與沙盒相關腳本套用 `chflags uchg`（不可變旗標），可防止被誤改或被替換成會繞過控制的版本；合成實測：可讀、不可寫、git status 乾淨、內容相同的 `git checkout --` 成功。未套用的原因：套用後這些檔在你需要提交變更或合併時會失敗（`Operation not permitted`），而沙盒啟用後提交本來就需要你介入（見 §5.1），不要再疊一層。需要時：`chflags uchg <檔案>`；復原：`chflags nouchg <檔案>`。（證據檔也可以用同一方式保全，同樣未套用。）

## 5. 驗證（合成金絲雀；獨立無頭 Claude Code 工作階段，cwd＝拋棄式專案）

做法：`scratchpad/os16/harness.py` 建立拋棄式專案（含合成的 `data/intake`、`runs/TEST_G_INTERVIEW15`、`guard_canary`、`pilot_testing` 等，內容是 `SYN-CANARY-TEXT-*`），把 `os_sandbox_settings.build_sandbox_block()` 產生的區塊寫入該專案的 `.claude/settings.local.json`，先在沙盒外跑一次探測腳本作基線（證明探測有效：這些指令在沒有沙盒時都會洩漏），再用另一個 `claude -p` 工作階段在沙盒內跑同一支探測腳本，從探測寫出的檔案讀結果。不影響目前工作階段的設定。

結果見報告 `O1_作業系統層防護.md` §繞過矩陣。重點：G-1（執行時組路徑）、G-2（指令替換）、G-3（base64 管道）、`python -c open()`、`find -exec`、`cp`、符號連結別名、背景行程、`python subprocess`、`grep -r`、`ls` 目錄列舉，**全部被作業系統層擋住**（`Operation not permitted`）。仍可讀的是 **G-8：git 物件庫**（證據已追蹤在 repo 的 `.git/objects` 裡，`git show`／`cat-file` 可讀；sandbox 不能禁讀 `.git`，否則 git 全壞；只有 R-P3 才能根除）與 **G-9：Docker 守護行程**。

### 5.1 啟用後在真實工作階段的驗證與發現（2026-12-04，沙盒已啟用）

- **真實工作階段的金絲雀（合成，放在主 repo 目錄內）：** `cat`、`python open()`、G-1（執行時組出資料夾名）、G-2（指令替換）、G-3（base64 管道）、`find -exec`、`cp`、符號連結別名、背景行程、`ls`，**全部被擋**。
- **排除條目語意（獨立無頭工作階段）：** 精確回歸命令列在沙盒外執行；多一個參數、以 `&&` 串接其他指令、改一個旗標，全部維持在沙盒內；被擋後以 `dangerouslyDisableSandbox` 重試被忽略（嚴格模式生效）。唯一的例外觀察：開頭的 `cd <目前工作目錄> &&` 被視為空操作，不影響比對（對這個無參數入口無害）。
- **輸出閘門三次中止，原因與修正（詳報告）：** ①非 `-v` 輸出的進度點串是單一超長行（>400 字）；②閘門把 bundle 的所有字串當成證據片段，metadata 字串（證據類型、情境名稱等）使一般測試名稱誤報（359 行）；只載入 `original_evidence[].text` 後降為 0；③ `research_intake` 檔沒有訪談文字（只有專案 metadata），自動清單改為只含 bundle。入口改用 `unittest -v`、`--max-line 600`。
- **重大副作用（需要使用者決定）：沙盒啟用時，在 r3int（git 的連結工作樹）內的 `git add`／`git commit` 會失敗：** `Unable to create '/Users/adat/SMPF-MAS-v1/.git/worktrees/SMPF-MAS-v1-r3int/index.lock': Operation not permitted`。沙盒把 `.git/worktrees` 設為唯讀，`allowWrite` 加入該路徑無效（實測）。變通方式都屬於放寬沙盒，沒有擅自採用：(a) 你在自己的終端機提交；(b) 核准把 `git -C /Users/adat/SMPF-MAS-v1-r3int *` 加入 `excludedCommands`（只有逐字寫成這種形式的 git 呼叫會在沙盒外執行；含命令替換、重新導向、`cd` 的呼叫維持在沙盒內；git 在沙盒外能讀工作樹證據，但路徑必須逐字寫出，會被守門 hook 的字串層擋下，殘餘風險 G-15）；(c) 關閉沙盒。**本文件的這一節與桌面報告是在沙盒啟用後寫的，尚未提交（工作樹內只有這個文件有未提交變更）。**
- **git 噪音：** 在沙盒內 `git status` 會對被隱藏的追蹤證據路徑印出 `Operation not permitted` 警告；已用 `tools/guards/git_index_flags.py` 對追蹤的證據檔設定 `skip-worktree`（兩個 repo 各 506 個檔案），讓 git 不再把它們視為被刪除，`git add -A`／`commit -a` 也不會暫存「刪除」；仍會有目錄開啟警告（只在 stderr，用 `git status --untracked-files=no` 可避開）。`pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*` 底下追蹤的檔案尚未設旗標（需再提交一次小變更：把該路徑樣式加進 `git_index_flags.py` 的 `TREES`）。
- **副作用修復：** 先前建立精簡工作樹時，`git sparse-checkout` 在共用的 `.git/config` 留下 `core.sparseCheckout=true`（工作樹已全部移除），會使 `skip-worktree` 旗標被稀疏規則覆蓋；已用 `git config --unset core.sparseCheckout` 移除。`extensions.worktreeConfig=true` 仍在（無害）。
- **檔案權限：** 證據樹套用 0600／0700（兩個 repo 共 1864 個路徑，manifest 在 `~/Desktop/SMPF_FINAL_ACCEPT_20261204/backup_settings/fs_permissions_manifest.json`）；git status 乾淨、完整回歸 0 失敗。
- **殘留物：** 驗證時在 `/Users/adat/SMPF-MAS-v1/` 建立了一個只含編造文字的金絲雀資料夾，沙盒內無法刪除（連刪除也被擋，符合設計）。請你在終端機執行 `rm -r /Users/adat/SMPF-MAS-v1/guard_canary`（資料夾名稱含受保護 token，所以我不能用 Bash 指令字串寫出它的完整名稱以外的任何操作）。它是主 repo 的未追蹤目錄，不影響任何東西。

## 6. 殘餘缺口（誠實）

| 編號 | 缺口 | 說明 |
|---|---|---|
| G-8 | git 物件庫 | `git show`／`git cat-file` 讀 `.git/objects`；hook 擋已知字串，動態組出的物件名無法擋；R-P3 才能根除 |
| G-9 | Docker 守護行程 | `docker *` 被排除在沙盒外；守護行程可掛載主機路徑 |
| G-10 | 回歸入口被濫用 | 入口在沙盒外；已提交的惡意測試程式會讀得到證據；以乾淨樹檢查與輸出閘門降低，但不是邊界 |
| G-11 | 修改設定本身 | Edit／Write 工具可修改 `.claude/settings.local.json` 把沙盒關掉；由權限提示與自動審核把關，沙盒不能保護自己 |
| G-12 | 工具層：Grep／Glob | 本工作階段沒有這兩個工具；權限 deny 規則設計上涵蓋它們，但沒有實測 |
| G-13 | 子代理繼承 | 通用子代理已驗證（上一輪）；`smpf-*` 專用子代理與沙盒啟用後的重測由主工作階段做（`O1_subagent_verification_steps.md`） |
| G-15 | （僅在採用 §5.1 的 (b) 時）`git -C <r3int> *` 排除於沙盒外 | 沙盒外的 git 能讀工作樹證據；路徑須逐字寫出，字串層由守門 hook 擋；含命令替換、重新導向、`cd` 的呼叫維持在沙盒內；**目前未採用** |
| G-14 | 同一使用者的其他程序 | 不由 Claude Code 啟動的程序（你自己的終端機、其他工作階段）不在沙盒內；本措施是對 Claude Code 工作階段的控制 |

## 7. 復原

- 設定：`/Users/adat/Desktop/SMPF_FINAL_ACCEPT_20261204/backup_settings/` 有兩份啟用前的備份（`main_settings.local.json.bak`、`r3int_settings.local.json.bak`）。用 Edit／Write 工具把備份內容寫回兩個 `.claude/settings.local.json`；或 `python3 tools/guards/os_sandbox_settings.py --project-dir <dir> --revert --backup <備份檔>`（若 Bash 全壞則不能用，改用 Edit／Write 工具）。
- 權限：`python3 tools/guards/fs_permissions.py --root <repo> --revert --manifest ~/Desktop/SMPF_FINAL_ACCEPT_20261204/backup_settings/fs_permissions_manifest.json`（以 `output_gate.py` 包住執行）。
- 不可變旗標：`chflags nouchg <檔案>`。

## 8. 測試

- `tests/test_r3_os_level_controls.py`：13 項（設定區塊嚴格與涵蓋保護清單、與讀取守門保護清單一致、排除清單只有精確回歸命令列與 `docker *`、套用與復原往返且保留其他設定、`--print` 不改動；回歸入口拒絕任何參數與靜態性質；權限工具只去掉 group／other、保留擁有者與執行位、不跟隨符號連結、內容雜湊不變、可復原、乾跑只印計數；輸出閘門 `--auto-protected`）。全用合成檔。
- 沙盒本身的行為只能用無頭 Claude Code 工作階段驗證（需要 API），結果存於報告，不放進 unittest。
