"""D10 freeze draft (engine 0.24.0; DECISION_REGISTER D10, 08_Evaluation_Protocol/04_正式實驗前置檢核.md item 13).

D10: the system is frozen only after the required tests, the 13 prerequisite checks and the data integration, with the
real program / website versions, a manifest, the two package ZIP hashes, acceptance and the researcher's sign-off; a
formal start needs a separate authorization. The checklist forbids automatic sign-off.

This module prepares what the researcher would sign and never signs it:
  - checks the A / B1 package pair (isolation.package.verify_pair; REFUSED stops here, nothing is zipped);
  - writes one deterministic ZIP per package (manifest files only, sorted, fixed timestamps and permissions; the run
    outputs under runs/ are never part of a package) and records each ZIP's SHA-256 and a zlib-independent content
    digest (SHA-256 over the sorted "sha256  path" lines);
  - records the engine commit and version, the pinned formula hash and the R3 rule-text hash, next to the commit each
    package was built from;
  - lists the 13 checklist items with the criterion text, the engineering evidence the developers supplied (optional
    JSON) and EMPTY researcher fields (status PASS / FAIL / NOT_TESTED / NEEDS_APPROVAL, evidence, tested version,
    date, reviewer).
The status is always DRAFT_UNSIGNED (or REFUSED): `frozen` and `formal_start_authorized` are always false, and the
reasons a freeze is not possible are listed. Signing and the actual freeze are the researcher's and are not part of
this engine.
"""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

CHECKLIST_FILE = Path("08_Evaluation_Protocol") / "04_正式實驗前置檢核.md"
RESEARCHER_STATUSES = ("PASS", "FAIL", "NOT_TESTED", "NEEDS_APPROVAL")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
SCHEMA = "smpf-freeze-draft/1"


class FreezeError(RuntimeError):
    pass


def checklist(root: Path | None = None) -> list[dict]:
    """The 13 items of the prerequisite checklist, read from the protocol table (id, item, criterion)."""
    from .util import ROOT
    text = ((root or ROOT) / CHECKLIST_FILE).read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        m = re.match(r"^\|\s*(\d{1,2})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$", line)
        if m:
            rows.append({"id": int(m.group(1)), "item": m.group(2), "criterion": m.group(3)})
    if [r["id"] for r in rows] != list(range(1, 14)):
        raise FreezeError(f"{CHECKLIST_FILE}: expected items 1-13, found {[r['id'] for r in rows]}")
    return rows


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def package_zip(pkg: Path, dest: Path) -> dict:
    """Deterministic ZIP of one package: every manifest file plus the manifest itself, sorted, fixed time and mode.
    Refuses a file whose bytes differ from the manifest."""
    from .isolation.package import MANIFEST_FILE
    man = json.loads((pkg / MANIFEST_FILE).read_text(encoding="utf-8"))
    names = sorted(set(man["files"]) | {MANIFEST_FILE})
    lines = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in names:
            f = pkg / rel
            if not f.is_file() or f.is_symlink():
                raise FreezeError(f"{pkg.name}/{rel}: missing or not a regular file")
            data = f.read_bytes()
            h = hashlib.sha256(data).hexdigest()
            want = (man["files"].get(rel) or {}).get("sha256")
            if want is not None and want != h:
                raise FreezeError(f"{pkg.name}/{rel}: bytes differ from the manifest")
            zi = zipfile.ZipInfo(rel, date_time=ZIP_TIME)
            zi.external_attr = 0o644 << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data, compresslevel=9)
            lines.append(f"{h}  {rel}")
    return {"zip": dest.name, "zip_sha256": _sha(dest), "files": len(names),
            "content_digest": hashlib.sha256(("\n".join(lines) + "\n").encode("utf-8")).hexdigest(),
            "manifest_sha256": _sha(pkg / MANIFEST_FILE)}


def _engine_source() -> dict:
    import subprocess
    from . import ENGINE_VERSION, scoring
    from .util import ROOT
    out = {"engine_version": ENGINE_VERSION, "formula_sha256": scoring.PINNED_SHA256,
           "rules_r3_sha256": _sha(ROOT / "smpf_mas" / "prompts" / "rules_r3.md")}
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=10)
        st = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True,
                            timeout=30)
        out.update({"commit": head.stdout.strip() or None, "dirty": bool(st.stdout.strip())})
    except Exception as e:  # noqa: BLE001 - git missing
        out.update({"commit": None, "dirty": None, "error": str(e)})
    return out


def draft(package_a, package_b, out_dir, evidence: dict | None = None) -> dict:
    """Write FREEZE_DRAFT.json (and, unless the pair is REFUSED, the two ZIPs) into a new folder `out_dir`."""
    from .isolation.package import PACKAGE_FILE, verify_pair
    out = Path(out_dir).resolve()
    if out.exists() and any(out.iterdir()):
        raise FreezeError(f"{out} exists and is not empty; a freeze draft never overwrites one")
    roots = [Path(package_a).resolve(), Path(package_b).resolve()]
    vp = verify_pair(*roots)
    items = []
    ev = (evidence or {}).get("items") or {}
    for it in checklist():
        e = ev.get(str(it["id"])) or {}
        items.append(dict(it, engineering_evidence={k: e.get(k) for k in ("status", "evidence", "missing")}
                          if e else None,
                          researcher={"status": None, "evidence": None, "tested_version": None, "date": None,
                                      "reviewer": None}))
    reasons = ["the 13 checklist items carry no researcher sign-off (automatic sign-off is forbidden; signing is "
               "the researcher's and is not part of this engine)"]
    doc = {"schema": SCHEMA, "status": "REFUSED" if vp["status"] == "REFUSED" else "DRAFT_UNSIGNED",
           "frozen": False, "formal_start_authorized": False,
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "engine": _engine_source(),
           "verify_pair": {"status": vp["status"],
                           "checks": [{k: c[k] for k in ("check", "result", "detail")} for c in vp["checks"]]},
           "packages": [], "checklist": items,
           "engineering_evidence_source": (evidence or {}).get("source"),
           "note": "A draft of what the researcher signs before a formal start (D10). It freezes nothing and signs "
                   "nothing; the researcher fields are empty by design."}
    out.mkdir(parents=True, exist_ok=True)
    if vp["status"] == "REFUSED":
        reasons.insert(0, "the package pair is REFUSED by verify-pair: "
                          + "; ".join(c["detail"] for c in vp["checks"] if c["result"] == "refuse")[:600])
    else:
        for r in roots:
            ident = json.loads((r / PACKAGE_FILE).read_text(encoding="utf-8"))
            z = package_zip(r, out / f"{ident['condition_id']}_{ident['package_id']}.zip")
            doc["packages"].append({"condition": ident["condition_id"], "package_id": ident["package_id"],
                                    "build_id": ident.get("build_id"), "status": ident.get("status"),
                                    "formal_evaluation": bool(ident.get("formal_evaluation")),
                                    "engine_version": ident.get("engine_version"),
                                    "source_commit": (ident.get("source") or {}).get("commit"),
                                    "source_dirty": (ident.get("source") or {}).get("dirty"), **z})
        if vp["status"] != "READY_FOR_RESEARCHER_REVIEW":
            reasons.append("verify-pair is " + vp["status"] + ": "
                           + "; ".join(c["detail"] for c in vp["checks"] if c["result"] == "unconfirmed"))
        if any(not p["formal_evaluation"] for p in doc["packages"]):
            reasons.append("development packages (formal packaging needs the researcher's approval; C07)")
        commits = {p["source_commit"] for p in doc["packages"]}
        if len(commits) != 1 or doc["engine"].get("commit") not in commits:
            reasons.append(f"the packages were built from {sorted(c or '?' for c in commits)}; the engine is at "
                           f"{doc['engine'].get('commit')}")
        if doc["engine"].get("dirty") or any(p["source_dirty"] for p in doc["packages"]):
            reasons.append("uncommitted changes in the engine or a package source")
    doc["not_freezable_because"] = reasons
    (out / "FREEZE_DRAFT.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if doc["packages"]:
        (out / "SHA256SUMS.txt").write_text("".join(f"{p['zip_sha256']}  {p['zip']}\n" for p in doc["packages"]),
                                            encoding="utf-8")
    return doc
