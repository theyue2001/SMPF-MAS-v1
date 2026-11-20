---
name: smpf-export
description: Export the two official SMPF deliverables, SMPF_Quality_House.pdf and SMPF_Results.xlsx, for a run (or a watermarked draft before the design-team decision). Use when the user asks for the quality house PDF, the results workbook, or the final deliverables.
argument-hint: <run_dir> [--draft] [--include-excerpts]
allowed-tools: Bash(python -m smpf_mas *)
---
# Export SMPF deliverables

Run `python -m smpf_mas export $ARGUMENTS`.

- Official files need a completed run (G4 passed) with a recorded design-team method decision. Otherwise the command refuses; offer `--draft`, which writes `*_DRAFT` files with a DRAFT watermark that must not be presented as final.
- Evidence excerpts are left out unless `--include-excerpts` is given; mention this choice to the user.
- Report the two file paths, the page size, page count and the decision ID/version. Do not open, summarise or paste the evidence content.
- Internal JSON and the Execution Log stay in the run directory; they are not a third deliverable.
