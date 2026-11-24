"""Round 9: the same simulated stage return for B2 that B1' received (matched reviewer protocol)."""
import sys, json, subprocess
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
variant, gate, stage = sys.argv[1], sys.argv[2], sys.argv[3]
dirs = json.load(open("/Users/adat/SMPF-MAS-v1/round6b/fresh/run_dirs_r9.json"))
R = "/Users/adat/SMPF-MAS-v1/" + dirs[variant]
v = integ.ReadOnlyView(R)
req = [r for r in v.get("human/requests").values() if r["status"] == "open"][0]
v.close()
head = {"G1": "SIMULATED development reviewer return (no genuine researcher approval): the quality checker's findings below are relayed unchanged; revise only what the evidence supports, keep needs that are supported, do not invent needs, do not drop evidence, keep every participant's statement. Quote marks only around verbatim evidence text.",
        "G2": "SIMULATED development reviewer return (no genuine researcher approval): the quality checker's G2 findings are relayed unchanged. Revise only what the evidence supports; do not invent needs, DRs or relation values; keep relation-value criteria consistent across DRs (same downgrade rule for the same condition); every flagged roof pair needs a deep-review item; every DR must stay one principal objective."}[gate]
notes = [f"{i['code']} {i.get('subject')}: {i['message'][:420]}" for i in req["issues"] if i["code"].startswith("SEMANTIC_QC") or i["code"] in ("UR_SUPPORT_INSUFFICIENT", "TRACE_UR_NOT_ADDRESSED")]
pf = f"/Users/adat/SMPF-MAS-v1/round6b/audit/r9_{variant}_{gate}_revision.payload.json"
json.dump({"notes": [head] + notes}, open(pf, "w"), ensure_ascii=False, indent=1)
rat = f"SIMULATION (DEVELOPMENT, not a researcher approval): Claude returned {stage} once on the researcher's instruction to proceed in simulation (matched protocol across A, B1 and B2) so the agent can address the quality checker's findings; unresolved findings are not accepted as corrections."
cmd = ["/opt/miniconda3/bin/python", "-m", "smpf_mas", "decide", R, "--request", req["request_id"], "--decision", "request_revision", "--target-stage", stage, "--payload", pf,
       "--reviewer-id", f"SIM-R9-{variant}-{gate}-01", "--reviewer-role", "simulated_development_reviewer", "--channel", "claude_code_transcription", "--instruction-source", "chat_message",
       "--instruction-text", "照建議處理 D6 和重跑，都是模擬的", "--rationale", rat]
r = subprocess.run(cmd, capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
print(req["request_id"], len(notes), "notes; rc", r.returncode, r.stderr[-200:])
