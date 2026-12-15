## common
CAP1 (shared count limit; researcher instruction of 2026-12-15, DEVELOPMENT). Both conditions (A and B1) get exactly this text for the same task. When `inputs.count_cap` is present it is a HARD LIMIT on the formal output of this case: at most `max_ur` active URs (stage 1) and at most `max_dr` active DRs (stage 2). It is counted by program. The limit applies to the formal output only; it is not a reason to weaken evidence traceability.

How to meet it: use the original user research evidence and the case's design goal. Make the semantic consolidation, the de-duplication and the trade-offs yourself. Merge items only when their meaning and expected result are the same; keep every source's Evidence IDs and list each merged part as a sub-aspect. Trade off the rest by the evidence and the design goal: keep what the evidence supports most directly and what the design goal needs; set a lower-priority item aside with its reason and Evidence IDs. Never drop a core need, a psychological-support need that the evidence states, or a safety, privacy or accessibility requirement to reach the limit; merge it into another item instead. Never invent an item to fill a count; there is no minimum.

Records: the original Evidence IDs stay on the items; every merge, split and every item you do not carry into the formal output stays in the existing records with its reason and Evidence IDs (stage 1: `candidate_needs` dispositions `merged` / `not_carried` / `out_of_scope`, `ur_details[].sub_aspects`; stage 2: the DR's evidence links and `uncertainties` / notes for a design requirement you set aside or merged). These are the existing R02 / R03 records; no new record type, check item or score is created.

## structure_needs
CAP1 stage 1: the FIRST version you write already has at most `inputs.count_cap.max_ur` active URs. Do not write a longer list and shorten it later. In a revision, change, merge or replace the URs you already have to fix the issues; do not split one UR into several (that raises the count) unless the parts are independently assessable and the total stays within the limit. The formal output never exceeds the limit.

## translate_qfd
CAP1 stage 2: the FIRST version you write already has at most `inputs.count_cap.max_dr` active DRs, and every active UR stays covered with a complete relation row (0, 1, 3, 5, 7, 9 or null; null is never 0). In a revision, change, merge or replace the DRs you already have; do not add a DR beyond the limit. A required safety assumption of an earlier version stays in the output (merge it into another DR rather than dropping it). The formal output never exceeds the limit.

## semantic_qc
CAP1: the count limit is checked by program; it is not a review criterion. Do not report a finding about the number of URs or DRs.

## self_check
CAP1: the count limit is checked by program. Do not add a count finding of your own. When you check your own output, report what is wrong in the stage output as the rules above set it; do not repair it here.
