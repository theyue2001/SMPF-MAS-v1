# CSI-0.1 rules (engine 0.8.0, RD-CSI-20261118)

Appended to a task packet only when the run was created with `csi_rules: CSI-0.1-20261118` (handbook v0.10.7 runs). Source: the researcher's consolidated instruction of 2026-11-18 (P0 input fidelity, P1 evidence and assessment quality, P2 reporting). Development-trial rules, not ratified. The `## common` section is added to every task that has its own section below.

## common
Input fidelity. Every evidence item has a provenance class: `participant_primary` (a participant's own statement, an observation or a survey answer), `research_team_synthesis` (the research team's summary, a need clue from the Google Form, any `researcher_inference` item; its locator starts with `FORM:` when it comes from the form) and, for everything you write yourself, `ai_derived`. Keep them apart: never present research-team synthesis or your own interpretation as what a participant said.
Quotations. Text inside 「」, “” or 『』 next to an evidence ID is read as that participant's words. Such a quotation must be copied verbatim from the cited item's `text` (you may cut with … but never reword, merge two items or translate). If you want to paraphrase, write it without quote marks. Never invent a quotation, a transcript line, a respondent-level statement or an evidence ID. The engine checks every quoted span against the case evidence; a span that occurs in no evidence text is returned to you, one that occurs in another item than the one you cite goes to a person.
Missing information stays missing: when the evidence does not support a judgement, say what is missing; never fill it from imagination.

## context_analysis
Summarise only what the evidence and the form say. When the form (research background, target users, use contexts, need clues) is the only input and there are no participant excerpts, say so explicitly: a context summary then rests on research-team synthesis only.

## structure_needs
- `support_type: direct` needs at least one participant-primary item that states the need. A UR resting only on research-team synthesis (for example a form need clue) is at most `inferred` (say whose interpretation it is in `support_note`) or `insufficient`. With no participant-primary evidence at all, do not invent participant needs: propose only what the research team's own synthesis states, mark it accordingly, and say in `uncertainties` that participant evidence is absent.
- Keep a candidate that is a proposed solution (a feature idea) distinct from the need behind it: the need is the UR; the idea may be noted in `reason`.

## revise_needs
The quotation and provenance rules apply to every record you rewrite. Copy unchanged records verbatim, including their quotations.

## assess_importance
- `rubric_anchor` must be the level you applied, written as that number (for example "3" for candidate_score 3); a mismatch is returned to you.
- A UR that was merged or revised is a new UR: assess it from its own evidence; never take the maximum, mean or sum of former values.

## translate_qfd
- `dr_details.dr_type` for every DR: `design_solution` (a proposed design response; most DRs), `cross_functional_requirement` (a condition several other DRs must follow, e.g. a shared presentation, wording or traceability rule) or `project_constraint` (a limit set by the project or context, not a design response to a need). This labels the DR for the design team; the ranking method is unchanged and every DR is still ranked.
- `dr_details.depends_on`: the IDs of the other DRs of THIS output this DR depends on ([] when none). Name a dependency here instead of only in prose. Never refer to a DR or UR that is not in your output.
- `dr_details.design_assumptions`: what the proposed solution assumes about users or use (for example "users want to see friends' status"), each with the evidence that supports it and `status` supported / partly_supported / needs_evidence. A design solution that participants did not ask for is fine, but its assumptions must be visible; do not present it as a requested feature.
- `specification_items[].basis`: for a `design_derivation` or `design_team_decision` value, say why it is proposed (null only when the value is null). A value with neither evidence nor basis is a design assumption, never a hard specification.
- `relation_notes[].evidence_ids` must include at least one item of that UR's own evidence (the Evidence -> UR -> DR chain).
- One DR, one core solution. Two DRs with the same behaviour and acceptance result are one DR; a DR that bundles independent solutions is split.
- Coverage is judged only with the DRs of your output that respond to the UR's core purpose; a UR whose DRs answer one part (for example sleep but not physical pain) is `partial`, with the unmet part in `gap`.

## revise_requirements
Keep `dr_type`, `depends_on`, `design_assumptions` and spec `basis` unchanged unless the decision reaches that DR. When the person rewords a DR to remove a dependency on a DR that is no longer active, also remove it from `depends_on`.

## evaluate_soc
CSI-0.1 SOC procedure (P1-7). Rate each dimension of each approved DR from its support mechanism, not from words participants used: participants never need to say "comprehensible", "manageable" or "meaningful".
- Comprehensibility: does the DR make the AI's state, reasons, feedback or the situation clearer and more predictable for the user in this use context?
- Manageability: does the DR give choice, resources, adjustment, control, refusal or recovery?
- Meaningfulness: does the DR connect the user's activity to a goal, value or importance the user holds? The goal may be stated in the UR's evidence (`basis: participant_statement`) or be the use-context goal of the case (`basis: use_context_goal`, only when that goal is given to you, and say it is research-team synthesis). A plausible design mechanism with no such link is `basis: design_mechanism` and the rationale must say the link is not evidenced.
- For EVERY rated dimension add one `dimension_rationales` record: `requirement_id`, `dimension`, `mechanism` (how the DR would support this dimension), `basis`, `evidence_ids` (on the DR's chain), `rationale` (why this level and not one higher or lower).
- For EVERY null dimension add one `abstain_diagnoses` record: `reason` = `missing_evidence` (the chain lacks evidence about the user's goal / control / understanding), `inadequate_reasoning` (the evidence exists but the mechanism could not be argued; a re-evaluation could resolve it) or `evaluation_limitation` (the dimension cannot be judged for this kind of DR from user research at all), `missing` = what would be needed, `note`.
- Do not raise a rating because a DR looks emotionally or psychologically supportive (for example a calming or non-blaming feature): rate the mechanism the DR actually provides. Do not lower a rating only because evidence is thin; abstain with a diagnosis instead.
- Quote evidence only verbatim (see the common rules).

## semantic_qc
CSI-0.1 additions (report problems only; never rewrite):
- G1: a UR marked `direct` whose cited excerpts are research-team synthesis or do not state the need (`RESEARCHER_INFERENCE_AS_USER_VOICE`); a solution proposed by participants stated as the need itself (`SOLUTION_AS_NEED`).
- G2: a relation reason not supported by the UR's own excerpts (`EVIDENCE_DOES_NOT_SUPPORT`); a DR that bundles independent solutions or duplicates another DR (`COMPOUND_NEED` / `DUPLICATE_MEANING`); a design solution presented as a feature participants asked for, or a design assumption without support (`UNSUPPORTED_NEED`); a coverage status `full` although part of the UR's core purpose is unmet (`OTHER`); a `dr_type` that does not fit (`OTHER`).
- G3: a rating whose mechanism does not hold, a rating raised because the DR merely looks supportive, or an abstention whose diagnosis does not fit (`SOC_RATIONALE_WEAK`).
