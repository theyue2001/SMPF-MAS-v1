# INCIDENT — concurrent orchestration of DEVPILOT-TESTG15-AB1B2-V0113-20261123 (2026-11-23)

Status: development debugging evidence. Written by the Claude Code session that caused part of the overwrite; no log, output, ledger or engine state of the affected pilot was edited, repaired or deleted.

## Affected pilot
`pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123/` — runs A `RUN-20261123T010002-258ccb`, B1 `RUN-20261123T010003-330245`. **Both runs are PROVENANCE_COMPROMISED and must be excluded from A-vs-B1 / B1-vs-B2 comparison.** The folder is retained untouched as debugging evidence (B2 was never started).

## What happened (from files and ledgers, local time UTC+8)
1. Two Claude Code sessions drove the same pilot. Session `61942bf3-…` (pilot ledger seq 4–9, usage ledger seq 2–6) dispatched subagents, recorded usage and advanced the engine from 09:25 to 09:49.
2. A second orchestrating session (this one) read `pilot next` as of the 09:25 state and dispatched `smpf-single-llm` and `smpf-need-structurer` on the Stage 1 `structure_needs` attempt-1 packets, which the other session had already answered and the engine had already consumed (usage already recorded at seq 3 / 4).
3. Overwritten after consumption:
   - B1 `need_structurer__structure_needs__a1__b446c833/output.json` at 09:52:28
   - A `single_llm__structure_needs__a1__d7a9c271/output.json` at 10:00:56
   The consumed originals were not backed up; they cannot be restored. `pilot verify` still reported `ok`, so it does not detect post-consumption overwrites.
4. This session's usage for those two calls (B1: 218855 tokens / 7 tool uses / 702270 ms; A: 168649 / 6 / 1199288) was **not** written to the usage ledger (B1 refused: already recorded; A not attempted). Recorded here instead, as reported by the harness.
5. A's `translate_qfd__a1__46242b71/output.json` (09:57:40) was written by the other session's subagent, not this one. No file in the pilot changed between 10:00:56 and 10:07:36.
6. No `advance`, `decide` or ledger write was made by this session.

## Handling
- Old pilot left in place; no repair, no rewrite.
- New pilot `DEVPILOT-TESTG15-AB1B2-V0113-20261123-R2` created from the original researcher-organised dataset (same bundle hash) with the same frozen config; this single session is its only orchestrator.
- Lesson for the pilot skill (engineering, not changed here): `pilot next` must be re-read immediately before each dispatch; check for a second orchestrating session before starting a drive loop; a post-consumption output hash check would make `pilot verify` catch this.
