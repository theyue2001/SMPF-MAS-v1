"""G1 adjudication draft v5 for RUN-20261119T014433-72601b (engine 0.9.2).

v4 -> v5 changes exactly one thing: UR13's rationale cited the semantic-QC finding by the first eight characters of its
issue id (86300727, all digits). The transfer guard reads eight digits in a row as a possible identifier and blocked the
revision task. The finding is now cited by code and subject; the issue_id itself stays in advisory_responses, which is
not sent to the agent. Nothing else changes.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
BASE = ROOT / "runs/TEST_G_INTERVIEW15"
V4 = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.v4.json"
OUT = BASE / "G1_adjudication_draft_RUN-20261119T014433-72601b.json"

raw = V4.read_text(encoding="utf-8")
OLD = "語意 QC 86300727："
NEW = "語意 QC SEMANTIC_QC_SOLUTION_AS_NEED@UR13："
assert raw.count(OLD) == 1, raw.count(OLD)
OUT.write_text(raw.replace(OLD, NEW), encoding="utf-8")
print("written", OUT)
