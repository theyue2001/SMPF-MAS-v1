"""Superseding corrections of a case's DESCRIPTIVE text (engine 0.11.4, ENG-RC-LABEL-20261123, development).

Why: the confirmed TEST_G_INTERVIEW15 intake file still calls its authentic, researcher-organised interview data
"TEST ONLY 模擬訪談演練" / "（虛構）". Only two of those fields reach an agent (`case_title` and the context
`environment`), and in the R2 pilot every context analyst raised the contradiction with the researcher's provenance
record (RD-PROVENANCE-TESTG15-20261123) as a risk. The intake file, its manifest and the researcher's confirmation
must stay byte-identical (they are the historical record and the confirmation is bound to their hash), so the
correction is a registered overlay applied at load time instead of an edit:

  * the registry (configs/case_descriptor_corrections.v1.json) names the case, the SHA-256 of the exact bundle file
    it corrects and the researcher decision it rests on; a different file (any byte changed) is never corrected;
  * only the two descriptive fields above can be overridden. Evidence, authorization, ids, case_type and every
    other field are out of reach, and an entry that names anything else is refused (fail loudly, never silently);
  * the application is written to `load_notes` (hence to case_meta and the run record) with the correction and
    decision ids, so the audit trail shows that a descriptor was superseded and where the original text lives.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .util import ROOT, read_json

REGISTRY_PATH = ROOT / "configs" / "case_descriptor_corrections.v1.json"
ALLOWED_SET_KEYS = {"title", "context_environment"}
_SHA = re.compile(r"^[0-9a-f]{64}$")


class DescriptorCorrectionError(ValueError):
    pass


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _validate(entry: dict) -> None:
    cid = entry.get("correction_id")
    for k in ("correction_id", "decision_id", "case_id", "bundle_sha256", "set"):
        if not entry.get(k):
            raise DescriptorCorrectionError(f"{cid or entry}: missing '{k}'")
    if not _SHA.match(str(entry["bundle_sha256"])):
        raise DescriptorCorrectionError(f"{cid}: bundle_sha256 must be a 64-hex SHA-256 of the bundle file")
    extra = set(entry["set"]) - ALLOWED_SET_KEYS
    if extra:
        raise DescriptorCorrectionError(f"{cid}: only {sorted(ALLOWED_SET_KEYS)} can be corrected, not {sorted(extra)}")
    if "title" in entry["set"] and not (isinstance(entry["set"]["title"], str) and entry["set"]["title"].strip()):
        raise DescriptorCorrectionError(f"{cid}: title must be a non-empty string")
    env = entry["set"].get("context_environment") or {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) and v.strip()
                                            for k, v in env.items()):
        raise DescriptorCorrectionError(f"{cid}: context_environment must map context_id -> non-empty text")


def load_registry(path: Path | None = None) -> list:
    p = Path(path) if path else REGISTRY_PATH
    if not p.exists():
        return []
    data = read_json(p)
    entries = data.get("corrections") or []
    seen = set()
    for e in entries:
        _validate(e)
        if e["correction_id"] in seen:
            raise DescriptorCorrectionError(f"duplicate correction_id {e['correction_id']}")
        seen.add(e["correction_id"])
    return entries


def apply(case_id: str, bundle_sha256: str, title: str, contexts: list, registry: list) -> tuple[str, list, list]:
    """(title, contexts, notes) with every matching correction applied. `contexts` is copied, never edited in place."""
    notes, contexts = [], [dict(c) for c in contexts]
    for e in registry:
        if e["case_id"] != case_id or e["bundle_sha256"] != bundle_sha256:
            continue
        changed = []
        if "title" in e["set"]:
            notes.append(f"title superseded: {title!r}")
            title = e["set"]["title"]
            changed.append("title")
        for ctx_id, text in (e["set"].get("context_environment") or {}).items():
            hit = [c for c in contexts if c.get("context_id") == ctx_id]
            if not hit:
                raise DescriptorCorrectionError(f"{e['correction_id']}: the bundle has no context {ctx_id}")
            notes.append(f"context {ctx_id} environment superseded: {hit[0].get('environment')!r}")
            hit[0]["environment"] = text
            changed.append(f"contexts[{ctx_id}].environment")
        notes.append(f"descriptor correction {e['correction_id']} (decision {e['decision_id']}) applied to "
                     f"{', '.join(changed)}; the intake file, its manifest and its confirmation are unchanged "
                     f"(bundle sha256 {bundle_sha256[:12]}…)")
    return title, contexts, notes
