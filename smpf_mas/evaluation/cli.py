"""`python -m smpf_mas eval ...` (Phase 4 evaluation). The integrator mounts it with

    from .evaluation.cli import register as register_eval
    register_eval(sub)

inside smpf_mas.cli.build_parser(). Every leaf parser sets `fn` like the rest of
the CLI. Exit codes: 0 ok, 1 check failed / leak found, 2 refused / invalid input.
"""
from __future__ import annotations

import json
import sys


def _print(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _runs(args) -> dict:
    out = {"A": args.a, "B1": args.b1}
    if getattr(args, "b2", None):
        out["B2"] = args.b2
    return out


def _alignment(args):
    from .metrics import identity_alignment, load_alignment
    if args.alignment and args.identity_alignment:
        raise SystemExit("use either --alignment or --identity-alignment, not both")
    if args.alignment:
        return load_alignment(args.alignment)
    if args.identity_alignment:
        return identity_alignment(args.identity_reason or "declared on the command line")
    return None


def cmd_check_fairness(args):
    from .fairness import check_fairness
    res = check_fairness(_runs(args), formal=args.formal)
    _print(res)
    return 2 if res["status"] == "refused" else 0


def cmd_compare(args):
    from .metrics import AlignmentError
    from .report import compare, write_report
    try:
        rep = compare(_runs(args), _alignment(args), args.k, formal=args.formal)
    except AlignmentError as exc:
        _print({"status": "refused", "error": str(exc)})
        return 2
    _print(write_report(rep, args.out))
    return 2 if rep["status"] == "refused" else 0


def cmd_ablation_check(args):
    from .ablation import check_ablation
    res = check_ablation(args.b1, args.b2)
    _print(res)
    return 1 if res["status"] == "fail" else 0


def cmd_metrics(args):
    from .metrics import AlignmentError, pair_metrics, run_metrics
    out = {"run": run_metrics(args.run_dir)}
    if args.with_run:
        try:
            out["pair"] = pair_metrics(args.run_dir, args.with_run, _alignment(args), args.k)
        except AlignmentError as exc:
            _print({"status": "refused", "error": str(exc)})
            return 2
    elif args.alignment or args.identity_alignment or args.k is not None:
        raise SystemExit("--alignment / --identity-alignment / --k need --with RUN_DIR")
    _print(out)
    return 0


def cmd_blind_export(args):
    from .blind import BlindExportRefused, LeakDetected, blind_export
    experts = [e.strip() for e in args.experts.split(",") if e.strip()]
    try:
        res = blind_export(args.a, args.b1, experts, args.seed, args.scheme, args.out,
                           include_excerpts=args.include_excerpts, formal=args.formal)
    except BlindExportRefused as exc:
        _print({"status": "refused", "error": str(exc)})
        return 2
    except LeakDetected as exc:
        _print({"status": "leak_detected", "error": str(exc), "findings": exc.findings[:50]})
        return 1
    _print(res)
    return 0


def cmd_blind_import(args):
    from ..util import write_json
    from .ratings import RatingsImportError, import_ratings
    try:
        res = import_ratings(args.key, args.records)
    except RatingsImportError as exc:
        _print({"status": "rejected", "problems": exc.problems})
        return 2
    if args.out:
        write_json(args.out, res)
    _print(res)
    return 0


def cmd_leak_scan(args):
    from .leaks import scan_package
    findings = scan_package(args.package_dir, args.literal or [])
    _print({"status": "leak_detected" if findings else "clean", "findings": findings})
    return 1 if findings else 0


def _pair_args(sp, b2=False):
    sp.add_argument("--a", required=True, help="condition A (single LLM) run directory")
    sp.add_argument("--b1", required=True, help="condition B1 (full MAS) run directory")
    if b2:
        sp.add_argument("--b2", help="condition B2 (MAS without supplementary retrieval) run directory")
    sp.add_argument("--formal", action="store_true", help="formal evaluation: an unfrozen config is a refusal")


def _align_args(sp):
    sp.add_argument("--alignment", help="human alignment file (smpf_mas/schemas/eval_alignment.schema.json)")
    sp.add_argument("--identity-alignment", action="store_true",
                    help="declare that equal IDs denote the same item (fixture runs only); stated in the output")
    sp.add_argument("--identity-reason", help="why identity alignment is valid here (recorded)")
    sp.add_argument("--k", type=int, help="pre-registered Top-k size (no default; omitted = Top-k not computed)")


def register(subparsers) -> None:
    ev = subparsers.add_parser("eval", help="Phase 4 evaluation: fairness, ablation integrity, metrics, blind review")
    sub = ev.add_subparsers(dest="eval_cmd", required=True)
    sp = sub.add_parser("check-fairness", help="verify that A / B1 / B2 runs of one case are comparable")
    _pair_args(sp, b2=True)
    sp.set_defaults(fn=cmd_check_fairness)
    sp = sub.add_parser("compare", help="descriptive A vs B1 and B1 vs B2 report (JSON + Markdown)")
    _pair_args(sp, b2=True)
    _align_args(sp)
    sp.add_argument("--out", required=True, help="output directory for ab_report.json / ab_report.md")
    sp.set_defaults(fn=cmd_compare)
    sp = sub.add_parser("ablation-check", help="show that B2 differs from B1 only in supplementary retrieval")
    sp.add_argument("--b1", required=True)
    sp.add_argument("--b2", required=True)
    sp.set_defaults(fn=cmd_ablation_check)
    sp = sub.add_parser("metrics", help="objective metrics of one run (and of a run pair with --with)")
    sp.add_argument("run_dir")
    sp.add_argument("--with", dest="with_run", help="second run of the same case for cross-run metrics")
    _align_args(sp)
    sp.set_defaults(fn=cmd_metrics)
    sp = sub.add_parser("blind-export", help="expert blind-review packages + researcher-only blinding key")
    sp.add_argument("--a", required=True)
    sp.add_argument("--b1", required=True)
    sp.add_argument("--experts", required=True, help="comma-separated anonymous expert IDs")
    sp.add_argument("--seed", required=True, help="randomisation seed (recorded in the key)")
    sp.add_argument("--scheme", required=True, choices=["independent", "balanced"],
                    help="randomisation scheme (pre-registration choice; no default)")
    sp.add_argument("--out", required=True, help="new or empty output directory")
    sp.add_argument("--include-excerpts", action="store_true", help="include de-identified evidence excerpts")
    sp.add_argument("--formal", action="store_true")
    sp.set_defaults(fn=cmd_blind_export)
    sp = sub.add_parser("blind-import", help="validate, unblind and summarise returned rating records")
    sp.add_argument("--key", required=True, help="researcher_only/blinding_key.json")
    sp.add_argument("records", nargs="+", help="record files or directories")
    sp.add_argument("--out", help="write the summary JSON here")
    sp.set_defaults(fn=cmd_blind_import)
    sp = sub.add_parser("leak-scan", help="scan a blind package directory for condition-revealing strings")
    sp.add_argument("package_dir")
    sp.add_argument("--literal", action="append", help="extra literal to search for (repeatable)")
    sp.set_defaults(fn=cmd_leak_scan)
