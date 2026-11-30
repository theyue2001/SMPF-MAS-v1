---
name: smpf-export
description: Export the two official SMPF deliverables, SMPF_Quality_House.pdf and SMPF_Results.xlsx, for a run (a watermarked draft for DEVELOPMENT runs or, in earlier rule sets, before the design-team decision; under R3 also the partial / blocked files and the X05 seal). Use when the user asks for the quality house PDF, the results workbook, or the final deliverables.
argument-hint: <run_dir> [--draft] [--include-excerpts]
allowed-tools: Bash(python -m smpf_mas *)
---
# Export SMPF deliverables

Run `python -m smpf_mas export $ARGUMENTS`.

- Earlier rule sets: official files need a completed run (G4 passed) with a recorded design-team method decision. Otherwise the command refuses; offer `--draft`, which writes `*_DRAFT` files with a DRAFT watermark that must not be presented as final.
- Evidence excerpts are left out unless `--include-excerpts` is given; mention this choice to the user.
- Report the two file paths, the page size, page count and the decision ID/version. Do not open, summarise or paste the evidence content.
- Internal JSON and the Execution Log stay in the run directory; they are not a third deliverable.
- R3 runs (engine 0.19.0): there is no design-team method decision (the final method M comes from the pre-registered ranking policy). A complete run gets the two files plus the R3 sheets / pages; a partial or blocked run (D04, `r3-stop`, a safety-review block) gets `*_PARTIAL` / `*_BLOCKED` files with its legal results only and no ranks; a run still in progress is refused (`--diagnostic` writes a labelled `*_IN_PROGRESS` copy). Each finished export also seals an X05 exchange file in `<run_dir>/exchange/sealed/` (for the evaluation website; not a third deliverable). Report its path and the release status (`analysis_status`).
