"""Round 8 simulated decisions mirroring the B1' protocol. usage: r8_decide.py VARIANT accept|importance|soc "<note>" """
import sys, json, subprocess
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
variant, kind = sys.argv[1], sys.argv[2]
note = sys.argv[3] if len(sys.argv) > 3 else ""
dirs = json.load(open("/Users/adat/SMPF-MAS-v1/round6b/fresh/run_dirs_r8.json"))
R = "/Users/adat/SMPF-MAS-v1/" + dirs[variant]
v = integ.ReadOnlyView(R)
req = [r for r in v.get("human/requests").values() if r["status"] == "open"][0]; v.close()
gate = req["gate_id"]
PY = "/opt/miniconda3/bin/python"
base = [PY, "-m", "smpf_mas", "decide", R, "--request", req["request_id"], "--reviewer-id", f"SIM-R8-{variant}-{gate}-{kind[:3]}", "--reviewer-role", "simulated_development_reviewer",
        "--channel", "claude_code_transcription", "--instruction-source", "chat_message", "--instruction-text", "照建議處理，都不需要我允許，這是模擬的，你可以直接開工"]
pre = "SIMULATION (DEVELOPMENT, not a researcher approval): "
if kind == "accept":
    cmd = base + ["--decision", "accept", "--rationale", pre + note]
elif kind == "importance":
    ab = sorted({i["subject"] for i in req["issues"] if i["code"] == "IMPORTANCE_AI_ABSTAIN"})
    allur = sorted({i["subject"] for i in req["issues"] if i["code"].startswith("IMPORTANCE_AI")})
    acc = "SIMULATED acceptance of the AI candidate so the DEVELOPMENT run can proceed diagnostically (Round 8, simulated reviewer); not individually reviewed by the researcher."
    ph = "SIMULATED PLACEHOLDER (DEVELOPMENT): the AI abstained for lack of evidence of an unmet-need consequence. 3 is a temporary stand-in (uniform provisional value, sensitivity analysis required); it is NOT an importance assessment and NOT evidence-based. Missing evidence is not importance 1. Needs individual researcher review."
    items = [({"need_id": u, "action": "override", "score": 3, "note": ph} if u in ab else {"need_id": u, "action": "accept", "note": acc}) for u in allur]
    pf = f"/Users/adat/SMPF-MAS-v1/round6b/audit/g2_importance_review.R8.{variant}.SIMULATED.json"
    json.dump({"importance_review": items}, open(pf, "w"), ensure_ascii=False, indent=1)
    cmd = base + ["--decision", "provide_input", "--payload", pf, "--rationale", pre + note + f" (abstained URs {ab} get a uniform provisional PLACEHOLDER 3)"]
elif kind == "soc":
    pf = f"/Users/adat/SMPF-MAS-v1/round6b/audit/g3_soc_review.R8.{variant}.SIMULATED.json"
    r = subprocess.run([PY, "-m", "smpf_mas", "simulate-soc", R, "--seed", "808", "--out", pf, "--meta-out", pf.replace(".json", ".meta.json")], capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
    n = len(json.load(open(pf))["soc_rating_review"])
    cmd = base + ["--decision", "provide_input", "--payload", pf, "--rationale", pre + f"{n} SOC cells the SOC agent legitimately abstained on are filled with labelled fixed-seed pseudo-random placeholders (simulate-soc, seed 808); not ratings, not evidence. " + note]
r = subprocess.run(cmd, capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
print(variant, gate, kind, req["request_id"], "rc", r.returncode, r.stderr[-300:])
