"""G1 adjudication draft v3 for RUN-20261119T014433-72601b.

Starts from v2 (researcher approved UR22, UR09, UR11, UR18, UR21 on 2026-11-19; UR14 kept as one for this trial).
Changes only: UR24 -> split into UR24 (sleep / fatigue) + UR26 (wrist discomfort) with candidate updates C42 / C43;
UR14 rationale and integration_note no longer rely on co-occurrence in one statement; the stale count remark in the
UR22 rationale is removed. Every other decision is copied from v2 unchanged.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
BASE = ROOT / "runs/TEST_G_INTERVIEW15"
V2 = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.v2.json"
OUT = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.json"
P = "E-SRC-INT-"
DRAFT = "（Claude 起草，研究者審閱後才生效）"


def e(*ks):
    return [P + k for k in ks]


doc = json.loads(V2.read_text(encoding="utf-8"))
adj = doc["g1_adjudication"]
by_id = {n["need_id"]: n for n in adj["needs"]}

# --- UR24: split (researcher instruction 2026-11-19, point 1) ---
by_id["UR24"] = {
    "need_id": "UR24", "action": "split",
    "split_into": [
        {"need_id": "UR24",
         "text": "減少睡眠不足與疲累（多與熬夜趕工有關）對精神狀態、做事效率與品質的影響",
         "evidence_ids": e("S01-0025", "S05-0024", "S12-0025", "S13-0025", "S15-0025", "S04-0024", "S04-0025"),
         "experience_level": "behavioral", "design_category": "function",
         "secondary_levels": ["reflective"], "secondary_categories": ["emotion"]},
        {"need_id": "UR26",
         "text": "減輕長時間打字與使用滑鼠造成的手腕痛",
         "evidence_ids": e("S04-0024", "S04-0025"),
         "experience_level": "visceral", "design_category": "use",
         "secondary_levels": ["behavioral"], "secondary_categories": []}],
    "rationale": DRAFT + "研究者指示拆成兩項獨立需求。拆分依據是需求內容，不是證據出現在哪一句話，也不是 UR 數量：(1) 成因不同：睡眠與疲累來自熬夜與休息不足，手腕痛來自長時間打字與握滑鼠；(2) 時間範圍不同：睡眠與疲累多與趕工有關，手腕痛『每次打字和握滑鼠都會』發生，不限趕工；(3) 預期結果不同：前者是精神、效率與品質不被拖垮，後者是減輕疼痛本身；(4) 可分別滿足，Stage 2 的設計回應也不同。"
                 "證據：原 UR24 的 7 個 Evidence ID 全部保留。UR24（睡眠與疲累）取 C42 的 S01-0025、S05-0024、S12-0025、S13-0025、S15-0025，另加 S04-0024『睡眠跟身體狀況也會影響』與 S04-0025『有時候睡眠不足和身體不好會影響效率』，因為這兩則的內容本身就陳述睡眠的影響；UR26（手腕痛）取 C43 的 S04-0024『滑鼠、鍵盤用久手腕會痛』與 S04-0025『每次打字和握滑鼠都會手腕痛』。沒有新增需求或證據。"
                 "分類（依 01_雙層需求分類SOP 重新判斷，原 UR24 為 behavioral/use，次 visceral/emotion）："
                 "UR24 第一層 behavioral：經驗內容是精神狀態與執行效率、品質（S01-0025、S05-0024、S15-0025）；次 reflective：S13-0025 陳述憂鬱情緒與找不到學習意義。第二層 function：轉譯時關注產品要提供什麼能力，因應使用者的身體狀態（S01-0025『計畫大於實際狀態』）；次 emotion：S13-0025、S12-0025 的情緒與健康擔憂。替代分類：behavioral/use（原 UR24 主分類）。"
                 "UR26 第一層 visceral：經驗內容是手腕疼痛這種直接的身體感受，與 SOP 的『燈光刺眼、聲音擾人』同類；次 behavioral：疼痛由打字與握滑鼠的操作動作造成。第二層 use：轉譯時關注操作方式與輸入方式（S04-0025 句尾可能是語音操作的構想）。替代分類：behavioral/use。"
                 "支持類型兩項都是 inferred：受訪者描述身體狀況與影響，沒有直接提出需求。請需求結構化代理在 ur_details 寫入兩項各自的 support_note；原 ambiguity_note 中『部分以語音操作以減輕手腕負擔（S04-0025，語意不清）』屬 UR26，不屬 UR24。"}

# --- UR14: researcher decision; rationale without the co-occurrence argument (point 5) ---
u14 = by_id["UR14"]
u14["correct_details"]["integration_note"] = (
    "C04（建模外掛部分）＋C25–C29。研究者決定本試行維持一項（2026-11-19），子面向與各自的證據分開保留："
    "(A) 建模與實體模型製作：做得出來（S12-0003、S07-0014、S01-0014、S09-0018）、拆件列印與尺寸／公差／製程（S01-0014、S03-0008、S15-0014、S04-0014）、"
    "重複處理細節（S08-0018、S08-0014）、建模外掛與構想（S08-0015、S09-0017）、提升自己的實體模型製作能力（C27，S07-0022，學習途徑）、占用時間（S04-0014、S14-0003）、希望得到協助（S09-0015）；"
    "(B) 渲染、場景修圖與展板排版：占用時間（S14-0003）、場景修圖達不到理想效果（S04-0014）、希望得到協助（S09-0015）。"
    "共同核心是製作階段把構想如預期做出來；A、B 都有『占用時間』與『做不出理想效果』兩種預期結果。A、B 是否應為獨立需求仍未定論，不以證據是否出現在同一句話或 UR 數量判斷。Stage 2 覆蓋檢核須分別判斷 A、B。")
u14["rationale"] = (
    DRAFT + "語意 QC 26745c70 指出 UR14 是複合需求。研究者決定本試行維持一項，並保留各子面向與其證據。改寫後的文字明確寫出兩個子面向：A 建模與實體模型；B 渲染、場景修圖與展板。"
    "兩者的共同核心是製作階段把構想如預期做出來，預期結果也重疊：建模同樣被描述為最花時間（S04-0014、S14-0003），渲染與展板也有做不出理想效果的問題（S04-0014）。"
    "QC 的第 (3) 點成立：原文『得到協助』排除了 C27 的學習途徑，新文字改寫成結果，不預設由工具代勞。"
    "A、B 是否應拆分，不以證據出現在同一句話或 UR 數量判斷；本草稿只記錄研究者在本試行的決定，獨立性留待後續校準。")

# --- UR22: approved; drop the alternative whose UR count is out of date after the UR24 split ---
u22 = by_id["UR22"]
u22["rationale"] = u22["rationale"].split("【替代方案】")[0].rstrip()

adj["needs"] = [by_id[n["need_id"]] for n in adj["needs"]]
adj["candidates"] = [c for c in adj["candidates"] if c["candidate_id"] not in ("C42", "C43")] + [
    {"candidate_id": "C42", "formal_need_ids": ["UR24"], "disposition": "kept",
     "reason": DRAFT + "UR24 拆分後，C42（睡眠與疲累）單獨成為 UR24。"},
    {"candidate_id": "C43", "formal_need_ids": ["UR26"], "disposition": "kept",
     "reason": DRAFT + "UR24 拆分後，C43（手腕痛）單獨成為 UR26。"}]
for a in adj["advisory_responses"]:
    if a["issue_id"] == "d87202efc692a62b":  # UR24 compound need: now split
        a["response"] = "agree"
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print("written", OUT)
