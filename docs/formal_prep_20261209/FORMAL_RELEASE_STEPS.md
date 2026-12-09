# 正式套件放行：現況與你要做的最後一步

引擎端已就緒（`RD-R3-FORMAL-PACKAGING-20261209`）。**步驟 1 到 4 開發端已依研究者允許完成**；只剩第 5 步（核准項寫入與提交），這一步依核准檔自己的規定只能由研究者本人做。

## 已完成（2026-12-09）
| 步驟 | 結果 |
|---|---|
| 1 案例草稿補 `verified_by` | 已補為「廖千岳（研究者聲明；對話委派轉錄）」，檔案權限 600 |
| 2 讓 git 樹乾淨且草稿不會被提交 | 已寫入 `.git/info/exclude`，`git status --short` 為空 |
| 3 兩個雜湊 | 案例檔 SHA-256 `f411590a…ddb0`；引擎輸入雜湊 `e0c37347…8850`；36 筆證據、case_type real |
| 4 逐字授權原話與雜湊 | 原話紀錄 `authorization_work/FORMAL_RELEASE_ANSWERS_20261209.md`（已提交）；核准項已填妥，引擎自己的 `entry_problems(formal)` 檢查為空 |

核准項（已填妥、**尚未生效**）：`formal_release_approval_FILLED_NOT_ACTIVE.json`。

## 第 5 步：你本人把核准項放進核准檔並提交
先讀一遍 `FORMAL_RELEASE_ANSWERS_20261209.md` 的「如實註記」（你沒有另外寫一句專門授權正式處理的話；若要用自己的措辭，改核准項的 `authorization_quote` 並重算 `authorization_quote_sha256`）。確認後在 repo 根目錄貼：

```
python - <<'E'
import json
f = 'configs/isolation/restricted_real_case_approvals.v1.json'
d = json.load(open(f, encoding='utf-8'))
e = json.load(open('docs/formal_prep_20261209/formal_release_approval_FILLED_NOT_ACTIVE.json', encoding='utf-8'))['entry']
d['approvals'].append(e)
json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('approvals:', len(d['approvals']))
E
git add configs/isolation/restricted_real_case_approvals.v1.json
git commit -m "Researcher FORMAL release approval for FORMAL_INPATIENT_SUPPORT_01"
git status --short
```
最後一行要是空的。

## 第 6 步：告訴我「核准已提交」
我會建 A/B1 正式套件（`isolation build --formal --approval-id APR-FORMAL-INPATIENT-01 --config 簽署的 FORMAL 設定`）、`verify`、`verify-pair`、`preflight`、產生 13 項凍結草稿，然後停在你的簽核。

---
不要做：不要提交案例草稿、不要把基準內容放進專案、套件建好後不要再改核准檔或案例草稿（改了套件會拒絕啟動，雜湊也對不上）。
