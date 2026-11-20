"""Display wording of recorded texts in the two deliverables (engine 0.9.3, development; not ratified).

Some human-decision texts were drafted by Claude Code and carry the drafting note "（Claude 起草，研究者審閱後才生效）"
("takes effect after the researcher's review"). Once the researcher submitted the text as their own decision, that
note is out of date: the decision is in effect. The deliverables therefore show the actual state ("drafted by Claude,
submitted by the researcher, in effect"); the original wording stays unchanged in the run's Shared Memory.

The note is only rewritten when the run itself shows a researcher submitting that drafted text (a recorded
human decision by the researcher role that contains the note). Nothing else in the texts is changed.
"""
from __future__ import annotations

DRAFT_NOTE = "（Claude 起草，研究者審閱後才生效）"
EFFECTIVE_NOTE = "（Claude 起草；研究者已審閱並提交，已生效）"


def effective_note(reviewer_id: str | None = None, decided_at: str | None = None) -> str:
    if reviewer_id and decided_at:
        return f"（Claude 起草；研究者 {reviewer_id} 於 {str(decided_at)[:10]} 審閱並提交，已生效）"
    return EFFECTIVE_NOTE


def drafts_submitted(view) -> bool:
    """True when the run records the researcher submitting at least one Claude-drafted text."""
    for d in view.get("human/decisions") or []:
        if d.get("reviewer_role") == "researcher" and DRAFT_NOTE in str(d):
            return True
    n = view.latest_version("human/G1/adjudication") or 0
    for ver in range(1, n + 1):
        e = view.get("human/G1/adjudication", ver) or {}
        if e.get("reviewer_role") == "researcher" and DRAFT_NOTE in str(e):
            return True
    return False


def show(text, enabled: bool = True, reviewer_id: str | None = None, decided_at: str | None = None):
    """The text as shown in a deliverable. Non-strings pass through unchanged."""
    if not enabled or not isinstance(text, str) or DRAFT_NOTE not in text:
        return text
    return text.replace(DRAFT_NOTE, effective_note(reviewer_id, decided_at))
