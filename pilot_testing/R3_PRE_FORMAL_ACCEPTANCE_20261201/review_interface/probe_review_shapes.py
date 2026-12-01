"""Check, on throwaway COPIES of the three paused runs, that every decision shape the review script can send is
accepted or refused by the engine as the review sheet says. Reviewer 'TEST-COPY-not-a-review', channel 'test'. The real
runs are never opened for writing; each case gets a fresh copy, deleted afterwards."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, '/Users/adat/SMPF-MAS-v1-r3int')
from smpf_mas.runs import open_run
S = Path(sys.argv[1])
RUNS = {"B9": ("/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T020101Z-226f/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T022302-463904", "REQ-G2-20261201T024624-932d66", ["16319ed0faa5267f"]),
        "B10": ("/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T031704Z-25eb/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T032505-bab1c7", "REQ-G2-20261201T034800-c5c984", ["61fc3d0f69599db6", "01e9c4f075f1b9ae"]),
        "WEB": ("/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201T055407Z-1024/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_CC/B1/RUN-20261201T055501-ad1c01", "REQ-G2-20261201T063759-80a120", ["d74676ce15002fc3", "6599077c851c3521", "b4c38056b54cd163"])}
CASES = [("B9", "accept_all"), ("B9", "request_revision"), ("B9", "pause"),
         ("B10", "accept_all"), ("B10", "request_revision"), ("B10", "explicitly_not_evaluate:DR03"),
         ("WEB", "accept_all"), ("WEB", "accept_named_R05"), ("WEB", "request_revision"),
         ("WEB", "explicitly_not_evaluate:DR04 DR06 DR10"), ("WEB", "pause")]
out = []
for key, case in CASES:
    src, req, rev = RUNS[key]
    dst = S / f"{key}_{case.replace(':', '_').replace(' ', '_')}"
    shutil.copytree(src, dst)
    run = open_run(dst)
    try:
        q = next(r for r in run.requests() if r["request_id"] == req)
        base = {"request_id": req, "reviewer_id": "TEST-COPY-not-a-review", "reviewer_role": "researcher",
                "channel": "test", "rationale": "interface check on a throwaway copy; not a review"}
        if case == "accept_all":
            dec = dict(base, decision="accept", issue_ids=[i["issue_id"] for i in q["issues"]])
        elif case == "accept_named_R05":
            dec = dict(base, decision="accept", issue_ids=rev)
        elif case == "request_revision":
            dec = dict(base, decision="request_revision", issue_ids=rev, target_stage="stage2")
        elif case == "pause":
            dec = dict(base, decision="pause")
        else:
            dec = dict(base, decision="explicitly_not_evaluate", subjects=case.split(":")[1].split())
        try:
            run.submit_decision(dec)
            st = run.advance()
            res = {"result": "ACCEPTED", "after": f"{st['status']} {st.get('phase')}",
                   "pending": [t.get("task_id", "")[:40] for t in st.get("pending_tasks") or []][:3],
                   "open": [(r["gate_id"], r["status"], sum(not i["waivable"] for i in r["issues"])) for r in run.requests()]}
        except Exception as exc:
            res = {"result": "REFUSED", "why": str(exc)[:300]}
    finally:
        run.ctx.memory.close()
    shutil.rmtree(dst)
    out.append({"run": key, "case": case, **res})
    print(key.ljust(4), case.ljust(38), json.dumps(res, ensure_ascii=False)[:330])
json.dump(out, open(S / "../review_shape_results.json", "w"), ensure_ascii=False, indent=1)
