"""`python -m smpf_mas intake ...` subcommands (wired by the integrator through
register(subparsers)). Offline only: no network, no LLM.

  intake form          Google Form export + mapping -> research_intake JSON + import report
  intake attachments   attachment manifest -> registry report (hash, format, readability); optional vault
  intake build-bundle  form + attachments + consent (+ identity map) -> bundle + intake manifest + report
  intake trace-check   bundle + intake manifest -> evidence/source/locator traceability report

Exit codes: 0 ok, 1 completed with blocking findings, 2 refused (IntakeError).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .common import IntakeError, safe_name, write_json_file


def _print(obj, stream=None):
    (stream or sys.stdout).write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def _guard(fn):
    def run(args):
        try:
            return fn(args)
        except IntakeError as exc:
            _print({"error": exc.code, "detail": exc.detail}, sys.stderr)
            return 2
    return run


@_guard
def cmd_form(args):
    from .deidentify import IdentityMap, Redactor
    from .form import import_form, load_mapping, read_form_export
    mapping = load_mapping(args.mapping)
    identity = IdentityMap.load(args.identity_map, mapping.min_term_length) if args.identity_map else None
    table = read_form_export(args.export, mapping.sheet)
    report, subs = import_form(table, mapping, Redactor(identity, mapping.student_id_pattern),
                               assign_case_id=args.case_id)
    if args.row is not None:
        subs = [s for s in subs if s.row == args.row]
    if args.case_id:
        subs = [s for s in subs if s.case_id == args.case_id]
    written = []
    if args.out_dir:
        out = Path(args.out_dir)
        for s in subs:
            if s.case_id and not s.blocking:
                p = out / f"{safe_name(s.case_id)}.research_intake.json"
                write_json_file(p, s.intake)
                written.append(str(p))
        write_json_file(out / "form_import_report.json", report)
    _print({"mapping_id": report["mapping"]["mapping_id"], "submissions": len(subs),
            "unmapped_columns": len(report["unmapped_columns"]), "missing_columns": report["missing_columns"],
            "blocking": sorted({b for s in subs for b in s.blocking}), "written": written}
           if args.out_dir else report)
    return 1 if any(s.blocking for s in subs) else 0


@_guard
def cmd_attachments(args):
    from .attachments import build_registry, load_attachment_manifest, resolve_refs, vault_copy
    manifest = load_attachment_manifest(args.attachments)
    resolution, referenced = None, None
    if args.form and args.mapping:
        from .form import import_form, load_mapping, read_form_export, select_submission
        mapping = load_mapping(args.mapping)
        _, subs = import_form(read_form_export(args.form, mapping.sheet), mapping)
        sub = select_submission(subs, args.row, manifest.case_id)
        resolution = resolve_refs(sub.attachment_refs, manifest)
        referenced = set(resolution["matched"])
    registry = build_registry(manifest, referenced)
    vaulted = vault_copy(registry, args.vault) if args.vault else []
    report = {"report_type": "smpf_attachment_registry", "case_id": manifest.case_id,
              "attachment_manifest_sha256": manifest.sha256, "sources": [r.public() for r in registry],
              "form_attachment_refs_unresolved": (resolution["unresolved"] + resolution["ambiguous"])
              if resolution else None, "vault": vaulted}
    if args.out:
        write_json_file(args.out, report)
    _print(report)
    return 0


@_guard
def cmd_build(args):
    from .bundle import build_bundle
    res = build_bundle(args.form, args.mapping, args.attachments, args.consent, args.out,
                       identity_map_path=args.identity_map, row=args.row, case_id=args.case_id,
                       vault_dir=args.vault)
    _print(res)
    return 0


@_guard
def cmd_trace(args):
    from .trace import trace_check
    res = trace_check(args.bundle, args.manifest, args.attachments, args.vault)
    if args.out:
        write_json_file(args.out, res)
    _print(res)
    return 0 if res["ok"] else 1


def register(subparsers):
    p = subparsers.add_parser("intake", help="offline Phase 4 intake: Google Form export + attachments -> bundle "
                                             "(no network, no LLM, no pre-Stage-1 gate)")
    sub = p.add_subparsers(dest="intake_cmd", required=True)

    f = sub.add_parser("form", help="map a Google Form response export (CSV/XLSX) to research_intake")
    f.add_argument("--export", required=True, help="form response export (.csv UTF-8 or .xlsx)")
    f.add_argument("--mapping", required=True, help="versioned mapping config JSON (configs/intake/)")
    f.add_argument("--out-dir", help="write <case_id>.research_intake.json and form_import_report.json here")
    f.add_argument("--row", type=int, help="data row (1 = first row under the header)")
    f.add_argument("--case-id", help="case ID when the mapping has no case_id column")
    f.add_argument("--identity-map", help="identity map OUTSIDE the project (optional; names -> [NAME:Pxx])")
    f.set_defaults(fn=cmd_form)

    a = sub.add_parser("attachments", help="register attachments: SHA-256, format by magic bytes, readability")
    a.add_argument("--attachments", required=True, help="attachment manifest (.json or .csv)")
    a.add_argument("--form", help="form export, to resolve its file-upload references locally (never fetched)")
    a.add_argument("--mapping")
    a.add_argument("--row", type=int)
    a.add_argument("--vault", help="read-only copy of the originals OUTSIDE the project, hash-verified")
    a.add_argument("--out", help="write the registry report JSON here")
    a.set_defaults(fn=cmd_attachments)

    b = sub.add_parser("build-bundle", help="build the eight-module bundle + intake manifest; then Stage 1 / G1")
    b.add_argument("--form", required=True)
    b.add_argument("--mapping", required=True)
    b.add_argument("--attachments", required=True)
    b.add_argument("--consent", required=True, help="consent register (.json or .csv)")
    b.add_argument("--out", required=True, help="output directory")
    b.add_argument("--identity-map", help="identity map OUTSIDE the project")
    b.add_argument("--row", type=int)
    b.add_argument("--case-id")
    b.add_argument("--vault")
    b.set_defaults(fn=cmd_build)

    t = sub.add_parser("trace-check", help="evidence -> source_id -> file hash -> locator re-extraction")
    t.add_argument("--bundle", required=True)
    t.add_argument("--manifest", required=True)
    t.add_argument("--attachments", help="attachment manifest used for the build")
    t.add_argument("--vault", help="vault directory used for the build")
    t.add_argument("--out")
    t.set_defaults(fn=cmd_trace)
    return p
