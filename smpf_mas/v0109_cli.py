"""CLI of engine 0.11.0 (handbook v0.10.9-dev, RD-V0109-20261122): evaluation mode / eligibility, the G2 audit,
SIMULATED SOC generation (DEVELOPMENT only) and gate re-validation in dependency order."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .util import read_json


def _print(x):
    print(json.dumps(x, ensure_ascii=False, indent=2, default=str))


def _info(run_dir):
    info = read_json(Path(run_dir) / "run.json")
    info["_run_dir"] = str(Path(run_dir).resolve())
    return info


def cmd_mode(args):
    from . import evaluation_mode, integrity as integ
    info = _info(args.run_dir)
    v = integ.ReadOnlyView(args.run_dir)
    try:
        ic = integ.current_integrity(v, info)
        el = evaluation_mode.eligibility(v, info, ic)
    finally:
        v.close()
    _print(el)
    return 0


def cmd_g2_audit(args):
    from . import g2_audit, integrity as integ
    from .runlock import run_lock
    if args.action == "packets":
        with run_lock(args.run_dir):
            _print(g2_audit.packets(args.run_dir, tuple(args.agents.split(","))))
        return 0
    if args.action == "pending":
        _print(g2_audit.pending(args.run_dir))
        return 0
    if args.action == "ingest":
        with run_lock(args.run_dir):
            _print(g2_audit.ingest(args.run_dir))
        return 0
    info = _info(args.run_dir)
    v = integ.ReadOnlyView(args.run_dir)
    try:
        if args.action == "facts":
            out = g2_audit.deterministic(v, info)
        elif args.action == "show":
            out = g2_audit.report(v, info)
        elif args.action == "to-prc":
            out = g2_audit.prc_proposal(v, info, args.correction_id, args.selection)
        else:  # mr-simulated
            out = g2_audit.mr_proposal(v, info, args.correction_id)
    finally:
        v.close()
    if args.out:
        doc = out.get("proposal", out) if isinstance(out, dict) else out
        Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        if isinstance(out, dict) and "proposal" in out:
            _print({k: v_ for k, v_ in out.items() if k != "proposal"})
            return 0
    _print(out)
    return 0


def cmd_simulate_soc(args):
    from . import integrity as integ, simulate_soc
    info = _info(args.run_dir)
    v = integ.ReadOnlyView(args.run_dir)
    prev = integ.ReadOnlyView(args.carry_from) if args.carry_from else None
    try:
        out = simulate_soc.generate(v, info, args.seed, prev)
    finally:
        v.close()
        if prev:
            prev.close()
    Path(args.out).write_text(json.dumps({"soc_rating_review": out["soc_rating_review"]}, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    if args.meta_out:
        Path(args.meta_out).write_text(json.dumps(out["simulation"], ensure_ascii=False, indent=1), encoding="utf-8")
    _print(out["simulation"])
    return 0


def cmd_revalidate(args):
    from . import integrity as integ, revalidation
    from .runlock import run_lock
    info = _info(args.run_dir)
    if args.preview:
        v = integ.ReadOnlyView(args.run_dir)
        try:
            p = revalidation.plan(v, info, args.gate)
        finally:
            v.close()
        _print({k: v_ for k, v_ in p.items() if not k.startswith("_")})
        return 0
    text = args.instruction_text
    if os.environ.get("CLAUDECODE") and not (text or "").strip():
        raise SystemExit("inside Claude Code a re-validation decision quotes the person's instruction "
                         "(--instruction-text and --instruction-source)")
    with run_lock(args.run_dir):
        try:
            out = revalidation.submit(args.run_dir, args.gate, reviewer_id=args.reviewer_id,
                                      reviewer_role=args.reviewer_role, rationale=args.rationale,
                                      instruction_text=text, instruction_source=args.instruction_source)
        except revalidation.RevalidationError as exc:
            raise SystemExit(f"re-validation refused: {exc}") from exc
    _print(out)
    return 0


def register(sub):
    m = sub.add_parser("mode", help="0.11.0: evaluation mode (DEVELOPMENT / FORMAL) and the four governance concepts")
    m.add_argument("run_dir")
    m.set_defaults(fn=cmd_mode)
    a = sub.add_parser("g2-audit", help="0.11.0: G2 audit - facts, agent packets, ingest, merged proposals, "
                                        "draft correction proposals (decides nothing)")
    a.add_argument("action", choices=("facts", "packets", "pending", "ingest", "show", "to-prc", "mr-simulated"))
    a.add_argument("run_dir")
    a.add_argument("--agents", default="qfd_translator,need_structurer",
                   help="packets for: qfd_translator, need_structurer, quality_checker (the re-check, after ingest)")
    a.add_argument("--correction-id", default="PRC-V0109-AUDIT")
    a.add_argument("--selection", default="qc_agreed", choices=("qc_agreed", "all"))
    a.add_argument("--out")
    a.set_defaults(fn=cmd_g2_audit)
    s = sub.add_parser("simulate-soc", help="0.11.0: SIMULATED SOC payload for the abstained cells (DEVELOPMENT only)")
    s.add_argument("run_dir")
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--carry-from", help="an earlier development run whose simulated values are carried over")
    s.add_argument("--out", required=True, help="payload file for decide --decision provide_input")
    s.add_argument("--meta-out")
    s.set_defaults(fn=cmd_simulate_soc)
    r = sub.add_parser("revalidate", help="0.11.0: re-validate the earliest stale gate (G3 / G4) on the current content")
    r.add_argument("run_dir")
    r.add_argument("--gate", required=True, choices=("G3", "G4"))
    r.add_argument("--preview", action="store_true")
    r.add_argument("--reviewer-id")
    r.add_argument("--reviewer-role")
    r.add_argument("--rationale")
    r.add_argument("--instruction-text")
    r.add_argument("--instruction-source", choices=("chat_message", "ask_user_question"))
    r.set_defaults(fn=cmd_revalidate)
