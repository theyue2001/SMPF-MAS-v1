"""Development-case exclusion registry and overlap check (engine 0.25.0; DECISION_REGISTER D09, prerequisite item 12).

D09: the formal case must never have been used in development ("未曾開發"); the sleep case and every development /
calibration case are excluded. Item 12 asks for an inventory of the development cases' evidence. This module keeps
that inventory as fingerprints only - no evidence text is stored:
  - case id, kind, input hash(es) the engine computed, the hashes of the original source files and form export
    recorded at intake (bundles), and one SHA-256 per evidence text after normalization (NFKC, whitespace and
    punctuation removed), so a reformatted copy of the same quote still matches;
and checks a candidate case against it (read-only). The check reports what overlaps; it never decides a case's
eligibility: the researcher confirms "未曾開發" when the formal case is chosen.
"""
from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path

REGISTRY = Path("configs") / "development_case_registry.v1.json"
SCHEMA = "smpf-dev-case-registry/1"


def norm_hash(text: str) -> str | None:
    """SHA-256 of a text after NFKC, with whitespace and punctuation removed (None for an empty text)."""
    t = unicodedata.normalize("NFKC", str(text or ""))
    t = "".join(ch for ch in t if not ch.isspace() and not unicodedata.category(ch).startswith("P")).lower()
    return hashlib.sha256(t.encode("utf-8")).hexdigest() if t else None


def _bundle_provenance(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    ip = raw.get("intake_provenance") if isinstance(raw, dict) else None
    if not isinstance(ip, dict):
        return {}
    src = ip.get("source_sha256")
    return {"source_sha256": sorted(set(src.values())) if isinstance(src, dict) else [],
            "form_export_sha256": ip.get("form_export_sha256")}


def fingerprint(case_path) -> dict:
    """The fingerprint of one case (a pilot-case folder or a bundle .json), read locally; no text leaves this call."""
    from .cases import load_case
    p = Path(case_path)
    case = load_case(p)
    hashes = sorted({h for e in case.evidence if (h := norm_hash((e or {}).get("text")))})
    out = {"case_id": case.case_id, "case_type": case.case_type, "input_hash": case.input_hash,
           "evidence_count": len(case.evidence), "evidence_text_sha256": hashes}
    if p.is_file():
        out.update(_bundle_provenance(p))
    return out


def load_registry(path=None) -> dict:
    from .util import ROOT
    return json.loads(Path(path or ROOT / REGISTRY).read_text(encoding="utf-8"))


def overlap(case_path, registry: dict | None = None) -> dict:
    """What a candidate case shares with the development cases: the same case id, input hash, source file or form
    export, or any normalized evidence text. Read-only; not an eligibility decision."""
    reg = registry or load_registry()
    fp = fingerprint(case_path)
    ev = set(fp["evidence_text_sha256"])
    src = set(fp.get("source_sha256") or [])
    matches = []
    for c in reg.get("cases") or []:
        why = []
        if c.get("case_id") == fp["case_id"]:
            why.append("same case_id")
        if fp["input_hash"] in (c.get("input_hashes") or []):
            why.append("same input hash")
        shared_src = src & set(c.get("source_sha256") or [])
        if shared_src:
            why.append(f"{len(shared_src)} shared original source file(s)")
        if fp.get("form_export_sha256") and fp.get("form_export_sha256") == c.get("form_export_sha256"):
            why.append("same form export")
        shared_ev = ev & set(c.get("evidence_text_sha256") or [])
        if shared_ev:
            why.append(f"{len(shared_ev)} of {len(ev)} evidence text(s) identical after normalization")
        if why:
            matches.append({"case_id": c.get("case_id"), "kind": c.get("kind"), "why": why})
    return {"candidate": {k: fp[k] for k in ("case_id", "case_type", "input_hash", "evidence_count")},
            "registry": {"schema": reg.get("schema"), "generated_at": reg.get("generated_at"),
                         "cases": len(reg.get("cases") or [])},
            "status": "OVERLAP_FOUND" if matches else "NO_OVERLAP_FOUND", "matches": matches,
            "note": "Read-only fingerprint comparison with the development-case registry (D09). NO_OVERLAP_FOUND is "
                    "not an eligibility decision: a case can be related to a development case in ways a fingerprint "
                    "cannot see. The researcher confirms that the formal case was never used in development."}
