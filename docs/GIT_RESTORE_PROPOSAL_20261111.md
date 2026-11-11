# Git 還原方案：`DECISION_REGISTER.md` 與換行字元（提案，待研究者核准）

研究者 2026-11-11 指示：「先比較 GitHub 與原始 v0.10 的 DECISION_REGISTER.md。若確認遭意外修改，提出還原方案。原始資料與後續研究決策分開保存。不得自行 push 或覆蓋研究資料。只有確認換行問題時才考慮 .gitattributes。」

本文件只是提案。正式 repo 與 GitHub 都沒有被修改。

## 1. 比對結果

- **GitHub 版本**：`origin` 的 `main` 是 `665e0d3`（2026-11-09 21:09 +0800，引擎 0.4.3），與本機 `origin/main` 相同（以 `git ls-remote` 確認）。
- **`DECISION_REGISTER.md` 確實被意外修改**：
  - GitHub 版本是「v0.10 原檔逐位元組相同的內容」，後面多附加 23 行（2469 位元組）。
  - 多出的內容是 2026-11-09 工程端誤加的 RD-OD19～23 與附錄共 10 條決議。後來依 R-1 移到 `docs/DECISION_REGISTER_SUPPLEMENT.md`，10 條都在。
  - 本機工作目錄的檔案已是 v0.10 原檔；只有 commit 裡的版本不同。
- **其他資料包檔案**：commit 裡的 blob 都與 v0.10 逐位元組相同（71 個）。2 個 `.pyc` 被 `.gitignore` 排除，沒有進 repo（E-22）。
- **換行問題確實存在**：
  - 這台電腦的 `core.autocrlf=true`（Git for Windows 系統預設）。
  - 資料包的 70 個文字檔原本都是 LF。
  - 實測：在這台電腦從 `665e0d3` 新 clone 出來，74 個資料包檔案只有 2 個二進位檔一致，70 個不同。

## 2. 還原方案

1. 新增 `.gitattributes`，讓資料包路徑不做換行轉換（內容見第 3 節）。
2. 一個 commit 包含三個檔案：
   - `.gitattributes`；
   - `DECISION_REGISTER.md`：工作目錄已是 v0.10 原檔，直接 add 即可；
   - `docs/DECISION_REGISTER_SUPPLEMENT.md`：後續研究決策另存，目前尚未進 git。
3. 研究者核准後，才 `git push origin main`。

已在暫存區的本機 clone 模擬，未動正式 repo：

- 套用後，`HEAD:DECISION_REGISTER.md` 與 v0.10 原檔逐位元組相同。
- 再從它新 clone，資料包 72 個檔案逐位元組相同，0 個不同；缺的 2 個是被忽略的 `.pyc`。

指令（核准後才執行）：

```powershell
# 1. 把第 3 節內容存成專案根目錄的 .gitattributes
git add .gitattributes DECISION_REGISTER.md docs/DECISION_REGISTER_SUPPLEMENT.md
git commit -m "Restore v0.10 DECISION_REGISTER.md; keep later decisions in docs/DECISION_REGISTER_SUPPLEMENT.md; .gitattributes keeps package bytes exact"
# 2. 研究者另行核准後：
git push origin main
```

## 3. 建議的 `.gitattributes`

```
# v0.10 原始資料包（鐵則）：逐位元組保存，任何平台 checkout 都不轉換換行字元。
/00_Data_Intake/** -text
/01_Project_Brief/** -text
/02_SMPF_Method_Rules/** -text
/03_QFD_SOC_Scoring/** -text
/04_Agent_Roles_and_Permissions/** -text
/05_Workflow_and_Stage_Gates/** -text
/06_Data_Schemas_and_Evidence/** -text
/07_Pilot_Cases/** -text
/08_Evaluation_Protocol/** -text
/CHANGELOG_v010.md -text
/CHANGELOG_v09.md -text
/CLAUDE.md -text
/DECISION_REGISTER.md -text
/PACKAGE_COMPLETENESS.json -text
/README.md -text
/*.docx -text
```

## 4. 不在本方案內

- **舊版仍留在歷史**：`665e0d3` 的舊版會留在 GitHub 歷史裡。要移除只能改寫歷史並強制 push。這是破壞性操作，也會抹掉稽核軌跡，不建議。
- **引擎與文件的其他變更**（0.4.4–0.4.7）：目前在工作目錄，未 commit。是否 commit、何時 push，另行決定。
