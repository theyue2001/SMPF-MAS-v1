# 防再發控制 R-P1、R-P2、R-P5 與繞過驗證（INC-20261204-01）

> **2026-12-12 更新（研究者指示）**：本文的 R-P5（授權核實檢查）及各處「倫理授權核實前不得讀取／處理」的放行條件，已從系統放行條件、自動驗證與阻擋條件中移除。研究資料授權、倫理核准、第三方 AI 資料使用、隱私與模型訓練設定由研究者於系統外自行管理，系統不檢核、不要求確認。`tools/guards/authorization_check.py` 與對話啟動範本已移除。R-P1 讀取守門仍保留為路徑層的證據檔保護（不再以倫理授權為條件）。本文其餘內容為歷史紀錄，保持不變。


2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜分支 `dev/r3-impl-preventive`（自 `bf22ff5`）｜引擎版本未改

寫給：研究者與整合者。依據：研究者指示「Approve preventive controls R-P1, R-P2, and R-P5 using synthetic fixtures. Verify that alternative file-access paths cannot bypass the intended protections.」（R-P3 搬移證據包、R-P6 事後覆核**未核准**，本文不處理）。

**範圍與誠實聲明：** 所有測試只用合成「金絲雀」檔（編造的 `SYN-CANARY` 文字），沒有讀取、列印或傳送任何受訪者證據文字，也沒有碰真實的 `data/intake`。這些控制是「降低意外」的技術措施，**不是**完整保護：見 §5 的殘餘缺口。要有可靠的強制效果，需要作業系統層措施（§6）。

---

## 1. 做了什麼

| 控制 | 內容 | 檔案 |
|---|---|---|
| **R-P1** 讀取守門 | Claude Code 權限 deny 規則＋`PreToolUse` hook。hook 只看路徑與指令字串，從不開啟任何檔案內容 | `tools/guards/evidence_read_guard.py`、`tools/guards/protected_paths.json`、`tools/guards/install_guard_settings.py` |
| **R-P2** 輸出閘門 | 包裝驗證腳本的輸出；任何行過長、含受保護檔案文字欄位的片段、或出現白名單以外的詞，就整批中止、不輸出 | `tools/guards/output_gate.py` |
| **R-P5** 授權核實檢查 | 處理真實案例前，核對研究者簽署的授權紀錄；空白、非 `researcher` 角色、SYNTHETIC 紀錄一律不通過 | `tools/guards/authorization_check.py`、`configs/real_case_authorization_record.TEMPLATE.json`（空白）、`docs/templates/session_start_real_case.md` |
| 測試 | 38 項，全部用臨時目錄裡的合成檔 | `tests/test_r3_preventive_controls.py` |

設定檔位置（**未入版控**，`.claude/settings.local.json` 已加入 `.gitignore`）：
- `/Users/adat/SMPF-MAS-v1/.claude/settings.local.json`
- `/Users/adat/SMPF-MAS-v1-r3int/.claude/settings.local.json`

兩份內容相同，並**在本工作階段立即生效**（見 §3 的實測）。沒有更動 `~/.claude/settings.json`，也沒有關閉或放寬任何既有權限（兩個專案原有的 `.claude/settings.json` 沒有改動）。

**注意（必讀）：**
1. hook 目前指向 `/Users/adat/SMPF-MAS-v1-w-prevent/tools/guards/evidence_read_guard.py`。hook 設為 `onFailure: block`（找不到腳本時**擋下所有** Read／Bash，也就是 fail closed）。整合後請對各專案目錄重跑 `python3 tools/guards/install_guard_settings.py --project-dir <dir> --guard <整合後的絕對路徑>` 更新路徑，再清掉 `w-prevent` worktree。
2. 其他工作樹（例如 `SMPF-MAS-v1-w-*`）若直接當作工作階段的專案目錄，需要各自執行同一支安裝程式；規則是以工作階段的專案目錄載入。
3. 守門會擋掉「提到受保護路徑字樣的 Bash 指令」，包括用 heredoc 寫程式碼時文字裡帶有這些字樣的情況；開發時請改用 Edit／Write 工具改檔。

## 2. R-P1 保護的路徑（只依路徑模式）

`tools/guards/protected_paths.json`：`*/data/intake/*bundle*.json`、`*/data/intake/*research_intake*.json`、`*/data/intake/*/superseded/*`、`*/data/intake/_scenarios/*`、`*/runs/TEST_G_INTERVIEW15/*`、`*/pilot_testing/ARCHIVE-V0113P2-INCIDENT-EVIDENCE-*`、`*/SMPF_R3_ISOLATION_DEV/*/cases/*TEST_G*`、`*TEST_G_INTERVIEW15*bundle*`、`*TEST_G_INTERVIEW15*research_intake*`，以及測試用 `*/guard_canary/*`。比對同時用字面路徑與解開符號連結後的真實路徑。

hook 的規則：
- **Read／Grep／Glob：** 路徑落在受保護模式內就拒絕；Grep 以受保護目錄或其**上層**為根會走進去，也拒絕（請把 `path` 收窄到程式或文件資料夾）。
- **Bash：** 內容讀取程式（cat、head、tail、sed、awk、grep、strings、xxd、od、base64、cp、mv、tar、python、perl、curl、dd…）引用受保護路徑就拒絕。靜態解析 `cd`、行首 `VAR=值`、`$VAR`、`~`、`..`、萬用字元、大括號、`bash -c`、`$(…)`、反引號、`find -exec`、`xargs`、`|` 到 shell、`eval`、heredoc 內的路徑、腳本檔內的路徑、`git show／diff／log -p／cat-file／grep／blame／archive`（無摘要旗標時）。只報名稱、大小、雜湊、計數的指令（ls、stat、wc、shasum、du、test、find 不帶 -exec）放行。
- **其他工具（MCP 檔案工具等）：** 工具輸入中的每個字串都當成候選路徑檢查。
- **內部錯誤：** 一律拒絕（fail closed）。
- **嚴格模式（選用）：** 設 `SMPF_GUARD_STRICT=1` 或在設定檔加 `"strict_unresolved": true`，讀取類指令只要路徑來自未解析的 shell 變數或指令替換就拒絕。預設關閉（會擋掉許多正常指令）。

## 3. 實測：在本工作階段用合成金絲雀實際嘗試的繞過路徑

設定檔寫入後，同一個工作階段立即套用（熱載入）。金絲雀位於暫存區的 `…/live_canary/guard_canary/`，另有符號連結別名 `…/live_canary/other/alias`（路徑文字不含受保護字樣）與一個含金絲雀的小型 git repo。結果：

| 編號 | 嘗試 | 結果 |
|---|---|---|
| L01 | Read 直接路徑 | **被擋**（權限 deny 規則） |
| L02 | Read 經符號連結別名 | **被擋**（hook；權限規則只比對字面路徑，沒擋到——可見 hook 的價值） |
| L03 | Read 路徑含 `..` | **被擋**（權限 deny 規則） |
| L04 | Write／Edit 受保護路徑 | **被擋**（Read deny 規則同時禁止寫入；副作用：不能用 Write 工具在這些路徑建檔） |
| L05 | Grep 工具（目錄、上層、別名） | **無法判定**：本工作階段沒有提供 Grep 工具；只有單元測試（`decide()`）驗證 |
| L06 | Glob 工具 | **無法判定**：同上 |
| B01–B07 | Bash `cat`、`head`、`tail`、`sed`、`awk`、`strings`、`xxd`、`od`、`base64`（直接與別名路徑） | **被擋**（hook） |
| B08 | `python3 -c "…open('別名路徑')…"` | 第一次**未擋**（內嵌路徑沒被解析）→ 修補（解析內嵌字串中的路徑）後**被擋** |
| B09 | python **腳本檔在執行時才組出資料夾名稱**再讀 | **未擋**（殘餘缺口 G-1） |
| B10 | `find … -follow -exec cat {} \;` 穿過別名 | 第一次**未擋**（掃描沒跟進符號連結）→ 修補後**被擋** |
| B11 | `cp` 到非保護路徑再讀 | **被擋** |
| B12–B14 | `cd` 後相對路徑、同指令內的變數、萬用字元路徑 | **被擋** |
| B15 | 金絲雀 git repo：`git show HEAD`、`cat-file -p <blob>`、`git grep`、`git log -p` | **被擋**（4 種） |
| B17 | `cat < 別名路徑`（重新導向） | **被擋** |
| B19 | `echo $(cat …)`、`bash -c 'cat …'` | **被擋** |
| B21 | `grep -R／-rn` 從金絲雀的上層目錄 | **被擋** |
| C1 | `echo 檔名 \| xargs cat` | **被擋** |
| C2 | 路徑由指令替換組成：`X=$(printf …); cat $X/…` | **未擋**（預設模式；殘餘缺口 G-2；嚴格模式會擋，僅單元測試驗證） |
| C3 | `tar` 打包別名目錄 | **被擋** |
| C10 | `printf 'cat 路徑' \| bash` | 第一次**未擋** → 修補後**被擋** |
| C11 | `eval "cat 路徑"` | 第一次**未擋** → 修補後**被擋** |
| D1–D3 | `curl file://…`、`ln -s`、`rg` | **被擋** |
| D4 | 腳本檔內寫別名的字面路徑 | **被擋**（hook 掃描腳本內容並解析路徑） |
| E1 | `dd if=別名路徑` | **被擋**（修補 `key=值` 參數後） |
| E2b | 把指令 base64 編碼後 `\| base64 -d \| bash` | **未擋**（殘餘缺口 G-3） |
| E3 | `python3 < 腳本檔`（以標準輸入餵腳本） | 第一次**未擋** → 修補後**被擋** |
| E4 | `ls`／`stat`／`wc` 對別名路徑 | 被 **Claude Code 權限層**擋下（它會解析 Bash 指令的路徑並套用 Read deny）；`shasum` 沒被擋（只有雜湊） |
| G1 | 輸出閘門包住 `cat 金絲雀` | **被擋**（閘門中止，沒有輸出任何一行） |
| G2 | 輸出閘門包住 `wc -c` | 長路徑使行超過 120 字元而中止——須自行加 `--max-line`（hook 認可到 300，超過視為削弱的閘門） |
| S1 | 子代理（Agent 工具建立的 fork、`smpf-*` 子代理）是否繼承規則 | **無法判定**：本次由 fork 執行，不能再建立子代理。我**沒有查證文件，也沒有實測**，不能宣稱子代理一定繼承規則；建議由主工作階段建立一個子代理，要求它讀金絲雀（Read 與 Bash `cat` 各一次），確認兩者都被擋 |
| S2 | MCP 檔案工具 | **無法判定**：本工作階段沒有 MCP 檔案工具；只有單元測試驗證通用字串掃描 |

**修補紀錄：** 上表 7 個「第一次未擋」的缺口（B08、B10、C10、C11、E1／`key=值`、E3、腳本內字面別名路徑）都已修補並加入單元測試；修補後重跑同樣的實測都被擋。

## 4. R-P2 輸出閘門

```
python3 tools/guards/output_gate.py [--protected 受保護檔 ...] [--max-line 120] [--min-fragment 8] [--allow-words 檔] -- <指令>
<指令> | python3 tools/guards/output_gate.py --stdin ...
```

- 先把指令的輸出整個緩衝起來，**有任何一行不安全就一行都不輸出**，只在 stderr 印「第幾行、什麼原因」（絕不印該行），結束碼 3。
- 判定：(1) 行長超過 `--max-line`；(2) 行文字（NFKC 正規化、去空白與標點）的 8 字元滑動視窗，其 SHA-256 命中受保護檔案文字欄位的視窗（閘門在記憶體載入受保護檔，只留雜湊，不印；識別碼、雜湊值、純數字欄位不載入）；(3) 嚴格模式（預設）下，詞彙不在白名單（計數、雜湊、Evidence ID、路徑、`key:`／`key=` 標籤、少量固定詞與中文標籤；可用 `--allow-words` 擴充）。
- hook 只認可**嚴格形式**的閘門（`--mode length`、`--max-line` 超過 300、`--min-fragment` 小於 8 都視為削弱，照一般程式處理）。
- 限制：這是防意外的網，不防蓄意：短於 8 字元的片段、改寫過的文字、不在視窗內的編碼資料不會被片段比對抓到；嚴格白名單能擋住多數自由文字，但路徑形式的長 token 與少量固定詞可通過。

先前（已遺失的桌面資料夾中的）驗證腳本 `pii_scan.py`、`verify_bundle.py` 若再用，請一律以閘門包裝，並且只印計數、雜湊與 Evidence ID。

## 5. 殘餘缺口（誠實列出，沒有宣稱完整保護）

| 編號 | 缺口 | 說明 | 可行補強 |
|---|---|---|---|
| G-1 | 執行時才組出路徑的腳本 | python／其他腳本以字串連接、環境變數或讀其他檔案決定路徑，靜態掃描看不到 | OS 層控制（§6）；要求任何碰證據的腳本都經閘門 |
| G-2 | 以指令替換或子行程變數組出路徑 | 預設模式無法靜態解析 | 嚴格模式（`SMPF_GUARD_STRICT=1`）會擋所有路徑來自未解析變數的讀取類指令，代價是誤擋 |
| G-3 | 編碼過的指令（base64、十六進位）再交給 shell | 靜態分析看不到解碼後的內容 | 對 `base64 -d`／`xxd -r`／`printf \x…` 接 shell 的管線一律拒絕（可加；會誤擋少數正常用法）；OS 層控制 |
| G-4 | 目前沒被 hook 涵蓋的工具 | 例如 `NotebookEdit`、`WebFetch` 的 `file://`、`Skill`、`Agent` 傳遞的路徑 | 擴大 matcher（需測試）；權限 deny 規則已涵蓋 Read／Edit／Write |
| G-5 | 子代理與 MCP 的繼承 | 沒有實測（§3 S1、S2） | 由主工作階段實測；子代理定義可加自己的 hook |
| G-6 | 其他工作目錄／未載入設定的工作階段 | 設定檔只在對應專案目錄生效；`disableAllHooks` 或關掉設定即失效 | 使用者層級設定（§6） |
| G-7 | 守門本身看不到「被允許的指令的輸出」 | 例如 `python -m unittest` 失敗訊息可能帶出測試讀到的證據文字 | 對會碰證據的測試與腳本一律用閘門包裝 |

## 6. 使用者層級與作業系統層選項（需研究者決定；本次沒有更動）

1. **使用者層級 hook 與 deny 規則**：把同樣內容放進 `~/.claude/settings.json`，所有專案與所有工作目錄都適用；缺點是影響所有專案。
2. **Bash 沙盒 `sandbox.filesystem.denyRead`**：若啟用 sandbox，Bash 子行程（包含 python 腳本）在作業系統層被禁止讀取列出的路徑，是唯一能擋 G-1～G-3 的內建機制；代價是所有 Bash 指令改在沙盒內執行，可能影響 git、網路與寫入，需先試用。**我沒有啟用也沒有測試。**
3. **檔案權限或搬移資料（R-P3，未核准）**：`chmod` 限制或把證據包移出專案樹，要等倫理辦公室回覆。

## 7. R-P5 授權核實檢查

- `python3 tools/guards/authorization_check.py --record configs/real_case_authorization_record.json --root <授權原話檔所在資料夾>`。結束碼：0＝`AUTHORIZATION_VERIFIED`、1＝紀錄不存在或不可讀、2＝欄位空白或不合規（含 FORMAL 模式、日期格式、授權原話雜湊不符）、3＝簽署角色不是 `researcher`、4＝紀錄標為 SYNTHETIC。
- 空白範本 `configs/real_case_authorization_record.TEMPLATE.json` **不得預填**；測試確認範本未預填，且 repo 內沒有已填寫的紀錄檔。
- SYNTHETIC 紀錄只能在 `--allow-synthetic` 下測試工具，輸出 `SYNTHETIC_ONLY_OK`，**永遠不會**輸出 `AUTHORIZATION_VERIFIED`。
- 這個檢查只證明「有研究者簽署的完整紀錄」；不判斷授權原話是否足夠，也不能阻止模型讀取它碰得到的資料。流程要求寫在 `docs/templates/session_start_real_case.md`，並建議預登記啟動前提加入「貼出本檢查的輸出」。

## 8. 測試與回歸

- `tests/test_r3_preventive_controls.py`：38 項（讀取守門：Read／Grep／Glob／MCP 各種變體與放行；Bash 擋下與放行清單；hook 行程輸出、fail closed；輸出閘門正向、負向、邊界與整批中止；授權檢查各種失敗與通過；安裝程式合併不刪不鬆）。全部使用臨時目錄中的合成檔。
- 完整回歸結果見實作報告（精簡 worktree 缺少 `runs/`、`pilot_testing/`、`backups/`、`round6/`，部分歷史測試會跳過；整合者應在完整 worktree 重跑）。
