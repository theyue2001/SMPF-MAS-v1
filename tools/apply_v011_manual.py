"""R3 B8: apply the researcher's v0.11 / R3 manual package to this branch (PERSON-RUN).

The v0.11 package files live in paths that `.claude/settings.json` protects (00-08 folders, CLAUDE.md, README.md,
DECISION_REGISTER.md, ...). Claude Code does not write them; the researcher / developer runs this script in their own
terminal, on the R3 integration branch only (RD-R3-SHEET-20261130 D1-1 B8; §7-B2).

What it does (nothing is written before every check passes):
  1. reads the manual ZIP out of the R3 update ZIP (or an already extracted manual folder), decoding CP950 names;
  2. verifies every file against the package's own MANIFEST_R3_SHA256.json;
  3. three-way safety check against the v0.10 originals the package archives (歷史封存_不可作現行指令/
     v0.10_原版被修訂文件.zip): a repository file is replaced only when it still equals its v0.10 original, so no
     local edit is lost; CLAUDE.md is never taken from the package (see --claude-md);
  4. copies the new and revised files, removes the files the package retires (they stay in the archive ZIP);
  5. checks that the engine's v0.10 pins (smpf_mas/spec_pins/PINS.json) are intact, so LEGACY runs keep their
     behaviour; prints the next steps (tests, commit).

  python tools/apply_v011_manual.py --zip "~/Downloads/給岳 00_R3_UPDATE-20261130T011610Z-1-001.zip" --dry-run
  python tools/apply_v011_manual.py --zip "..."                 # apply the package (CLAUDE.md untouched)
  python tools/apply_v011_manual.py --zip "..." --claude-md     # also install docs/r3_b8_proposed/CLAUDE.md
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUAL_MARK = "SMPF_MAS_System_Manual_v0.11_R3"
ARCHIVE = "歷史封存_不可作現行指令/v0.10_原版被修訂文件.zip"
PROPOSED_CLAUDE = ROOT / "docs" / "r3_b8_proposed" / "CLAUDE.md"
# the CLAUDE.md this proposal was written against (v0.10 + the 2026-11-24 development section)
EXPECTED_CLAUDE_SHA = "990a009de48faa95f15e89391d6b38615e21f3031780262c562649f7e780c446"
# root files the package moves into the archive folder (identical copies there)
MOVED_TO_ARCHIVE = {"CHANGELOG_v09.md": "歷史封存_不可作現行指令/CHANGELOG_v09.md",
                    "CHANGELOG_v010.md": "歷史封存_不可作現行指令/CHANGELOG_v010.md"}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _name(info: zipfile.ZipInfo) -> str:
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode("cp437")
    for enc in ("utf-8", "cp950"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return info.filename


def _extract(zf: zipfile.ZipFile, dest: Path) -> None:
    for info in zf.infolist():
        name = _name(info)
        if info.is_dir() or name.endswith("/"):
            continue
        target = (dest / name).resolve()
        if dest.resolve() not in target.parents:
            raise SystemExit(f"refused: unsafe path in the ZIP: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(zf.read(info))


def manual_from_zip(path: Path, tmp: Path) -> Path:
    outer = zipfile.ZipFile(path)
    inner = [i for i in outer.infolist() if MANUAL_MARK in _name(i) and _name(i).endswith(".zip")]
    if len(inner) != 1:
        raise SystemExit(f"refused: expected one {MANUAL_MARK} ZIP inside {path.name}, found {len(inner)}")
    _extract(zipfile.ZipFile(io.BytesIO(outer.read(inner[0]))), tmp / "manual")
    return find_root(tmp / "manual")


def find_root(base: Path) -> Path:
    hits = list(base.rglob("MANIFEST_R3_SHA256.json"))
    if len(hits) != 1:
        raise SystemExit(f"refused: expected one MANIFEST_R3_SHA256.json under {base}, found {len(hits)}")
    return hits[0].parent


def verify_manifest(root: Path) -> dict:
    man = json.loads((root / "MANIFEST_R3_SHA256.json").read_text(encoding="utf-8"))
    bad = [p for p, h in man["files"].items() if not (root / p).is_file() or sha((root / p).read_bytes()) != h]
    listed = set(man["files"]) | {"MANIFEST_R3_SHA256.json"}
    extra = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
             and p.relative_to(root).as_posix() not in listed]
    if bad or extra:
        raise SystemExit(f"refused: the package does not match its manifest: changed/missing {bad[:10]}, "
                         f"unlisted {extra[:10]}")
    return man


def plan(manual: Path, target: Path) -> dict:
    with tempfile.TemporaryDirectory() as t:
        _extract(zipfile.ZipFile(manual / ARCHIVE), Path(t))
        base = {p.relative_to(t).as_posix(): p.read_bytes() for p in Path(t).rglob("*") if p.is_file()}
    copies, same, conflicts = [], [], []
    for p in sorted(manual.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(manual).as_posix()
        if rel == "CLAUDE.md":
            continue  # never from the package: the merged proposal is installed only with --claude-md
        cur = target / rel
        if cur.is_file():
            if cur.read_bytes() == p.read_bytes():
                same.append(rel)
                continue
            if rel not in base or cur.read_bytes() != base[rel]:
                conflicts.append(rel)  # the repository changed this file after v0.10: never overwritten
                continue
        copies.append(rel)
    removals = []
    for rel, b in sorted(base.items()):
        cur = target / rel
        if rel == "CLAUDE.md" or (manual / rel).is_file() or not cur.is_file():
            continue
        if cur.read_bytes() != b:
            conflicts.append(rel)
        else:
            removals.append(rel)
    for rel, arch in MOVED_TO_ARCHIVE.items():
        cur = target / rel
        if cur.is_file():
            if cur.read_bytes() != (manual / arch).read_bytes():
                conflicts.append(rel)
            else:
                removals.append(rel)
    return {"copy": copies, "unchanged": same, "remove": sorted(set(removals)), "conflicts": sorted(set(conflicts))}


def check_pins(target: Path) -> list[str]:
    pins = json.loads((target / "smpf_mas" / "spec_pins" / "PINS.json").read_text(encoding="utf-8"))
    base = target / "smpf_mas" / "spec_pins" / pins["pin_set"]
    return [rel for rel, h in pins["files"].items() if not (base / rel).is_file() or sha((base / rel).read_bytes()) != h]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="apply the v0.11 / R3 manual package (person-run)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--zip", help="the R3 update ZIP that contains the manual ZIP")
    src.add_argument("--manual-dir", help="an already extracted manual folder (holds MANIFEST_R3_SHA256.json)")
    ap.add_argument("--target", default=str(ROOT), help="repository root (default: this repository)")
    ap.add_argument("--claude-md", action="store_true", help="also install docs/r3_b8_proposed/CLAUDE.md")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    target = Path(a.target).expanduser().resolve()
    with tempfile.TemporaryDirectory() as t:
        manual = manual_from_zip(Path(a.zip).expanduser(), Path(t)) if a.zip else find_root(Path(a.manual_dir))
        man = verify_manifest(manual)
        p = plan(manual, target)
        claude = None
        if a.claude_md:
            cur = target / "CLAUDE.md"
            got = sha(cur.read_bytes()) if cur.is_file() else None
            if got != EXPECTED_CLAUDE_SHA:
                p["conflicts"].append(f"CLAUDE.md (sha {got} is not the version the proposal was written against)")
            else:
                claude = PROPOSED_CLAUDE.read_bytes()
        pins = check_pins(target)
        report = {"package_status": man.get("status"), "files_in_package": len(man["files"]),
                  "copy": p["copy"], "remove": p["remove"], "unchanged": len(p["unchanged"]),
                  "conflicts": p["conflicts"], "claude_md": "install proposal" if claude else "untouched",
                  "engine_pins_changed": pins, "dry_run": a.dry_run}
        if p["conflicts"] or pins:
            report["result"] = "REFUSED: nothing written (resolve the conflicts first)"
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 2
        if not a.dry_run:
            for rel in p["copy"]:
                dst = target / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(manual / rel, dst)
            for rel in p["remove"]:
                (target / rel).unlink()
            if claude is not None:
                (target / "CLAUDE.md").write_bytes(claude)
            report["result"] = "APPLIED"
            report["next"] = ["python -m unittest discover -s tests -t .", "git status", "git add -A && git commit"]
        else:
            report["result"] = "DRY RUN: nothing written"
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
