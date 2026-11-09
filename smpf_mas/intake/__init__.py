"""Phase 4 offline intake (workstream C1): Google Form export + attachments ->
de-identified, consent-filtered, traceable eight-module bundle.

v0.9 (DECISION_REGISTER): intake is data conversion only. There is no
sufficiency score, threshold, supplement request or pre-gate here; a built
bundle goes straight to Stage 1 / G1.

Hard limits of this package:
  * no network access (Drive URLs are resolved to local files through an
    attachment manifest, never fetched) and no LLM call;
  * evidence is segmented deterministically by the type the researcher
    declared; nothing is generated (no quotes, participants, contexts or
    importance values);
  * the three integrity_authorization flags are copied from the researcher's
    confirmation, never set by this tool;
  * identity-map content never reaches the bundle, manifest or reports.

Modules: form (export -> research_intake), attachments (manifest, registry,
vault), formats (magic bytes, readers, locators), consent, deidentify,
extract, bundle (assembly + manifest), trace (traceability check), cli.
"""

INTAKE_TOOL_VERSION = "0.1.0"

from .common import IntakeError  # noqa: E402

__all__ = ["INTAKE_TOOL_VERSION", "IntakeError"]
