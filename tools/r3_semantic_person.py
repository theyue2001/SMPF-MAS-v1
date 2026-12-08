#!/usr/bin/env python
"""R3 C: the person-side steps of the live semantic acceptance, from outside the execution package (DEVELOPMENT).

Run inside the operator's Claude Code session, so every write is recorded under that session (lease actor
claude_code) and every decision as a transcription quoting the authorisation (never as a person typing). Each step
ends with `release-run`, so the package's next orchestrating session can own the run again. Every call is appended to
<evidence>/person_side/ACTIONS.jsonl with the command, exit code and engine answer.

    python tools/r3_semantic_person.py accept   --out <evidence> --request REQ-.. --rationale "..."
    python tools/r3_semantic_person.py revise   --out <evidence> --request REQ-.. --stage stage1 --issue-ids a b --rationale "..."
    python tools/r3_semantic_person.py consensus --out <evidence> --step 10 --seed 5202
    python tools/r3_semantic_person.py advance  --out <evidence>
    python tools/r3_semantic_person.py pause    --out <evidence> --request REQ-.. --rationale "..."
    python tools/r3_semantic_person.py simreview --out <evidence> --requirement DR06 --category privacy \\
        --outcome conditional --conditions <json> --rationale "..." --authorization-file <txt>
        (engine 0.23.4; only where the researcher authorized SIMULATED mandatory reviews, RD-R3-SIMREVIEW-20261201)
    python tools/r3_semantic_person.py simgen   --out <evidence> --step 5 --seed 5701
        (the registered generator writes its file into the run; nothing is imported)
    python tools/r3_semantic_person.py webimport --out <evidence> --file <X02 the website exported> [--advance]
        (website live-run import, 2026-12-01: the website X02 carries the generator's values unchanged)
    python tools/r3_semantic_person.py relay    --out <evidence> --request REQ-.. --decision request_revision \\
        --stage stage2 --issue-ids a b --rationale "..." --instruction-file <verbatim message> --received-at <ISO>
        (2026-12-02: a researcher's decision relayed by the user in chat. Recorded as a transcription quoting that
        message, reviewer_role researcher, reviewer_id researcher-relayed-in-chat; not SIMULATED, never a simulated
        role, and never in a researcher's name: Claude Code cannot verify who the researcher is)
    python tools/r3_semantic_person.py relay-stop --out <evidence> --note-file <txt> --instruction-file <verbatim>
        (2026-12-03: the researcher's relayed decision to stop the run; r3-stop --reason researcher_stop, the note
        quotes the decision; no decision is recorded on the open request)
    python tools/r3_semantic_person.py export --out <evidence> --cond B1 --dest <dir>
        (the legal results of a stopped run: _PARTIAL / _BLOCKED files, no ranks, X05 sealed in the run)
    --engine-root <package root>  (any step; 2026-12-03, build15 terminations: run the engine copy the run was built
        with, e.g. a 0.27.x package, instead of the repository's newer engine, so the appended records carry the run's
        own engine version)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IMPORTED_BY = ("Claude Code（R3 C 套件外操作工作階段）依 RD-R3-SHEET-20261130 A7 與 CLAUDE.md DEVELOPMENT 授權轉錄；"
               "SIMULATED_USER_CONSENSUS 開發測試值，不是使用者共識")
WEB_IMPORTED_BY = ("Claude Code（R3 套件外操作工作階段）依 CLAUDE.md DEVELOPMENT 授權與 RD-R3-SHEET-20261130 A7 轉錄；"
                   "數值由登記產生器 SIMULATED_USER_CONSENSUS/uniform_int_seeded_v1 產生（種子見 person_side），原封不動"
                   "輸入本機網站 smpf-eval-web 089bc51（測試資料庫 smpf_eval_test）後由網站匯出；開發測試值，不是使用者共識")
PREFIX = "SIMULATED 開發測試決定（不是研究者的決定，不得作正式依據）。"


ENGINE_ROOT = [REPO]  # --engine-root replaces it for one call of this tool
WORK_DIR = [REPO]


def engine(*args) -> dict:
    """The engine of this repository, or with --engine-root the engine copy of that folder. The copy is imported
    through PYTHONPATH from a working directory outside the package (the evidence folder): the operator acts from
    outside the package, as for every other person-side step; the engine resolves its own files from its module."""
    import os
    env = dict(os.environ)
    if ENGINE_ROOT[0] != REPO:
        env["PYTHONPATH"] = str(ENGINE_ROOT[0])
    p = subprocess.run([sys.executable, "-m", "smpf_mas", *args], cwd=WORK_DIR[0], env=env, capture_output=True,
                       text=True, timeout=600)
    try:
        out = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        out = p.stdout[-2000:]
    return {"argv": list(args), "exit": p.returncode, "stdout": out, "stderr": p.stderr[-1500:]}


def record(out: Path, step: str, results: list) -> None:
    f = out / "person_side" / "ACTIONS.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as h:
        h.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "step": step,
                            "results": results}, ensure_ascii=False) + "\n")


def run_dir(out: Path, cond: str) -> str:
    return json.loads((out / "STATE.json").read_text(encoding="utf-8"))["runs"][cond]


def package_root_of(run_path: str):
    """The isolation package (folder with smpf_package.json and its own smpf_mas) that holds this run, else None."""
    for parent in Path(run_path).resolve().parents:
        if (parent / "smpf_package.json").is_file() and (parent / "smpf_mas").is_dir():
            return parent
    return None


def decision(a, kind: str) -> list:
    out = Path(a.out).resolve()
    rd = run_dir(out, a.cond)
    args = ["decide", rd, "--request", a.request, "--decision", kind, "--reviewer-id", "claude-code-r3c-operator",
            "--reviewer-role", "simulated_researcher", "--channel", "claude_code_transcription",
            "--instruction-file", str(out / "person_side" / "AUTHORIZATION_QUOTE.txt"), "--instruction-source",
            "chat_message", "--instruction-received-at", a.received_at, "--transcriber",
            "Claude Code (R3 C operator session, outside the package)", "--rationale", PREFIX + a.rationale]
    if kind == "request_revision":
        args += ["--target-stage", a.stage, "--issue-ids", *a.issue_ids]
    elif kind == "accept" and getattr(a, "issue_ids", None):  # C-2b / C-5b: a named accept (build9)
        args += ["--issue-ids", *a.issue_ids]
    if getattr(a, "payload", None):  # engine 0.26.0 (r3_ruleset v1): constraints and other v1 decision payloads
        args += ["--payload", str(Path(a.payload).resolve())]
    return [engine(*args)]


RELAY_REVIEWER_ID = "researcher-relayed-in-chat"


def relay(a) -> list:
    """A researcher's decision the user relayed in chat (2026-12-02): the decision and its direction are the
    researcher's, Claude Code only transcribes them. No SIMULATED prefix, no simulated_* role, no name."""
    out = Path(a.out).resolve()
    rd = run_dir(out, a.cond)
    args = ["decide", rd, "--request", a.request, "--decision", a.decision, "--reviewer-id", RELAY_REVIEWER_ID,
            "--reviewer-role", "researcher", "--channel", "claude_code_transcription",
            "--instruction-file", str(Path(a.instruction_file).resolve()), "--instruction-source", "chat_message",
            "--instruction-received-at", a.received_at, "--transcriber",
            "Claude Code (R3 operator session, outside the package)", "--rationale", a.rationale]
    if a.decision == "request_revision":
        args += ["--target-stage", a.stage]
    if a.issue_ids:
        args += ["--issue-ids", *a.issue_ids]
    if getattr(a, "payload", None):  # 2026-12-03 (R-7): e.g. notes the transcriber attaches, labelled as such
        args += ["--payload", str(Path(a.payload).resolve())]
    return [engine(*args)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("accept", "revise", "pause", "consensus", "advance", "simreview", "simgen", "webimport", "relay",
                 "relay-stop", "export"):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.add_argument("--cond", default="B1", choices=("A", "B1"))
        if name == "relay":  # a researcher's decision relayed in chat, transcribed verbatim (not simulated)
            s.add_argument("--request", required=True)
            s.add_argument("--decision", required=True,
                           choices=("accept", "request_revision", "explicitly_not_evaluate", "pause"))
            s.add_argument("--stage", default="stage2", choices=("stage1", "stage2", "stage3"))
            s.add_argument("--issue-ids", nargs="+")
            s.add_argument("--rationale", required=True)
            s.add_argument("--instruction-file", required=True, help="the relayed message, verbatim")
            s.add_argument("--received-at", required=True, help="when the relayed message was received (ISO)")
            s.add_argument("--payload", help="JSON decision payload (notes, assumption_confirmations, ...)")
        if name == "relay-stop":  # the researcher's relayed decision to stop the run (2026-12-03)
            s.add_argument("--note-file", required=True, help="UTF-8 note quoting the researcher's decision verbatim")
            s.add_argument("--instruction-file", required=True, help="the relayed message, verbatim (kept with "
                                                                    "the evidence; must exist)")
        if name == "export":
            s.add_argument("--dest", required=True, help="output directory for the exported files")
            s.add_argument("--diagnostic", action="store_true",
                           help="engine export --diagnostic: a run still in progress gets the labelled IN_PROGRESS "
                                "copy (no X05 seal, not a deliverable); build15, 2026-12-03")
        if name == "simreview":  # a SIMULATED mandatory review the researcher explicitly authorized for this run
            s.add_argument("--requirement", required=True)
            s.add_argument("--category", required=True, choices=("safety", "privacy", "accessibility", "regulatory"))
            s.add_argument("--outcome", required=True, choices=("pass", "conditional", "block"))
            s.add_argument("--conditions")
            s.add_argument("--rationale", required=True)
            s.add_argument("--authorization-file", required=True,
                           help="the researcher's verbatim authorization for SIMULATED reviews of this run")
        if name in ("accept", "revise", "pause"):
            s.add_argument("--request", required=True)
            s.add_argument("--payload", help="JSON decision payload (r3_ruleset v1: constraints, ...)")
            s.add_argument("--rationale", required=True)
            s.add_argument("--received-at", default="2026-11-30T08:10:00Z",
                           help="when the quoted instruction was received (build8: 2026-12-01)")
        if name == "revise":
            s.add_argument("--stage", required=True, choices=("stage1", "stage2", "stage3"))
            s.add_argument("--issue-ids", nargs="+", required=True)
        if name == "accept":
            s.add_argument("--issue-ids", nargs="+", help="name R3_SELF_DOWNGRADE / R3_SELF_RECLASSIFY issues "
                                                         "to confirm them (C-2b / C-5b); a bulk accept leaves them open")
        if name == "webimport":
            s.add_argument("--file", required=True, help="the consensus file the website exported")
            s.add_argument("--advance", action="store_true", help="advance once after an accepted import")
        if name in ("consensus", "simgen"):
            s.add_argument("--step", required=True, choices=("5", "10"))
            s.add_argument("--seed", required=True)
    ap.add_argument("--engine-root", default=None, help="run the engine copy of this folder (e.g. the run's package)")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    if a.engine_root:
        ENGINE_ROOT[0] = Path(a.engine_root).resolve()
        WORK_DIR[0] = out
    rd = run_dir(out, a.cond)
    if not a.engine_root:
        # 2026-12-08 model-record fix: a run inside an isolation package is always driven with that package's own
        # engine copy. Without it the repository engine wrote packets whose declared_model read `inherit`.
        pkg = package_root_of(rd)
        if pkg is not None and pkg != REPO:
            ENGINE_ROOT[0] = pkg
            WORK_DIR[0] = out
    if a.cmd == "accept":
        res = decision(a, "accept")
    elif a.cmd == "revise":
        res = decision(a, "request_revision")
    elif a.cmd == "pause":
        res = decision(a, "pause")
    elif a.cmd == "relay":
        res = relay(a)
    elif a.cmd == "relay-stop":
        if not Path(a.instruction_file).is_file():
            raise SystemExit("refused: the verbatim instruction file does not exist")
        note = Path(a.note_file).read_text(encoding="utf-8").strip()
        res = [engine("r3-stop", rd, "--reason", "researcher_stop", "--by",
                      "researcher (relayed in chat; transcribed by Claude Code)", "--note", note)]
    elif a.cmd == "export":
        res = [engine("export", rd, "--out", str(Path(a.dest).resolve()), *(["--diagnostic"] if a.diagnostic else []))]
    elif a.cmd == "simreview":
        args = ["safety-review", rd, "--requirement", a.requirement, "--category", a.category, "--outcome", a.outcome,
                "--reviewer-id", "SIMULATED-claude-code", "--reviewer-role", "simulated_safety_reviewer",
                "--rationale", a.rationale, "--simulated-authorization-file", str(Path(a.authorization_file).resolve())]
        if a.conditions:
            args += ["--conditions", str(Path(a.conditions).resolve())]
        res = [engine(*args)]
    elif a.cmd == "consensus":
        sim = engine("consensus-simulate", "--step", a.step, "--seed", a.seed, rd)
        res = [sim]
        if sim["exit"] == 0 and isinstance(sim["stdout"], dict):
            res.append(engine("consensus-import", rd, sim["stdout"]["file"], "--imported-by", IMPORTED_BY))
            if res[-1]["exit"] == 0:
                res.append(engine("advance", rd))
    elif a.cmd == "simgen":
        res = [engine("consensus-simulate", "--step", a.step, "--seed", a.seed, rd)]
    elif a.cmd == "webimport":
        res = [engine("consensus-import", rd, str(Path(a.file).resolve()), "--imported-by", WEB_IMPORTED_BY)]
        if a.advance and res[0]["exit"] == 0:
            res.append(engine("advance", rd))
    else:
        res = [engine("advance", rd)]
    res.append(engine("release-run", rd, "--reason", f"person-side operator finished: {a.cmd} (R3 C)"))
    res.append(engine("next-actions", rd))
    record(out, a.cmd, res)
    for r in res:
        so = r["stdout"]
        brief = {k: so.get(k) for k in ("status", "phase", "error", "detail", "confirmed", "waiting")} \
            if isinstance(so, dict) else so
        print(r["argv"][0], "exit", r["exit"], json.dumps(brief, ensure_ascii=False)[:600])
    na = res[-1]["stdout"] if isinstance(res[-1]["stdout"], dict) else {}
    for act in na.get("actions") or []:
        print("next:", act.get("type"), act.get("subagent"), act.get("task"), act.get("request_id"), act.get("step"))
    return 0 if all(r["exit"] == 0 for r in res) else 1


if __name__ == "__main__":
    raise SystemExit(main())
