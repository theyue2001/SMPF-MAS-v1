## common
IDS1 (both conditions; researcher's instruction of 2026-12-17, DEVELOPMENT). Identifier stability. It adds to the rules above and takes precedence where it differs; it adds no field, check item, threshold, budget, round or formula, and it never lowers an evidence, safety, privacy or accessibility standard.

A regeneration, a revision and a self-revision keep the identity of what they keep. `inputs.id_registry` (present in a revision) lists every id any earlier version of this run used - a UR id in stage 1, a DR id in stage 2 - with its status (`active`: in the version you revise; `retired`: used earlier, gone since), the Evidence IDs it was anchored to (a DR: also its linked URs) and the first and last version that used it. It carries no wording.

1. An item you keep (the same item, even reworded, narrowed or with a changed evidence set) keeps its id, its Evidence IDs and its counterevidence. Do not renumber.
2. An id names one item for the whole run. Never give a retired id, or the id of an item you replaced, to a different item. A new item gets an id that is not in the registry.
3. Each id appears once in one output. Cite only Evidence IDs that the case has (the evidence list of this packet) and, in stage 2, link a DR only to approved URs.
4. A change of identity is allowed when evidence supports it and it is logged: a split (the part that continues the item keeps the id, the other parts get new ids), a merge (the merged item keeps one id and names the other ids in its `integration_note`), a replacement or a withdrawal. Write it in the `revision_log`: the subject is the id, the reason names the Evidence IDs that support the change. A change of the evidence set under an unchanged id needs no log; the check only reports it as a diagnostic.
5. The independent checker and the engine read the structured ids and the log; an id change with no log, or one the log does not support with a cited Evidence ID, is returned to you.

## structure_needs
IDS1 (stage 1): the ids are UR ids (`need_id`). In a revision (`inputs.previous_output` present) copy the `need_id` of every need you keep exactly as in `previous_output`; do not renumber the list from UR01 again. When a need is withdrawn its id is retired and never reused.

## translate_qfd
IDS1 (stage 2): the ids are DR ids (`requirement_id`). In a revision copy the `requirement_id` of every DR you keep exactly as in `previous_output`, with its `linked_need_ids`, its relation rows and its evidence links; do not renumber the DRs. A new DR gets an unused id; a withdrawn DR's id is retired and never reused. A DR links only to approved URs (`inputs.approved_needs`).
