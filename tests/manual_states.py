"""Every RECORDED state of the live R3 manual files (shared by the ManualSync tests).

The live manual folders are the researcher's to write; each engine generation prepares its wording in
docs/r3_gen*_proposed/ (and older docs/r3_*_proposed/) next to an apply script that pins the old and new sha256.
A live manual or package template is valid when it is in ANY recorded state: every 64-hex string in any
apply_*.sh there plus the sha256 of every prepared manual file there. A text that is in none of them still fails.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_HEX64 = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{64}(?![0-9a-fA-F])")


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def proposal_dirs():
    return sorted(p for p in (ROOT / "docs").glob("r3_*proposed") if p.is_dir())


def recorded_texts() -> list:
    """Paths of every prepared manual file (the recorded texts)."""
    return [f for d in proposal_dirs() for f in sorted(d.glob("*.md"))]


def recorded_hashes() -> set:
    out = set()
    for d in proposal_dirs():
        for script in d.glob("apply_*.sh"):
            out.update(_HEX64.findall(script.read_text(encoding="utf-8")))
    out.update(sha(f) for f in recorded_texts())
    return out


def is_recorded(path) -> bool:
    return sha(path) in recorded_hashes()


def recorded_bytes() -> set:
    """Bytes of every prepared manual file (for 'package template follows a recorded text' checks)."""
    return {f.read_bytes() for f in recorded_texts()}
