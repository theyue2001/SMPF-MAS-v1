# R3 B8｜文件同步（引擎 0.20.0）

2026-11-30｜DEVELOPMENT｜分支 `dev/r3-integration`｜依據 `RD-R3-SHEET-20261130`（D1-1：B8）、§7-B2（只在新分支修改受保護路徑）

**範圍**（工作計劃 B8）：
1. 同步 `CLAUDE.md`、`AGENTS.md`、`.claude/agents`、`smpf_mas/prompts` 與技能：移除 B2 預設與選法敘述。
2. 套用 v0.11 手冊 02–08 的修訂。
3. 對照 R3-R01–R10 與舊 R01–R14。
4. 只留一份現行手冊、一個入口，舊文件在版本索引中標為歷史。

驗收：共同規則與提示的 A/B 一致性（hash）。

**沒有改動**：
- 公式：`smpf_scoring.py` 雜湊仍為 `c2edfc6a…`。
- 量尺、SOC 權重、排序政策、Gate 判準。
- `allow_formal_run=false` 不變。

## 0. 受保護路徑：Claude Code 寫入被擋，改由你套用

我嘗試把 v0.11 手冊檔案複製到 repo 時，Claude Code 的自動模式安全判斷拒絕了這個指令。這些路徑受 `.claude/settings.json` 保護：00–08 資料夾、`CLAUDE.md`、`README.md`、`DECISION_REGISTER.md`、`CHANGELOG_*`、`PACKAGE_COMPLETENESS.json`。

雖然 §7-B2 已授權在新分支修改，我沒有繞過這道防線，**受保護路徑一個檔案都沒改**。這部分改成兩樣東西：
- **套用腳本** `tools/apply_v011_manual.py`：由你在自己的終端機執行。
- **CLAUDE.md 合併提案**：`docs/r3_b8_proposed/CLAUDE.md`，逐段說明見 `docs/R3_B8_CLAUDE_MD_PROPOSED.md`。

### 套用腳本做什麼

寫入任何檔案前，腳本先完成以下檢查：
1. 從下載的 R3 更新 ZIP 取出手冊 ZIP，處理 CP950 檔名。
2. 逐檔比對手冊自帶的 `MANIFEST_R3_SHA256.json`：83 檔，全部相符。
3. **三方比對**：手冊封存了 v0.10 原版。repo 中的檔案只有在仍等於 v0.10 原版時才會被取代，所以不會蓋掉本地修改；有任何衝突就整批拒絕。實際比對結果：除 `CLAUDE.md` 外，所有被修訂的檔案在 repo 中都仍是 v0.10 原版，沒有衝突。
4. **CLAUDE.md 不取自手冊**：只有加 `--claude-md` 才安裝合併提案，而且只覆蓋本提案依據的那一版（SHA-256 `990a009d…`）。
5. 套用後確認引擎的 v0.10 釘選檔沒有變動。

指令：

```
cd /Users/adat/SMPF-MAS-v1-r3int
python tools/apply_v011_manual.py --zip "$HOME/Downloads/給岳 00_R3_UPDATE-20261130T011610Z-1-001.zip" --dry-run
python tools/apply_v011_manual.py --zip "$HOME/Downloads/給岳 00_R3_UPDATE-20261130T011610Z-1-001.zip" --claude-md
python -m unittest discover -s tests -t .
```

**套用的內容**：
- 複製 50 檔：29 個修訂檔、21 個新檔。新檔包括：
  - `00_兩組共同分析規則_R3.md`、R3_02、R3_03、R3_04
  - `R3_輸出與欄位映射.md`、`R3_audit_extension.schema.json`、`R3_缺口補測.md`
  - 新的 08 實驗控制與評估八份
  - `CHANGELOG_v011.md`、`MANIFEST_R3_SHA256.json`、`R3_封裝核對紀錄.md`
  - 封存區 `歷史封存_不可作現行指令/`
- 移除 9 檔，內容都已在手冊的封存 ZIP 中：
  - 舊 08 的四份文件與兩份範本
  - 根目錄的 v0.10 Word 手冊
  - `CHANGELOG_v09.md`、`CHANGELOG_v010.md`（封存區內有相同的副本）

**我在 scratchpad 的 repo 副本上實測過**（沒有寫入本 repo；證據在 `docs/r3_b8_proposed/apply_test_evidence.json`）：
- 套用結果：複製 50、移除 9、衝突 0。
- 套用後全部測試 1247 項通過。略過 13 項，其中 8 項是因為副本沒有放 `runs/`、`backups/`。
- A/B 一致性仍成立。

**建議的後續步驟（由你決定）**：在 `.claude/settings.json` 的 deny 清單加上四個新路徑：`CHANGELOG_v011.md`、`MANIFEST_R3_SHA256.json`、`R3_封裝核對紀錄.md`、`歷史封存_不可作現行指令/**`。權限設定沒有替你改。

## 1. 舊規則集不受手冊更新影響（v0.10 釘選）

引擎在執行時會讀 14 個 v0.10 檔案，手冊修訂了其中多數：
- `02_SMPF_Method_Rules/method_rules_v07.json`：存進每個 run，也放進封包。
- 三份方法 SOP：放進封包。
- 04 資料夾的 8 份角色規格：放進封包。
- 第四階段的 `prioritization_output.schema.json`：v0.11 把 P 從可選的最終方法中拿掉。
- 舊 08 的盲評範本：LEGACY 的 `evaluation/blind.py` 使用。

如果直接套用，舊規則集的 run 會改用新文字，最終方法為 P 的舊 run 也會變成 schema 不合格。

**作法**：
- 這 14 個檔案的 v0.10 原版放在 `smpf_mas/spec_pins/v0.10/`，`PINS.json` 記錄各檔雜湊。每一檔都與手冊封存的原版逐位元組相同。
- `util.spec_file(rel, r3)` 決定讀哪一份：R3 的 run 讀現行手冊，舊規則集讀釘選檔。
- 套用到的地方：角色規格、方法 SOP（`compose_prompt` 以封包的 `+R3` 判斷）、`rules/method_rules`（建立 run 時依設定判斷），以及第四階段的交接驗證（`handoff.validate(..., r3=)`）。
- 盲評範本固定用釘選檔（LEGACY D08）。

**目前行為不變**：手冊還沒套用，釘選檔與現行檔相同，所以全部測試結果不變。

## 2. 隔離執行套件

- **各自的操作規則**：研究者的套件範本已經給 A、B1 各自的操作規則（`單一LLM操作規則.md`／`多代理系統操作規則.md`），內容與手冊的 R3_02、R3_03 相同。所以共用引擎複本現在排除 R3_02、R3_03（`common_engine_excluded`），每組只拿到自己的那一份。
- **不再複製 08**：`08_Evaluation_Protocol` 不再放進執行套件。理由是 v0.11 CLAUDE.md 規定「不得把評估材料讀入正式分析代理」；實驗控制規則由各範本的「實驗控制規範」提供；引擎執行時也不讀 08。
- 已加入測試。

## 3. 代理、技能與 AGENTS.md

| 檔案 | 改動 |
|---|---|
| `AGENTS.md` | 加上 R3：M 預登錄為最終排序，沒有人選法；只有 A 與 B1；共識評分；具名真人安全覆核。「正式四案」改為「正式案例」。受保護清單加上手冊的新路徑 |
| `smpf-prioritizer` | 最終方法的來源：R3 是預登錄政策，舊規則集是設計團隊。partial／blocked 不顯示名次 |
| `smpf-coordinator` | R3 沒有方法決策；待辦的人工輸入改為共識評分、安全覆核、研究者停止，都屬於本人 |
| `smpf-need-structurer`、`smpf-soc-evaluator` | R3 不發 `assess_importance`／`evaluate_soc` 封包，k 與 SOC 只來自使用者共識 |
| 技能 `smpf-experiment`、`smpf-pilot`、`smpf-run` | 預設 A 與 B1；B2 只供舊規則集；R3 設定不含方法決策；R3 的三種暫停 |
| 技能 `smpf-test-playbook` | 新增「R3 先讀」一節；原有表格標為舊規則集 |
| 技能 `smpf-export` | 說明改寫 |
| `smpf_mas/prompts` | **不改**。掃描後，其中沒有 B2 或設計團隊選法的敘述。R3 規則（`rules_r3.md`）在 B5 已兩組共用，改動提示詞會改變提示詞雜湊，沒有必要 |

## 4. R3 規則對照與版本索引

- **規則對照**：`docs/DECISION_REGISTER_SUPPLEMENT.md` 第 3 節（只增不改）列出 R3-R01–R10 與舊 R01–R14（v0.10.10）的逐條對照。舊 R05、R06、R14 在 R3 中不適用（k 與 SOC 改為使用者共識），其餘沿用、補充或取代。研究者的手冊 `DECISION_REGISTER.md` 不由工程端修改。
- **版本索引**：`docs/VERSION_INDEX.md`。入口是 `README.md`（手冊 v0.11），現行文件依序列出；舊手冊（HANDBOOK_v0.10.x）、舊同步提案、舊操作手冊、各輪報告、舊 run 與 pilot 都標為歷史。

## 5. A/B 一致性（hash）

`tools/r3_ab_consistency.py` 在 R3 下比對 A 與 B1 共做的任務：`context_analysis`、`structure_needs`、`translate_qfd`。

| 檢查 | 套用前 | 套用後（副本） |
|---|---|---|
| A 的完整指示與 B1 去掉角色規格後的指示逐位元組相同 | 3／3 | 3／3 |
| A 的自檢含 B1 語意 QC 的 R3 判準 | 是 | 是 |
| 研究者範本中兩組的共同分析規則相同 | 是 | 是 |
| 手冊的 `00_兩組共同分析規則_R3.md` 與範本的副本相同 | （手冊未套用） | 是 |

雜湊表：
- `docs/r3_b8_proposed/ab_consistency_before_apply.json`
- `docs/r3_b8_proposed/ab_consistency_after_apply_scratch.json`

## 6. 驗收（`tests/test_r3_b8.py`，9 項；另 `tests/test_isolation.py` 新增 1 項）

| 驗收 | 結果 |
|---|---|
| 釘選檔雜湊完整，涵蓋所有被修訂、而且執行時會讀的檔案 | PASS |
| 模擬手冊更新（暫存根目錄）：R3 封包的角色規格與 SOP 用新版，舊規則集的封包用 v0.10 | PASS |
| `rules/method_rules`：R3 的 run 存新版，舊規則集存 v0.10 | PASS |
| 第四階段 schema：舊規則集可以 P 為最終方法；套用 R3 schema 後，R3 的 run 只接受 M | PASS |
| 盲評範本使用釘選的 LEGACY 副本 | PASS |
| A/B 一致性雜湊表全部一致 | PASS |
| 套用腳本：dry run 不寫入；本地修改造成衝突時整批拒絕；CLAUDE.md 版本不符時拒絕；不會取用手冊的 CLAUDE.md；與 manifest 不符時拒絕 | PASS |
| 提案 CLAUDE.md：開頭是 v0.11 原文，保留禁止事項與開發授權要點，不含已取代的句子 | PASS |
| 技能、代理與 AGENTS.md 沒有 B2 預設，R3 下也沒有設計團隊選法 | PASS |
| 執行套件不含 08、R3_02 與 R3_03 依條件排除 | PASS |

**回歸**：共 1247 tests OK（skipped=5）。

## 7. 待你處理或確認

1. **套用手冊與 CLAUDE.md**：執行第 0 節的指令。或者明確同意，並在權限設定中開放，由我寫入。
2. **CLAUDE.md 提案的三個確認點**：見 `docs/R3_B8_CLAUDE_MD_PROPOSED.md` 末段。
   - 保留 v0.10 的禁止事項。
   - 研究者停止（`r3-stop`）是否不在模擬授權內。
   - 開頭的英文原文照錄。
3. **權限設定**：是否把手冊的新路徑加入 `.claude/settings.json` 的 deny 清單。

仍待研究者決定：M（正式模型）、Q1（「免費」類需求）、Q2（重複證據）、ENG-RC-EVIDENCE。
