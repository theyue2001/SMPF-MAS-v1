"""Small shared helpers: canonical JSON, hashing, ids, timestamps, paths."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = Path(__file__).resolve().parent

SPEC_DIRS = {
    "intake": ROOT / "00_Data_Intake",
    "brief": ROOT / "01_Project_Brief",
    "method": ROOT / "02_SMPF_Method_Rules",
    "scoring": ROOT / "03_QFD_SOC_Scoring",
    "agents": ROOT / "04_Agent_Roles_and_Permissions",
    "workflow": ROOT / "05_Workflow_and_Stage_Gates",
    "schemas": ROOT / "06_Data_Schemas_and_Evidence",
    "pilots": ROOT / "07_Pilot_Cases",
    "evaluation": ROOT / "08_Evaluation_Protocol",
}
# engine 0.20.0 (R3 B8): v0.10 copies of the package files the engine reads at run time and the v0.11 / R3 manual
# revises (smpf_mas/spec_pins/PINS.json). Runs of the earlier rule sets keep reading them; R3 runs read the live package.
SPEC_PIN_DIR = PKG / "spec_pins" / "v0.10"


def spec_file(rel: str, r3: bool) -> Path:
    """The package file `rel` (relative to the repository root) for a run: the live file for an R3 run, the pinned
    v0.10 copy (when one exists) for a run of an earlier rule set, so a package update never changes a LEGACY run."""
    if not r3:
        pin = SPEC_PIN_DIR / rel
        if pin.is_file():
            return pin
    return ROOT / rel


def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj) -> str:
    return sha256_text(canonical_json(obj))


def sha256_file_normalized(path: Path) -> str:
    """SHA-256 of a text file with CRLF normalised to LF (git autocrlf safe)."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
