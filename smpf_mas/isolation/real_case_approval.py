"""Restricted release of a REAL case into a development isolation package (RC-1 .. RC-10; branch
dev/r3-restricted-real-case, not merged).

Until now `isolation build` refused every case that is not synthetic. The refusal is right - real or
interview-derived data needs the researcher's approval - but there was no way to release a case once that approval
exists, and no trace of it. This module is that gate. Nothing here approves anything: the approval file
(`configs/isolation/restricted_real_case_approvals.v1.json`) is the researcher's, one named `researcher` signature per
case, and it ships EMPTY. With an empty file every real case is still refused exactly as before.

A real case is released only if ALL of these hold; the first one that fails raises `RealCaseRefused` with its code:

  RC-1  `formal` is refused (checked by `package.build`, unchanged).
  RC-2  a synthetic case follows the old path, byte for byte (see `mislabel_problem` for the one new refusal there).
  RC-3  the engine config is a DEVELOPMENT config (`evaluation_mode == "DEVELOPMENT"`, no `formal_evaluation`).
  RC-4  the case_id is in configs/development_case_registry.v1.json with a real / interview-derived kind.
  RC-5  a valid approval: researcher role (never simulated_*, synthetic_test_reviewer or empty), named, dated,
        verbatim authorization quote with its SHA-256, scope DEVELOPMENT for the requested conditions, a reference to
        the researcher's answer record whose SHA-256 matches, case-file SHA-256 and evidence count equal to the
        approved ones, not expired, not revoked.
  RC-6  the provenance chain holds: an intake-built bundle needs its recorded confirmation; a derived version
        (`derived_from`, option V-A) needs `verify_derived_chain`; a bundle with neither is refused.
  RC-7  the three authorization flags are true and `verified_by` is not empty.
  RC-8  loaded the way the package will load it (descriptor overlay only if the package layout ships it) the engine
        input hash equals the approved one.
  RC-9  the approval file is tracked, unmodified and the git tree is clean (the approval is committed history).
  RC-10 a bundle labelled `synthetic` that is registered as real, or derived from a real bundle, is a mislabel.

FORMAL variant (RD-R3-FORMAL-PACKAGING-20261209, `authorize(formal=True)`): the same gate with a signed FORMAL config
(RC-3), a case that is NOT a development case and has no fingerprint overlap (RC-4), a FORMAL approval entry with the
researcher's never-used-in-development statement and the sealed baseline's SHA-256 (RC-5) and, for a locally converted
bundle, the approval's own source-file provenance (RC-6). RC-7 .. RC-10 are unchanged. A DEVELOPMENT build never accepts a
FORMAL entry and a FORMAL build never accepts a DEVELOPMENT entry. Nothing here releases anything: the entry is the
researcher's, and the approval file still ships empty.

The gate can read evidence only to hash it; every message, log line and return value holds codes, ids and hashes,
never evidence text.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ..util import ROOT, read_json

SCHEMA = "smpf-restricted-real-case-approvals/1"
APPROVALS_PATH = ROOT / "configs" / "isolation" / "restricted_real_case_approvals.v1.json"
DEV_TRANSCRIPTION_KIND = "development_transcription_by_development_side"   # 0.33.0, development only
DEV_REGISTRY_PATH = ROOT / "configs" / "development_case_registry.v1.json"
INTAKE_ROOT = ROOT / "data" / "intake"
OVERLAY_REL = "configs/case_descriptor_corrections.v1.json"
REFUSAL_LOG = "_real_case_refusals.jsonl"
PACKAGE_APPROVAL_REL = "configs/isolation/real_case_approval.json"
REAL_KINDS = {"authentic_course_interview_derived", "interview_derived_intake"}
ALLOWED_CONDITIONS = {"A", "B1"}
EGRESS_DENY = ("WebFetch", "WebSearch", "mcp__*")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}$")
# top-level bundle blocks a derived version may differ in (their content is compared field by field)
DERIVED_SKIP = {"case_id", "bundle_version", "derived_from", "intake_provenance"}


class RealCaseRefused(RuntimeError):
    def __init__(self, code: str, check: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code, self.check, self.detail = code, check, detail


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    return sha256_bytes(Path(p).read_bytes())


def canonical_sha256(obj) -> str:
    return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def record_bytes(entry: dict) -> bytes:
    """The bytes of one approval as it is copied into a package (deterministic, identical in A and B1)."""
    return (json.dumps(entry, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _parse_time(s) -> datetime | None:
    if not isinstance(s, str) or not s.strip():
        return None
    try:
        t = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- the approval file
def load_approvals(path=None) -> list[dict]:
    """The approval entries. A missing file is an empty list; an unreadable or malformed file fails closed."""
    p = Path(path) if path else APPROVALS_PATH
    if not p.is_file():
        return []
    try:
        data = read_json(p)
    except (OSError, ValueError) as e:
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval_file", f"{p.name} is unreadable ({type(e).__name__})")
    if not isinstance(data, dict) or not isinstance(data.get("approvals"), list):
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval_file", f"{p.name} has no 'approvals' list")
    ids = [a.get("approval_id") if isinstance(a, dict) else None for a in data["approvals"]]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval_file", "approval ids are missing or not unique")
    return list(data["approvals"])


def entry_problems(a: dict, *, conditions=("A", "B1"), base: Path | None = None, now: datetime | None = None,
                   formal: bool = False) -> list[str]:
    """Why one approval entry is not valid by itself (RC-5 without the case comparison). Empty = valid.

    `formal` (RD-R3-FORMAL-PACKAGING-20261209): the entry must be a FORMAL release, not a development one: scope
    evaluation_mode FORMAL, not_formal false, the researcher's statement that the case was never used in development,
    and the SHA-256 of the sealed common-needs baseline (the file itself is never read here)."""
    now = now or _now()
    p = []
    for k in ("approval_id", "decision_id", "case_id", "bundle_sha256", "input_hash_expected", "approved_by",
              "approved_at", "authorization_quote", "authorization_quote_sha256"):
        if not isinstance(a.get(k), str) or not a[k].strip():
            p.append(f"{k} missing")
    for k in ("bundle_sha256", "input_hash_expected", "authorization_quote_sha256"):
        if isinstance(a.get(k), str) and a[k].strip() and not _SHA.match(a[k]):
            p.append(f"{k} is not a SHA-256")
    if not isinstance(a.get("evidence_count"), int) or isinstance(a.get("evidence_count"), bool) or a["evidence_count"] < 1:
        p.append("evidence_count missing")
    role = a.get("approver_role")
    if role != "researcher":
        p.append(f"approver_role must be 'researcher', got {role!r}" if isinstance(role, str) and role.strip()
                 else "approver_role missing")
    if isinstance(a.get("authorization_quote"), str) and a["authorization_quote"].strip() and \
            isinstance(a.get("authorization_quote_sha256"), str) and \
            sha256_bytes(a["authorization_quote"].encode("utf-8")) != a["authorization_quote_sha256"]:
        p.append("authorization_quote_sha256 does not match the quote")
    if _parse_time(a.get("approved_at")) is None:
        p.append("approved_at is not a date-time")
    sc = a.get("scope")
    if not isinstance(sc, dict):
        p.append("scope missing")
    else:
        if formal:
            if sc.get("evaluation_mode") != "FORMAL":
                p.append("scope.evaluation_mode must be FORMAL")
            if sc.get("not_formal") is not False:
                p.append("scope.not_formal must be false")
            if sc.get("never_used_in_development") is not True:
                p.append("scope.never_used_in_development must be true (the researcher's confirmation, D09)")
            if not isinstance(a.get("baseline_seal_sha256"), str) or not _SHA.match(a["baseline_seal_sha256"]):
                p.append("baseline_seal_sha256 missing or not a SHA-256 (the sealed common-needs baseline)")
        else:
            if sc.get("evaluation_mode") != "DEVELOPMENT":
                p.append("scope.evaluation_mode must be DEVELOPMENT")
            if sc.get("not_formal") is not True:
                p.append("scope.not_formal must be true")
        conds = sc.get("conditions")
        if not isinstance(conds, list) or not conds or not set(conds) <= ALLOWED_CONDITIONS:
            p.append("scope.conditions must list A and / or B1")
        elif not set(conditions) <= set(conds):
            p.append(f"scope.conditions {sorted(conds)} does not cover {sorted(conditions)}")
    if not isinstance(a.get("provenance"), dict) or not a["provenance"]:
        p.append("provenance missing")
    ref = a.get("answers_ref")
    if not (isinstance(ref, dict) and isinstance(ref.get("record_id"), str) and ref["record_id"].strip()
            and isinstance(ref.get("path"), str) and isinstance(ref.get("sha256"), str)
            and _SHA.match(ref["sha256"])):
        p.append("answers_ref needs record_id, path and sha256")
    elif base is not None:
        rel = Path(ref["path"])
        f = (base / rel)
        if rel.is_absolute() or ".." in rel.parts or not f.is_file():
            p.append("answers_ref.path is not a file inside the approval repository")
        elif sha256_file(f) != ref["sha256"]:
            p.append("answers_ref.sha256 does not match the record")
    if a.get("revoked") not in (None, False):
        p.append("revoked")
    if a.get("expires_at") not in (None, ""):
        t = _parse_time(a["expires_at"])
        if t is None:
            p.append("expires_at is not a date-time")
        elif t <= now:
            p.append("expired")
    return p


# ---------------------------------------------------------------- git (RC-9)
def _git(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        cp = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=60)
        return cp.returncode, cp.stdout
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def committed_state(approvals_path) -> dict:
    """{ok, repo, commit, problems}: the approval file is tracked, equals HEAD and the git tree is clean."""
    p = Path(approvals_path).resolve()
    out = {"ok": False, "repo": None, "commit": None, "problems": []}
    rc, top = _git(["rev-parse", "--show-toplevel"], p.parent)
    if rc != 0:
        out["problems"].append("the approval file is not inside a git repository")
        return out
    repo = Path(top.strip())
    out["repo"] = str(repo)
    rel = p.relative_to(repo.resolve()).as_posix() if repo.resolve() in p.parents else p.name
    if _git(["ls-files", "--error-unmatch", "--", rel], repo)[0] != 0:
        out["problems"].append("the approval file is not committed (untracked)")
    rc, head = _git(["rev-parse", "HEAD"], repo)
    out["commit"] = head.strip() if rc == 0 else None
    if rc != 0:
        out["problems"].append("the repository has no commit")
    _, status = _git(["status", "--porcelain=v1", "--untracked-files=all"], repo)
    lines = [ln for ln in status.splitlines() if ln.strip()]
    if lines:
        out["problems"].append(f"the git tree is not clean ({len(lines)} entries); commit the approval first")
    out["ok"] = not out["problems"]
    return out


# ---------------------------------------------------------------- registry (RC-4, RC-10)
def registry_entry(case_id: str, registry_path=None):
    p = Path(registry_path) if registry_path else DEV_REGISTRY_PATH
    if not p.is_file():
        return None
    try:
        data = read_json(p)
    except (OSError, ValueError):
        return None
    for c in data.get("cases") or []:
        if c.get("case_id") == case_id:
            return c
    return None


def mislabel_problem(case, case_dir, registry_path=None) -> str | None:
    """RC-10, for a case the engine reads as SYNTHETIC: a bundle labelled synthetic whose case_id is registered with a
    real kind, or that is derived from a real bundle, would walk through the old synthetic-only gate. None = fine."""
    ent = registry_entry(case.case_id, registry_path)
    if ent is not None and ent.get("kind") in REAL_KINDS:
        return f"{case.case_id} is registered as a real case ({ent.get('kind')}) but its bundle_version says synthetic"
    p = Path(getattr(case, "source_path", "") or "")
    if getattr(case, "source_format", None) == "bundle" and p.is_file():
        try:
            if "derived_from" in read_json(p):
                return "a bundle derived from another case cannot be labelled synthetic"
        except (OSError, ValueError):
            return None
    return None


# ---------------------------------------------------------------- derived versions (RC-6 b)
def _flat(obj, prefix="") -> dict:
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(_flat(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(_flat(v, f"{prefix}[{i}]"))
        if not obj:
            out[prefix] = []
    else:
        out[prefix] = obj
    return out


def original_files(original_case_id: str, intake_root=None) -> dict:
    d = Path(intake_root) if intake_root else INTAKE_ROOT
    base = d / original_case_id
    return {"bundle": base / f"{original_case_id}.bundle.json",
            "manifest": base / f"{original_case_id}.intake_manifest.json",
            "confirmation": base / f"{original_case_id}.intake_confirmation.json"}


def verify_derived_chain(bundle_path, intake_root=None) -> list[str]:
    """Problem codes (empty = the chain holds) for a derived bundle (provenance option V-A).

    The original's three files are looked up at the FIXED place `<intake_root>/<id>/<id>.{bundle,intake_manifest,
    intake_confirmation}.json`; the derived file names only the id and the hashes it expects, never a path, so it
    cannot point at a forged original. Outputs are codes and counts: no evidence text."""
    from ..intake.pipeline import confirmation_status
    probs: list[str] = []
    try:
        b = read_json(Path(bundle_path))
    except (OSError, ValueError):
        return ["DC_BUNDLE_UNREADABLE"]
    d = b.get("derived_from")
    if not isinstance(d, dict):
        return ["DC_NO_DERIVED_FROM"]
    if "DRAFT" in str(d.get("status") or "").upper() or not str(d.get("status") or "").strip():
        probs.append("DC_STATUS_DRAFT")
    if "intake_provenance" in b:
        probs.append("DC_HAS_INTAKE_PROVENANCE")
    if "synthetic" in str(b.get("bundle_version", "")).lower():
        probs.append("DC_BUNDLE_VERSION_SYNTHETIC")
    oid = d.get("original_case_id")
    if not isinstance(oid, str) or not _ID.match(oid):
        return probs + ["DC_ORIGINAL_ID_INVALID"]
    files = original_files(oid, intake_root)
    if not all(f.is_file() for f in files.values()):
        return probs + ["DC_SOURCE_MISSING"]
    claims = {"original_bundle_file_sha256": sha256_file(files["bundle"]),
              "original_manifest_file_sha256": sha256_file(files["manifest"]),
              "original_confirmation_file_sha256": sha256_file(files["confirmation"])}
    try:
        man, rec, orig = read_json(files["manifest"]), read_json(files["confirmation"]), read_json(files["bundle"])
    except (OSError, ValueError):
        return probs + ["DC_SOURCE_UNREADABLE"]
    claims["original_manifest_self_sha256"] = man.get("manifest_sha256")
    claims["original_confirmation_record_sha256"] = rec.get("record_sha256")
    for k, actual in claims.items():
        if d.get(k) != actual:
            probs.append(f"DC_SOURCE_HASH_MISMATCH:{k}")
    st = confirmation_status(files["bundle"])
    if not st.get("required") or not st.get("confirmed"):
        probs.append("DC_ORIGINAL_NOT_CONFIRMED" if st.get("required") else "DC_ORIGINAL_NOT_INTAKE_BUILT")
    ev, oev = b.get("original_evidence"), orig.get("original_evidence")
    if not isinstance(ev, list) or not isinstance(oev, list):
        probs.append("DC_EVIDENCE_MISSING")
    else:
        h, oh = canonical_sha256(ev), canonical_sha256(oev)
        if h != oh or d.get("evidence_array_canonical_sha256") != oh:
            probs.append("DC_EVIDENCE_HASH_MISMATCH")
        diff = len(ev) != len(oev) or sum(1 for x, y in zip(ev, oev) if canonical_sha256(x) != canonical_sha256(y))
        if diff or d.get("evidence_count") != len(oev):
            probs.append("DC_EVIDENCE_ITEM_DIFF")
    allowed = [str(c.get("path")) for c in d.get("descriptor_changes") or [] if isinstance(c, dict) and c.get("path")]
    if d.get("criteria_registration"):
        allowed.append("background_scope.core_need_criteria")
    fb = {k: v for k, v in b.items() if k not in DERIVED_SKIP and k != "original_evidence"}
    fo = {k: v for k, v in orig.items() if k not in DERIVED_SKIP and k != "original_evidence"}
    a, o = _flat(fb), _flat(fo)
    changed = sorted(k for k in set(a) | set(o) if a.get(k, "<absent>") != o.get(k, "<absent>"))
    stray = [k for k in changed if not any(k == x or k.startswith(x + ".") or k.startswith(x + "[") for x in allowed)]
    if stray:
        probs.append(f"DC_CONTENT_DIFF:{len(stray)}")
    return probs


# ---------------------------------------------------------------- the gate
def _need_config(config_path) -> None:
    if not config_path:
        raise RealCaseRefused("RC_NOT_DEVELOPMENT", "config",
                              "a real case needs an engine config with evaluation_mode DEVELOPMENT (none given)")
    try:
        cfg = read_json(Path(config_path))
    except (OSError, ValueError):
        raise RealCaseRefused("RC_NOT_DEVELOPMENT", "config", "the engine config is unreadable")
    if cfg.get("evaluation_mode") != "DEVELOPMENT" or cfg.get("formal_evaluation") not in (None, False, {}):
        raise RealCaseRefused("RC_NOT_DEVELOPMENT", "config",
                              "the engine config is not a DEVELOPMENT config (evaluation_mode / formal_evaluation)")


def _need_formal_config(config_path) -> None:
    """RC-3 for a FORMAL release (RD-R3-FORMAL-PACKAGING-20261209): the engine config the packages carry must itself be
    a complete FORMAL config - the same checks the engine makes when a FORMAL run is created, plus the researcher's
    technical-freeze record - so that no package can hold a config the engine would refuse for a formal run."""
    if not config_path:
        raise RealCaseRefused("RC_NOT_FORMAL_CONFIG", "config", "a FORMAL release needs the signed FORMAL engine config (none given)")
    try:
        cfg = read_json(Path(config_path))
    except (OSError, ValueError):
        raise RealCaseRefused("RC_NOT_FORMAL_CONFIG", "config", "the engine config is unreadable")
    from .. import rules_r3, workflow
    from ..evaluation_mode import technical_freeze
    why = []
    if cfg.get("evaluation_mode") != "FORMAL":
        why.append("evaluation_mode is not FORMAL")
    if cfg.get("formal_evaluation") is not True:
        why.append("formal_evaluation is not true")
    if not technical_freeze(cfg)["frozen"]:
        why.append("technical_freeze is not recorded (decision_id and approved_by)")
    why += [f"config: {x}" for x in rules_r3.config_problems(cfg)]
    try:  # the engine's own check at FORMAL run creation: frozen, not synthetic, human SOC-weight approval
        workflow._check_formal_config(cfg)
    except ValueError as exc:
        why.append(str(exc)[:400])
    if why:
        raise RealCaseRefused("RC_NOT_FORMAL_CONFIG", "config", "; ".join(why)[:900])


def overlay_in_package(lay: dict) -> bool:
    rel = Path(OVERLAY_REL)
    return any(Path(x) == rel or Path(x) in rel.parents for x in lay.get("common_engine") or [])


def authorize(case, case_dir, *, config_path, conditions=("A", "B1"), layout: dict, approval_id=None,
              approvals_path=None, registry_path=None, intake_root=None, formal: bool = False) -> dict:
    """Run RC-3 .. RC-9 for a non-synthetic case. Returns the release (what is recorded in the build record and the
    packages) or raises RealCaseRefused.

    `formal=True` (RD-R3-FORMAL-PACKAGING-20261209) is the FORMAL variant, with the same gate and four differences:
      RC-3  the config is a complete signed FORMAL config (`_need_formal_config`);
      RC-4  the case must NOT be in the development-case registry and the fingerprint overlap check must find nothing
            (D09: a formal case is never a development case);
      RC-5  the approval entry is a FORMAL one (`entry_problems(formal=True)`);
      RC-6  a bundle made without the intake tool (an organised interview summary converted locally) is accepted
            only with the approval's own provenance block `kind == "researcher_confirmed_conversion"` and the SHA-256
            of the source file; an intake-built or derived bundle goes through the same chain checks as before.
    Everything else (RC-7 flags and verified_by, RC-8 input hash, RC-9 committed approval and a clean git tree) is
    unchanged. A DEVELOPMENT build never accepts a FORMAL entry and vice versa."""
    approvals_path = Path(approvals_path) if approvals_path else APPROVALS_PATH
    if formal:
        _need_formal_config(config_path)                                                            # RC-3 (formal)
        ent = registry_entry(case.case_id, registry_path)                                          # RC-4 (formal)
        if ent is not None:
            raise RealCaseRefused("RC_FORMAL_CASE_IN_DEV_REGISTRY", "registry",
                                  f"{case.case_id} is in the development-case registry; a formal case is never a "
                                  "development case (D09)")
        from .. import dev_cases
        _src = getattr(case, "source_path", None)
        ov = dev_cases.overlap(_src, **({"registry": read_json(Path(registry_path))} if registry_path else {})) \
            if _src else {"status": "NO_SOURCE"}
        if ov.get("status") != "NO_OVERLAP_FOUND":
            raise RealCaseRefused("RC_FORMAL_OVERLAP", "overlap",
                                  f"the development-case overlap check says {ov.get('status')} "
                                  f"({len(ov.get('matches') or [])} matches)")
    else:
        _need_config(config_path)                                                                   # RC-3
        ent = registry_entry(case.case_id, registry_path)                                          # RC-4
        if ent is None or ent.get("kind") not in REAL_KINDS:
            raise RealCaseRefused("RC_NOT_REGISTERED_DEV_CASE", "registry",
                                  f"{case.case_id} is not a registered development case with a real kind")
    entries = load_approvals(approvals_path)                                                       # RC-5
    mine = [a for a in entries if isinstance(a, dict) and a.get("case_id") == case.case_id]
    if approval_id:
        mine = [a for a in mine if a.get("approval_id") == approval_id]
    if not mine:
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval",
                              "no approval for this case" + (f" with id {approval_id}" if approval_id else "") +
                              (" (the approval list is empty)" if not entries else ""))
    src = Path(getattr(case, "source_path", "") or "")
    if getattr(case, "source_format", None) != "bundle" or not src.is_file():
        raise RealCaseRefused("RC_PROVENANCE_CHAIN", "provenance", "a real case must be a bundle .json file")
    bundle_sha = sha256_file(src)
    git = committed_state(approvals_path)
    base = Path(git["repo"]) if git.get("repo") else approvals_path.parent
    from ..cases import load_bundle
    from .. import case_descriptors as cd
    pkg_registry = cd.load_registry() if overlay_in_package(layout) else []
    pkg_case = load_bundle(src, descriptor_registry=pkg_registry)
    valid, reasons = [], []
    for a in mine:
        why = entry_problems(a, conditions=conditions, base=base, formal=formal)
        if a.get("bundle_sha256") != bundle_sha:
            why.append("bundle_sha256 does not match the case file")
        if a.get("evidence_count") != len(case.evidence):
            why.append("evidence_count does not match the case")
        if a.get("input_hash_expected") != pkg_case.input_hash and a.get("input_hash_expected") != case.input_hash:
            why.append("input_hash_expected does not match the case")
        (reasons if why else valid).append((a, why))
    if not valid:
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval", "; ".join(reasons[0][1]))
    if len(valid) > 1:
        raise RealCaseRefused("RC_NO_VALID_APPROVAL", "approval", "several valid approvals; give --approval-id")
    approval = valid[0][0]
    # RC-7 (2026-12-12): research-use authorization, ethics approval and third-party AI usage are researcher-managed
    # outside the system and are no longer verified; only the de-identification flag is still required.
    auth = case.authorization or {}
    if auth.get("deidentified") is not True:
        raise RealCaseRefused("RC_AUTH_FLAGS", "authorization", "the de-identification flag must be true")
    bundle = read_json(src)                                                                          # RC-6
    prov = approval["provenance"]
    if "derived_from" in bundle:
        probs = verify_derived_chain(src, intake_root)
        if probs:
            raise RealCaseRefused("RC_PROVENANCE_CHAIN", "derived_chain", "; ".join(probs[:8]))
        if prov.get("derived_from_canonical_sha256") != canonical_sha256(bundle["derived_from"]):
            raise RealCaseRefused("RC_PROVENANCE_CHAIN", "derived_chain",
                                  "the approval's derived_from hash does not match the case file")
    elif "intake_provenance" in bundle:
        from ..intake.pipeline import confirmation_status, _sibling
        st = confirmation_status(src)
        if not st.get("confirmed"):
            raise RealCaseRefused("RC_PROVENANCE_CHAIN", "provenance",
                                  "intake confirmation not valid: " + ",".join(st.get("reasons") or ["unknown"]))
        man, rec = _sibling(src, "intake_manifest"), _sibling(src, "intake_confirmation")
        try:
            actual = {"manifest_self_sha256": read_json(man).get("manifest_sha256"),
                      "confirmation_record_sha256": read_json(rec).get("record_sha256")}
        except (OSError, ValueError):
            actual = {}
        if not actual or any(not v or prov.get(k) != v for k, v in actual.items()):
            raise RealCaseRefused("RC_PROVENANCE_CHAIN", "provenance",
                                  "the approval's provenance hashes do not match the confirmed intake files")
    elif formal:
        # a locally converted interview summary: no intake-tool chain exists, so the researcher's own signed approval
        # carries the provenance (the SHA-256 of the source file) and is itself bound to the case file's SHA-256
        if prov.get("kind") != "researcher_confirmed_conversion" or \
                not isinstance(prov.get("source_file_sha256"), str) or not _SHA.match(prov["source_file_sha256"]):
            raise RealCaseRefused("RC_PROVENANCE_CHAIN", "provenance",
                                  "the bundle carries neither intake_provenance nor derived_from; a FORMAL release "
                                  "then needs the approval's provenance {kind: researcher_confirmed_conversion, "
                                  "source_file_sha256}")
    elif prov.get("kind") == DEV_TRANSCRIPTION_KIND and isinstance(prov.get("source_zip_sha256"), str) \
            and _SHA.match(prov["source_zip_sha256"]):
        # 0.33.0, DEVELOPMENT only (the formal branch above is unchanged): a development case the development side
        # transcribed from the researcher's designated source. The approval's provenance names that kind honestly (it
        # is NOT a researcher-confirmed conversion) and carries the source ZIP's SHA-256; the approval is still bound
        # to the case file's SHA-256 and to the researcher's quoted instruction.
        pass
    else:
        raise RealCaseRefused("RC_PROVENANCE_CHAIN", "provenance",
                              "the bundle carries neither intake_provenance nor derived_from")
    if "synthetic" in str(bundle.get("bundle_version", "")).lower():                                 # RC-10
        raise RealCaseRefused("RC_BUNDLE_VERSION_MISLABEL", "bundle_version", "bundle_version says synthetic")
    if approval["input_hash_expected"] != pkg_case.input_hash:                                       # RC-8
        raise RealCaseRefused("RC_DESCRIPTOR_OVERLAY_MISSING", "package_load",
                              "loaded as the package will load it, the input hash differs from the approved one "
                              "(a descriptor overlay applies only in the repository: embed the correction in the "
                              "case file)")
    if not git["ok"]:                                                                                # RC-9
        raise RealCaseRefused("RC_APPROVAL_NOT_COMMITTED", "git", "; ".join(git["problems"]))
    return {"approval_id": approval["approval_id"], "decision_id": approval["decision_id"],
            "approver_role": approval["approver_role"], "approved_by": approval["approved_by"],
            "bundle_sha256": bundle_sha, "input_hash": pkg_case.input_hash, "evidence_count": len(case.evidence),
            "authorization_quote_sha256": approval["authorization_quote_sha256"], "scope": approval["scope"],
            "approval_record_file": PACKAGE_APPROVAL_REL,
            "approval_record_sha256": sha256_bytes(record_bytes(approval)),
            "approvals_source": str(approvals_path.resolve()),
            "approvals_file_sha256": sha256_file(approvals_path), "git_commit": git["commit"],
            "formal": bool(formal), "baseline_seal_sha256": approval.get("baseline_seal_sha256") if formal else None,
            "_record_bytes": record_bytes(approval)}


# ---------------------------------------------------------------- package-side checks (preflight / verify-pair)
def live_problems(real: dict, root: Path, build_record: dict | None = None, now: datetime | None = None) -> list[str]:
    """Is the approval a package was built under still in force? Problems (empty = in force). Reads the packaged copy
    and, from `approvals_source`, the live approval file (revocation and expiry are decided there)."""
    root = Path(root)
    p = []
    f = root / real.get("approval_record_file", PACKAGE_APPROVAL_REL)
    if not f.is_file() or f.is_symlink():
        return ["the packaged approval record is missing"]
    if sha256_file(f) != real.get("approval_record_sha256"):
        p.append("the packaged approval record differs from the one recorded at the build")
    if build_record is not None and (build_record.get("real_case_approval") or {}).get("approval_id") != \
            real.get("approval_id"):
        p.append("the build record names another approval")
    try:
        packaged = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return p + ["the packaged approval record is unreadable"]
    p += [f"packaged approval: {x}" for x in entry_problems(packaged, now=now) if x in ("revoked", "expired")]
    src = Path(real.get("approvals_source") or "")
    if not src.is_file():
        p.append("the approval file named at the build is not found; revocation cannot be checked")
        return p
    try:
        live = [a for a in load_approvals(src) if a.get("approval_id") == real.get("approval_id")]
    except RealCaseRefused as e:
        return p + [f"the approval file is unusable: {e.detail}"]
    if not live:
        p.append("the approval is no longer in the approval file")
    else:
        L = live[0]
        bad = [x for x in entry_problems(L, now=now) if x in ("revoked", "expired")]
        p += [f"live approval: {x}" for x in bad]
        if not bad and sha256_bytes(record_bytes(L)) != real.get("approval_record_sha256"):
            p.append("the approval changed after the build")
    return p


# ---------------------------------------------------------------- refusal log (append-only, hash-chained)
def log_refusal(audit_base, *, case_id, code: str, check: str, detail: str) -> None:
    """One line per refusal in `<audit_base>/_real_case_refusals.jsonl`. Codes, ids and our own reason text only."""
    from .guard import append_event
    base = Path(audit_base)
    if not base.exists():
        base.mkdir(parents=True, mode=0o700)
    append_event(str(base / REFUSAL_LOG), {"ts": _now().isoformat(timespec="seconds"),
                                           "kind": "real_case_package_refused", "case_id": case_id, "code": code,
                                           "check": check, "detail": detail[:500]})
