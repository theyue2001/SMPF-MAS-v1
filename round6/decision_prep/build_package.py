"""Round 6 decision package builder: Traditional-Chinese Markdown (-> Word) and Excel decision table. Content only; applies nothing."""
import json, re, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import decision_data as DD
H = Path(__file__).parent
S = json.load(open(H / "state.json")); SC = json.load(open(H / "scenarios.json")); DV = json.load(open(H / "defect_verification.json"))
RC = json.load(open(H / "recon.json")); BM = json.load(open(H / "baseline_metrics.json"))["run"]
AUD = Path("/Users/adat/SMPF-MAS-v1/round6")
A = json.load(open(AUD / "agent_tasks/r6_A_need_audit/output.json")); E1 = json.load(open(AUD / "agent_tasks/r6_E_independent_recheck/output.json"))
E2 = json.load(open(AUD / "agent_tasks/r6_E2_roof_recheck/output.json")); C = json.load(open(AUD / "agent_tasks/r6_C_matrix_roof_audit/output.json"))
EVD = S["evidence"]; UR = {u["need_id"]: u for u in S["urs"]}
VZ = {"agree": "同意", "disagree": "不同意", "uncertain": "不確定"}
RECHECK = {v["ref"]: v["verdict"] for v in E1["verdicts"]}
SIDE = "E-SRC-INT01-"

def ans(eid):
    t = EVD[eid]["text"]; a = t.split("回答：", 1)[1] if "回答：" in t else t
    return re.sub(r"\s*\n\s*", " ", a).strip()
def pid(eid): return EVD[eid]["participant_id"]
def sid(eid): return eid.replace(SIDE, "E-")
def quote(eid): return f"{sid(eid)}（{pid(eid)}）「{ans(eid)}」"
def ids_short(ids): return "、".join(f"{sid(e)}({pid(e)})" for e in ids) or "（無受訪者證據；治理／規則事項）"
def esc(t): return str(t).replace("|", "／").replace("\n", " ")
def eff_text(eff): return "；".join(f"{g}：{eff[g]}" for g in ("G1", "G2", "G3", "G4"))
def table(h, rows):
    out = ["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"]
    for r in rows: out.append("| " + " | ".join(esc(x) for x in r) + " |")
    return "\n".join(out)
ORDER = sorted(DD.DECISIONS, key=lambda d: d["order"])
ph = [u for u in S["urs"] if u["k_source"] == "researcher_rule_placeholder"]; assert len(ph) == 15
kaud = {x["need_id"]: x for x in A["k_audit"]}

# ---------- rows for the 15 placeholder k ----------
def k_rows():
    rows = []
    for u in ph:
        eids = u["evidence_ids"]
        rows.append([u["need_id"], u["text"], "1（佔位規則）", "；".join(quote(e) for e in eids), kaud[u["need_id"]]["note"].replace("；佔位 k=1 改為 null。", "").replace("佔位 k=1 改為 null", "").strip("；。") , "null", VZ[RECHECK["K-" + u["need_id"]]]])
    return rows
K15 = k_rows()
assert all(r[-1] == "同意" for r in K15)

# ---------- single-decision grids ----------
G = SC["grid"]
def grid_rows(key, label_fmt):
    return [[label_fmt(k), "、".join(v[0]), f"第 {v[1]}", f"第 {v[2]}"] for k, v in G[key].items()]
SCEN = [[n, "、".join(x["top1"]), "、".join(x["top5"]), x["tau_b_vs_current"]] for n, x in SC["scenarios"].items()]
RI = sorted(SC["rank_interval"].items(), key=lambda kv: SC["baseline_rank"][kv[0]])[:8]

# ---------- reconciliation (identities asserted in recon.py) ----------
X = RC["crosstab"]
RECON = [
 ["議題生命週期：舊分類『已驗證解決』", "舊治理分類 resolved_verified＝228（舊匯出稱『已驗證解決』）", "9 態生命週期：REVISION_APPLIED 229；VERIFIED_RESOLVED 0", f"其中 {X['resolved_verified -> REVISION_APPLIED']} 項（有變更紀錄、內容確實改變）屬舊『已驗證解決』，另 1 項 REVISION_APPLIED 無變更紀錄且目前仍被偵測。舊名只代表『已修訂且不再被偵測』，依 R09 尚無肯定 QC 驗證，故不是已解決。", "已對帳；標籤已改（A09）"],
 ["舊 closure_unverified", f"closure_unverified＝{RC['legacy_governance_class']['closure_unverified']}", f"OPEN＝{RC['nine_state_lifecycle']['OPEN']}", "一對一（153→153）。多為 SOC 缺漏／棄權，補入 SIMULATED 值後不再被偵測；是否歸 SIMULATED_RESOLUTION 待研究者（D-17）。", "已對帳；待決定"],
 ["舊 approved_exception", f"approved_exception＝{RC['legacy_governance_class']['approved_exception']}", f"ACCEPTED_LIMITATION {X['approved_exception -> ACCEPTED_LIMITATION']}＋SIMULATED_RESOLUTION {X['approved_exception -> SIMULATED_RESOLUTION']}", "142 為核准的例外；30 全由 simulated_development_reviewer 作成，不得當成研究者授權。", "已對帳"],
 ["舊 unresolved", f"unresolved＝{RC['legacy_governance_class']['unresolved']}", f"NEEDS_EVIDENCE 9＋ESCALATED 4＋RESOLUTION_PROPOSED 1＋REVISION_APPLIED（仍被偵測）1", "15＝9＋4＋1＋1。", "已對帳"],
 ["G2 阻擋議題 19→7", "歷史報告：19 項 G2 假設／衝突議題", f"{RC['g2_release']['blocking']} 項阻擋＋{RC['g2_release']['nonblocking']} 項不阻擋（合計 19）", "19→7 是 R11 的分類細化（不阻擋的 12 項是部分有證據支持或已標示的假設），不是問題被解決；七項阻擋重新評估後全部維持，無靜默降級。", "已對帳"],
 ["強制設計審查名單", "歷史（正式母執行）8 項：DR05、06、07、16、19、23、27、31", "現行 10 項：加 DR10、DR17（R12 動態篩查）", "現行 8 項為 reviewed_simulated（模擬覆核者）、DR16、DR31 為 analysis_proposed；沒有任何一項由實際具名覆核者完成。現行篩查把 DR27 評為低，歷史清單保留它與現行不一致（D-16）。", "已對帳；待具名覆核者"],
 ["Gate：歷史通過 vs 目前有效 vs 放行", "歷史：G1–G4 皆曾核准", "依賴狀態 4/4 current；G2 放行 BLOCKED；G3／G4 為 PROVISIONAL", "三者回答不同問題（核准歷史／指紋是否變動／阻擋議題是否解決）。匯出已並列顯示，不再只寫『有效』。", "已對帳"],
 ["k『33/33 已審查』", "33 筆 k 的 rater_role 皆 researcher", "18 項證據導出（AI 候選經研究者審查接受）；15 項研究者佔位規則", "舊計數把研究者的決定與證據審查混為一談；現行計數不含佔位。", "已對帳；待決定（D-01）"],
 ["SOC『人工審查』67 格", "舊匯出標 67 格為人工審查", "67 格 SIMULATED；29 格 AI 候選；受測者 0 格", "已改標為『模擬 SIMULATED（非研究結果）』，0 格誤標。", "已對帳"],
 ["『46 項更正＝研究者決定』", "舊匯出稱研究者決定 46 項更正（模擬）", "0 項研究者決定；46 項模擬覆核者決定", "已改寫為拆分說明。", "已對帳"],
 ["核准旗標：未標示模擬的歷史核准", "第六輪交付 7 列出 G3 v1、G4 v1", "實際為三筆：G3 v1、G4 v1、G4 v2 的 simulated 旗標皆為空", "**本次對帳新發現**：G4 v2 與模擬的 G2 v2 同為 08:00:11.412 的 post_run_correction，推定同屬模擬操作（時間戳記推定，非逐字紀錄）。歷史紀錄不改寫，只揭露（D-19）；現行程式會在新核准標記。", "新發現；待決定"],
 ["決定者統計", "第五輪最終：21 筆決定", "16 筆研究者（1119test，繼承自正式母執行）、5 筆 SIM-DEV-01（模擬）", "正式母執行 16 筆決定全為研究者；模擬決定一律標 SIMULATED。", "已對帳"],
 ["獨立覆核統計（86 項提案）", "第六輪原報告：同意 67、不同意 3、不確定 16", "屋頂 8 項以更正封包重做後：同意 65、不同意 7、不確定 14", "屋頂項：原 同意4／不確定3／不同意1 → 現 同意2／不同意5／不確定1；其餘 78 項不變。", "已更正（報告 01、03、05 已重建）"],
]
chk_old = sum(1 for r in DV["verdicts"].values() if r["R6-E"] == "agree"); assert (chk_old, sum(1 for r in DV["verdicts"].values() if r["R6-E2"] == "agree")) == (4, 2)
cnt1 = collections.Counter(v["verdict"] for v in E1["verdicts"]); cnt2 = collections.Counter(v["verdict"] for v in E2["verdicts"]); roof_old = collections.Counter(RECHECK[r] for r in DV["verdicts"])
new_tot = {k: cnt1[k] - roof_old[k] + cnt2[k] for k in ("agree", "disagree", "uncertain")}
assert (cnt1["agree"], cnt1["disagree"], cnt1["uncertain"]) == (67, 3, 16) and (new_tot["agree"], new_tot["disagree"], new_tot["uncertain"]) == (65, 7, 14), (cnt1, new_tot)

DEFECT_ROWS = [
 ["缺陷 1：SOC 封包缺理由欄", "原 R6-D 封包 32 格的 dimension_rationales 皆為 null，且未帶 system_level_rationale，審查代理（正確地）回報 0 格可審；已由 R6-D2 重做", f"packet_builders.soc_cell 取用 run 實際儲存的 ratings／system_level_rationale；check_soc_cells 拒絕『有數值卻無理由』與舊鍵", f"獨立驗證（直接讀 run）：32／32 格的評分與理由與 R6-D2 封包完全一致（差異 {len(DV['soc']['cells_differing_from_run'])} 格）；run 內 29 個有數值的構面，無一缺理由；舊封包 {DV['soc']['old_packet_cells_with_dimension_rationales_null']}／{DV['soc']['old_packet_cells']} 格的理由欄為 null 被新檢查偵測"],
 ["缺陷 2：屋頂『提案值』誤標為現行值", "原 R6-E 封包 8 個屋頂項中 6 項的 current_correlation 其實是審查者的提案值（4 項 null→weak_negative；2 項 strong_negative→weak_negative）", "packet_builders.roof_item：current_correlation 取自 run 儲存的屋頂（null 保持 null 並標 current_is_unevaluated）；proposed_correlation 另立；check_roof_items 拒絕不一致", f"獨立驗證（直接讀 run 的 24 列屋頂）：更正封包 8／8 項現行值一致（不一致 {len(DV['roof']['new_items_mismatching_run'])}）；原封包 {len(DV['roof']['old_items_mismatching_run'])}／8 項不一致，被新檢查偵測"],
]
VER_ROWS = [[r, VZ[v["R6-E"]], VZ[v["R6-E2"]], "是" if v["changed"] else "否"] for r, v in DV["verdicts"].items()]

# ---------- protocol content ----------
GATE_REEXEC = [
 ["G1", "重新執行", "新 run 由已確認資料包重新產生 UR 候選；歷史 G1 核准不沿用。", "69 則證據（以輸入雜湊沿用）；歷史 UR 只作參照包"],
 ["G2", "重新執行", "k（assess_importance＋研究者 importance_review）、DR、r、屋頂、R11 放行全部重評；歷史 G2 v1–v3 不沿用，也不繼承 BLOCKED。", "歷史的研究者 G2 決定只作參照（逐字紀錄）"],
 ["G3", "重新執行", "SOC 重新取得；DEVELOPMENT 允許模擬覆核但一律標 SIMULATED；受測者 SOC 另列（目前 0 格）。", "歷史的 67 格模擬值不匯入（它們依附舊 DR）"],
 ["G4", "重新執行", "三排序同時計算；k 有 pending 時不出核准排名，只出診斷情境；最終方法由設計團隊（D-21）。", "α、β、SOC 權重以預登記值（D-21）"],
]
PROTO = [
 ["F0 前置", "(1) 研究者填 approved_decisions.json（逐項 approved／pending，具名＋決議編號）；未填＝pending。(2) 程式碼現為未提交狀態：`python tools/pilot_readiness.py --orchestrator-model claude-sonnet-5-5` 對 DEV2 為 BLOCKED（39 個未提交檔案，本輪另新增 round6 工具與測試）；須由研究者自行 commit 或還原，我不 commit。(3) D-20、D-21 決定後寫入『新設定檔副本』（不改現有 configs）。(4) OD-9 倫理確認仍為 WARNING。", "決定紀錄、乾淨的 git 狀態、預登記參數", "任一未備即停止"],
 ["F1 凍結與乾跑", "`python -m smpf_mas pilot init --pilot-id DEV2-FRESH-<日期> --case data/intake/DEV2_AC_INTERVIEW8/DEV2_AC_INTERVIEW8.bundle.json --config <新設定檔> --variants B1 --orchestrator-model claude-sonnet-5-5 --initiated-by <研究者ID> --dry-run`；通過後去掉 --dry-run。", "pilot_manifest（輸入雜湊、程式指紋、受保護路徑指紋）", "dry-run 有任何 BLOCKED 即停止"],
 ["F2 新執行", "`python -m smpf_mas pilot start <pilot_dir> --variant B1 --backend claude_code --orchestrator-model claude-sonnet-5-5`。不得使用 pilot-fork（會沿用母 run_id 與歷史核准）。", "新的 run_id（須不同於 RUN-20261121T080323-802c96）", "run_id 相同即停止"],
 ["F3 G1", "子代理重新產生 UR；證據沿用（輸入雜湊相同）。D-07、D-08、D-12、D-13 由研究者在 G1 以 R01／R08 程序輸入。", "G1 新核准（具名）", "停在每個人工決定；Claude 不核准"],
 ["F4 套用檢查", "`python round6/decision_prep/extract_state.py <新 run> new_state.json`，再 `python round6/decision_prep/apply_check.py approved_decisions.json state.json new_state.json --out apply_report.json`。applicable 者才可由研究者在該 Gate 輸入；needs_reconfirmation（新 run 重新產生了不同內容）退回研究者。", "apply_report.json", "不得略過；pending 一律不套用"],
 ["F5 G2", "k：agent 候選＋研究者 importance_review；pending 的 k＝不為該 UR 提供 k（UR 維持未評分；不是 0、不補值、不估算；現有 run 的 post-run-correction 不能把 k 設成 null）。F1 乾跑時核對 k 審查政策：未經研究者審查的 AI 候選不得進入計算。D-03、05、06、09、10、11、14 在此輸入。R11 放行重新評估。", "G2 核准或 BLOCKED（誠實呈現）", "引擎對 null k 回報 importance_missing；是否能續行以實測為準，不強行"],
 ["F6 G3", "SOC 候選；模擬覆核（若採用）一律標 SIMULATED；D-15 重評格由研究者輸入。", "S；標示受測者 SOC＝0", "—"],
 ["F7 G4", "k 完整→三排序同時計算；k 有 pending→只產出診斷情境：`python round6/decision_prep/scenarios.py <新 run> new_state.json diag.json`（標『診斷—未核准』），不出核准排名。方法決定屬設計團隊，Claude 不選。", "三排序或診斷情境表", "不得把診斷情境當最終排序"],
 ["F8 驗證", "`pilot verify`、`verify-log`、`verify-calc`、`integrity`、`eval metrics`、全套測試；母執行 run.json／R5 沙盒／v0.10 套件／scoring pin 雜湊須不變。", "驗證報告", "任一失敗：記錄並在同一 Gate 重檢"],
 ["F9 匯出", "只匯出 DRAFT（浮水印）。k 有 pending 且引擎無法匯出時，只交付診斷表，不強行匯出。", "DRAFT 檔或診斷表", "—"],
]
PRESERVE = [
 ["已確認資料包與 69 則證據", "沿用", "輸入雜湊相同才沿用；雜湊不同即視為不同資料"],
 ["scoring 釘選計算器與公式", "沿用", "PINNED_SHA256 c2edfc6a…；不改"],
 ["歷史 UR／DR／k／r／SOC／屋頂", "不匯入為核准；僅作參照包", "附來源 run、核准者（研究者或模擬）；任何套用須經 apply_check 與研究者輸入"],
 ["歷史研究者決定（16 筆，來自正式母執行）", "僅作參照", "保留逐字紀錄與決定者；新 run 的決定須重新做"],
 ["歷史模擬決定（5 筆）與 67 格模擬 SOC", "不沿用", "依附舊 DR；新 run 若再用模擬須重新標 SIMULATED"],
 ["未決的研究者決定", "保持 pending", "不套用、不預設；k 為 null 不是 0"],
]
fresh_note = ""
b = BM
COMPARE = [
 ["證據忠實度", "ID 有效且已授權的可追溯率（strict／link-level）；語意被讀偏的 UR 數；引文逐字檢查；已引用／未引用證據", f"strict {b['evidence_traceability']['overall']['strict']['numerator']}/{b['evidence_traceability']['overall']['strict']['denominator']}；link {b['evidence_traceability']['overall']['link_level']['numerator']}/{b['evidence_traceability']['overall']['link_level']['denominator']}（只驗 ID，不驗語意）；語意讀偏／過度概括 8／33；證據 69＝69，45 引用、24 未引用（23 背景＋1 含糊）", "待填", "待填", "`eval metrics`；語意項由具名人員或獨立覆核"],
 ["UR 分類與覆蓋", "UR 數；兩層分類與研究者一致數；拆分決定；覆蓋 FULL／PARTIAL／UNCERTAIN；無 DR 回應的子需求", "UR 33；分類 32／33 同意；拆分候選 5；現行覆蓋 FULL 25／PARTIAL 8（審查後提案 FULL 23／PARTIAL 8／UNCERTAIN 2）；無 DR 的子需求 2（UR14-B、UR13-B）", "待填", "待填", "G1／G2 輸出；以 evidence-ID 集合比對配對"],
 ["k 與 r 的理由", "證據導出 k 比例／null 比例；非零 r 有 Evidence ID 的比例；重複計入與錨點問題數", f"k：證據導出 18／33（54.5%）、佔位 15／33、null 0；r：非零 47／1056（4.5%），皆附 Evidence ID；審查旗標：重複計入風險 {sum(1 for x in C['nonzero_review'] if x['double_count_risk'])}／47、證據不足 {sum(1 for x in C['nonzero_review'] if not x['evidence_sufficient'])}、錨點不符 {sum(1 for x in C['nonzero_review'] if not x['anchor_ok'])}", "待填", "待填", "`importance.csv`、`relations.csv`（null 與 0 分開）"],
 ["風險處理", "強制設計審查：具名覆核者完成數；偵測過度／不足；生命週期 VERIFIED_RESOLVED 數", "具名覆核 0／10；偏過度 9、偏不足 0；VERIFIED_RESOLVED 0／568（REVISION_APPLIED 229、OPEN 153）", "待填", "待填", "issue_registry；mandatory_review"],
 ["Gate 有效性", "G2 放行狀態與阻擋數；過期／上游無效數；模擬核准數與未標示數；人工介入次數", f"G2 BLOCKED（{RC['g2_release']['blocking']} 項阻擋）；依賴 4/4 current；核准 9 版：已標模擬 4、未標示但屬模擬 3（G3 v1、G4 v1、G4 v2）、真實研究者 2（G1 v1、G2 v1）；人工決定 {b['human_intervention']['human_decisions']}（16 研究者＋5 模擬）", "待填", "待填", "`integrity`；dependency"],
 ["排名敏感度", "第 1 名蒙地卡羅頻率；τ-b 中位數／最小；單格替代使第 1 名改變數；名次區間", "DR17 第 1 名 39.3%（1500 次）；τ-b 中位 0.797／最小 0.589；29 個單格替代中 3 個使第 1 名改變；DR17 名次 5／50／95 百分位 1／2／7", "待填（k 有 pending 時以診斷情境表示）", "待填", "robustness；scenarios.py"],
 ["可重現性", "固定計算重算一致；紀錄雜湊鏈；完整性檢查通過數；同輸入重跑的差異", "Fraction 重算與系統值一致（最大差 ≤1e-16）；verify-log ok；完整性 43／43；全套測試：第六輪 952 通過／5 略過；本輪新增 21 項後為 973 通過／5 略過", "待填", "待填", "`verify-calc`、`verify-log`、`replay_calc.py`"],
]
RULES = [
 "三欄只做描述性比較；本系統沒有經校準的數值門檻，不自訂『通過／不通過』標準，也不因此宣稱改善或惡化。",
 "配對比較只對『身分相同』的項目（相同 evidence-ID 集合與文字雜湊）；新 run 重新產生的 UR／DR 不與舊編號硬配。",
 "新跑一輪與基準的差異必須歸因：決定套用、LLM 非決定性、或規則／程式變更；無法歸因者照實標示。",
 "第二個試行案例：參數（SOC 權重、α／β、方法決策、k 規則）在執行前預登記；不使用正式四案調整 Prompt；不與 DEV2 的數值做排名優劣比較，只比較程序品質指標。",
 "所有比較表保留 DEVELOPMENT／SIMULATED 標示；模擬值不計入證據忠實度或 k／r 理由。",
 "不人為改善：若新跑一輪的問題變多（例如 BLOCKED 更多、k pending 使排名無法產生），照實呈現。",
]
LIMITS = [
 "本文件所有『建議判斷』都是提案：證據層是受訪者原話；設計推論與審查推論已分欄標示；沒有任何 k、r、UR、DR、SOC、屋頂或 Gate 狀態被修改，沒有任何核准被偽造。",
 "稽核與覆核由 Claude Code 子代理完成（無外部 API）；覆核不是真相，也不是研究者決定。本輪逐項對 run 重驗的範圍：屋頂 8 項與 SOC 32 格（見 §5），以及覆核封包的 k 18 項與 relation 18 項的現行值（0 項不一致）；覆蓋（coverage）等其他項的現行標籤未逐項重驗。",
 "引擎對 null k 的行為是 importance_missing（不計算 Q／M／P）；『把 null 的 UR 自 h 移除』只是診斷情境，不是核准規則。",
 "本機沒有 LibreOffice／pycel，Excel 公式未重算；本包的 Excel 決定表為純資料表，未使用公式。",
 "引擎版本未升（0.12.0）；本輪新增的是稽核封包工具、決定包工具與測試，未改產品計算程式。",
 "沒有 commit 或 push；沒有啟動正式評估；沒有凍結系統。",
]


def split_objectives(x):
    return "；".join(f"{o['objective']}（{ids_short(o['evidence_ids'])}）" for o in x["independent_objectives"])
def split_dup(x):
    return "、".join(x.get("semantic_duplicate_of") or []) or "—"

if __name__ == "__main__":
    print("ok", len(ORDER), len(K15), len(SCEN))
