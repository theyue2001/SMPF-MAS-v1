"""SMPF–MAS research prototype engine.

Builds on the v0.10 development package in this repository. Research rules
(formulas, four stages / 13 steps, G1–G4, seven agents, three rankings with a
human final-method decision, shared infrastructure, A/B fairness, memory
ablation) come from the specification folders 00–08 and are not redefined here.
"""

ENGINE_VERSION = "0.4.3"  # 0.3.0 acceptance fixes: approval supersession, structured conflicts,
                          # decision provenance, classification-stability check
                          # 0.3.1 prompt v3: UR = user need (WHAT), DR only in Stage 2 (SOP 01/02);
                          # semantic-QC code SOLUTION_AS_NEED
                          # 0.3.2 targeted G1 human adjudication (05/02 step 4-5): per-item decisions,
                          # need structurer applies only those, deterministic fidelity check, same-gate recheck
                          # 0.3.3 partial adjudication records (decisions over several messages; revision
                          # starts only when every open issue is decided)
                          # 0.3.4 fidelity check also compares the secondary tags of split parts
                          # 0.3.5 G1 semantic-QC packet without engine bookkeeping (request IDs tripped the
                          # identifier guard); recorded retry of a semantic QC that did not run
                          # 0.3.6 adjudication 'correct_note': the person can have an out-of-date
                          # ambiguity_note corrected by the need structurer (checked: note must change)
                          # 0.3.7 conflict rulings and decisions of every adjudication round carry into later
                          # G1 checks and the semantic-QC packet (an earlier ruling showed as a waiver)
                          # 0.4.0 E-1 targeted G2 revision (relation values + DR wording only, researcher-
                          # approved with restrictions); integrates the parallel workstreams (docs/PARALLEL_WORKSTREAMS.md)
                          # 0.4.1 E-1 roof item: rationale text of one roof pair corrected by decision
                          # (C-6=B); G2 semantic QC gets every G2 round + accepted findings
                          # 0.4.2 a roof:a~b issue is answered by a roof-rationale decision on that pair
                          # 0.4.3 RD-OD19/19a/21: no UR 'explicitly not evaluated' at G2–G4; targeted return to
                          # G1 (exclude only) + Stage 2 drops only the removed URs' relation columns (unlinked
                          # DR kept, escalated); formal_evaluation config frozen with every approval
SPEC_PACKAGE_VERSION = "v0.10"
FORMULA_VERSION = "0.7"  # prioritization_output.schema.json const
METHOD_VERSION = "SMPF-MAS spec v0.10 / formula 0.7"
SCHEMA_VERSION = "spec-v0.10+eng-0.2"

CONDITIONS = {
    "A": "single_llm_baseline",
    "B1": "full_mas",
    "B2": "full_mas_no_supplementary_retrieval",
}
