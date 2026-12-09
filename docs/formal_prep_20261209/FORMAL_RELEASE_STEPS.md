# 正式套件放行：你要做的步驟（在 repo 根目錄的終端機）

引擎端已就緒（`RD-R3-FORMAL-PACKAGING-20261209`）。要讓我建 A/B1 正式套件，你要先完成下面 6 步，都是你本人的聲明或雜湊，我不能代做。

## 1. 補案例草稿的 `verified_by`（授權旗標的核實者）
```
python - <<'E'
import json
p = 'data/intake/FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json'
d = json.load(open(p, encoding='utf-8'))
d['integrity_authorization']['verified_by'] = '廖千岳（研究者聲明）'
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('verified_by set')
E
chmod 600 data/intake/FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json
```

## 2. 讓 git 工作樹乾淨（案例草稿絕不能被提交）
```
echo 'data/intake/FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json' >> .git/info/exclude
git status --short
```
`git status --short` 要是空的（先把其他未提交的檔案提交掉）。

## 3. 算兩個雜湊
```
shasum -a 256 data/intake/FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json
python -c "from smpf_mas.cases import load_case; print(load_case('data/intake/FORMAL_INPATIENT_SUPPORT_01_bundle_DRAFT.json').input_hash)"
```
第一行是 `bundle_sha256`，第二行是 `input_hash_expected`。

## 4. 逐字授權原話與它的雜湊
寫下你**逐字**授權「把這個案例的資料送外部 AI（Claude）做正式處理」的原話（現有的 A2 只授權開發模式），然後：
```
python3 -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode('utf-8')).hexdigest())" "<你的原話>"
shasum -a 256 docs/formal_prep_20261209/authorization_work/A2_authorization_quote_FORMAL_INPATIENT_SUPPORT_01.md
```
第一行是 `authorization_quote_sha256`，第二行是 `answers_ref.sha256`。

## 5. 填核准項並提交
把 `formal_release_approval_TEMPLATE.json` 的 `<…>` 欄位填好，內容放進
`configs/isolation/restricted_real_case_approvals.v1.json` 的 `approvals` 陣列（原本是 `[]`），然後只提交那個檔案：
```
git add configs/isolation/restricted_real_case_approvals.v1.json
git commit -m "Researcher FORMAL release approval for FORMAL_INPATIENT_SUPPORT_01"
git status --short
```
`git status --short` 要是空的。

## 6. 告訴我「核准已提交」
我會做：建 A/B1 正式套件（`isolation build --formal --approval-id APR-FORMAL-INPATIENT-01 --config 簽署的 FORMAL 設定`）、`verify`、`verify-pair`、`preflight`、產生 13 項凍結草稿，然後停在你的簽核。

---
不要做：不要把案例草稿提交、不要把基準內容放進專案、不要在套件建好後改核准檔（改了套件會拒絕啟動）。
