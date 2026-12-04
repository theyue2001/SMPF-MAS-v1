#!/usr/bin/env python3
"""Copy the engine's X05 schema to the website repository (same bytes, one source of truth) and refresh SHA256SUMS.txt.

Engine and website keep the X05 schema as the same file (smpf_mas/schemas/r3x05_sealed_results.schema.json and
resources/schemas/x05_sealed_results.schema.json). R3-ext-0.3-draft changes it in two places (O-P3-02 history fields,
O-P3-03 integrity block); after the engine's schema is merged, run this once, review the website diff, commit it there.

  python tools/sync_x05_schema_to_web.py [--web ~/smpf-eval-web] [--write]

Without --write it only reports whether the two differ. Never touches a database or the engine.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "smpf_mas" / "schemas" / "r3x05_sealed_results.schema.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", default=str(Path.home() / "smpf-eval-web"))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    web = Path(a.web) / "resources" / "schemas"
    target, sums = web / "x05_sealed_results.schema.json", web / "SHA256SUMS.txt"
    eng = json.loads(ENGINE.read_text(encoding="utf-8"))
    cur = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
    out = (json.dumps(eng, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    print("identical" if cur == eng else "DIFFERENT", f"(engine sha256 {hashlib.sha256(out).hexdigest()[:12]})")
    if cur == eng or not a.write:
        return 0 if cur == eng else 1
    target.write_bytes(out)
    text = sums.read_text(encoding="utf-8")
    text = re.sub(r"^[0-9a-f]{64}(  x05_sealed_results\.schema\.json)$", hashlib.sha256(out).hexdigest() + r"\1", text, flags=re.M)
    sums.write_text(text, encoding="utf-8")
    print("website schema and SHA256SUMS.txt updated; review and commit it in the website repository")
    return 0


if __name__ == "__main__":
    sys.exit(main())
