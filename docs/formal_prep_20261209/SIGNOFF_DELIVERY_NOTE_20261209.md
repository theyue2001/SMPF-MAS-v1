# 本次已簽交付說明（2026-12-09）

請優先使用此說明；原「00_先讀」及建議對照表保留為歷史來源，不是新的待填表。

- 13 項研究者欄位全部填寫（65/65）。簽核者廖千岳，日期 2026-12-09，對話委派轉錄。
- PASS 11，NOT_TESTED 1（第6項），NEEDS_APPROVAL 1（第13項）。第10、11項 PASS 是依原包允許的限制接受方式登錄，並不表示未發生事項已通過實測或倫理原件已獨立核實。
- formal_start_authorized=true，依原包第3步簽署；frozen=false，原始 verify-pair 與套件狀態保留。不可自行把未測項改為 PASS 或繞過本機控制。
- 本次已簽 FREEZE_DRAFT.json SHA-256: `af1d0fabe47362a0819bb4d626087cef719510e3b218748eca37176431f5830b`。
- 原兩組套件未隨包上傳，故無法在此重新驗證其實際位元組。不得更改案例、套件、設定或核准原件。

## Claude Code 開發視窗交付指令

Use the filled FREEZE_DRAFT.json as the researcher's delegated sign-off for ISO-FORMAL-INPATIENT-R1. Register RD-R3-FORMAL-PACKAGE-SIGNOFF-20261209, verify the actual local package manifests, ZIP hashes and commit against the signed record, then apply it to the existing canonical freeze-draft location using the existing authorized procedure. Preserve the original draft as a backup. Do not regenerate the packages, alter rules or approvals, change NOT_TESTED to PASS, or bypass any release control. The researcher has authorized formal_start_authorized=true with the documented limitations; Step 5/10 human consensus must be obtained during execution. Website remains deferred. A must execute before B1, never concurrently. Do not request repeated sign-offs for completed items. If actual mandatory preflight conditions still fail, report all concrete blockers together. Otherwise provide the existing launch command for A. Report in Traditional Chinese.
