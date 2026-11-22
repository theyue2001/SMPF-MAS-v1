# Round 6 — process breaches observed during agent execution (AUDIT 16, actual behaviour)

1. R6-D2 (smpf-quality-checker) wrote a stray 1-byte file `/tmp/placeholder_unused` (content `x`) in addition to its output.json
   (its own report). The Write tool cannot be restricted to a single path, so a prompt-level rule ("write only output_path") is the
   only barrier. The file was inspected, found harmless, and removed by the main session; it was not part of any output.
2. Earlier rounds: three audit agents wrote non-verbatim text inside quotation marks; the deterministic quote check refused it
   (a software control worked as intended).
3. R6-D (risk/SOC audit): the packet the main session built carried no SOC rationales (they live in `system_level_rationale`),
   so the agent correctly reported 0 reviewable cells; this was a packet-construction defect of the main session, not agent error.

- 獨立覆核封包（r6_E）屋頂項的 `current_correlation` 欄位誤填為審查代理的「提案值」（實際現行值：DR06~DR08、DR11~DR16 為 strong_negative；DR05~DR31、DR06~DR31、DR07~DR31、DR09~DR30 為 null）。覆核代理的理由文字仍正確指出「降級」與「依賴未核定設計」，推測看見了 cause 與 reason 內的『現況』說明；此為我方封包缺陷，已在交付文件中以實際值呈現，並在報告中揭露，覆核結果對這 6 項的信賴度因此降低。
