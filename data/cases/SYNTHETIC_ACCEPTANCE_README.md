# Synthetic acceptance cases (fictional)

`SYN_C_SLEEP_COMPLETE.json` and `SYN_D_ACTIVITY_COMPLETE.json` are evidence-complete **synthetic** bundles written on 2026-11-09 for engine acceptance tests. Every participant (SC-P01…, SD-P01…), quote, observation, survey answer and importance rating is fictional. They are not research data and must never be cited as evidence.

Built-in test conditions:
- One genuine disagreement between evidence items (C: E01 vs E04 on reminder frequency; D: E05/E07 vs E13 on summary detail).
- One item with withdrawn consent (`restricted`), which must be excluded (C: E17; D: E16).
- One researcher-inference-only memo, which must never be presented as a user statement (C: E16; D: E15).
- Importance ratings are recorded per need clue (CL). They are not mapped onto UR IDs automatically (OD-5), so G2 asks a person for k_i.

Regenerate: `python tools/make_synthetic_acceptance_cases.py data/cases`.

## v2 (corrected) — `SYN_C_SLEEP_COMPLETE_V2.json`, `SYN_D_ACTIVITY_COMPLETE_V2.json`
Written after the G1 REQUEST_REVISION on the v1 runs. The v1 files above stay unchanged and serve as negative tests (flawed provenance/context/clue links that G1 must catch). v2 fixes evidence provenance (no mixed observation/self-report, focus-group utterances per speaker, moderator summaries as `researcher_inference`), context attribution (survey question wording, no context-less items) and clue→evidence links, and keeps the planted conflict (C: context-dependent; D: same-context inter-participant), the restricted item and the researcher inference. Every change is listed in `SYNTHETIC_ACCEPTANCE_V2_CHANGELOG.md`.

Regenerate: `python tools/make_synthetic_acceptance_cases_v2.py data/cases` (refuses to overwrite a different file). Config: `configs/acceptance_complete_synthetic_v2.json`.
