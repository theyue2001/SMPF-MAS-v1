#!/usr/bin/env python3
"""Build a DERIVED case version of an intake-built, researcher-confirmed case (provenance option V-A) and verify it.

Run it in the RESEARCHER'S terminal (never in a development session): it reads the original bundle's evidence text
in-process, because it must hash and compare it. Output is counts, sha256 values, field NAMES, problem codes and
booleans only; an error prints the exception class and a hash of the message, never any text.

    python tools/build_derived_case_version.py --original-id <ID> --new-id <ID_V2> --version-suffix +derived-v2 \
        --spec <spec.json> [--intake-root DIR] [--out-dir DIR]

What it does (and only this):
  * copies the original bundle, renames `intake_provenance` to `derived_from.original_intake_provenance`, sets the new
    `case_id` and `bundle_version` (the suffix must keep the word "synthetic" out of it);
  * applies exactly the researcher's `field_changes` (strings) and `core_need_criteria` from the spec;
  * writes `derived_from` with the chain of custody hashes the engine's release gate (`verify_derived_chain`) expects:
    the original's bundle, manifest and confirmation hashes, the evidence array hash and count, per change the field
    path with the before and after hashes, and the criteria registration;
  * verifies the result BEFORE it is put in place: the gate's own `verify_derived_chain` must return no problem, the
    390-style evidence array must be byte-identical (array, per item, per text, order), the engine must load it as a real
    case with the registered criteria, and a neutrality control (same derivation, no changes, original case id) must
    give the same engine input hash as the original. On any failure nothing is written.

It never writes a sentence of its own: every descriptor and criterion text comes from the spec, which only the
researcher writes. It refuses to overwrite a file, to write into the original's folder, to touch the evidence array,
`case_id`, `bundle_version`, `derived_from`, `intake_provenance`, or any `integrity_authorization` field except
`verified_by` / `verified_at`, and to accept a blank decision, a blank `registered_by`, or a template placeholder.

Spec (JSON, researcher-written):
  {"decision": {"decision_id": "...", "approved_by_role": "researcher", "approved_by": "...", "approved_at": "..."},
   "field_changes": [{"path": "background_scope.topic", "value": "...", "create": false}, ...],
   "core_need_criteria": [{"criterion_id": "CC01", "statement": "...", "source": "...", "registered_by": "...",
                            "includes": [], "excludes": [], "usage_note": [], "clarifications": []}],
   "criteria_registration": {"decision_id": "...", "registered_by": "...", "registered_at": "..."}}
A path uses dots and list selectors, by position `contexts_behaviors[0].environment` or by field value
`contexts_behaviors[context_id=CTX01].environment`; the tool records the positional form.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from smpf_mas.cases import load_bundle  # noqa: E402
from smpf_mas.isolation import real_case_approval as rca  # noqa: E402

FORBIDDEN_ROOTS = {"original_evidence", "intake_provenance", "derived_from", "case_id", "bundle_version"}
ALLOWED_INTEGRITY = {"verified_by", "verified_at"}
PLACEHOLDERS = ("＿＿", "____", "研究者填寫", "研究者依原文填寫", "【研究者", "TODO", "<請", "（請")
RESIDUAL_MARKERS = ("TEST ONLY", "虛構", "fictional", "synthetic")
SPEC_KEYS = {"decision", "field_changes", "core_need_criteria", "criteria_registration"}
_TOK = re.compile(r"([^.\[\]]+)|\[([^\]]+)\]")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}$")


class Refused(Exception):
    """A refusal; the message is a fixed code, never content."""


def safe_err(e: BaseException) -> str:
    return f"{type(e).__name__}:{hashlib.sha256(str(e).encode('utf-8')).hexdigest()[:12]}"


def _jhash(obj) -> str:
    return rca.canonical_sha256(obj)


def _nonblank(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _has_placeholder(s: str) -> bool:
    return any(p in s for p in PLACEHOLDERS)


# ------------------------------------------------------------------------------------------ spec
def check_spec(spec) -> None:
    if not isinstance(spec, dict) or set(spec) - SPEC_KEYS:
        raise Refused("SPEC_UNKNOWN_KEYS")
    dec = spec.get("decision")
    if not isinstance(dec, dict) or dec.get("approved_by_role") != "researcher":
        raise Refused("SPEC_DECISION_ROLE_NOT_RESEARCHER")
    for k in ("decision_id", "approved_by", "approved_at"):
        if not _nonblank(dec.get(k)) or _has_placeholder(dec[k]):
            raise Refused(f"SPEC_DECISION_BLANK:{k}")
    for i, c in enumerate(spec.get("field_changes") or []):
        if not isinstance(c, dict) or set(c) - {"path", "value", "create"} or not _nonblank(c.get("path")):
            raise Refused(f"SPEC_FIELD_CHANGE_INVALID:{i}")
        if not _nonblank(c.get("value")) or _has_placeholder(c["value"]):
            raise Refused(f"SPEC_FIELD_VALUE_BLANK_OR_PLACEHOLDER:{i}")
    crit = spec.get("core_need_criteria") or []
    if not isinstance(crit, list):
        raise Refused("SPEC_CRITERIA_NOT_A_LIST")
    seen = set()
    for i, c in enumerate(crit):
        if not isinstance(c, dict) or not _nonblank(c.get("criterion_id")) or not _nonblank(c.get("statement")):
            raise Refused(f"SPEC_CRITERION_INVALID:{i}")
        if c["criterion_id"] in seen:
            raise Refused(f"SPEC_CRITERION_DUPLICATE:{i}")
        seen.add(c["criterion_id"])
        if not _nonblank(c.get("registered_by")):
            raise Refused(f"SPEC_CRITERION_NOT_REGISTERED:{i}")
        for k, v in _walk_strings(c):
            if _has_placeholder(v):
                raise Refused(f"SPEC_CRITERION_PLACEHOLDER:{i}")
    reg = spec.get("criteria_registration")
    if crit:
        if not isinstance(reg, dict) or any(not _nonblank(reg.get(k)) or _has_placeholder(reg[k])
                                            for k in ("decision_id", "registered_by", "registered_at")):
            raise Refused("SPEC_CRITERIA_REGISTRATION_BLANK")
    elif reg:
        raise Refused("SPEC_REGISTRATION_WITHOUT_CRITERIA")


def _walk_strings(obj, prefix=""):
    if isinstance(obj, str):
        yield prefix, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{prefix}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{prefix}[{i}]")


# ------------------------------------------------------------------------------------------ paths
def _tokens(path: str):
    toks = []
    pos = 0
    for m in _TOK.finditer(path):
        if m.start() != pos and path[pos:m.start()] != ".":
            raise Refused("PATH_SYNTAX")
        pos = m.end()
        toks.append(("key", m.group(1)) if m.group(1) is not None else ("sel", m.group(2)))
    if not toks or pos != len(path):
        raise Refused("PATH_SYNTAX")
    return toks


def apply_change(bundle: dict, path: str, value, create: bool) -> tuple[str, str]:
    """Set `value` at `path`; return (positional path, before-hash). The leaf must exist unless `create`."""
    toks = _tokens(path)
    first = toks[0][1] if toks[0][0] == "key" else ""
    if first in FORBIDDEN_ROOTS or first == "":
        raise Refused("PATH_FORBIDDEN_ROOT")
    if first == "integrity_authorization" and (len(toks) != 2 or toks[1][1] not in ALLOWED_INTEGRITY):
        raise Refused("PATH_INTEGRITY_FIELD_NOT_ALLOWED")
    if path.startswith("background_scope.core_need_criteria"):
        raise Refused("PATH_USE_CRITERIA_SECTION")
    cur = bundle
    positional = ""
    for n, (kind, tok) in enumerate(toks):
        last = n == len(toks) - 1
        if kind == "key":
            if not isinstance(cur, dict):
                raise Refused("PATH_NOT_A_MAPPING")
            if last:
                if tok not in cur and not create:
                    raise Refused("PATH_LEAF_MISSING")
                before = _jhash(cur.get(tok)) if tok in cur else _jhash(None)
                cur[tok] = value
                return (positional + ("." if positional else "") + tok), before
            if tok not in cur:
                raise Refused("PATH_MISSING")
            positional += ("." if positional else "") + tok
            cur = cur[tok]
        else:
            if not isinstance(cur, list):
                raise Refused("PATH_NOT_A_LIST")
            if tok.isdigit():
                idx = int(tok)
            elif "=" in tok:
                k, v = tok.split("=", 1)
                hits = [i for i, x in enumerate(cur) if isinstance(x, dict) and str(x.get(k)) == v]
                if len(hits) != 1:
                    raise Refused("PATH_SELECTOR_NOT_UNIQUE")
                idx = hits[0]
            else:
                raise Refused("PATH_SYNTAX")
            if not 0 <= idx < len(cur):
                raise Refused("PATH_INDEX_RANGE")
            if last:
                raise Refused("PATH_LEAF_IS_LIST_ITEM")
            positional += f"[{idx}]"
            cur = cur[idx]
    raise Refused("PATH_SYNTAX")


# ------------------------------------------------------------------------------------------ build
def build_derived(original: dict, files: dict, new_id: str, suffix: str, spec: dict) -> tuple[dict, list]:
    man, rec = rca.read_json(files["manifest"]), rca.read_json(files["confirmation"])
    b = copy.deepcopy(original)
    prov = b.pop("intake_provenance", None)
    if not isinstance(prov, dict):
        raise Refused("ORIGINAL_NOT_INTAKE_BUILT")
    dec = spec["decision"]
    changes = []
    for c in spec.get("field_changes") or []:
        pos, before = apply_change(b, c["path"], c["value"], bool(c.get("create")))
        changes.append({"path": pos, "before_sha256": before, "after_sha256": _jhash(c["value"]),
                        "decision_id": dec["decision_id"]})
    crit = spec.get("core_need_criteria") or []
    reg = None
    if crit:
        b.setdefault("background_scope", {})["core_need_criteria"] = copy.deepcopy(crit)
        reg = dict(spec["criteria_registration"])
        reg.update({"criteria_canonical_sha256": _jhash(crit), "criteria_count": len(crit)})
    ev = original["original_evidence"]
    b["case_id"] = new_id
    b["bundle_version"] = f"{original.get('bundle_version', '')}{suffix}"
    b["derived_from"] = {
        "status": f"DERIVED_APPROVED:{dec['decision_id']}",
        "approved_by_role": "researcher", "approved_by": dec["approved_by"], "approved_at": dec["approved_at"],
        "original_case_id": original["case_id"],
        "original_bundle_file_sha256": rca.sha256_file(files["bundle"]),
        "original_manifest_self_sha256": man.get("manifest_sha256"),
        "original_manifest_file_sha256": rca.sha256_file(files["manifest"]),
        "original_confirmation_record_sha256": rec.get("record_sha256"),
        "original_confirmation_file_sha256": rca.sha256_file(files["confirmation"]),
        "evidence_array_canonical_sha256": rca.canonical_sha256(ev), "evidence_count": len(ev),
        "renamed_fields": {"intake_provenance": "derived_from.original_intake_provenance"},
        "original_intake_provenance": prov,
        "descriptor_changes": changes, "criteria_registration": reg,
        "note": "Not an intake-tool product. Chain of custody = the hashes above; checked by verify_derived_chain.",
    }
    return b, changes


def _write_json(path: Path, obj, mode: int) -> bytes:
    data = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return data


def residual_markers(b: dict) -> list:
    out = []
    for key in ("background_scope", "contexts_behaviors", "integrity_authorization"):
        for p, s in _walk_strings(b.get(key), key):
            if any(m.lower() in s.lower() for m in RESIDUAL_MARKERS):
                out.append(p)
    return sorted(out)


def run(original_id: str, new_id: str, suffix: str, spec: dict, intake_root: Path, out_dir: Path) -> dict:
    if not _ID.match(original_id) or not _ID.match(new_id):
        raise Refused("ID_INVALID")
    if new_id == original_id:
        raise Refused("NEW_ID_EQUALS_ORIGINAL")
    if "synthetic" in suffix.lower() or not suffix.strip():
        raise Refused("SUFFIX_INVALID")
    check_spec(spec)
    files = rca.original_files(original_id, intake_root)
    if not all(p.is_file() for p in files.values()):
        raise Refused("ORIGINAL_FILES_MISSING")
    out_dir = out_dir.resolve()
    if out_dir == (intake_root / original_id).resolve():
        raise Refused("OUT_DIR_IS_ORIGINAL_FOLDER")
    target = out_dir / f"{new_id}.bundle.json"
    report_path = out_dir / f"{new_id}.derivation_report.json"
    if target.exists() or report_path.exists():
        raise Refused("OUTPUT_EXISTS_NO_OVERWRITE")
    original = rca.read_json(files["bundle"])
    if "synthetic" in str(original.get("bundle_version", "")).lower():
        raise Refused("ORIGINAL_IS_SYNTHETIC_LABELLED")

    derived, changes = build_derived(original, files, new_id, suffix, spec)
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    work = Path(tempfile.mkdtemp(prefix=".derive_", dir=out_dir))
    try:
        os.chmod(work, 0o700)
        staged = work / target.name
        data = _write_json(staged, derived, 0o600)

        problems = rca.verify_derived_chain(staged, intake_root)
        ev, ev2 = original["original_evidence"], rca.read_json(staged)["original_evidence"]
        ident = {
            "array_hash_equal": rca.canonical_sha256(ev) == rca.canonical_sha256(ev2),
            "items_identical": f"{sum(1 for x, y in zip(ev, ev2) if rca.canonical_sha256(x) == rca.canonical_sha256(y))}/{len(ev)}",
            "texts_identical": f"{sum(1 for x, y in zip(ev, ev2) if x.get('text') == y.get('text'))}/{len(ev)}",
            "ids_identical_in_order": [e.get('evidence_id') for e in ev] == [e.get('evidence_id') for e in ev2],
        }
        n = len(ev)
        ident_ok = ident["array_hash_equal"] and ident["items_identical"] == f"{n}/{n}" \
            and ident["texts_identical"] == f"{n}/{n}" and ident["ids_identical_in_order"]

        c_orig = load_bundle(files["bundle"], descriptor_registry=[])
        c_new = load_bundle(staged, descriptor_registry=[])
        # neutrality control: same derivation without any change, under the ORIGINAL case id
        ctl_spec = {"decision": spec["decision"]}
        ctl, _ = build_derived(original, files, original_id, suffix, ctl_spec)
        ctl_path = work / "control.bundle.json"
        _write_json(ctl_path, ctl, 0o600)
        c_ctl = load_bundle(ctl_path, descriptor_registry=[])
        engine = {
            "case_type_original": c_orig.case_type, "case_type_new": c_new.case_type,
            "evidence_items_loaded": [len(c_orig.evidence), len(c_new.evidence)],
            "core_need_criteria_loaded": len(c_new.core_need_criteria),
            "core_need_criteria_in_spec": len(spec.get("core_need_criteria") or []),
            "input_hash_original": c_orig.input_hash, "input_hash_new": c_new.input_hash,
            "neutrality_control_input_hash_equals_original": c_ctl.input_hash == c_orig.input_hash,
        }
        flags = (derived.get("integrity_authorization") or {})
        auth = {k: bool(flags.get(k)) for k in sorted(flags) if k != "verified_by" and isinstance(flags.get(k), bool)}
        auth["verified_by_nonblank"] = _nonblank(flags.get("verified_by"))
        fail = []
        if problems:
            fail.append("verify_derived_chain")
        if not ident_ok:
            fail.append("evidence_not_identical")
        if engine["case_type_new"] != "real":
            fail.append("case_type_not_real")
        if engine["evidence_items_loaded"][0] != engine["evidence_items_loaded"][1]:
            fail.append("evidence_count_loaded")
        if engine["core_need_criteria_loaded"] != engine["core_need_criteria_in_spec"]:
            fail.append("criteria_count")
        if not engine["neutrality_control_input_hash_equals_original"]:
            fail.append("neutrality_control")
        report = {
            "tool": "build_derived_case_version", "new_case_id": new_id, "original_case_id": original_id,
            "result": "REFUSED_VERIFICATION" if fail else "BUILT_AND_VERIFIED",
            "failed_checks": fail, "derived_chain_problem_codes": problems,
            "evidence_count": n, "evidence_identity": ident, "field_changes_applied": len(changes),
            "changed_paths": [c["path"] for c in changes],
            "criteria_count": len(spec.get("core_need_criteria") or []),
            "engine": engine, "authorization_flags": auth,
            "residual_marker_field_paths": residual_markers(derived),
            "bundle_version_contains_synthetic": "synthetic" in derived["bundle_version"].lower(),
            "new_bundle_sha256": hashlib.sha256(data).hexdigest(), "new_bundle_bytes": len(data),
            "next_steps": ["commit the new file (git add <path>; git commit)", "rebuild the development case registry",
                           "run dev-case-overlap", "preregister the expected input hash above",
                           "only then the researcher's approval entry (RC-5) can name this file's sha256"],
        }
        if fail:
            return report
        os.replace(staged, target)
        _write_json(report_path, report, 0o600)
        report["written"] = [target.name, report_path.name]
        return report
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--original-id", required=True)
    ap.add_argument("--new-id", required=True)
    ap.add_argument("--version-suffix", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--intake-root", default=None)
    ap.add_argument("--out-dir", default=None, help="default: <intake-root>/<new-id> (a NEW folder)")
    a = ap.parse_args(argv)
    root = Path(a.intake_root) if a.intake_root else rca.INTAKE_ROOT
    out = Path(a.out_dir) if a.out_dir else root / a.new_id
    try:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        rep = run(a.original_id, a.new_id, a.version_suffix, spec, root, out)
    except Refused as e:
        print(json.dumps({"result": "REFUSED", "code": str(e)}, ensure_ascii=False))
        return 2
    except Exception as e:  # never print the message: it could contain content
        print(json.dumps({"result": "ERROR", "error": safe_err(e)}, ensure_ascii=False))
        return 3
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["result"] == "BUILT_AND_VERIFIED" else 1


if __name__ == "__main__":
    sys.exit(main())
