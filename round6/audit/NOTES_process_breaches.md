# Round 6 — process breaches observed during agent execution (AUDIT 16, actual behaviour)

1. R6-D2 (smpf-quality-checker) wrote a stray 1-byte file `/tmp/placeholder_unused` (content `x`) in addition to its output.json
   (its own report). The Write tool cannot be restricted to a single path, so a prompt-level rule ("write only output_path") is the
   only barrier. The file was inspected, found harmless, and removed by the main session; it was not part of any output.
2. Earlier rounds: three audit agents wrote non-verbatim text inside quotation marks; the deterministic quote check refused it
   (a software control worked as intended).
3. R6-D (risk/SOC audit): the packet the main session built carried no SOC rationales (they live in `system_level_rationale`),
   so the agent correctly reported 0 reviewable cells; this was a packet-construction defect of the main session, not agent error.

- 獨立覆核封包（r6_E）屋頂項的 `current_correlation` 欄位誤填為審查代理的「提案值」（實際現行值：DR06~DR08、DR11~DR16 為 strong_negative；DR05~DR31、DR06~DR31、DR07~DR31、DR09~DR30 為 null）。覆核代理的理由文字仍正確指出「降級」與「依賴未核定設計」，推測看見了 cause 與 reason 內的『現況』說明；此為我方封包缺陷，已在交付文件中以實際值呈現，並在報告中揭露，覆核結果對這 6 項的信賴度因此降低。

## Follow-up (2026-11-22, decision preparation) — corrected
- `packet_builders.py` now builds roof items with separate `current_correlation` (read from the run's own roof; null stays null and is flagged
  `current_is_unevaluated`) and `proposed_correlation`; `check_roof_items` refuses a packet whose current value differs from the run, and
  `check_soc_cells` refuses a rated SOC cell without rationale. `make_packet_E2.py` rebuilt the 8 roof items; a fresh independent
  `smpf-quality-checker` re-answered them (R6-E2). The first R6-E2 answer was refused by the deterministic quote guard (non-evidence text inside
  quotation marks; summary counted 9 items instead of 8) and is kept as `output_attempt1_REFUSED.json`; the accepted answer replaced it after a
  rewrite request. Regression tests: `tests/test_round6_packaging.py`.
- Effect on conclusions: the original R6-E roof answers are superseded. 4 null-roof proposals: R6-E said agree/agree/uncertain/disagree, R6-E2 says
  disagree ×4; DR06~DR08 downgrade: uncertain → disagree; DR11~DR16: uncertain (unchanged); DR05~DR17, DR16~DR26: agree (unchanged). Deliverables
  01, 03 and 05 were rebuilt with the corrected verdicts (the pre-change copies are not kept in the delivered folder).
- All of these are still audit proposals; no roof value was changed.
