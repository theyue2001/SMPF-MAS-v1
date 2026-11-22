import json, re, sys
from pathlib import Path
H = Path("/Users/adat/SMPF-MAS-v1/round6b"); AUD = H / "audit"; OUT = H / "deliverables"; OUT.mkdir(exist_ok=True)
R6 = Path("/Users/adat/SMPF-MAS-v1/round6")
J = lambda p: json.load(open(p, encoding="utf-8"))
S = J(AUD / "state.json"); EVD = S["evidence"]; UR = {u["need_id"]: u for u in S["urs"]}; DR = {d["requirement_id"]: d for d in S["drs"]}
K6 = J(H / "agent_tasks/r6b_K_k_reassessment/output.json"); R6B = J(H / "agent_tasks/r6b_R_r_reassessment/output.json")
SC = J(AUD / "scen6b.json"); SENS = J(AUD / "sens_cells.json"); SCEN_OLD = J(R6 / "decision_prep/scenarios.json")
A6 = J(R6 / "agent_tasks/r6_A_need_audit/output.json"); C6 = J(R6 / "agent_tasks/r6_C_matrix_roof_audit/output.json")
sid = lambda e: e.replace("E-SRC-INT01-", "E-")
def ans(e):
    t = EVD[e]["text"]; a = t.split("回答：", 1)[1] if "回答：" in t else t
    return re.sub(r"\s*\n\s*", " ", a).strip()
quote = lambda e: f"{sid(e)}（{EVD[e]['participant_id']}）「{ans(e)}」"
def esc(t): return str(t).replace("|", "／").replace("\n", " ")
def table(h, rows):
    out = ["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"]
    out += ["| " + " | ".join(esc(x) for x in r) + " |" for r in rows]
    return "\n".join(out)
def write(name, text):
    lines, out, prev = text.split("\n"), [], ""
    for ln in lines:
        if ln.startswith("|") and prev.strip() and not prev.startswith("|"): out.append("")
        out.append(ln); prev = ln
    (OUT / name).write_text("\n".join(out), encoding="utf-8"); print("wrote", name, len(text))
