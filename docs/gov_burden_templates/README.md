# Governance-burden templates (S5, preregistered)

Empty tables: column names only. T1, T2, T3, T5 and T6 are written by `tools/gov_burden.py` (read-only extraction); T4 is
the researcher's voluntary self-report sheet (consent, not an evaluation of anyone). Simulated and test decisions are
counted apart from a person's, and a simulated decision's researcher time is 0 (it never enters T4).
`python tools/gov_burden.py validate <dir>` checks columns, decider kinds, simulated time and long digit sequences.
The class table is `configs/issue_class_table_v1.json` (frozen; SHA-256 in `configs/issue_class_table_v1.sha256`).
Details: `docs/R3_M2_MEASUREMENT_IMPLEMENTATION_20261204.md`.
