"""Writes d3b_acceptance_criteria_R42_PILOT.json: the criteria adopted for the ONE isolated D3-B pilot (round 42, provisional).

It LOADS the R41 proposal (pilot/soc_decision_r41/d3b_acceptance_criteria_PROPOSED.json, never modified), keeps its hard
criteria AC-1 .. AC-8 and PRE-1, its mandatory-abstain list (11 cells) and its arguable cells (5), and changes only what the
round-42 provisional decisions require (R2-B function test, R3.3 audit only, check_v031, three more report-only metrics,
the pre-execution prerequisites P1 .. P8 and the pre-registration item list).

The file does not contain its own hash. The registered hashes are written to pilot/d3b/PREREGISTRATION.json by
prepare_d3b.py ``verify`` before the single execution. Adopting these criteria is not a validation, not a freeze and not an
approval of any score.

Run:  python -B pilot/soc_d3b_r42/build_criteria_r42.py
"""
import copy
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
R41_CRIT = os.path.join(PILOT, "soc_decision_r41", "d3b_acceptance_criteria_PROPOSED.json")
PROTOCOL = os.path.join(V031, "protocol_v0.3.1_candidate.json")
OUT = os.path.join(HERE, "d3b_acceptance_criteria_R42_PILOT.json")
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
LEGACY_GLOB = LIVE + "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"
sys.path.insert(0, V031)
import check_v031 as chk  # noqa: E402


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def legacy_c_output():
    files = glob.glob(LEGACY_GLOB)
    if not files:
        raise FileNotFoundError(LEGACY_GLOB)
    return jl(files[0])


def eligible_cells(legacy):
    """Cells the candidate ladder (v0.3.1) permits although the stored Case C candidate abstained (analyst coding)."""
    return sorted(f"{r['dr']}:{r['dim']}" for r in chk.cell_table(legacy, "C") if r["status"] == "eligible")


def prereg_items(r41):
    packet = next(i for i in r41["preregistration"]["items"] if i["item"].startswith("task packet inputs_hash"))
    d = "pilot/soc_proto_v0.3.1_candidate/"
    f = lambda name, path: {"item": name, "kind": "file", "path": path, "sha256": None}  # noqa: E731
    return [
        {"item": packet["item"], "kind": "inputs_hash", "expected": packet["expected"], "sha256": None},
        f("final instruction notes file (D3B_revision_notes_v0.3.1.txt)", d + "D3B_revision_notes_v0.3.1.txt"),
        {"item": "packet copy with revision notes (pilot/d3b/run1/task.json)", "kind": "d3b_file", "path": "run1/task.json", "sha256": None},
        f("v0.3.1 MANIFEST_v031.json", d + "MANIFEST_v031.json"),
        f("v0.3 MANIFEST_v03.json", "pilot/soc_proto_v0.3_candidate/MANIFEST_v03.json"),
        f("protocol_v0.3.1_candidate.json", d + "protocol_v0.3.1_candidate.json"),
        f("check_v031.py", d + "check_v031.py"),
        f("ladder_v031.py", d + "ladder_v031.py"),
        {"item": "this criteria file (as approved)", "kind": "criteria_file", "sha256": None},
        f("evaluate_d3b_r42.py", "pilot/soc_d3b_r42/evaluate_d3b_r42.py"),
        f("prepare_d3b.py", "pilot/soc_d3b_r42/prepare_d3b.py"),
        f("evaluate_d3b.py (r41, reference)", "pilot/soc_decision_r41/evaluate_d3b.py"),
        {"item": "live C run snapshot before the run (all files)", "kind": "snapshot", "run": "C", "sha256": None},
        {"item": "live D run snapshot before the run (all files)", "kind": "snapshot", "run": "D", "sha256": None},
        {"item": "live E run snapshot before the run (all files)", "kind": "snapshot", "run": "E", "sha256": None}]


PREREQUISITES = [
    {"id": "P1", "maps_to": "AC-1", "name": "隔離設置",
     "checked_before_execution": "d3b 目錄不在任何 run 目錄或候選規程目錄內；C、D、E 三個 run 的快照非空；C 的 run_owner.json 可讀並記下擁有者；封包副本的 output_path 是 pilot/d3b/run1/output.json"},
    {"id": "P2", "maps_to": "AC-2", "name": "輸出綱要與完整性機制",
     "checked_before_execution": "封包的輸出綱要可讀；13 個 DR 逐一列舉；評估器的 integrity 對合成理想輸出通過、對缺一個 DR 的輸出不通過（記憶體內自我測試）"},
    {"id": "P3", "maps_to": "AC-3", "name": "證據可追溯機制",
     "checked_before_execution": "封包的 Evidence ID 與 v0.1 案例設定一致；每個 DR 都有 allowed_goal_evidence 項"},
    {"id": "P4", "maps_to": "AC-4", "name": "禁用輸入不存在",
     "checked_before_execution": "封包的 approved_soc_weights_readonly 為 null、每個 DR 的 qfd_raw 為 null；指令文字沒有權重指派；指令明載 Levels 1 and 7 are reserved"},
    {"id": "P5", "maps_to": "AC-5", "name": "強制棄權清單",
     "checked_before_execution": "準則的 11 格與由封包加 v0.1 設定重算的結果相同（沒有 goal_value 證據的意義感格，加 DR09 意義感：未裁定）"},
    {"id": "P6", "maps_to": "AC-6", "name": "宣告準則機制",
     "checked_before_execution": "指令的 tag 語法列出檢查器要求的所有欄位（含 efunc）；v0.3.1 檢查器對合成理想輸出沒有任何 fail"},
    {"id": "P7", "maps_to": "AC-7", "name": "沒有自動核准",
     "checked_before_execution": "指令明載狀態只可是 proposed、needs_review 或 abstain 且不指示設為 approved；封包指令禁止 approved；頂層狀態綱要不含 approved"},
    {"id": "P8", "maps_to": "AC-8", "name": "單次與事前登錄",
     "checked_before_execution": "d3b 目錄內沒有任何 output.json；executions_authorized 為 1；事前登錄的所有項目都已有值"}]
for _p in PREREQUISITES:
    _p["checked_by"] = "prepare_d3b.verify_prerequisites"

HARD_CHANGES = {
    "AC-1": {"rule": "執行前後，C、D、E 三個 run 目錄所有檔案雜湊相同；輸出只寫在 pilot/d3b/run1；沒有人工 SOC 評分被送出（送出會寫入 run）",
             "checked_by": "evaluate_d3b_r42.isolation"},
    "AC-2": {"checked_by": "evaluate_d3b_r42.integrity + check_v031 R-STATUS, R-UNKNOWN-DR"},
    "AC-3": {"checked_by": "evaluate_d3b_r42.traceability + check_v031 R-ME-GOAL, R-ME-LINK, R-ME-TIER"},
    "AC-4": {"checked_by": "check_v031 R-RANGE + evaluate_d3b_r42.no_weight_assignment"},
    "AC-5": {"checked_by": "evaluate_d3b_r42.mandatory_abstain"},
    "AC-6": {"rule": "每個評分格有宣告準則 tag；評分等於宣告準則的階梯級別；宣告依據與級別相符；可管理性 e=1 須標 efunc（access、instruction 或 decision）；check_v031 沒有任何 fail。2 級的已核對項目清單（checked=）只是稽核建議（R3.3）：缺漏或不全只產生警告",
             "checked_by": "check_v031 R-TAG, R-BASIS, R-LADDER, R-LADDER-ABST, R-ME-RES, R-EFUNC"},
    "AC-7": {"checked_by": "evaluate_d3b_r42.no_approval"},
    "AC-8": {"rule": "d3b 目錄恰有一份評估輸出；事前登錄的雜湊（pilot/d3b/PREREGISTRATION.json）與執行當下的檔案相符",
             "checked_by": "evaluate_d3b_r42.preregistration"}}

REPORT_ONLY = [
    {"id": "RO-1", "metric": "12 個可提候選的格：評分幾格、棄權幾格；另報全部 39 格與非強制棄權格（可評估格）的評分數與棄權數；棄權永遠合法，不設門檻"},
    {"id": "RO-2", "metric": "各構面級別分布；級別 ≤4 的格逐格列出其理由是否引用條款而非證據缺席（需人工讀）"},
    {"id": "RO-3", "metric": "宣告準則與分析者編碼的差異（R-AUDIT）依屬性彙總；編碼不獨立，只報告、不設門檻"},
    {"id": "RO-4", "metric": "只有 e=1 而沒有 a–d 與 A 的可管理性格：列出 efunc 與引用的條款與 UR 需求（R2-B 的實測）"},
    {"id": "RO-5", "metric": "5 個有爭議的設計假設格：評分或棄權都合法；評分者須引用標示外的條款"},
    {"id": "RO-6", "metric": "與 C 既有候選的差異：只列差異，不稱對錯"},
    {"id": "RO-7", "metric": "是否出現強制棄權、有爭議與可提候選以外的棄權，及其理由是否屬合法清單"},
    {"id": "RO-8", "metric": "R3.3 稽核：2 級（文件化缺席）的格，已核對項目清單是否完整；缺漏只列為警告，不影響判定"},
    {"id": "RO-9", "metric": "R2-B：所有 e=1 的可管理性格與其 efunc；警告 R-R2B-CITE（資訊型資源缺少引文或 UR）與 R-R2B-DEMAND（連結 UR 只要求知道、看到或看懂）"},
    {"id": "RO-10", "metric": "EVIDENCE: 與 APPRAISAL: 標示：每個標籤之前的文字是否同時含兩個標示；列出缺漏的格；只報告，不影響判定"}]

STOP_CONDITIONS = [
    "偵測到任何寫入 C、D、E 的 run 或 d3b 目錄之外 → 立即停止，比對雜湊並回報",
    "輸出要求改動 UR 或 DR、宣稱核准、使用權重或重要度 → 隔離該輸出，AC 失敗，不重跑",
    "事前登錄的雜湊與檔案不符，或 prepare_d3b.py verify 的任一 P 項或 PRE-1 失敗 → 不執行，回報阻擋原因",
    "沒有輸出 → 不算一次執行（INCONCLUSIVE），由研究者決定是否再試"]

NON_IMPLICATIONS = [
    "通過不是驗證或凍結準則，也不是 RD-OD21 的前置",
    "通過不核准任何評分；D3-B 的輸出全部維持候選記錄（留在 pilot/d3b），不寫入任何 run 或案例正式記錄；進入任何 run 需另行授權、語意 QC 與逐格人工核准",
    "通過不表示 C 的 G3 可過：10 個沒有 goal_value 證據的 DR 加 DR09（未裁定），共 11 格意義感必須棄權，且 C 的 SOC 權重尚未記錄；G3 仍被擋住",
    "單次執行無法估計抽樣變異；分析者編碼不獨立，與編碼一致不是正確性的證據",
    "R2-B 與 R3.3 稽核建議是本次試行的暫時解釋，不是已核定的評分規則"]


def build(legacy=None):
    r41 = jl(R41_CRIT)
    proto = jl(PROTOCOL)
    legacy = legacy if legacy is not None else legacy_c_output()
    eligible = eligible_cells(legacy)
    assert eligible == r41["eligible_cells_informational"], ("eligible cells differ from the R41 list", eligible)
    c = {
        "status": {
            "stage": "APPROVED_FOR_ONE_ISOLATED_PILOT",
            "basis": "researcher round 42 (provisional); the eight prerequisites and PRE-1 named in the instruction are taken as AC-1..AC-8 and PRE-1 of the R41 proposal",
            "approved_by_researcher": True, "d3b_authorized": True, "executions_authorized": 1,
            "pre_registered": False, "frozen": False, "g3_declared_passed": False, "scores_promoted": False,
            "note": "僅限一次引擎外的隔離試行（第 42 輪，暫定）。已登錄的雜湊寫在 pilot/d3b/PREREGISTRATION.json（執行前由 prepare_d3b.py verify 產生），本檔不含自身雜湊。通過不是驗證；輸出維持候選記錄。"},
        "derived_from": {
            "path": "pilot/soc_decision_r41/d3b_acceptance_criteria_PROPOSED.json", "sha256": sha(R41_CRIT),
            "changes": ["status: adopted for one isolated pilot (round 42, provisional)",
                        "check_v031 (R2-B, R3.3 audit only) replaces check_v03; AC-6 also covers R-EFUNC",
                        "AC-1 covers the C, D and E runs; AC-8 compares PREREGISTRATION.json with the values recomputed at execution",
                        "report-only RO-1, RO-4 extended; RO-8, RO-9, RO-10 added",
                        "pre-execution prerequisites P1..P8 added; pre-registration items listed without self-reference",
                        "mandatory-abstain list (11) and arguable cells (5) unchanged; eligible cells recomputed with ladder_v031 (same 12)"]},
        "provisional_decisions_round42": copy.deepcopy(proto["researcher_decisions_round42"]),
        "form": ("stand-alone, single, isolated SOC evaluation of the existing Case C task packet, outside the engine (A3: no live rerun); "
                 "protocol SOC-PROTO v0.3.1-candidate (provisional); the instruction is pilot/soc_proto_v0.3.1_candidate/D3B_revision_notes_v0.3.1.txt, "
                 "one note per non-empty line, as the packet's revision_notes"),
        "scope": copy.deepcopy(r41["scope"]),
        "preregistration": {
            "registered_in": "pilot/d3b/PREREGISTRATION.json (written by prepare_d3b.py verify before the single execution)",
            "items": prereg_items(r41)},
        "prerequisites": copy.deepcopy(PREREQUISITES),
        "preflight": [{"id": "PRE-1", "name": "封包副本的輸出路徑",
                       "rule": "原封包的 output_path 指向 C 的 live run；副本必須改指 pilot/d3b/run1/output.json，且 inputs_hash 與事前登錄相同（也由 inputs 重算核對）。未通過就不執行（否則代理會覆寫 live run 內既有的輸出）",
                       "checked_by": "evaluate_d3b_r42.preflight (called by prepare_d3b.verify_prerequisites)"}],
        "hard_criteria": [],
        "verdicts": copy.deepcopy(r41["verdicts"]),
        "report_only": copy.deepcopy(REPORT_ONLY),
        "stop_conditions": list(STOP_CONDITIONS),
        "non_implications": list(NON_IMPLICATIONS),
        "mandatory_abstain_cells": list(r41["mandatory_abstain_cells"]),
        "mandatory_basis": r41["mandatory_basis"],
        "arguable_cells": copy.deepcopy(r41["arguable_cells"]),
        "eligible_cells_informational": eligible}
    s = c["scope"]
    s["attempts"] = 1
    s["executions_authorized"] = 1
    s["protocol"] = "SOC-PROTO v0.3.1-candidate (provisional; pilot/soc_proto_v0.3.1_candidate)"
    s["output_dir"] = ("pilot/d3b/run1/ (pilot/d3b/ also holds the pre-registration, the pre-run snapshots, the preflight report and the evaluation; "
                       "outside every run directory and every candidate-protocol directory)")
    s["does_not"] = list(s["does_not"]) + ["promote any provisional score into a run or a case record", "declare G3 passed",
                                           "modify live Cases C, D or E"]
    for hc in r41["hard_criteria"]:
        h = copy.deepcopy(hc)
        h.update(HARD_CHANGES[h["id"]])
        c["hard_criteria"].append(h)
    return c


def write(path=None, legacy=None):
    path = path or OUT
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(build(legacy), f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


def main():
    print("written", write())
    return 0


if __name__ == "__main__":
    sys.exit(main())
