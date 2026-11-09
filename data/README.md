# data/

- `data/cases/` — authorised, de-identified case inputs (pilot-case folders or eight-module bundle `.json`). The UI and `smpf_mas` list cases here. Anything placed here can be read by Claude Code and, through task packets, by its subagents.
- `data/restricted/` — material Claude Code must never read (identity maps, raw recordings, consent forms). The recommended project permissions in `docs/CLAUDE_CODE_WORKFLOW.md` deny Claude Code Read/Edit here once you install them in `.claude/settings.json`. Permission rules are not an OS sandbox: a script run by hand can still open these files, so the safest place for identity maps is outside this project folder.

Real research data is not part of the repository. Check authorisation (research use, de-identification, external AI processing) before copying anything into `data/cases/`.
