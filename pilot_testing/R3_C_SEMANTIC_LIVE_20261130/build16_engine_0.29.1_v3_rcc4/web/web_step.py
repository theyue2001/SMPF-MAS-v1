#!/usr/bin/env python
"""build15 website half of one Step 5 / Step 10 exchange (DEVELOPMENT; pre-registration section 3, as build14).

1. person-side `simgen`: the registered generator SIMULATED_USER_CONSENSUS writes its file into the run (not imported);
2. the run's pending list (X01 / X03) and the generator file go into the local website container; `b13_web.php
   pending` imports the list into the test database smpf_eval_test, enters every generator value unchanged and exports
   the website's consensus file (X02 / X04);
3. person-side `webimport --advance` imports the website's file.
A refusal by the website is recorded and nothing is imported here (the pre-registered fallback is a separate step).

    python web/web_step.py --out <evidence> --cond A --step 5 --seed 5851 --reset 1 [--engine-root <package>]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WEB = "smpf-eval-web-web-1"
HELPER = REPO / "pilot_testing" / "R3_C_SEMANTIC_LIVE_20261130" / "build13_engine_0.27.0_v2_rcc2" / "web" / "b13_web.php"


ENGINE_ROOT: list = []


def person(*args) -> int:
    return subprocess.run([sys.executable, str(REPO / "tools" / "r3_semantic_person.py"), *ENGINE_ROOT, *args],
                          cwd=REPO).returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cond", required=True, choices=("A", "B1"))
    ap.add_argument("--step", required=True, choices=("5", "10"))
    ap.add_argument("--seed", required=True)
    ap.add_argument("--reset", default="0", choices=("0", "1"))
    ap.add_argument("--engine-root", help="the run's package (passed to r3_semantic_person.py)")
    a = ap.parse_args()
    if a.engine_root:
        ENGINE_ROOT[:] = ["--engine-root", a.engine_root]
    out = Path(a.out).resolve()
    web = out / "web"
    web.mkdir(exist_ok=True)
    if person("simgen", "--out", str(out), "--cond", a.cond, "--step", a.step, "--seed", a.seed) != 0:
        print("simgen failed")
        return 1
    last = json.loads((out / "person_side" / "ACTIONS.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    sim = last["results"][0]["stdout"]
    run_dir = Path(json.loads((out / "STATE.json").read_text(encoding="utf-8"))["runs"][a.cond])
    pending = run_dir / "exchange" / f"{sim['responds_to']}.json"
    gen = Path(sim["file"])
    subprocess.run(["docker", "exec", WEB, "mkdir", "-p", "/tmp/b13"], check=True)
    subprocess.run(["docker", "cp", str(HELPER), f"{WEB}:/tmp/b13/b13_web.php"], check=True)
    for f in (pending, gen):
        subprocess.run(["docker", "cp", str(f), f"{WEB}:/tmp/b13/{f.name}"], check=True)
    p = subprocess.run(["docker", "exec", WEB, "php", "/tmp/b13/b13_web.php", "pending", pending.name, gen.name,
                        f"SIMULATED-SEED{a.seed}", a.reset], capture_output=True, text=True)
    try:
        res = json.loads(p.stdout)
    except ValueError:
        res = {"raw_stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
    res["exit"] = p.returncode
    res["seed"] = a.seed
    (web / f"{a.cond}_step{a.step}_website.json").write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                                             encoding="utf-8")
    name = (res.get("export") or {}).get("file")
    if p.returncode != 0 or not name:
        print(json.dumps({"website": "refused", "result": res}, ensure_ascii=False)[:2000])
        return 2
    local = web / f"{a.cond}_step{a.step}_{name}"
    subprocess.run(["docker", "cp", f"{WEB}:/tmp/b13/{name}", str(local)], check=True)
    print(json.dumps({"website": "accepted", "export": res["export"], "missing": res.get("missing"),
                      "entered": len(res.get("entered") or {})}, ensure_ascii=False))
    return person("webimport", "--out", str(out), "--cond", a.cond, "--file", str(local), "--advance")


if __name__ == "__main__":
    raise SystemExit(main())
