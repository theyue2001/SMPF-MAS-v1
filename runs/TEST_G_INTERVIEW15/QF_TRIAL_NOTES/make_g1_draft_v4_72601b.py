"""G1 adjudication draft v4 for RUN-20261119T014433-72601b (engine 0.9.1, RD-SUBASPECT-20261119).

Starts from v3 and changes only:
- UR24 / UR26 split parts: classifications as the researcher decided (2026-11-19), evidence spans of S04-0024 /
  S04-0025 named per part, single-participant fact for UR26, records set through split-part correct_details;
- structured sub_aspects for UR09, UR11 (direct and inferred parts kept apart) and UR14 (two parts, independence
  question left open).
Every other decision is copied from v3 unchanged.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
BASE = ROOT / "runs/TEST_G_INTERVIEW15"
V3 = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.v3.json"
OUT = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.json"
P = "E-SRC-INT-"
DRAFT = "（Claude 起草，研究者審閱後才生效）"


def e(*ks):
    return [P + k for k in ks]


def aspect(aid, text, st, *ev):
    return {"aspect_id": aid, "text": text, "support_type": st, "evidence_ids": e(*ev)}


doc = json.loads(V3.read_text(encoding="utf-8"))
adj = doc["g1_adjudication"]
by_id = {n["need_id"]: n for n in adj["needs"]}

# --- UR24 / UR26 (researcher points 1-3) ---
u24 = by_id["UR24"]
part24, part26 = u24["split_into"]
part24.update(experience_level="behavioral", design_category="use", secondary_levels=[],
              secondary_categories=["emotion"])
part24["correct_details"] = {
    "support_type": "inferred",
    "support_note": "推論：受訪者描述睡眠不足與疲累對精神、效率與品質的影響，沒有直接提出需求。證據來自 6 位受訪者（S01、S04、S05、S12、S13、S15）；S04 的兩則陳述算同一位受訪者。各則支持本 UR 的片段：S01-0025『睡眠不足會導致精神狀態不好…影響整體執行效率』；S05-0024『睡不好、身體不舒服，後面做事情就更難達到想要的品質』；S12-0025『很會熬夜，但實在很不健康』；S13-0025『睡眠不足與運動量不夠導致精神不集中、容易陷入憂鬱情緒』；S15-0025『壓力過高或休息不足時，會直接影響判斷與執行品質』；S04-0024 只取『睡眠跟身體狀況也會影響』；S04-0025 只取『有時候睡眠不足和身體不好會影響效率』。S04 兩則的手腕痛片段屬 UR26，不作為本 UR 的支持。",
    "integration_note": "拆分自原 UR24（C42＋C43）：本項只含 C42（睡眠不足與疲累）；C43（手腕痛）另成 UR26。"}
part26.update(experience_level="visceral", design_category="use", secondary_levels=["behavioral"],
              secondary_categories=[])
part26["correct_details"] = {
    "support_type": "inferred",
    "support_note": "推論：受訪者描述手腕疼痛，沒有直接提出需求。證據只來自 1 位受訪者（S04）的 2 則陳述，不可視為兩位受訪者。支持本 UR 的片段：S04-0024 只取『像滑鼠、鍵盤用久手腕會痛』；S04-0025 只取『每次打字和握滑鼠都會手腕痛』。S04-0025 句尾『會不會設計軟體做部分語音的有淺力』語意不清，可能是語音操作的構想，不當作直接需求。兩則的睡眠片段屬 UR24。",
    "integration_note": "拆分自原 UR24（C42＋C43）：本項只含 C43（手腕痛）；C42（睡眠不足與疲累）留在 UR24。"}
u24["rationale"] = (
    DRAFT + "研究者指示拆成兩項獨立需求。拆分依據是需求內容，不是證據是否出現在同一句話，也不是 UR 數量："
    "(1) 成因不同：睡眠與疲累來自熬夜與休息不足，手腕痛來自長時間打字與握滑鼠；(2) 時間範圍不同：睡眠與疲累多與趕工有關，手腕痛『每次打字和握滑鼠都會』發生；"
    "(3) 預期結果不同：前者是精神、效率與品質不被拖垮，後者是減輕疼痛本身；(4) 可分別滿足，設計回應也不同。"
    "證據：原 UR24 的 7 個 Evidence ID 全部保留，沒有新增需求或證據。S04-0024、S04-0025 兩則同時連到 UR24 與 UR26，但各自只以對應的片段支持（片段寫在兩項的 support_note）；S04 只算一位受訪者。"
    "分類依研究者決定：UR24 為 behavioral/use，次要面向保留 emotion（S13-0025 的憂鬱情緒、S12-0025 的健康擔憂）；UR26 為 visceral/use，次要經驗層次為 behavioral，並註明證據只來自一位受訪者。"
    "兩項的 ur_details 由研究者指定（split 的 correct_details），代理逐字寫入。")

# --- structured sub-aspects (researcher points 4-7) ---
by_id["UR09"]["correct_details"]["sub_aspects"] = [
    aspect("UR09-A", "完成小步驟的成就感與獎勵", "direct", "S02-0015", "S02-0016", "S02-0017"),
    aspect("UR09-B", "看見長期累積的進展而建立信心", "direct",
           "S13-0018", "S13-0024", "S02-0018", "S10-0021", "S12-0018", "S13-0013"),
    aspect("UR09-C", "與同儕或過去的自己比較時不陷入自我懷疑", "inferred", "S02-0005", "S02-0008", "S03-0014")]
by_id["UR11"]["correct_details"]["sub_aspects"] = [
    aspect("UR11-A", "看見同學朋友的狀態、互動與分享進度", "direct", "S07-0017", "S07-0015", "S07-0018", "S02-0018"),
    aspect("UR11-B", "知道別人也在承受壓力而不覺得孤單", "inferred", "S02-0021", "S03-0021")]
by_id["UR14"]["correct_details"]["sub_aspects"] = [
    aspect("UR14-A", "建模與實體模型製作：做得出來、拆件列印與尺寸／公差／製程、重複處理細節（含提升自身製作能力的學習途徑）",
           "direct", "S08-0015", "S09-0015", "S09-0017", "S09-0018", "S07-0014", "S12-0003", "S01-0014",
           "S03-0008", "S04-0014", "S15-0014", "S07-0022", "S08-0018", "S08-0014", "S14-0003"),
    aspect("UR14-B", "渲染、場景修圖與展板排版：減少占用的時間、達到理想效果", "direct",
           "S09-0015", "S04-0014", "S14-0003")]
for nid, extra in (("UR09", "子面向以結構化欄位 sub_aspects 記錄（UR09-A、UR09-B 為 direct，UR09-C 為 inferred），交給 Stage 2 逐項判斷覆蓋；UR 層級的 direct 不代表 UR09-C 有直接證據。"),
                   ("UR11", "子面向以結構化欄位 sub_aspects 記錄（UR11-A 為 direct，UR11-B 為 inferred），交給 Stage 2 逐項判斷覆蓋；UR 層級的 direct 不代表 UR11-B 有直接證據。"),
                   ("UR14", "兩個子面向以結構化欄位 sub_aspects 記錄（UR14-A、UR14-B），交給 Stage 2 逐項判斷覆蓋；只回應其中一個時，UR14 不會被判為完整回應。A、B 是否應為獨立需求仍待後續校準。")):
    by_id[nid]["rationale"] = by_id[nid]["rationale"].rstrip() + extra

# Quote marks only around verbatim evidence text (CSI quote check): labels written in quote marks lose them.
FIX = {"UR18": [("與『指組員』的解讀相容", "與它在講組員的解讀相容"),
                ("不把『組員延誤造成的擔心』寫成受訪者陳述", "不把組員延誤造成的擔心寫成受訪者陳述")],
       "UR09": [("與 A、B 的『看見自己的完成』不同", "與 A、B 看見自己的完成不同")],
       "UR14": [("A、B 都有『占用時間』與『做不出理想效果』兩種預期結果", "A、B 都有占用時間與做不出理想效果兩種預期結果")]}
for nid, pairs in FIX.items():
    cd = by_id[nid]["correct_details"]
    for k in ("support_note", "integration_note"):
        for old, new in pairs:
            if k in cd and old in cd[k]:
                cd[k] = cd[k].replace(old, new)
part24["correct_details"]["support_note"] = part24["correct_details"]["support_note"].replace(
    "S01-0025『睡眠不足會導致精神狀態不好…影響整體執行效率』", "S01-0025『睡眠不足會導致精神狀態不好』『影響整體執行效率』")

adj["needs"] = [by_id[n["need_id"]] for n in adj["needs"]]
OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
print("written", OUT)
