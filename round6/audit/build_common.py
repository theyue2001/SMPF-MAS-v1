import json
from pathlib import Path
R = Path("/Users/adat/SMPF-MAS-v1/round6")
OUT = R / "deliverables"
def J(p): return json.load(open(R / p))
A = J("agent_tasks/r6_A_need_audit/output.json"); B = J("agent_tasks/r6_B_dr_coverage_audit/output.json")
C = J("agent_tasks/r6_C_matrix_roof_audit/output.json"); D = J("agent_tasks/r6_D_soc_risk_audit/output.json")
D2 = J("agent_tasks/r6_D2_soc_audit/output.json"); E = J("agent_tasks/r6_E_independent_recheck/output.json")
TA = J("agent_tasks/r6_A_need_audit/task.json")["inputs"]; TB = J("agent_tasks/r6_B_dr_coverage_audit/task.json")["inputs"]
TE = J("agent_tasks/r6_E_independent_recheck/task.json")["inputs"]
EV_ORIG = {v["ref"]: v for v in E["verdicts"]}
EV = dict(EV_ORIG)
# follow-up: the 8 roof items were asked again with a corrected packet (R6-E2); the original answers were based on a mislabelled current value
_E2 = J("agent_tasks/r6_E2_roof_recheck/output.json")
for _v in _E2["verdicts"]: EV[_v["ref"]] = _v
EVZ = {"agree": "同意", "disagree": "不同意", "uncertain": "不確定", None: "—"}
def ev(ref): return EVZ[EV.get(ref, {}).get("verdict")]
def short(t, n=90):
    t = (t or "").replace("\n", " ").replace("|", "／")
    return t if len(t) <= n else t[:n] + "…"
def eid(ids): return "、".join(i.replace("E-SRC-INT01-", "E-") for i in ids or [])
def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows: out.append("| " + " | ".join(str(x).replace("\n", " ") for x in r) + " |")
    return "\n".join(out)
def _blank_before_tables(text):
    out, prev = [], ""
    for ln in text.split("\n"):
        if ln.startswith("|") and prev.strip() and not prev.startswith("|"):
            out.append("")
        out.append(ln); prev = ln
    return "\n".join(out)
def write(name, text):
    text = _blank_before_tables(text)
    (OUT / name).write_text(text, encoding="utf-8"); print("wrote", name, len(text))
