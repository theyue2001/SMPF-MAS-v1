# 雙工具工作流程：Claude Code 與 Codex 共用同一套專案

## 一份規範、兩個入口
| 內容 | Claude Code | Codex | 單一來源 |
|---|---|---|---|
| 專案指令 | `CLAUDE.md`（自動讀） | `AGENTS.md`（自動讀，內容指向 CLAUDE.md） | `CLAUDE.md` |
| 七代理＋單一 LLM 角色提示詞 | `.claude/agents/*.md` 子代理 | `tools/codex_dispatch.py` 讀同一檔、去掉 YAML 後送給 `codex exec` | `.claude/agents/*.md` |
| 受保護路徑 | `.claude/settings.json` deny 規則（強制） | `AGENTS.md` 文字規範＋`codex_dispatch.py` 事後雜湊檢查 | `.claude/settings.json` |
| 流程（run / step / export） | `.claude/skills/*`（`/smpf-step` 等） | `AGENTS.md`「執行七代理語意階段」＋`codex_dispatch.py` | 引擎 CLI |
| 計算、Gate、紀錄 | `python -m smpf_mas`（兩者完全相同） | 同左 | `smpf_mas/` |

沒有任何角色提示詞或規範被複製成第二份，所以不會各自漂移。

## Codex 跑一個 run
```bash
python -m smpf_mas run --case 07_Pilot_Cases/synthetic_01 --condition B1 --backend claude_code
# --backend claude_code 的意思是「產生任務封包、由外部代理回答」，並不限定只能用 Claude；封包格式與引擎檢查兩邊相同
python tools/codex_dispatch.py <run_dir> --dry-run   # 先看下一步與提示詞
python tools/codex_dispatch.py <run_dir>             # 迴圈派送，遇人工決策停止
```
遇到 `human_decision`：到本機 UI 或自己的終端機用 `decide` 決定，再重跑 `codex_dispatch.py`。

## 安全檢查（`codex_dispatch.py`）
每次呼叫 Codex 前後，對「受保護路徑」與「run 目錄（排除該封包的 output 檔）」做 SHA-256 比對；有任何多餘變動即停止（結束碼 2）。Codex 的 `workspace-write` sandbox 允許寫整個專案，這個檢查是補上 Claude Code 子代理 `tools: Read, Write` 所提供的範圍限制。

## 未驗證事項（請先小規模試）
- 撰寫時這台機器沒有安裝 `codex`，`codex exec --sandbox workspace-write -C <dir> -` 的旗標是依 Codex CLI 文件寫的，**尚未實際執行過**。請先用合成案例 `synthetic_01` 跑一次，確認旗標與你安裝的版本相符。
- 模型輸出的品質與 Claude 不同，引擎的硬檢核仍會擋格式問題，但語意品質需自行評估。
