"""One-entry intake workflow: form -> attachments -> bundle -> trace-check -> summary
-> researcher confirmation -> (then, and only then) Stage 1.

This module only ORCHESTRATES the existing intake functions (form.import_form,
attachments.build_registry/resolve_refs, bundle.build_bundle, trace.trace_check).
It does not re-implement their logic, makes no network call and no LLM call,
and never repairs, infers or fills in missing research evidence: every problem
is reported with a correction instruction and the researcher decides.

Workspace layout (default data/intake/, git-ignored; holds only the de-identified bundle):

  <workspace>/<case>/<case>.bundle.json            same bytes as `intake build-bundle`
                     <case>.intake_manifest.json   same bytes as `intake build-bundle`
                     <case>.intake_report.json     same bytes as `intake build-bundle`
                     <case>.research_intake.json   same bytes as `intake build-bundle`
                     <case>.intake_summary.json    this module: status, findings, researcher summary
                     <case>.intake_confirmation.json  written ONLY by confirm_intake() (a person)
                     superseded/<sha12>/...        older unconfirmed/replaced versions (never deleted)
  <workspace>/import_ledger.jsonl                  append-only audit of every attempt

Identity maps and the raw-file vault must stay OUTSIDE the project (enforced by the
existing IdentityMap.load / vault_copy); nothing from them is written here.

Stage-1 safeguard: a bundle that carries `intake_provenance` (i.e. was built by this
tool chain) may only be used to create a run when a valid researcher confirmation
bound to the exact bundle and manifest hashes exists (require_confirmed).
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

from ..util import ROOT, now_iso
from . import INTAKE_TOOL_VERSION
from .attachments import build_registry, load_attachment_manifest, resolve_refs
from .bundle import build_bundle, check_bundle_identity
from .common import IntakeError, canonical_sha256, read_json_file, safe_name, sha256_file, write_json_file
from .deidentify import IdentityMap, Redactor
from .form import import_form, load_mapping, read_form_export, select_submission

PIPELINE_VERSION = "1.0.0"
DEFAULT_WORKSPACE = ROOT / "data" / "intake"
JOB_PATH_KEYS = ("form_export", "mapping", "attachment_manifest", "consent_register", "identity_map", "vault",
                 "workspace")
# engine 0.8.0 (CSI-0.1 P0-1, RD-CSI-20261118): the design team's Google Form submission is the single entry point;
# research attachments (and their consent register) are optional. Without them the job names the data
# classification itself, and the pipeline uses an empty attachment manifest and consent register.
JOB_REQUIRED = ("form_export", "mapping")
JOB_KEYS = JOB_PATH_KEYS + ("case_id", "row", "data_classification")
DATA_CLASSIFICATIONS = ("synthetic_test_only", "research_data")

# code -> (what happened, how to correct it).  Texts carry no participant data.
MESSAGES = {
    "DATA_CLASSIFICATION_REQUIRED": ("沒有附件清單時，需在工作檔寫明資料分類",
                                     "在工作檔加 \"data_classification\": \"research_data\" 或 \"synthetic_test_only\""),
    "FORM_ONLY_NO_ATTACHMENTS": ("本次只匯入 Google 表單內容，沒有研究附件",
                                 "附件為選填；若有訪談逐字稿或 ZIP，可加入附件清單後重新匯入"),
    # fatal (the bundle could not be built)
    "FILE_NOT_FOUND": ("找不到輸入檔案", "確認路徑正確、檔案存在；路徑相對於工作檔所在資料夾或目前資料夾"),
    "CSV_NOT_UTF8": ("CSV 不是 UTF-8 編碼", "在 Google 表單／試算表下載 CSV（UTF-8），或改用 XLSX"),
    "JSON_INVALID": ("JSON 檔格式錯誤", "用文字編輯器檢查逗號、引號與括號"),
    "FORM_EXPORT_EMPTY": ("表單匯出檔沒有資料列", "確認下載的是「回應」分頁且至少有一列提交"),
    "FORM_EXPORT_UNSUPPORTED": ("表單匯出檔格式不支援", "只支援 .csv（UTF-8）與 .xlsx"),
    "FORM_SHEET_NOT_FOUND": ("XLSX 找不到對應設定指定的工作表", "核對欄位對應設定的 sheet 名稱"),
    "MAPPING_CONFIG_INVALID": ("欄位對應設定不合規", "用 configs/intake/ 的範本重新複製後修改"),
    "MAPPING_TARGET_UNKNOWN": ("欄位對應設定含未知目標欄位", "target 必須是 research_intake schema 的欄位"),
    "MAPPING_PARSE_INCOMPATIBLE": ("欄位對應設定的 parse 與目標型別不符", "依範本調整 parse 種類"),
    "DEID_CONFIG_INVALID": ("去識別化設定不合規", "檢查對應設定中的 deidentification 區塊"),
    "SUBMISSION_NOT_SELECTED": ("匯出檔含多列提交，無法判定要匯入哪一列",
                                "指定列號（row）或案例代碼（case_id），一次只匯入一份提交"),
    "FORM_IMPORT_BLOCKED": ("表單匯入被擋下（表頭缺漏、案例代碼缺漏或結構不合規）",
                           "依下方「必要欄位缺漏」逐項修正表單匯出檔或對應設定"),
    "ATTACHMENT_MANIFEST_INVALID": ("附件清單不合規", "用 configs/intake/attachment_manifest.TEMPLATE.json 對照修正"),
    "LOCAL_PATH_IS_URL": ("附件清單的 local_path 是網址", "先把檔案下載到本機，local_path 填本機路徑；系統不會連網下載"),
    "CASE_ID_MISMATCH": ("附件清單的 case_id 與表單提交不一致", "把兩邊改成同一個案例代碼"),
    "CONSENT_REGISTER_INVALID": ("同意登錄不合規", "狀態只能是 approved_for_processing／unverified／restricted／withdrawn；"
                                 "每列需有 participant_id 或 source_id"),
    "IDENTITY_MAP_REQUIRED": ("研究資料必須提供身分對照表", "提供放在專案資料夾外的身分對照表（OD-23，無例外）"),
    "IDENTITY_MAP_INVALID": ("身分對照表不合規", "對照 docs/PHASE4_INTAKE.md §4 的格式"),
    "PATH_INSIDE_PROJECT": ("身分對照表或原始檔保管庫放在專案資料夾內", "移到專案資料夾以外（例如 D:\\secure\\）"),
    "VAULT_HASH_CONFLICT": ("保管庫已有同名但內容不同的檔案", "更換保管庫資料夾，或確認原始檔未被改動"),
    "VAULT_COPY_HASH_MISMATCH": ("原始檔複製到保管庫後雜湊不符", "重試；若重複發生，檢查磁碟與檔案是否被占用"),
    "INTAKE_SCHEMA_INVALID": ("表單轉出的資料不符 research_intake schema", "看匯入報告中的欄位路徑，修正表單答案或對應設定"),
    "BUNDLE_SCHEMA_INVALID": ("資料包不符 schema", "多半由前一項問題造成，先修正其他發現後重跑"),
    "LOAD_BUNDLE_FAILED": ("引擎無法載入產出的資料包", "回報工程人員；請勿手動修改資料包"),
    "LOAD_BUNDLE_CHECK_FAILED": ("引擎載入的證據與確認集合不一致", "回報工程人員；請勿手動修改資料包"),
    "NORMALIZER_DROPPED_EVIDENCE": ("標準化時遺失證據", "回報工程人員"),
    "MANIFEST_SCHEMA_INVALID": ("資料身分 manifest 不合規", "回報工程人員"),
    "CASE_ALREADY_IMPORTED_DIFFERENT_DATA": (
        "此案例已匯入並經研究者確認，但這次輸入產生了不同的資料包",
        "確定要取代時，加上「允許取代」（--replace／介面勾選）；舊版會封存在 superseded/，不會被刪除"),
    "DUPLICATE_SUBMISSION": ("同一份表單提交（相同匯出檔與列號）已用另一個案例代碼匯入過",
                            "改用原案例代碼；若確定要另立案例，才加上「允許取代」"),
    "IDMAP_COLUMN_NOT_FOUND": ("找不到指定的欄位", "選擇表頭中實際存在的欄位名稱"),
    "IDMAP_COLUMN_AMBIGUOUS": ("指定的欄位名稱在表頭出現多次", "先在檔案中讓表頭唯一"),
    "HEADER_ROW_OUT_OF_RANGE": ("表頭列號超出檔案列數", "把表頭列號改成檔案中真正的表頭所在列"),
    "IDMAP_NAME_TOO_SHORT": ("有姓名少於 2 個字元", "身分對照表要求至少 2 字；請改成全名或另設別名"),
    "IDMAP_DUPLICATE_NAME": ("有兩列的姓名相同，無法判斷是不是同一個人", "一列代表一個人；請合併或修正重複的列"),
    "IDMAP_NO_PEOPLE": ("姓名欄沒有任何值", "確認選對欄位與表頭列號"),
    "IDMAP_BAD_PARTICIPANT_ID": ("參與者代號格式不合", "代號只能用英數字、底線、連字號"),
    "IDMAP_DUPLICATE_PARTICIPANT_ID": ("參與者代號重複", "讓每個人的代號唯一"),
    "IDMAP_OUTPUT_EXISTS": ("輸出檔已存在且內容不同，為免覆蓋已中止", "換一個檔名或資料夾"),
    "FORM_EXPORT_NOT_UTF8": ("匯出檔不是 UTF-8", "另存為 CSV（UTF-8）或 XLSX"),
    "WIZARD_SPEC_INVALID": ("精靈的回答不完整", "回到對應步驟補齊後再按「開始檢查」"),
    "INVALID_JOB": ("匯入工作檔缺少必要欄位或含未知欄位", "對照 configs/intake/intake_job.TEMPLATE.json"),
    "INTAKE_NOT_FOUND": ("找不到這個案例的匯入結果", "先執行 `python -m smpf_mas intake run`"),
    "INTAKE_BLOCKED": ("資料驗證未通過，不能確認", "先修正「阻擋項目」並重新檢查"),
    "WARNINGS_NOT_ACKNOWLEDGED": ("尚有需研究者認可的警告，未勾選認可",
                                 "逐項閱讀警告；認可後加上 --acknowledge-warnings（介面勾選）"),
    "REVIEWER_REQUIRED": ("確認者姓名／角色未填", "填入 reviewer_id 與 reviewer_role"),
    "INTAKE_INTEGRITY_FAILED": ("資料包或 manifest 與檢查當時不一致", "重新執行 intake run，勿手動修改檔案"),
    "INTAKE_NOT_CONFIRMED": ("此資料包由 intake 工具產生，但尚未經研究者確認，不能啟動第一階段",
                            "先檢視摘要並執行 `python -m smpf_mas intake confirm`（或在介面「匯入資料」確認）"),
    # findings from the pipeline
    "FORM_COLUMN_MISSING": ("表單匯出檔缺少必要欄位", "核對表頭是否與對應設定的 column 完全相同"),
    "FORM_COLUMN_DUPLICATE": ("表單匯出檔表頭重複", "刪除重複欄位或在對應設定指定 occurrence"),
    "FORM_FIELD_BLANK_OR_INVALID": ("部分表單答案無法轉換，已留空（系統不猜測）",
                                    "修正該答案或對應設定的 map／enum 後重跑；或接受留空"),
    "FORM_FIELD_WITHHELD_RESIDUAL_PII": ("表單某欄位含疑似個資而被保留不用", "去識別化後重新填寫該欄位"),
    "FORM_ATTACHMENT_REF_UNRESOLVED": ("表單裡填的上傳檔，沒有對到你電腦上的檔案",
                                      "精靈：回到「選附件」為它指定檔案，確實沒有就選「我沒有這個檔案」。"
                                      "手動模式：在附件清單補上該檔案的列（local_path 指向本機檔案）"),
    "FORM_ATTACHMENT_REF_AMBIGUOUS": ("表單裡填的上傳檔，對應到多個檔案", "讓檔名／連結唯一，或在「選附件」手動指定"),
    "ATTACHMENT_FILE_MISSING": ("附件清單指向的本機檔案不存在", "確認 local_path，或把該列從附件清單移除"),
    "ATTACHMENT_UNREADABLE": ("附件無法讀取或格式不支援", "轉成支援格式（txt／docx／pdf／xlsx／csv），"
                                                        "或在附件清單把 evidence_rule 設為 register_only 只登錄不擷取"),
    "ATTACHMENT_NOT_REFERENCED_BY_FORM": ("附件清單有檔案，但表單沒有引用", "確認該檔案確實屬於這份提交"),
    "EVIDENCE_RULE_NOT_DECLARED": ("附件未宣告 evidence_rule，未擷取任何證據", "在附件清單為該列填入 evidence_rule"),
    "REGISTER_ONLY": ("附件僅登錄、不擷取證據（依研究者宣告）", "無須處理；若要納入證據，改宣告 evidence_rule"),
    "RULE_FORMAT_INCOMPATIBLE": ("附件格式與宣告的 evidence_rule 不相容", "更換 evidence_rule 或檔案格式"),
    "CONTEXT_ID_NOT_IN_FORM": ("附件的 context_id 不在表單的情境清單中", "更正附件清單的 context_id，或在表單補上該情境"),
    "SURVEY_QUESTION_COLUMNS_REQUIRED": ("問卷表附件未列出題目欄位", "在附件清單的 survey.question_columns 明列"),
    "CONSENT_UNVERIFIED": ("部分證據的同意狀態未確認，已排除", "在同意登錄補上 approved_for_processing（僅在確有同意時）"),
    "CONSENT_RESTRICTED": ("部分證據同意受限，已排除", "尊重限制；如狀態有誤，由研究者修正同意登錄"),
    "CONSENT_WITHDRAWN": ("部分證據的同意已撤回，已排除", "不得使用；無須處理"),
    "RESIDUAL_PII_NEEDS_REVIEW": ("部分證據去識別化後仍疑似含個資，已排除", "在身分對照表補上對應姓名／學號後重跑，或自行去識別化原檔"),
    "SEGMENTS_NEED_REVIEW": ("部分片段需人工覆核，未納入證據（例如逐字稿裡的說話者稱呼對不上）",
                              "確認訪談者／主持人稱呼、受訪者姓名或代號都已填進對照；細節在 intake_report.json 的 needs_review_segments"),
    "CONSENT_ENTRY_UNKNOWN_SOURCE": ("同意登錄含不存在的 source_id", "更正同意登錄的 source_id（可能打錯）"),
    "AUTHORIZATION_SOURCES_DISAGREE": ("表單與附件清單的授權旗標不一致，已取較嚴格者", "核對兩邊的授權答案"),
    "IDENTITY_MAP_NOT_PROVIDED": ("未提供身分對照表，只做樣式去識別化", "非研究資料可接受；否則補上對照表"),
    "CASE_NOT_AUTHORIZED_FOR_ANALYSIS": ("研究者尚未確認「已去識別化」與「研究用途核准」",
                                         "由研究者在表單授權題確認後重新匯出（工具不會代為設定）"),
    "EXTERNAL_AI_PROCESSING_NOT_APPROVED": ("研究者尚未核准外部 AI 處理，Claude Code 子代理不會收到任何資料",
                                            "由研究者在表單授權題確認後重新匯出（工具不會代為設定）"),
    "NEED_CLUE_CITES_MISSING_EVIDENCE": ("需求線索引用了不存在的證據編號", "修正線索的 evidence_ids，或補上該證據"),
    "NO_EVIDENCE_INCLUDED": ("沒有任何證據進入資料包", "先處理上方的附件／同意／去識別化問題"),
    "PARTICIPANT_COUNT_NOT_REPORTED": ("表單未回報參與者人數", "補填人數，或接受（僅影響摘要核對）"),
    "PARTICIPANT_COUNT_MISMATCH": ("表單回報的參與者人數多於證據涵蓋的人數",
                                   "確認是否有參與者的資料未提交或被排除；確認時必須寫下說明"),
    "PARTICIPANT_COUNT_EXCEEDED": ("證據涵蓋的參與者多於表單回報的人數（證據來源與回報不一致）",
                                   "更正表單的參與人數，或核對附件清單／同意登錄中的參與者代號"),
    "EXPLANATION_REQUIRED": ("此警告必須寫下說明才能確認", "在確認時為每個指定的警告代碼填寫說明（--explain CODE=說明）"),
    "TRACE_BROKEN": ("證據追溯檢查失敗（來源檔、雜湊或定位點對不上）", "看追溯明細；重新匯入原始檔，勿手動修改資料包或附件"),
    "TRACE_UNEXPECTED_ERROR": ("追溯檢查無法執行", "確認附件檔仍在清單所指的位置"),
}
# warnings that need a written explanation from the researcher at confirmation (stored in the record)
EXPLANATION_REQUIRED = ("PARTICIPANT_COUNT_MISMATCH",)
BLOCKING_ISSUE_CODES = {"CASE_NOT_AUTHORIZED_FOR_ANALYSIS", "EXTERNAL_AI_PROCESSING_NOT_APPROVED",
                        "NEED_CLUE_CITES_MISSING_EVIDENCE"}


def _msg(code):
    return MESSAGES.get(code, (code, "查閱 docs/PHASE4_INTAKE.md 對應說明"))


def finding(code: str, level: str, where=None, count=None) -> dict:
    what, fix = _msg(code)
    out = {"code": code, "level": level, "message": what, "fix": fix}
    if where:
        out["where"] = where
    if count is not None:
        out["count"] = count
    return out


# ------------------------------------------------------------------ job file
def normalize_job(job: dict, base_dir=None) -> dict:
    """Validate a job mapping; resolve relative paths against base_dir (default: cwd)."""
    unknown = sorted(set(job) - set(JOB_KEYS) - {"job_type", "_comment"})
    missing = [k for k in JOB_REQUIRED if not job.get(k)]
    if unknown or missing:
        raise IntakeError("INVALID_JOB", "; ".join(([f"missing: {', '.join(missing)}"] if missing else []) +
                                                   ([f"unknown: {', '.join(unknown)}"] if unknown else [])))
    base = Path(base_dir) if base_dir else Path.cwd()
    out = {}
    for k in JOB_KEYS:
        v = job.get(k)
        if v in (None, ""):
            out[k] = None
        elif k in JOB_PATH_KEYS:
            p = Path(str(v)).expanduser()
            out[k] = p if p.is_absolute() else (base / p)
        else:
            out[k] = v
    if out["row"] is not None:
        try:
            out["row"] = int(out["row"])
        except (TypeError, ValueError) as exc:
            raise IntakeError("INVALID_JOB", "row must be an integer") from exc
    return out


def _form_only_inputs(ws: Path, job: dict, case_id: str) -> dict:
    """CSI-0.1 P0-1: a form submission without research attachments. Writes an empty attachment manifest (with the
    data classification the job states; never assumed) and / or an empty consent register into the workspace, so
    the unchanged build / trace steps run on the form alone. Nothing is added to the form's content."""
    job = dict(job)
    d = ws / ".staging" / f"formonly-{uuid.uuid4().hex}"
    d.mkdir(parents=True, exist_ok=True)
    note = "form-only submission: no research attachments (engine 0.8.0, CSI-0.1 P0-1)"
    if job.get("attachment_manifest") is None:
        cls = job.get("data_classification")
        if cls not in DATA_CLASSIFICATIONS:
            raise IntakeError("DATA_CLASSIFICATION_REQUIRED", f"data_classification must be one of {DATA_CLASSIFICATIONS}")
        p = d / "attachment_manifest.form_only.json"
        p.write_text(json.dumps({"manifest_type": "smpf_attachment_manifest", "case_id": case_id,
                                 "data_classification": cls, "description": note, "attachments": []},
                                ensure_ascii=False, indent=2), encoding="utf-8")
        job["attachment_manifest"] = p
    if job.get("consent_register") is None:
        p = d / "consent_register.form_only.json"
        p.write_text(json.dumps({"register_type": "smpf_consent_register", "case_id": case_id, "description": note,
                                 "entries": []}, ensure_ascii=False, indent=2), encoding="utf-8")
        job["consent_register"] = p
    return job


def load_job(path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise IntakeError("FILE_NOT_FOUND", p.name)
    return normalize_job(read_json_file(p), p.parent)


# ------------------------------------------------------------------ ledger / paths
def _ledger_path(ws: Path) -> Path:
    return ws / "import_ledger.jsonl"


def _ledger_read(ws: Path) -> list:
    p = _ledger_path(ws)
    if not p.is_file():
        return []
    import json
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _ledger_add(ws: Path, entry: dict) -> None:
    import json
    ws.mkdir(parents=True, exist_ok=True)
    with open(_ledger_path(ws), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"at": now_iso(), **entry}, ensure_ascii=False, sort_keys=True) + "\n")


def case_dir(case_id: str, workspace=None) -> Path:
    return Path(workspace or DEFAULT_WORKSPACE) / safe_name(case_id)


def _stem(case_id: str) -> str:
    return safe_name(case_id)


def _files(directory: Path, case_id: str) -> dict:
    s = _stem(case_id)
    return {"bundle": directory / f"{s}.bundle.json", "manifest": directory / f"{s}.intake_manifest.json",
            "report": directory / f"{s}.intake_report.json", "research_intake": directory / f"{s}.research_intake.json",
            "summary": directory / f"{s}.intake_summary.json",
            "confirmation": directory / f"{s}.intake_confirmation.json"}


def _sibling(bundle_path, suffix: str) -> Path:
    p = Path(bundle_path)
    name = p.name
    stem = name[:-len(".bundle.json")] if name.endswith(".bundle.json") else p.stem
    return p.with_name(f"{stem}.{suffix}.json")


# ------------------------------------------------------------------ the pipeline
def _classify_sources(registry, resolution, optional_columns=frozenset()) -> list:
    """Essential evidence that is missing blocks; optional material only warns.
    Optional = a form upload column the mapping marks `optional: true`, or a register_only
    attachment (never an evidence source). Everything else the form or manifest declares is essential."""
    out = []
    for key, code in (("unresolved", "FORM_ATTACHMENT_REF_UNRESOLVED"), ("ambiguous", "FORM_ATTACHMENT_REF_AMBIGUOUS")):
        for ref in resolution[key]:
            level = "warning" if ref.get("column") in optional_columns else "blocking"
            out.append(finding(code, level, where=f"{ref.get('column')}#{ref.get('position')}"))
    for rec in registry:
        if not rec.exists:
            out.append(finding("ATTACHMENT_FILE_MISSING", "warning" if rec.evidence_rule == "register_only" else "blocking",
                               where=rec.source_id))
        elif not rec.readable and rec.evidence_rule != "register_only":
            out.append(finding("ATTACHMENT_UNREADABLE", "blocking", where=rec.source_id))
        if rec.evidence_rule == "register_only":
            out.append(finding("REGISTER_ONLY", "info", where=rec.source_id))
        if "NOT_REFERENCED_BY_FORM" in rec.notes:
            out.append(finding("ATTACHMENT_NOT_REFERENCED_BY_FORM", "warning", where=rec.source_id))
    return out


def _classify_report(report: dict, manifest: dict) -> list:
    out = []
    for iss in report["issues"]:
        code = iss["code"]
        lvl = "blocking" if code in BLOCKING_ISSUE_CODES else "warning"
        out.append(finding(code, lvl, where=iss.get("source_id") or iss.get("clue_id")))
    by_code: dict = {}
    for ex in report["exclusions"]["evidence"]:
        for c in ex["reason_codes"]:
            by_code[c] = by_code.get(c, 0) + 1
    for code, n in sorted(by_code.items()):
        out.append(finding(code, "warning", count=n))
    for st in report["exclusions"]["sources"]:
        for code in st["reason_codes"]:
            if code not in MESSAGES or code == "ATTACHMENT_FILE_MISSING":
                continue   # file/format problems are already reported as source findings
            out.append(finding(code, "info" if code == "REGISTER_ONLY" else "warning", where=st["source_id"]))
    if report["needs_review_segments"]:
        out.append(finding("SEGMENTS_NEED_REVIEW", "warning", count=len(report["needs_review_segments"])))
    return out


def _dedupe(findings: list) -> list:
    seen, out = set(), []
    for f in findings:
        k = (f["code"], f.get("where"), f["level"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def _step(name, status, **extra):
    return {"step": name, "status": status, **extra}


def build_summary(case_id, status_parts: dict) -> dict:
    findings = _dedupe(status_parts["findings"])
    blocking = [f for f in findings if f["level"] == "blocking"]
    warnings = [f for f in findings if f["level"] == "warning"]
    trace = status_parts["traceability"]
    vstatus = "blocked" if blocking else ("pass_with_warnings" if warnings else "pass")
    summary = {
        "summary_type": "smpf_intake_summary", "pipeline_version": PIPELINE_VERSION,
        "intake_tool_version": INTAKE_TOOL_VERSION, "case_id": case_id, "generated_at": now_iso(),
        "validation": {"status": vstatus, "blocking": len(blocking), "warnings": len(warnings)},
        "traceability": trace,
        "ready_to_confirm": not blocking and trace["status"] == "pass",
        "needs_warning_acknowledgement": bool(warnings),
        "explanations_required": sorted({f["code"] for f in warnings if f["code"] in EXPLANATION_REQUIRED}),
        "project": status_parts["project"], "participants": status_parts["participants"],
        "attachments": status_parts["attachments"], "evidence": status_parts["evidence"],
        "authorization": status_parts["authorization"],
        "findings": findings, "steps": status_parts["steps"], "identity": status_parts["identity"],
        "form_import": status_parts["form_import"],
        "next_step": ("檢視摘要；確認無誤後執行 `python -m smpf_mas intake confirm --case "
                      f"{case_id}`（或在 UI「匯入資料」按確認），之後才能啟動第一階段"
                      if not blocking and trace["status"] == "pass"
                      else "先修正「阻擋項目」後重新執行 `python -m smpf_mas intake run`；未通過前不能啟動第一階段"),
    }
    return summary


def run_intake(job: dict, replace: bool = False) -> dict:
    """Run form -> attachments -> bundle -> trace-check and persist the result.

    `job` is a normalize_job() mapping. Returns the summary dict plus `outcome`
    (imported | replaced | duplicate_identical) and `case_dir`. Raises IntakeError
    only for refusals (duplicates, unknown inputs); content problems become findings.
    A form/attachment/consent/identity-map problem that stops the bundle from being
    built is returned as a blocked summary with no case_dir (nothing is written to the
    case folder); the attempt is still recorded in the ledger.
    """
    ws = Path(job.get("workspace") or DEFAULT_WORKSPACE)
    steps, early = [], []
    fatal = None
    case_id = None
    sub = None
    table = None
    registry, resolution = [], {"matched": [], "unresolved": [], "ambiguous": []}
    form_info = {}

    try:
        # ---- step 1: form field mapping + validation (intake form)
        mapping = load_mapping(job["mapping"])
        identity = IdentityMap.load(job["identity_map"], mapping.min_term_length) if job.get("identity_map") else None
        table = read_form_export(job["form_export"], mapping.sheet)
        form_report, subs = import_form(table, mapping, Redactor(identity, mapping.student_id_pattern),
                                        assign_case_id=job.get("case_id"))
        sub = select_submission(subs, job.get("row"), job.get("case_id"))
        case_id = sub.case_id or None
        for m in form_report["missing_columns"]:
            early.append(finding("FORM_COLUMN_MISSING", "warning" if m["optional"] else "blocking", where=m["column"]))
        for d in form_report["duplicate_headers"]:
            early.append(finding("FORM_COLUMN_DUPLICATE", "blocking", where=d["column"]))
        for b in sub.blocking:
            if b not in ("MAPPED_COLUMN_MISSING", "DUPLICATE_HEADER"):
                early.append(finding("FORM_IMPORT_BLOCKED", "blocking", where=b))
        if sub.blocking and not any(f["level"] == "blocking" for f in early):
            early.append(finding("FORM_IMPORT_BLOCKED", "blocking"))
        issue_counts: dict = {}
        for iss in sub.issues:
            code = iss["code"]
            if code in ("VALUE_NOT_MAPPED", "VALUE_NOT_INTEGER", "REQUIRED_FIELD_EMPTY") or code.startswith("RECORD_"):
                code = "FORM_FIELD_BLANK_OR_INVALID"
            issue_counts.setdefault(code, []).append(iss.get("target"))
        for code, targets in sorted(issue_counts.items()):
            early.append(finding(code, "warning", where=", ".join(sorted({t for t in targets if t})[:6]) or None,
                                 count=len(targets)))
        form_info = {"submissions_in_export": len(subs), "selected_row": sub.row,
                     "unmapped_columns": len(form_report["unmapped_columns"]),
                     "missing_required_columns": [m["column"] for m in form_report["missing_columns"]
                                                  if not m["optional"]],
                     "form_export_sha256": table.sha256, "mapping_id": mapping.mapping_id,
                     "mapping_version": mapping.mapping_version}
        steps.append(_step("form", "blocked" if sub.blocking else "ok"))
        if sub.blocking:
            raise _Stop()

        # ---- step 2: attachments (references, hashes, formats) + consent register shape
        if job.get("attachment_manifest") is None:
            early.append(finding("FORM_ONLY_NO_ATTACHMENTS", "warning"))
        if job.get("attachment_manifest") is None or job.get("consent_register") is None:
            job = _form_only_inputs(ws, job, sub.case_id)  # P0-1: attachments are optional
        am = load_attachment_manifest(job["attachment_manifest"])
        if am.case_id != sub.case_id:
            raise IntakeError("CASE_ID_MISMATCH", "attachment manifest case_id differs from the form submission")
        resolution = resolve_refs(sub.attachment_refs, am)
        registry = build_registry(am, set(resolution["matched"]))
        optional_cols = frozenset(f.column.strip() for f in mapping.fields
                                  if f.parse == "file_upload_urls" and f.optional)
        src_findings = _classify_sources(registry, resolution, optional_cols)
        early += src_findings
        steps.append(_step("attachments", "blocked" if any(f["level"] == "blocking" for f in src_findings) else "ok"))
    except _Stop:
        fatal = None
    except IntakeError as exc:
        fatal = exc

    if fatal is not None or sub is None or sub.blocking:
        return _blocked_result(ws, job, case_id, early, steps, fatal, form_info, table)

    # ---- duplicate-submission guard (before anything is written to the case folder)
    ledger = _ledger_read(ws)
    clash = [e for e in ledger if e.get("form_export_sha256") == table.sha256 and e.get("form_row") == sub.row
             and e.get("case_id") != case_id and e.get("outcome") in ("imported", "replaced")]
    if clash and not replace:
        _ledger_add(ws, {"outcome": "refused", "code": "DUPLICATE_SUBMISSION", "case_id": case_id,
                         "form_export_sha256": table.sha256, "form_row": sub.row})
        raise IntakeError("DUPLICATE_SUBMISSION", f"already imported as case {clash[-1]['case_id']}")

    # ---- step 3 + 4: bundle (staging dir) and traceability
    staging = ws / ".staging" / uuid.uuid4().hex
    try:
        try:
            res = build_bundle(job["form_export"], job["mapping"], job["attachment_manifest"], job["consent_register"],
                               staging, identity_map_path=job.get("identity_map"), row=job.get("row"),
                               case_id=job.get("case_id"), vault_dir=job.get("vault"))
        except IntakeError as exc:
            steps.append(_step("bundle", "blocked", code=exc.code))
            return _blocked_result(ws, job, case_id, early, steps, exc, form_info, table)
        steps.append(_step("bundle", "ok"))
        from .trace import trace_check
        try:
            trace = trace_check(res["bundle"], res["manifest"], job["attachment_manifest"], job.get("vault"))
        except IntakeError as exc:
            trace = {"ok": False, "evidence_checked": 0, "broken": [{"code": "TRACE_UNEXPECTED_ERROR",
                                                                        "detail": exc.code}]}
        steps.append(_step("trace", "ok" if trace["ok"] else "failed"))
        summary = _assemble(case_id, staging, res, trace, early, registry, resolution, steps, form_info)
        return _promote(ws, case_id, staging, res, summary, form_info, replace)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        try:
            (ws / ".staging").rmdir()
        except OSError:
            pass


class _Stop(Exception):
    pass


def _blocked_result(ws, job, case_id, early, steps, fatal, form_info, table) -> dict:
    findings = list(early)
    if fatal is not None:
        findings.append(finding(fatal.code, "blocking", where=(fatal.detail or None) if fatal.code in (
            "FILE_NOT_FOUND", "FORM_IMPORT_BLOCKED", "CASE_ID_MISMATCH") else None))
    if not any(f["level"] == "blocking" for f in findings):
        findings.append(finding("FORM_IMPORT_BLOCKED", "blocking"))
    summary = {
        "summary_type": "smpf_intake_summary", "pipeline_version": PIPELINE_VERSION, "case_id": case_id,
        "generated_at": now_iso(),
        "validation": {"status": "blocked", "blocking": sum(f["level"] == "blocking" for f in _dedupe(findings)),
                       "warnings": sum(f["level"] == "warning" for f in _dedupe(findings))},
        "traceability": {"status": "not_run", "evidence_checked": 0, "broken": []},
        "ready_to_confirm": False, "needs_warning_acknowledgement": False,
        "findings": _dedupe(findings), "steps": steps, "form_import": form_info, "bundle_built": False,
        "next_step": "先修正「阻擋項目」後重新執行；未通過前不會產生資料包，也不能啟動第一階段",
        "outcome": "blocked", "case_dir": None,
    }
    _ledger_add(ws, {"outcome": "blocked", "case_id": case_id,
                     "codes": sorted({f["code"] for f in summary["findings"] if f["level"] == "blocking"}),
                     "form_export_sha256": (table.sha256 if table else None), "form_row": form_info.get("selected_row")})
    return summary


def _assemble(case_id, staging, res, trace, early, registry, resolution, steps, form_info) -> dict:
    report = read_json_file(res["report"])
    manifest = read_json_file(res["manifest"])
    bundle = read_json_file(res["bundle"])
    intake = read_json_file(res["research_intake"])
    findings = list(early)
    findings += _classify_report(report, manifest)
    counts = manifest["counts"]
    if counts["evidence_included"] == 0:
        # engine 0.8.0 (CSI-0.1 P0-1): a form-only submission (no attachment registered) is valid; Stage 1 / G1 then
        # handle the absence of participant evidence (nothing is invented). Registered attachments that yield no
        # evidence still block: something went wrong with them.
        form_only = counts.get("sources_registered", len(registry)) == 0
        findings.append(finding("NO_EVIDENCE_INCLUDED", "warning" if form_only else "blocking"))
    pids = [p["participant_id"] for p in bundle["users_samples"]["participants"]]
    reported = (intake.get("target_users") or {}).get("participant_count")
    if reported is None:
        findings.append(finding("PARTICIPANT_COUNT_NOT_REPORTED", "warning"))
    elif len(pids) > reported:     # evidence from people the form did not report: provenance cannot be reconciled
        findings.append(finding("PARTICIPANT_COUNT_EXCEEDED", "blocking", where=f"表單回報 {reported} 人／證據涵蓋 {len(pids)} 人"))
    elif len(pids) < reported:
        findings.append(finding("PARTICIPANT_COUNT_MISMATCH", "warning", where=f"表單回報 {reported} 人／證據涵蓋 {len(pids)} 人"))
    if not trace["ok"]:
        findings.append(finding("TRACE_BROKEN", "blocking", count=len(trace["broken"])))
    bg, tu = intake.get("research_background") or {}, intake.get("target_users") or {}
    received = [{"source_id": s["source_id"], "source_type": s["source_type"], "format": s["format"],
                 "readable": s["readable"], "processing_status": s["processing_status"],
                 "consent_status": s["consent_status"], "referenced_by_form": s["referenced_by_form"],
                 "evidence_candidates": s["evidence_candidates"], "evidence_included": s["evidence_included"],
                 "sha256": (s["sha256"] or "")[:12] or None} for s in manifest["sources"]]
    parts = {
        "findings": findings, "steps": steps, "form_import": form_info,
        "traceability": {"status": "pass" if trace["ok"] else "fail", "evidence_checked": trace["evidence_checked"],
                         "broken": trace["broken"]},
        "project": {"topic": bg.get("topic"), "design_target": bg.get("design_target"), "purpose": bg.get("purpose"),
                    "population": tu.get("population"), "case_type": manifest["bundle"]["case_type"],
                    "data_classification": manifest["data_classification"]},
        "participants": {"reported": reported, "in_evidence": len(pids), "ids": pids},
        "attachments": {"registered": counts["sources_registered"], "parsed": counts["sources_parsed"],
                        "form_refs": counts["form_attachment_refs"],
                        "form_refs_unresolved": counts["form_attachment_refs_unresolved"], "received": received},
        "evidence": {"candidates": counts["evidence_candidates"], "included": counts["evidence_included"],
                     "excluded_consent": counts["evidence_excluded_consent"],
                     "excluded_residual_pii": counts["evidence_needs_review_residual_pii"],
                     "segments_needs_review": counts["segments_needs_review"]},
        "authorization": {k: manifest["authorization"][k] for k in ("deidentified", "research_use_approved",
                                                                    "external_ai_processing_approved")},
        "identity": {"bundle_sha256": manifest["bundle"]["sha256"], "manifest_sha256": manifest["manifest_sha256"],
                     "engine_input_hash": manifest["bundle"]["engine_input_hash"]},
    }
    return build_summary(case_id, parts)


def _promote(ws: Path, case_id, staging: Path, res: dict, summary: dict, form_info, replace) -> dict:
    final = case_dir(case_id, ws)
    new_files = _files(staging, case_id)
    write_json_file(new_files["summary"], {k: v for k, v in summary.items() if k not in ("outcome", "case_dir")})
    new_bundle_sha, new_manifest_sha = res["bundle_sha256"], res["manifest_sha256"]
    outcome = "imported"
    ledger_base = {"case_id": case_id, "bundle_sha256": new_bundle_sha, "manifest_sha256": new_manifest_sha,
                   "form_export_sha256": form_info.get("form_export_sha256"), "form_row": form_info.get("selected_row"),
                   "status": summary["validation"]["status"], "trace": summary["traceability"]["status"]}
    old_files = _files(final, case_id)
    if old_files["bundle"].exists():
        old_manifest = read_json_file(old_files["manifest"]) if old_files["manifest"].exists() else {}
        same = old_manifest.get("manifest_sha256") == new_manifest_sha and \
            old_files["bundle"].exists() and sha256_file(old_files["bundle"]) == new_bundle_sha
        if same:
            summary.update(outcome="duplicate_identical", case_dir=str(final))
            _ledger_add(ws, {**ledger_base, "outcome": "duplicate_identical"})
            return _attach_confirmation(summary, old_files["bundle"])
        confirmed = confirmation_status(old_files["bundle"])["confirmed"]
        if confirmed and not replace:
            _ledger_add(ws, {**ledger_base, "outcome": "refused", "code": "CASE_ALREADY_IMPORTED_DIFFERENT_DATA"})
            raise IntakeError("CASE_ALREADY_IMPORTED_DIFFERENT_DATA", f"case {case_id}")
        tag = (old_manifest.get("bundle") or {}).get("sha256") or sha256_file(old_files["bundle"])
        arch = final / "superseded" / tag[:12]
        arch.mkdir(parents=True, exist_ok=True)
        for f in final.iterdir():
            if f.is_file():
                os.replace(f, arch / f.name)
        outcome = "replaced"
    final.mkdir(parents=True, exist_ok=True)
    for f in staging.iterdir():
        if f.is_file():
            os.replace(f, final / f.name)
    summary.update(outcome=outcome, case_dir=str(final))
    _ledger_add(ws, {**ledger_base, "outcome": outcome})
    return _attach_confirmation(summary, _files(final, case_id)["bundle"])


def _attach_confirmation(summary: dict, bundle_path) -> dict:
    summary["confirmation"] = confirmation_status(bundle_path)
    summary["bundle_path"] = str(bundle_path)
    return summary


# ------------------------------------------------------------------ confirmation
def _confirmation_body_hash(rec: dict) -> str:
    return canonical_sha256({k: v for k, v in rec.items() if k != "record_sha256"})


def confirmation_status(bundle_path) -> dict:
    """{required, confirmed, reasons}. `required` = the bundle was built by the intake
    tool chain (carries intake_provenance). `confirmed` = a record exists whose hashes
    match the bundle and manifest on disk, with a clean validation state."""
    bp = Path(bundle_path)
    try:
        bundle = read_json_file(bp)
    except (OSError, ValueError):
        return {"required": False, "confirmed": False, "reasons": ["BUNDLE_UNREADABLE"]}
    if "intake_provenance" not in bundle:
        return {"required": False, "confirmed": True, "reasons": []}
    cpath, mpath = _sibling(bp, "intake_confirmation"), _sibling(bp, "intake_manifest")
    if not cpath.is_file():
        return {"required": True, "confirmed": False, "reasons": ["NO_CONFIRMATION_RECORD"]}
    try:
        rec = read_json_file(cpath)
    except (OSError, ValueError):
        return {"required": True, "confirmed": False, "reasons": ["CONFIRMATION_UNREADABLE"]}
    reasons = []
    if rec.get("record_sha256") != _confirmation_body_hash(rec):
        reasons.append("CONFIRMATION_RECORD_ALTERED")
    if rec.get("bundle_sha256") != sha256_file(bp):
        reasons.append("BUNDLE_CHANGED_AFTER_CONFIRMATION")
    if not mpath.is_file():
        reasons.append("MANIFEST_MISSING")
    else:
        reasons += check_bundle_identity(bp, mpath)
        if read_json_file(mpath).get("manifest_sha256") != rec.get("manifest_sha256"):
            reasons.append("MANIFEST_CHANGED_AFTER_CONFIRMATION")
    if rec.get("blocking_findings") != 0 or rec.get("trace_ok") is not True:
        reasons.append("CONFIRMATION_NOT_CLEAN")
    if not (rec.get("confirmed_by") and rec.get("reviewer_role")):
        reasons.append("REVIEWER_MISSING")
    return {"required": True, "confirmed": not reasons, "reasons": reasons,
            "confirmed_by": rec.get("confirmed_by"), "confirmed_at": rec.get("confirmed_at"),
            "acknowledged_warnings": rec.get("acknowledged_warnings", []),
            "explanations": rec.get("explanations", {})}


def require_confirmed(case) -> None:
    """Stage-1 entry guard (CLI run/experiment and the UI call this). Cases that are
    not intake-built bundles (pilot folders, hand-made synthetic bundles) pass."""
    if getattr(case, "source_format", None) != "bundle":
        return
    st = confirmation_status(case.source_path)
    if st["required"] and not st["confirmed"]:
        raise IntakeError("INTAKE_NOT_CONFIRMED", ",".join(st["reasons"]))


def _locate(case_id: str | None, workspace=None, bundle=None) -> tuple[Path, str]:
    if bundle:
        bp = Path(bundle)
        cid = read_json_file(bp)["case_id"]
        return bp.parent, cid
    if not case_id:
        raise IntakeError("INTAKE_NOT_FOUND", "give --case or --bundle")
    d = case_dir(case_id, workspace)
    if not _files(d, case_id)["summary"].is_file() and not _files(d, case_id)["bundle"].is_file():
        raise IntakeError("INTAKE_NOT_FOUND", case_id)
    return d, case_id


def read_status(case_id=None, workspace=None, bundle=None) -> dict:
    d, cid = _locate(case_id, workspace, bundle)
    f = _files(d, cid)
    if f["summary"].is_file():
        summary = read_json_file(f["summary"])
    else:
        summary = {"case_id": cid, "validation": {"status": "unknown (no intake_summary; legacy four-command output)"},
                   "ready_to_confirm": False, "findings": []}
    summary["bundle_path"] = str(f["bundle"])
    summary["case_dir"] = str(d)
    if f["bundle"].is_file():
        summary["confirmation"] = confirmation_status(f["bundle"])
        summary["bundle_matches_summary"] = (summary.get("identity", {}).get("bundle_sha256")
                                             == sha256_file(f["bundle"]))
    return summary


def confirm_intake(case_id=None, *, reviewer_id: str, reviewer_role: str, acknowledge_warnings: bool = False,
                   note: str | None = None, workspace=None, bundle=None, channel: str = "cli",
                   explanations: dict | None = None) -> dict:
    """Record the researcher's confirmation. Refuses unless validation and traceability
    passed on the exact files on disk; warnings need explicit acknowledgement."""
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip():
        raise IntakeError("REVIEWER_REQUIRED")
    d, cid = _locate(case_id, workspace, bundle)
    f = _files(d, cid)
    if not f["summary"].is_file():
        raise IntakeError("INTAKE_NOT_FOUND", f"{cid}: no intake_summary (run `intake run` first)")
    summary = read_json_file(f["summary"])
    if not summary.get("ready_to_confirm"):
        raise IntakeError("INTAKE_BLOCKED", f"{summary['validation']['blocking']} blocking finding(s), "
                                           f"trace {summary['traceability']['status']}")
    probs = check_bundle_identity(f["bundle"], f["manifest"])
    mani = read_json_file(f["manifest"])
    if probs or mani["manifest_sha256"] != summary["identity"]["manifest_sha256"] \
            or sha256_file(f["bundle"]) != summary["identity"]["bundle_sha256"]:
        raise IntakeError("INTAKE_INTEGRITY_FAILED", ",".join(probs) or "summary/bundle hash differ")
    warnings = [x for x in summary["findings"] if x["level"] == "warning"]
    if warnings and not acknowledge_warnings:
        raise IntakeError("WARNINGS_NOT_ACKNOWLEDGED", ", ".join(sorted({w["code"] for w in warnings})))
    explanations = {k: str(v).strip() for k, v in (explanations or {}).items() if str(v or "").strip()}
    missing = [c for c in summary.get("explanations_required", []) if c not in explanations]
    if missing:
        raise IntakeError("EXPLANATION_REQUIRED", ", ".join(missing))
    st = confirmation_status(f["bundle"])
    if st["confirmed"]:
        return {"case_id": cid, "already_confirmed": True, **st}
    rec = {"record_type": "smpf_intake_confirmation", "case_id": cid, "pipeline_version": PIPELINE_VERSION,
           "confirmed_by": reviewer_id.strip(), "reviewer_role": reviewer_role.strip(), "confirmed_at": now_iso(),
           "channel": channel, "bundle_sha256": summary["identity"]["bundle_sha256"],
           "manifest_sha256": summary["identity"]["manifest_sha256"], "trace_ok": True, "blocking_findings": 0,
           "validation_status": summary["validation"]["status"],
           "acknowledged_warnings": sorted({w["code"] for w in warnings}),
           "explanations": dict(sorted(explanations.items())),
           "evidence_included": summary["evidence"]["included"], "note": (note or "").strip() or None}
    rec["record_sha256"] = _confirmation_body_hash(rec)
    tmp = f["confirmation"].with_suffix(".tmp")
    write_json_file(tmp, rec)
    if f["confirmation"].exists():                      # stale/invalid record: keep it, never overwrite silently
        os.replace(f["confirmation"], f["confirmation"].with_name(
            f"{f['confirmation'].stem}.invalid-{now_iso().replace(':', '')}.json"))
    os.replace(tmp, f["confirmation"])
    ws = Path(workspace) if workspace else d.parent
    if workspace or _ledger_path(ws).exists():          # never create a ledger beside a stray bundle folder
        _ledger_add(ws, {"outcome": "confirmed", "case_id": cid, "bundle_sha256": rec["bundle_sha256"],
                         "confirmed_by": rec["confirmed_by"], "channel": channel})
    return {"case_id": cid, "already_confirmed": False, **confirmation_status(f["bundle"])}


def list_intakes(workspace=None) -> list:
    ws = Path(workspace or DEFAULT_WORKSPACE)
    out = []
    if not ws.is_dir():
        return out
    for sp in sorted(ws.glob("*/*.intake_summary.json")):
        try:
            s = read_json_file(sp)
            bp = sp.with_name(sp.name.replace(".intake_summary.json", ".bundle.json"))
            out.append({"case_id": s["case_id"], "validation": s["validation"]["status"],
                        "ready_to_confirm": s.get("ready_to_confirm"),
                        "evidence_included": (s.get("evidence") or {}).get("included"),
                        "confirmed": confirmation_status(bp)["confirmed"] if bp.exists() else False,
                        "generated_at": s.get("generated_at")})
        except (OSError, ValueError, KeyError):
            continue
    return out


# ------------------------------------------------------------------ text report
_LEVEL = {"blocking": "【阻擋】", "warning": "【警告】", "info": "【資訊】"}
_VSTATUS = {"pass": "通過", "pass_with_warnings": "通過（有警告）", "blocked": "未通過"}


def render_text(s: dict) -> str:
    ln = []
    ln.append(f"案例：{s.get('case_id') or '（未判定）'}　結果：{s.get('outcome', '')}")
    v = s["validation"]
    ln.append(f"資料驗證：{_VSTATUS.get(v['status'], v['status'])}（阻擋 {v['blocking']}、警告 {v['warnings']}）")
    t = s["traceability"]
    ln.append(f"證據追溯：{ {'pass': '通過', 'fail': '失敗', 'not_run': '未執行'}.get(t['status'], t['status']) }"
              + (f"（檢查 {t['evidence_checked']} 筆證據）" if t["status"] != "not_run" else ""))
    if s.get("project"):
        p = s["project"]
        ln.append(f"專案：{p.get('topic') or '—'}｜設計標的：{p.get('design_target') or '—'}｜目標族群：{p.get('population') or '—'}")
        pa = s["participants"]
        ln.append(f"參與者：表單回報 {pa['reported'] if pa['reported'] is not None else '未填'} 人；證據涵蓋 {pa['in_evidence']} 人")
        a, e = s["attachments"], s["evidence"]
        ln.append(f"附件：登錄 {a['registered']} 份、已擷取 {a['parsed']} 份、表單引用 {a['form_refs']} 份（找不到 {a['form_refs_unresolved']}）")
        for r in a["received"]:
            ln.append(f"  - {r['source_id']}｜{r['source_type']}｜{r['format']}｜{r['processing_status']}｜"
                      f"同意 {r['consent_status']}｜證據 {r['evidence_included']}/{r['evidence_candidates']}")
        ln.append(f"證據：候選 {e['candidates']}、納入 {e['included']}、同意排除 {e['excluded_consent']}、"
                  f"疑似個資排除 {e['excluded_residual_pii']}、待覆核片段 {e['segments_needs_review']}")
        au = s["authorization"]
        ln.append("授權（研究者提供）：去識別化 {} / 研究用途 {} / 外部 AI 處理 {}".format(
            *("是" if au[k] else "否" for k in ("deidentified", "research_use_approved", "external_ai_processing_approved"))))
    for f in s["findings"]:
        extra = (f"（{f['where']}）" if f.get("where") else "") + (f"×{f['count']}" if f.get("count") else "")
        ln.append(f"{_LEVEL[f['level']]}{f['message']}{extra}\n      → {f['fix']}")
    c = s.get("confirmation")
    if c is not None:
        ln.append("研究者確認：" + ("已確認" if c["confirmed"] else "尚未確認") +
                  (f"（{c.get('confirmed_by')}）" if c.get("confirmed_by") else ""))
    ln.append("下一步：" + s["next_step"])
    return "\n".join(ln)
