# Round 9 simulated development decisions (2026-11-23)

**Status: DEVELOPMENT / SIMULATED. Not researcher ratifications. Not applicable to formal evaluation cases.**
They do not approve OD-28, OD-25 or any change of handbook R11; they only make the development engine stricter or more
explicit so that development pilots are comparable and honest.

Authorisation: the user's chat messages (channel: Claude Code conversation transcript), verbatim:
- "照建議處理 D1 到 D5，都是模擬的"
- "照建議處理 D6 和重跑，都是模擬的"

| id | decision (the recommended option) | where |
|---|---|---|
| RD-R9-SIM-D1 | Condition A stays strict (OD-12/OD-28) and is reported as a designed outcome. A labelled diagnostic, rule A-SUPP-1 (AI candidates with a valid score used and marked unreviewed; abstain left out; null relation never read as 0; approved calculator unchanged; QFD-only), is applied identically to A and to B's AI candidates (`baseline-supplement`). Not an engine run. | `baseline_supplement.py`, `cli.py`, `baseline.py` (explanatory failure record) |
| RD-R9-SIM-D2 | (a) The audit's independent `needs_evidence` finding overrides a DR's own supported / partly_supported declaration for release severity (need / mechanism concepts; stricter wins). (b) A "design hypothesis with verification plan" tier is NOT adopted. | `audit_v01010.py` |
| RD-R9-SIM-D3 | An unresolved conflict flagged high_impact by the domain agent whose DRs carry a material / serious safety or privacy risk is treated as a high-risk conflict. | `audit_v01010.py`, `rules_v01010.py` |
| RD-R9-SIM-D4 | A quality-check `disagree` on a UR's k is an unresolved scoring dispute (blocking); evidence that is only praise for current performance → abstain (both k rubrics, unratified candidate guidance). | `audit_v01010.py`, `rules_v01010.py`, `importance.py`, `rules_v0107.py` |
| RD-R9-SIM-D5 | Read-only ranking-stability marks in DRAFT exports (rank-1 lead, near-tie groups, simulated SOC dimensions and placeholder-k share of the top five). | `rank_stability.py`, `exports/*` |
| RD-R9-SIM-D6 | Commit the Round 9 code and tests on the local branch `dev/round9-rootcause-dev2`; NOT merged to main, NOT pushed. | git |
| RD-R9-SIM-RERUN | A fresh matched A / B1 / B2 development pilot on DEV2_AC_INTERVIEW8 with the committed code; simulated reviewer decisions only, labelled. | pilot `DEV2-R9-*` |

Also in this branch (not a decision): fixes of confirmed defects — attribution audit marks an issue raised on a gate-returned
output version as `superseded_corrected_by_gate_return`; the mandatory-review rows keep every material / serious screened
category; the G2 audit packet carries the engine's own high-impact flag and the merged audit lists the agent-vs-engine gap.
