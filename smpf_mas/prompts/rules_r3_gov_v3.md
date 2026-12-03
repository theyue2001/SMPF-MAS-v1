# R3 candidate rules v3 (R3-CANDIDATE-RULES-v3, engine 0.29.0; RD-R3-B14-REVIEW-20261203 section 3, RD-R3-D17-20261203)

Appended to a task packet only when the run was created with `rule_revision: R3` and `r3_ruleset: v3`, after the v1 and v2 rules (which stay in force). The single LLM (condition A) and the MAS agents (condition B1) get exactly this text for the same task. These are the D-17 consolidated review's corrections as the researcher decided them; nothing here changes a formula, a scale, a weight, a ranking or a permission.

## common
v3 (both conditions). A claim judged unsupported stays unsupported in any wording: rewording, a synonym or a new segment label does not clear it. Counterevidence is never dropped silently.

## structure_needs
v3: every `inferred` segment is also judged by the checker: is the inference a reasonable reading of the evidence it starts from, without adding a claim the evidence does not carry? An inference judged not reasonable must be narrowed like a partly supported segment.

## revise_needs
v3: rewording the same claim does not clear it either; only its removal, the researcher's authorised design inference or new authorised evidence does. If your revision removes counterevidence that the earlier version linked to a UR you keep (an `evidence_links` entry with role `counterevidence`), give the reason in `revision_log` (name the UR and the Evidence ID); the checker judges it, and a removal without a reason is returned.

## translate_qfd
v3: in point 1 of the v2 rules, a capability is "really removed" only when no DR describes it any more, in any wording: not in its requirement text, system behaviour, trigger, specification items or verification criteria, and not in any other DR. When the need fulfilment of a DR falls and the DR shares a UR with other DRs, record that UR's coverage as partial (with its gap and improvement) unless the other DRs still fully cover it; the checker judges it.

## revise_requirements
v3: if your revision removes counterevidence of a DR or of a DR conflict that the earlier version carried (`evidence_links` role `counterevidence`, `r3_justification.counterevidence_ids`, an assumption's `evidence.counterevidence_ids`, `dr_conflicts[].counterevidence_ids`), give the reason in `revision_log` (name the DR and the Evidence ID); the checker judges it, and a removal without a reason is returned. Do not reduce the DRs that support a core UR, or their need fulfilment, without recording the coverage that results.

## semantic_qc
v3 adds four item types to `inputs.r3_v2.assessment_items`; answer each in `r3_v2_assessments` by its `item_id` (a missing or malformed answer makes the review incomplete):
1. `prior_claim` items → `prior_claim_assessments` {`item_id`, `verdict` `still_asserted` / `removed` / `now_supported`, `current_segment`, `reason`}: an earlier unsupported claim whose words are gone. `still_asserted` if the current text says the same thing in any wording (name the segment in `current_segment`); `now_supported` only if a current `supported` segment cites new authorised evidence that really supports it (name it); otherwise `removed` (`current_segment` "").
2. `inference` items → `inference_assessments` {`item_id`, `verdict` `reasonable` / `not_reasonable`, `reason`}: is the inferred segment a reasonable reading of the evidence it starts from (`basis`, `basis_evidence_ids`), without adding a claim the evidence does not carry?
3. `coverage_effect` items → `coverage_effect_assessments` {`item_id`, `verdict` `full` / `partial`, `reason`}: with the DRs that support the UR now and their declared need fulfilment, is the UR still fully covered? Say `full` only when you can point to what covers each part of the need.
4. `counterevidence_removed` items → `counterevidence_removal_assessments` {`item_id`, `verdict` `justified` / `not_justified`, `reason`}: counterevidence the earlier version carried for this subject is gone. `justified` only when the revision log gives a reason that the evidence itself bears out (for example it never opposed this subject); a missing reason is `not_justified`.
5. In `redesign` items, set `removed_capability_confirmed` true only if no DR, in any wording, still provides the capability (requirement text, system behaviour, trigger, specification items, verification criteria of every DR); say in the reason where you looked.
6. Findings: never use `OTHER` for an evidence-fidelity, core-need, safety or privacy problem; use the specific code (`EVIDENCE_DOES_NOT_SUPPORT`, `UNSUPPORTED_NEED`, `RESEARCHER_INFERENCE_AS_USER_VOICE`, `CLASSIFICATION_DOUBT`, `SAFEGUARD_INADEQUATE`, `SAFEGUARD_UNCLEAR`, ...). `OTHER` is only for an advisory remark that no specific code fits.

## self_check
v3: answer the `prior_claim`, `inference`, `coverage_effect` and `counterevidence_removed` items exactly as the semantic check describes, and confirm a removed capability only if no DR, in any wording, still provides it. You judge your own output, so be strict: a paraphrase of an unsupported claim is `still_asserted`. Never use `OTHER` for an evidence-fidelity, core-need, safety or privacy problem; use the specific code.
