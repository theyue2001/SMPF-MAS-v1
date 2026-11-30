"""`python -m smpf_mas pilot ...` - isolated, reproducible pilot testing (A / B1 / B2 / exploratory variants).

Exit codes: 0 ok, 1 verification failed, 2 refused / invalid input.
"""
from __future__ import annotations

import json
import sys


def _print(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _guard(fn):
    def wrapped(args):
        from .core import PilotError
        try:
            return fn(args)
        except PilotError as exc:
            _print({"status": "refused", "error": str(exc)})
            return 2
    return wrapped


def _exploratory(items) -> dict:
    out = {}
    for it in items or []:
        mech, _, decision = it.partition("=")
        if not mech.strip():
            raise SystemExit(f"--exploratory expects MECHANISM=DECISION_ID, got {it!r}")
        out[mech.strip()] = decision.strip()
    return out


@_guard
def cmd_mechanisms(args):
    from .mechanisms import describe
    _print({"mechanisms": describe(),
            "note": "Only supplementary_memory_retrieval (variant B2) is the registered ablation (08/03, 08/04). "
                    "exploratory_existing_switch = an existing engine config switch, exploratory only, researcher "
                    "decision ID required for a real case; not_available = would change the SMPF method."})
    return 0


@_guard
def cmd_init(args):
    from .core import init_pilot
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    _print(init_pilot(args.pilot_id, args.case, args.config, variants, args.root, _exploratory(args.exploratory),
                      args.orchestrator_model, args.purpose or "", args.initiated_by, args.source_archive or [],
                      args.allow_incomplete_preregistration, bool(getattr(args, "dry_run", False))))
    return 0


@_guard
def cmd_start(args):
    from .core import start_variant
    _print(start_variant(args.pilot_dir, args.variant, args.backend, args.fixtures, args.provenance, args.replicate,
                         args.orchestrator_model, args.allow_code_drift))
    return 0


@_guard
def cmd_status(args):
    from .core import status
    _print(status(args.pilot_dir))
    return 0


@_guard
def cmd_next(args):
    from .core import pilot_next
    _print(pilot_next(args.pilot_dir))
    return 0


@_guard
def cmd_advance(args):
    from .core import pilot_advance
    _print(pilot_advance(args.pilot_dir, args.variant, args.orchestrator_model, args.allow_code_drift))
    return 0


@_guard
def cmd_record_usage(args):
    from .core import record_usage
    _print(record_usage(args.pilot_dir, args.packet, args.total_tokens, args.tool_uses, args.duration_ms, args.model,
                        args.source, args.correction_reason, args.orchestrator_model))
    return 0


@_guard
def cmd_collect(args):
    from .core import collect
    _print(collect(args.pilot_dir, args.k, args.alignment, args.orchestrator_model))
    return 0


@_guard
def cmd_verify(args):
    from .core import verify
    res = verify(args.pilot_dir)
    _print(res)
    return 1 if res["status"] != "ok" else 0


def register(subparsers) -> None:
    p = subparsers.add_parser("pilot", help="isolated, reproducible pilot testing: A / B1 / B2 and exploratory "
                                            "mechanism variants on one case")
    sub = p.add_subparsers(dest="pilot_cmd", required=True)
    sp = sub.add_parser("mechanisms", help="which mechanisms can be switched off, and their protocol status")
    sp.set_defaults(fn=cmd_mechanisms)

    sp = sub.add_parser("init", help="create a new pilot: frozen input copy, hashes, environment, variant configs")
    sp.add_argument("--pilot-id", required=True)
    sp.add_argument("--case", required=True, help="confirmed case bundle (.bundle.json) or pilot case folder")
    sp.add_argument("--config", required=True, help="the base (B1) run config; A and B2 use it unchanged")
    sp.add_argument("--variants", default="A,B1", help="primary variants (default A,B1; Experiment 2 v0.5-R3 has no "
                                                        "B2 formal condition - B2 only on request for legacy configs)")
    sp.add_argument("--exploratory", action="append", metavar="MECHANISM=DECISION_ID",
                    help="also run B1 with ONE existing mechanism switched off (repeatable; see `pilot mechanisms`)")
    sp.add_argument("--root", help="pilot root folder (default <repo>/pilot_testing)")
    sp.add_argument("--orchestrator-model", help="model ID of the Claude Code session that will dispatch the "
                                                 "subagents (declared; recorded as declared)")
    sp.add_argument("--purpose")
    sp.add_argument("--initiated-by", help="who set up this pilot (researcher id)")
    sp.add_argument("--source-archive", action="append", help="original source archive (e.g. the case .zip): hashes "
                                                              "recorded, never copied (repeatable)")
    sp.add_argument("--allow-incomplete-preregistration", metavar="REASON",
                    help="start although SOC weights / alpha-beta / method decision are not pre-registered "
                         "(recorded and reported; A will fail at Stage 3/4 without weights)")
    sp.add_argument("--dry-run", action="store_true",
                    help="run every check and print what would be created; writes and copies nothing")
    sp.set_defaults(fn=cmd_init)

    sp = sub.add_parser("start", help="create and advance the run of one variant inside the pilot")
    sp.add_argument("pilot_dir")
    sp.add_argument("--variant", required=True)
    sp.add_argument("--replicate", type=int, default=1, help="repeated run index (default 1)")
    sp.add_argument("--backend", choices=["claude_code", "file", "none"], default="claude_code")
    sp.add_argument("--fixtures")
    sp.add_argument("--provenance", choices=["synthetic_fixture", "human_authored"])
    sp.add_argument("--orchestrator-model")
    sp.add_argument("--allow-code-drift", metavar="REASON", help="run although engine files changed since init")
    sp.set_defaults(fn=cmd_start)

    for name, fn, hlp in (("status", cmd_status, "status of every run of the pilot"),
                          ("next", cmd_next, "packets to dispatch and human decisions pending, for every run")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("pilot_dir")
        sp.set_defaults(fn=fn)

    sp = sub.add_parser("advance", help="advance every run (or one variant) after subagents answered / people decided")
    sp.add_argument("pilot_dir")
    sp.add_argument("--variant")
    sp.add_argument("--orchestrator-model")
    sp.add_argument("--allow-code-drift", metavar="REASON")
    sp.set_defaults(fn=cmd_advance)

    sp = sub.add_parser("record-usage", help="transcribe the usage Claude Code reported for one subagent call")
    sp.add_argument("pilot_dir")
    sp.add_argument("--packet", required=True, help="the task.json the subagent answered")
    sp.add_argument("--total-tokens", type=int)
    sp.add_argument("--tool-uses", type=int)
    sp.add_argument("--duration-ms", type=int)
    sp.add_argument("--model", help="model the harness reported for the call, if it did")
    sp.add_argument("--source", default="claude_code_agent_tool_result")
    sp.add_argument("--correction-reason")
    sp.add_argument("--orchestrator-model")
    sp.set_defaults(fn=cmd_record_usage)

    sp = sub.add_parser("collect", help="read-only snapshots, CSV tables, fairness / ablation / variant checks, report")
    sp.add_argument("pilot_dir")
    sp.add_argument("--k", type=int, help="pre-registered Top-k (only with --alignment)")
    sp.add_argument("--alignment", help="human UR/DR alignment file for cross-run metrics")
    sp.add_argument("--orchestrator-model")
    sp.set_defaults(fn=cmd_collect)

    sp = sub.add_parser("verify", help="integrity and isolation check of a pilot")
    sp.add_argument("pilot_dir")
    sp.set_defaults(fn=cmd_verify)
