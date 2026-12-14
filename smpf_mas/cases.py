"""Case loading: pilot-case folders (07) and standardized eight-module bundles (00).

A CaseInput holds only *input data* (evidence, contexts, clues, importance
records, proposed weights, authorization). Agent outputs stored next to a pilot
case (structured_needs.json, qfd_requirements.json, ...) are not inputs; they are
served to agents by a FileBackend so that their provenance stays explicit.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import case_descriptors as cd
from . import evidence as ev
from .schema import validate_named
from .util import read_json, sha256_obj

LEGACY_BUNDLE_FIELDS = ("quality_review",)  # v0.8 sufficiency remnants; ignored (v0.9 removed G0)


class CaseLoadError(ValueError):
    pass


@dataclass
class CaseInput:
    case_id: str
    case_type: str  # "synthetic" | "real"
    title: str
    source_format: str  # "pilot_folder" | "bundle"
    source_path: str
    evidence: list = field(default_factory=list)
    contexts: list = field(default_factory=list)
    need_clues: list = field(default_factory=list)
    importance_records: list = field(default_factory=list)
    proposed_weights: dict = field(default_factory=dict)  # proposals only; never treated as approved
    authorization: dict = field(default_factory=dict)
    load_notes: list = field(default_factory=list)
    fixture_dir: str | None = None
    # engine 0.21.0 (C-1b, simulated checklist fill): the researcher's pre-registered core-need criteria, the same list
    # for A and B1; [] = none registered (then the field stays out of the input hash, so earlier cases keep theirs).
    # C-1b user-confirmed in RD-R3-CONFIRM-20261201.
    core_need_criteria: list = field(default_factory=list)
    # engine 0.32.0 (R5 common structured input, researcher's decision of 2026-12-14): the research team's case
    # background, extracted once from the original form (research purpose, subjects, method, execution), the same
    # field names and verbatim text for A and B1. Context for understanding the situation only, never evidence;
    # {} = none registered (then the field stays out of the input hash, so earlier cases keep theirs).
    case_background: dict = field(default_factory=dict)

    def input_payload(self) -> dict:
        d = asdict(self)
        for k in ("source_path", "fixture_dir", "load_notes"):
            d.pop(k)
        if not d.get("core_need_criteria"):
            d.pop("core_need_criteria", None)
        if not d.get("case_background"):
            d.pop("case_background", None)
        return d

    @property
    def input_hash(self) -> str:
        return sha256_obj(self.input_payload())

    def evidence_by_id(self) -> dict:
        return {e["evidence_id"]: e for e in self.evidence}


def _check_evidence(items: list, case_id: str) -> list[str]:
    errors, seen = [], set()
    for it in items:
        if it["case_id"] != case_id:
            errors.append(f"{it['evidence_id']}: case_id {it['case_id']} != {case_id}")
        if it["evidence_id"] in seen:
            errors.append(f"duplicate evidence_id {it['evidence_id']}")
        seen.add(it["evidence_id"])
        errors += [f"{it['evidence_id']}: {e}" for e in ev.validate_item(it)]
    return errors


def load_pilot_case(folder: Path) -> CaseInput:
    folder = Path(folder)
    cfg = read_json(folder / "run_config.json")
    records = read_json(folder / "evidence.json")
    case_id = cfg["case_id"]
    for r in records:
        errs = validate_named("evidence_record", r)
        if errs:
            raise CaseLoadError(f"{folder}/evidence.json {r.get('evidence_id')}: {errs}")
    items = [ev.from_evidence_record(r) for r in records]
    errs = _check_evidence(items, case_id)
    if errs:
        raise CaseLoadError("; ".join(errs))
    synthetic = cfg.get("type") == "SYNTHETIC_ENGINEERING_ONLY"
    notes = []
    importance = []
    needs_path = folder / "structured_needs.json"
    if needs_path.exists():
        for n in read_json(needs_path):
            if n.get("importance") is not None:
                importance.append({
                    "need_id": n["need_id"], "score": n["importance"],
                    "source_or_protocol": "synthetic fixture value in structured_needs.json (engineering test only)"
                    if synthetic else "importance field in structured_needs.json",
                    "provenance": "synthetic_fixture" if synthetic else "existing_rating",
                    "rater_role": None, "rated_at": None})
        notes.append("importance records taken from structured_needs.json 'importance' field")
    if synthetic:
        authorization = {"deidentified": True, "research_use_approved": True,
                         "external_ai_processing_approved": True,
                         "verified_by": "synthetic fixture: contains no real participant data",
                         "verified_at": None}
        notes.append("synthetic case: authorization flags reflect absence of real participant data "
                     "(engineering tests may use Claude Code subagents); real cases need researcher-confirmed flags")
    else:
        auth = cfg.get("authorization")
        if not auth:
            raise CaseLoadError("non-synthetic pilot case needs an explicit authorization block in run_config.json")
        authorization = auth
    proposed = {k: cfg[k] for k in ("soc_weights", "integration_weights") if k in cfg}
    if proposed:
        notes.append("run_config weights loaded as PROPOSALS; a recorded approval is still required (G3/G4)")
    for rec in importance:
        e = validate_named("importance_record", rec)
        if e:
            raise CaseLoadError(f"importance {rec['need_id']}: {e}")
    criteria = core_need_criteria(cfg.get("core_need_criteria"), folder / "run_config.json")  # 0.21.0 (C-1b)
    return CaseInput(case_id=case_id, case_type="synthetic" if synthetic else "real",
                     title=cfg.get("scenario", case_id), source_format="pilot_folder", core_need_criteria=criteria,
                     source_path=str(folder), evidence=items, contexts=[], need_clues=[],
                     importance_records=importance, proposed_weights=proposed,
                     authorization=authorization, load_notes=notes, fixture_dir=str(folder))


def load_bundle(path: Path, descriptor_registry=None) -> CaseInput:
    """`descriptor_registry`: None = configs/case_descriptor_corrections.v1.json; [] = apply nothing (tests, audits)."""
    path = Path(path)
    bundle = read_json(path)
    errs = validate_named("standardized_research_bundle", bundle)
    if errs:
        raise CaseLoadError(f"{path}: {errs}")
    case_id = bundle["case_id"]
    notes = []
    for f in LEGACY_BUNDLE_FIELDS:
        if f in bundle:
            notes.append(f"ignored legacy field '{f}' (v0.8 sufficiency review; no pre-intake gate in v0.9+)")
    sources = {s.get("source_id"): s for s in (bundle.get("methods_sources") or {}).get("sources", [])}
    items = [ev.from_bundle_evidence(e, case_id, sources) for e in bundle["original_evidence"]]
    errs = _check_evidence(items, case_id)
    if errs:
        raise CaseLoadError("; ".join(errs))
    known = {e["evidence_id"] for e in items}
    for clue in bundle.get("pain_points_need_clues", []):
        missing = [x for x in clue.get("evidence_ids", []) if x not in known]
        if missing:
            notes.append(f"need clue {clue.get('clue_id')} cites evidence not in bundle: {missing}")
    importance = []
    protocol = (bundle.get("need_importance") or {}).get("assessment_protocol")
    synthetic = "synthetic" in str(bundle.get("bundle_version", "")).lower()
    for r in (bundle.get("need_importance") or {}).get("records", []):
        rec = {"need_id": r["need_id"], "score": r["score"],
               "source_or_protocol": r.get("source_or_protocol") or protocol or "unspecified",
               "provenance": "synthetic_fixture" if synthetic else "existing_rating",
               "rater_role": r.get("rater_role"), "rated_at": r.get("rated_at")}
        e = validate_named("importance_record", rec)
        if e:
            raise CaseLoadError(f"importance {r.get('need_id')}: {e}")
        importance.append(rec)
    auth = dict(bundle["integrity_authorization"])
    title = (bundle.get("background_scope") or {}).get("topic") or case_id
    contexts = list(bundle.get("contexts_behaviors", []))
    try:  # ENG-RC-LABEL-20261123: registered, hash-bound corrections of the two descriptive fields agents see
        registry = cd.load_registry() if descriptor_registry is None else descriptor_registry
        if registry:
            title, contexts, cnotes = cd.apply(case_id, cd.file_sha256(path), title, contexts, registry)
            notes += cnotes
    except cd.DescriptorCorrectionError as exc:
        raise CaseLoadError(f"{path}: descriptor correction refused: {exc}") from exc
    criteria = core_need_criteria((bundle.get("background_scope") or {}).get("core_need_criteria"), path)
    background = case_background((bundle.get("background_scope") or {}).get("case_background"), path)
    return CaseInput(case_id=case_id, case_type="synthetic" if synthetic else "real",
                     title=title, core_need_criteria=criteria, case_background=background,
                     source_format="bundle", source_path=str(path), evidence=items,
                     contexts=contexts,
                     need_clues=list(bundle.get("pain_points_need_clues", [])),
                     importance_records=importance, proposed_weights={},
                     authorization=auth, load_notes=notes, fixture_dir=None)


def core_need_criteria(raw, path) -> list:
    """C-1b (engine 0.21.0): `background_scope.core_need_criteria` = [{criterion_id, statement, ...}] registered by the
    researcher before the run (both conditions get the same list). Absent = none registered."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise CaseLoadError(f"{path}: background_scope.core_need_criteria must be a list")
    out, seen = [], set()
    for i, c in enumerate(raw):
        cid = c.get("criterion_id") if isinstance(c, dict) else None
        if not isinstance(cid, str) or not cid.strip() or not str(c.get("statement") or "").strip() or cid in seen:
            raise CaseLoadError(f"{path}: core_need_criteria[{i}] needs a unique criterion_id and a statement")
        seen.add(cid)
        out.append(dict(c))
    return out


CASE_BACKGROUND_SCHEMA = "smpf-case-background/1"


def case_background(raw, path) -> dict:
    """Engine 0.32.0 (R5): `background_scope.case_background` = {schema, use, source, fields:[{field_name, text}]},
    extracted once from the research team's form and registered in the bundle, so that A and B1 read the same field
    names and the same verbatim text. `use` must say it is context only (never evidence). Absent = none registered."""
    if raw is None:
        return {}
    bad = lambda why: CaseLoadError(f"{path}: background_scope.case_background {why}")  # noqa: E731
    if not isinstance(raw, dict) or raw.get("schema") != CASE_BACKGROUND_SCHEMA:
        raise bad(f"must be an object with schema {CASE_BACKGROUND_SCHEMA}")
    if raw.get("use") != "context_only_not_evidence":
        raise bad("use must be 'context_only_not_evidence'")
    src = raw.get("source")
    if not isinstance(src, dict) or not str(src.get("file_sha256") or "").strip():
        raise bad("needs source.file_sha256 (the original form file)")
    fields = raw.get("fields")
    if not isinstance(fields, list) or not fields:
        raise bad("needs a non-empty fields list")
    seen = set()
    for i, f in enumerate(fields):
        name = f.get("field_name") if isinstance(f, dict) else None
        text = f.get("text") if isinstance(f, dict) else None
        if not isinstance(name, str) or not name.strip() or not isinstance(text, str) or not text.strip() \
                or name in seen or set(f) != {"field_name", "text"}:
            raise bad(f"fields[{i}] needs a unique field_name and a non-empty text, and nothing else")
        seen.add(name)
    return dict(raw)


def load_case(path) -> CaseInput:
    p = Path(path)
    if p.is_dir() and (p / "run_config.json").exists():
        return load_pilot_case(p)
    if p.is_file() and p.suffix == ".json":
        return load_bundle(p)
    raise CaseLoadError(f"{p}: expected a pilot-case folder with run_config.json or a bundle .json")
