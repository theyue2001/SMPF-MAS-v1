from build_common import *
import json
b = J("audit/a14b_scenarios.json")
SRC = {"ai_candidate_accepted": "證據導出（AI 候選經研究者審查接受）", "researcher_rule_placeholder": "研究者佔位規則（非證據判斷）"}
rows = []; knull = 0; kchg = 0
for x in A["k_audit"]:
    ref = f"K-{x['need_id']}"; p = x["proposed_k"]; c = x["current_k"]
    if p is None: act = "改為 null（未評估）"; knull += 1
    elif p != c: act = f"{c}→{p}"; kchg += 1
    else: act = "維持"
    rows.append([x["need_id"], c, SRC.get(x["k_source"], x["k_source"]), "null" if p is None else p, act, x["uncertainty"], ev(ref), eid(x["evidence_ids"]), short(x["note"], 110)])
r_rows = []
for s in C["stage_b_verdicts"]:
    if s["verdict"] != "keep":
        ref = f"REL-{s['requirement_id']}|{s['need_id']}"; r_rows.append([f"{s['requirement_id']}×{s['need_id']}", s["current"], s["proposed_strength"], s["basis"], ev(ref), "階段B零值/低值審查", short(s["rationale"], 150)])
for s in C["additional_candidates"]:
    ref = f"REL-{s['requirement_id']}|{s['need_id']}"; r_rows.append([f"{s['requirement_id']}×{s['need_id']}", s["current"], s["proposed_strength"], s["basis"], ev(ref), "新增候選（僅情境分析）", short(s["rationale"], 150)])
flag = []
for s in C["nonzero_review"]:
    alt = s.get("alternative_strength")
    if alt is not None and alt != s["current"] or s.get("double_count_risk") or not s.get("anchor_ok", True) or not s.get("evidence_sufficient", True):
        ref = f"REL-{s['requirement_id']}|{s['need_id']}"
        flag.append([f"{s['requirement_id']}×{s['need_id']}", s["current"], "—" if alt is None else alt, "是" if s.get("double_count_risk") else "否",
                     "是" if s.get("anchor_ok", True) else "否", "是" if s.get("evidence_sufficient", True) else "否", ev(ref), short(s["rationale"], 150)])
md = f"""# 交付 4：k 與 r 修正提案（僅提案，未套用）

> 範圍：DEV2_AC_INTERVIEW8，第五輪最終沙盒（執行標籤 RUN-…-SBX-V01010-R5__PRC-20261122-02）。DEVELOPMENT / SIMULATED。
> 本文件的所有數值**都是提案**：沒有任何 k、r 或屋頂值被修改；原核定判斷不動；是否採用屬研究者權限。提案來源為 Claude Code 子代理（無外部 API），再由**另一個獨立子代理**逐項覆核（同意／不同意／不確定），並由決定性程式驗證 Evidence ID 存在與引文逐字。

## 1. k（需求重要度）

規則：k 是研究者審查過的證據導出值；15 項 k=1 是「研究者佔位規則」（代理棄權後的最低錨點處理），**不是證據判斷**，本審查不把它當證據導出評估。審查者沒有補造證據，所以沒有證據支持未滿足後果的項目提案為 null（未評估，不是 0）。

共 33 項：提案改為 null {knull} 項、改變數值 {kchg} 項、其餘維持。

{table(["UR","現值","現值來源","提案","動作","不確定度","獨立覆核","Evidence","理由摘要"], rows)}

「獨立覆核」欄的「—」代表該項**未納入**獨立覆核（覆核範圍＝15 項佔位＋UR08、UR13、UR26 共 18 項 k）。

獨立覆核重點：
- 佔位 k 改為 null（15 項）：覆核全數同意（證據只是現有優點或未來願望，沒有未滿足後果）。
- **UR26（3→2）**：覆核「不確定」。三則證據都是現有優點，後果為反推，且大半已含在 UR01；提案卻仍給 2，與 UR03、UR13 等「只有優點或願望者改 null」不一致。**需研究者判斷是 2 還是 null**。
- UR08（3→2）、UR13（2→null）：覆核同意。

### k 提案對排序的影響（探索性情境，不是建議）
{table(["情境","Kendall τ-b（對現行 M 排序）","第1名","第1名是否改變","前5重疊"], [[k.replace("_"," "), v["tau_b"], "、".join(v["top1"]), "是" if v["top1_changed"] else "否", v["top5_overlap"]] for k, v in b["scenarios"].items() if k.startswith(("placeholders","agent_k"))])}

解讀：**佔位 k 的處理方式本身就會移動排名**（k=3 時第1名變為 DR31，τ-b 0.386）。現行第1名 DR17 在「佔位項移出」下仍是第1名，但在「代理 k 提案」下變為 DR18。這表示：在 15 項佔位 k 被研究者以證據取代前，**不能把第1名視為穩定**。系統沒有選哪個 k；選擇權在研究者。

## 2. r（UR×DR 關係強度）

規則：r 衡量**設計對應強度**（0/1/3/5/7/9 或 null）。沒有非零配額；稀疏本身不是缺陷（1056 格中 47 格非零，4.5%）。審查未發現須為加密矩陣而加分的系統性理由。

### 2.1 建議調整或新增候選（階段B與新增）
{table(["格","現值","提案","依據","獨立覆核","來源","理由摘要"], r_rows)}

- DR14×UR17（3→1）：覆核同意（證據只談拿錯邊按錯鈕，沒有按鍵過多的說法）。
- **DR06×UR04（0→1）**：覆核「不同意」——沒有任何使用者證據把定點降溫與電費連結，加 1 有「加密矩陣」之嫌。**不建議採用**；僅保留為情境分析。
- DR10×UR10（0→1）：覆核不確定；DR15×UR13（0→1）：覆核同意（仍為邊際）。

### 2.2 非零格審查（有替代值、重複計入風險、錨點或證據問題者）
{table(["格","現值","替代值","重複計入風險","錨點符合","證據充足","獨立覆核","理由摘要"], flag)}

### 2.3 方法學不一致（B 類）：以「證據強度」降 r
提案把 DR08×UR07（7→5）與 DR32×UR31（7→5）降低，理由是**需求本身的證據不足**（UR07、UR31 都是研究者推論）。獨立覆核指出：**r 衡量的是設計對應，不是證據強度**；這兩格的 DR 文字與 UR 文字一致，降低 r 混用了兩個概念。建議：**不要以降 r 處理證據限制**；證據限制應在 UR 層（UNCERTAIN／補訪談）與覆蓋軌道（requirement_coverage）處理。DR08 行為只重述目標、機制空洞（DR 品質問題）才是可能使 r 較低的正當理由，這屬 DR 修正，不是 r 修正。

### 2.4 重複計入（共同結果）風險
- DR17×UR26（5→3）、DR17×UR14（9→7）、DR01×UR26（3→1）：UR26（心情）是涼爽與回家先涼的**結果**，不是獨立機制。覆核：DR17×UR26 不確定（5 與 3 差異缺乏充分理由）；DR17×UR14 同意存在重複計入風險；DR01×UR26 同意。
- 對排名的影響（a14b）：DR17×UR26=3 或 DR17×UR14=7 **各自單獨**就使第1名由 DR17 變為 DR18（τ-b 0.995）。DR17 與 DR18 的 M 值差距僅 {b['top_margin']['M_top1']:.3f} vs {b['top_margin']['M_top2']:.3f}。→ 第1名對這兩格極度敏感，**需研究者裁定這兩格再討論「第一名」**。

## 3. 屋頂矩陣（見交付 5 §4 的完整衝突紀錄）
屋頂不進入 Q／S／M／P 計算（已核對 calc 與依賴指紋都不使用屋頂）；改屋頂只影響 G2 衝突狀態與 R11 放行判定，不使 G3/G4 數值過期。

## 4. 套用規則
1. 任何 k、r 變更都必須經 `post-run-correction submit`（研究者具名核准、保存變更紀錄），並依 R13 選擇性重算（k／r 變更只使 G4 過期，G3 保留）。**限制（後續更正）：`importance_k` 只接受 k=1–5；現有 run 沒有把 k 改成 null（未評分）的操作，null 只能在新 run 的 G2 以『不提供 k』實現。**
2. 在 DEVELOPMENT 中可用**模擬決定**套用一個「情境版本」做比較，但必須標 SIMULATED，且不得稱為研究結果。
3. 本輪**沒有**套用任何一項。
"""
write("04_k與r修正提案.md", md)
json.dump({"k": [dict(zip(["need_id","current","source","proposed","action","uncertainty","recheck","evidence","note"], r)) for r in rows],
           "r_adjust": r_rows, "r_flagged": flag}, open(OUT / "04_k與r修正提案.json", "w"), ensure_ascii=False, indent=1)
