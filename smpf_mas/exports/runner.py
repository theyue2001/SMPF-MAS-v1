"""Export entry point used by the CLI, the local UI and Claude Code skills."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..agents.backends import NullBackend
from .model import ExportNotReady, collect
from .pdf import write_pdf
from .xlsx import write_xlsx

__all__ = ["export_run", "ExportNotReady"]


def export_run(run_dir, out_dir=None, draft: bool = False, include_excerpts: bool = False,
               sensitivity_alphas=None) -> dict:
    """sensitivity_alphas (0.5.2, OD-21): an explicit α list adds the descriptive Step-13 α comparison as a
    labelled supplementary sheet/page; None (default) leaves both deliverables without it. No default grid."""
    from ..workflow import open_context
    run_dir = Path(run_dir)
    sens = None
    if sensitivity_alphas is not None:
        from ..sensitivity import analyze
        sens = analyze(run_dir, sensitivity_alphas)  # read-only; refuses a stale prioritization
    ctx = open_context(run_dir, NullBackend())
    try:
        model = collect(ctx, run_dir, draft=draft, include_excerpts=include_excerpts)
        model["sensitivity"] = sens
        out = Path(out_dir) if out_dir else run_dir / "exports"
        out.mkdir(parents=True, exist_ok=True)
        suffix = "" if model["status"] == "FINAL" else "_DRAFT"
        pdf_path = out / f"SMPF_Quality_House{suffix}.pdf"
        xlsx_path = out / f"SMPF_Results{suffix}.xlsx"
        pdf_info = write_pdf(model, pdf_path)
        write_xlsx(model, xlsx_path)
        result = {"status": model["status"], "pdf": str(pdf_path), "xlsx": str(xlsx_path), **pdf_info,
                  "case_id": model["ids"]["case_id"], "run_id": model["ids"]["run_id"],
                  "decision_id": model["ids"]["decision_id"], "decision_version": model["ids"]["decision_version"],
                  "include_excerpts": include_excerpts,
                  "sensitivity_alphas": sens["alphas"] if sens else None}
        result["sha256"] = {pdf_path.name: hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
                            xlsx_path.name: hashlib.sha256(xlsx_path.read_bytes()).hexdigest()}
        ctx.log.event("export", status=model["status"], output_hash=result["sha256"][pdf_path.name],
                      details={k: v for k, v in result.items() if k not in ("pdf", "xlsx")})
        return result
    finally:
        ctx.memory.close()
