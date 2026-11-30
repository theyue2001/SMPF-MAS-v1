"""Export entry point used by the CLI, the local UI and Claude Code skills."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..agents.backends import NullBackend
from ..util import read_json
from .check import check_exports, write_check
from .model import ExportNotReady, collect
from .pdf import write_pdf
from .xlsx import write_xlsx

__all__ = ["export_run", "ExportNotReady"]


def export_run(run_dir, out_dir=None, draft: bool = False, include_excerpts: bool = False,
               sensitivity_alphas=None, layout: str | None = None, diagnostic: bool = False) -> dict:
    """sensitivity_alphas (0.5.2, OD-21): an explicit α list adds the descriptive Step-13 α comparison as a
    labelled supplementary sheet/page; None (default) leaves both deliverables without it. No default grid.
    layout (0.8.0, CSI-0.1 P2-6): "decision" = quality house + the eight-part design-decision pages; "legacy" = the
    earlier appendix pages; None = "decision" for a CSI run, "legacy" otherwise."""
    from ..workflow import open_context
    from .. import r3_export as rx
    run_dir = Path(run_dir)
    r3 = None
    if rx.is_r3_run(run_dir):  # engine 0.19.0 (R3 B7): R10 release status decides which deliverables exist
        r3 = rx.gather(run_dir)
        a = r3["release"]["analysis_status"]
        if a != "complete":
            if a == "in_progress" and not diagnostic:
                raise ExportNotReady(f"R3 run in progress ({r3['run_status']}): the deliverables and the X05 seal "
                                     "come when the run completes or is stopped (r3-stop); use the diagnostic option "
                                     "for a labelled in-progress copy")
            from .r3_status import export_r3_status
            ctx = open_context(run_dir, NullBackend())
            try:
                return export_r3_status(ctx, run_dir, r3, out_dir)
            finally:
                ctx.memory.close()
    sens = None
    if sensitivity_alphas is not None:
        from ..sensitivity import analyze
        sens = analyze(run_dir, sensitivity_alphas)  # read-only; refuses a stale prioritization
    ctx = open_context(run_dir, NullBackend())
    try:
        try:
            model = collect(ctx, run_dir, draft=draft or r3 is not None, include_excerpts=include_excerpts, r3=r3)
        except ExportNotReady:
            if not diagnostic:
                raise
            # 0.9.0 (RD-QF-20261119 Phase 5/7): a run stopped at a gate gets clearly labelled diagnostic files
            from .diagnostic import export_diagnostic
            return export_diagnostic(ctx, run_dir, out_dir)
        from ..versioning import new_export_id
        model["ids"]["export_id"] = new_export_id()
        model["sensitivity"] = sens
        if layout is not None:
            if layout not in ("decision", "legacy"):
                raise ValueError("layout must be 'decision' or 'legacy'")
            model["layout"] = layout
        from ..supp_sensitivity import analyse as supp_analyse
        alphas = sensitivity_alphas
        if alphas is None:
            alphas = (read_json(run_dir / "run.json").get("config") or {}).get("sensitivity_alphas")
        model["supp_sensitivity"] = supp_analyse(model, alphas, model.get("_stage2_requirements_all"))
        out = Path(out_dir) if out_dir else run_dir / "exports"
        out.mkdir(parents=True, exist_ok=True)
        # 0.9.0: the standard names only after all gates passed with a decision and no confirmed error;
        # otherwise the file name says what it is (DRAFT before the decision, DIAGNOSTIC when blocked)
        an = model.get("analysis") or {}
        if model["status"] != "FINAL":
            suffix = "_DRAFT"
        elif model["layout"] == "decision" and an.get("analysis_status") == "blocked_diagnostic":
            suffix = "_DIAGNOSTIC"
        else:
            suffix = ""
        pdf_path = out / f"SMPF_Quality_House{suffix}.pdf"
        xlsx_path = out / f"SMPF_Results{suffix}.xlsx"
        pdf_info = write_pdf(model, pdf_path)
        write_xlsx(model, xlsx_path)
        ids = model["ids"]
        result = {"status": model["status"], "pdf": str(pdf_path), "xlsx": str(xlsx_path), **pdf_info,
                  "case_id": ids["case_id"], "run_id": ids["run_id"], "revision_id": ids.get("revision_id"),
                  "export_id": ids.get("export_id"), "analysis_status": an.get("analysis_status"),
                  "integrity_status": (model.get("integrity") or {}).get("status"),
                  "decision_id": ids["decision_id"], "decision_version": ids["decision_version"],
                  "include_excerpts": include_excerpts,
                  "sensitivity_alphas": sens["alphas"] if sens else None,
                  "layout": model["layout"], "result_status": model["csi_report"]["result_status"]["label_zh"]}
        result["sha256"] = {pdf_path.name: hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
                            xlsx_path.name: hashlib.sha256(xlsx_path.read_bytes()).hexdigest()}
        if model.get("registry") is not None:
            from ..versioning import export_record
            reg = model["registry"]
            (run_dir / "export_checks").mkdir(exist_ok=True)
            export_record(run_dir / "export_checks" / f"export_record_{ids['export_id']}.json", {
                "run_id": ids["run_id"], "revision_id": ids.get("revision_id"), "export_id": ids["export_id"],
                "kind": ("post-run correction revision: G2 fields corrected by a recorded researcher decision, applied by "
                         "the engine on a copy of the run, re-checked and recomputed with the pinned formulas (earlier "
                         "versions kept; not a new analysis run)" if model.get("corrections") else
                         "post-run review revision: report-layer classification and records on the same analysis state "
                         "(no stage output, gate decision, number or formula changed; not a new analysis)"
                         if model.get("review") else "re-export of an existing analysis state (not a new analysis)"),
                **({"corrections": sorted({c["decision_ref"] for c in model["corrections"]}),
                    "corrections_verified": all(c["verified"] or c.get("superseded_by") for c in model["corrections"])}
                   if model.get("corrections") else {}),
                **({"review_id": model["review"]["review_id"], "review_sha256": model["review"]["_sha256"],
                    "base_revision_id": model["review"]["base"].get("revision_id"),
                    "base_export_id": model["review"]["base"].get("export_id"),
                    "triage_counts": reg.get("triage_counts")} if model.get("review") else {}),
                "analysis_status": an.get("analysis_status"), "integrity_status": result["integrity_status"],
                "files": result["sha256"], "issue_counts": reg["counts"], "open_red": reg["open_red"],
                "generated_at": ids["generated_at"], "engine_version": ids["engine_version"]})
        # 0.6.0 handbook v0.10.7: export check after G4 (format, versions, cross-file consistency); not a gate
        chk = check_exports(model, pdf_path, xlsx_path, pdf_info)
        chk["sha256"] = result["sha256"]
        chk_path = write_check(chk, run_dir)
        result["export_check"] = {"status": chk["status"], "warnings": chk["warnings"], "path": str(chk_path),
                                  "failed": [c["id"] for c in chk["checks"] if c["result"] == "fail"],
                                  "warned": [c["id"] for c in chk["checks"] if c["result"] == "warn"]}
        result.pop("axis_labels", None)
        if r3 is not None:  # engine 0.19.0 (R3 B7): the X05 sealed results next to the two deliverables
            doc = rx.sealed_results(r3, [{"kind": "quality_house_pdf", "file_name": pdf_path.name,
                                          "sha256": result["sha256"][pdf_path.name]},
                                         {"kind": "results_xlsx", "file_name": xlsx_path.name,
                                          "sha256": result["sha256"][xlsx_path.name]}], ids.get("export_id"))
            result["x05"] = rx.seal(ctx, run_dir, doc)
            result["analysis_status_r3"] = r3["release"]["analysis_status"]
            result["ranks_publishable"] = r3["release"]["ranks_publishable"]
        ctx.log.event("export", status=model["status"], output_hash=result["sha256"][pdf_path.name],
                      details={k: v for k, v in result.items() if k not in ("pdf", "xlsx")})
        ctx.log.event("export_check", status=chk["status"], details=result["export_check"])
        return result
    finally:
        ctx.memory.close()
