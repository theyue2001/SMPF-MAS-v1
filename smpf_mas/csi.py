"""Consolidated System Improvement rules (CSI-0.1-20261118; engine 0.8.0). Deterministic checks only.

Source: the researcher's consolidated instruction of 2026-11-18 ("SMPF–MAS v0.10.7 — Consolidated System
Improvement and Verification", P0/P1/P2). Opt-in per run: experiment config `csi_rules: "CSI-0.1-20261118"`
(handbook v0.10.7 runs only), stored in run.json when the run is created and never changed during the run.
Runs without it (every run created before engine 0.8.0) behave exactly as before.

Status: DEVELOPMENT-TRIAL implementation of the researcher's instruction. Not ratified as a formal rule set and
not empirically validated. Nothing here changes a formula (QFD h_j, Min–Max, SOC (x−1)/6, Step 12 / 13), an
agent, a stage or a gate; no numeric quality threshold is introduced. Every check states a structural fact:
an ID exists or not, a set equals another, a quoted string occurs in the case evidence or not, one record is
older than another.

Issue codes (each mapped to an existing G1 / G2 major item by rules_v0107.gate_item):
  QUOTE_NOT_IN_EVIDENCE           P0-3  a quoted span attributed to evidence occurs in no case evidence text
  QUOTE_SOURCE_MISATTRIBUTED      P0-3  the quoted span occurs in case evidence, but not in the cited items
  QUOTE_UNATTRIBUTED_NOT_FOUND    P0-3  (info) an unattributed quoted span is not in the case evidence
  UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE  P1-2  support_type direct, but no participant-primary evidence
  DR_REFERENCE_INVALID            P0-6  a DR names a DR / UR that is excluded or not in the case (not waivable)
  DR_DEPENDS_ON_INVALID           P0-6  structured depends_on names an inactive or unknown DR (not waivable)
  (G2 report summary `dr_change_impact`) P0-5  what a DR exclusion changed (URs, h range, Min–Max anchors)
  COVERAGE_RECHECK_REQUIRED       P0-5  a UR lost part of its supporting DRs: its claimed status must be re-judged
  UR_UNADDRESSED_AFTER_DR_CHANGE  P0-5  no active DR has r > 0 to the UR after a DR change
  RELATION_EVIDENCE_NOT_FROM_UR   P1-1  a relation reason cites none of the UR's own evidence
  SPEC_VALUE_WITHOUT_BASIS        P1-3  a specification value with no evidence and no source that can carry it
  DR_RELATION_PROFILE_DUPLICATE   P1-3  (info) two DRs have identical positive relation profiles
  DR_NO_PRIMARY_RESPONSE          P1-3  (info) no UR has r >= 7 to the DR: a proposed design solution
  DR_TYPE_MISSING                 P1-12 a dr_details entry has no dr_type
  IMPORTANCE_ANCHOR_MISMATCH      P1-5  rubric_anchor differs from candidate_score
  IMPORTANCE_STALE_AFTER_MERGE    P1-5  a k candidate predates the UR's last merge / revision
  SOC_RATIONALE_INCOMPLETE        P1-7  a rated dimension has no mechanism / rationale record
  SOC_ABSTAIN_DIAGNOSIS_MISSING   P0-4  an abstained dimension has no diagnosis (missing evidence / reasoning /
                                        evaluation limitation)
"""
from __future__ import annotations

import re
import unicodedata

CSI_VERSION = "CSI-0.1-20261118"
DECISION_ID = "RD-CSI-20261118"
STATUS = "development_trial_implementation_not_ratified"
SOURCE = ("Researcher instruction 2026-11-18 'SMPF–MAS v0.10.7 — Consolidated System Improvement and Verification' "
          "(P0 input fidelity / P1 evidence & assessment quality / P2 robustness & reporting)")

PROVENANCE_CLASSES = ("participant_primary", "research_team_synthesis", "ai_derived", "unspecified")
PROVENANCE_ZH = {"participant_primary": "受訪者原始證據", "research_team_synthesis": "研究團隊綜整",
                 "ai_derived": "AI 推論（代理產出）", "unspecified": "未標示類型"}
PRIMARY_TYPES = ("quote", "observation", "survey_response")
FORM_SOURCE_ID = "FORM"

DR_TYPES = ("design_solution", "cross_functional_requirement", "project_constraint")
DR_TYPE_ZH = {"design_solution": "設計解方", "cross_functional_requirement": "跨功能要求",
              "project_constraint": "專案限制", None: "未標示"}
ABSTAIN_REASONS = ("missing_evidence", "inadequate_reasoning", "evaluation_limitation")
ABSTAIN_REASON_ZH = {"missing_evidence": "證據不足", "inadequate_reasoning": "推理不足",
                     "evaluation_limitation": "評估本身的限制"}
SOC_BASIS = ("participant_statement", "use_context_goal", "design_mechanism")
G3_EXCLUSION_BASES = ("design_scope", "project_constraint", "duplicate_or_invalid")
G3_EXCLUSION_BASIS_ZH = {"design_scope": "設計範圍外", "project_constraint": "專案限制",
                         "duplicate_or_invalid": "重複或無效的 DR"}

# Codes a person can never `accept` (P0-7: critical evidence and dependency errors cannot be silently waived)
NON_WAIVABLE_CODES = frozenset({
    "QUOTE_NOT_IN_EVIDENCE", "DR_REFERENCE_INVALID", "DR_DEPENDS_ON_INVALID", "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE",
    "IMPORTANCE_ANCHOR_MISMATCH", "IMPORTANCE_STALE_AFTER_MERGE", "SOC_ABSTAIN_DIAGNOSIS_MISSING",
    "SOC_RATIONALE_INCOMPLETE", "EVIDENCE_NOT_FOUND", "EVIDENCE_NOT_AUTHORIZED",
    # dependency / traceability facts that the v0.5.2 trace checks report: under CSI never waivable when escalated
    "TRACE_TEXT_REFERENCES_INACTIVE_ID"})

ISSUE_CODES = (
    "QUOTE_NOT_IN_EVIDENCE", "QUOTE_SOURCE_MISATTRIBUTED", "QUOTE_UNATTRIBUTED_NOT_FOUND",
    "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE", "DR_REFERENCE_INVALID",
    "DR_DEPENDS_ON_INVALID", "COVERAGE_RECHECK_REQUIRED", "UR_UNADDRESSED_AFTER_DR_CHANGE",
    "RELATION_EVIDENCE_NOT_FROM_UR", "SPEC_VALUE_WITHOUT_BASIS", "DR_RELATION_PROFILE_DUPLICATE",
    "DR_NO_PRIMARY_RESPONSE", "DR_TYPE_MISSING", "IMPORTANCE_ANCHOR_MISMATCH", "IMPORTANCE_STALE_AFTER_MERGE",
    "SOC_RATIONALE_INCOMPLETE", "SOC_ABSTAIN_DIAGNOSIS_MISSING")

# G1 / G2 major item of each CSI code (presentation; rules_v0107.gate_item consults this)
GATE_ITEM = {
    "G1": {"QUOTE_NOT_IN_EVIDENCE": "G1-01", "QUOTE_SOURCE_MISATTRIBUTED": "G1-01",
           "QUOTE_UNATTRIBUTED_NOT_FOUND": "G1-01", "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE": "G1-01"},
    "G2": {"QUOTE_NOT_IN_EVIDENCE": "G2-03", "QUOTE_SOURCE_MISATTRIBUTED": "G2-03",
           "QUOTE_UNATTRIBUTED_NOT_FOUND": "G2-03", "DR_REFERENCE_INVALID": "G2-02", "DR_DEPENDS_ON_INVALID": "G2-02",
           "COVERAGE_RECHECK_REQUIRED": "G2-03", "UR_UNADDRESSED_AFTER_DR_CHANGE": "G2-03",
           "RELATION_EVIDENCE_NOT_FROM_UR": "G2-03", "SPEC_VALUE_WITHOUT_BASIS": "G2-02",
           "DR_RELATION_PROFILE_DUPLICATE": "G2-02", "DR_NO_PRIMARY_RESPONSE": "G2-02", "DR_TYPE_MISSING": "G2-02",
           "IMPORTANCE_ANCHOR_MISMATCH": "G2-01", "IMPORTANCE_STALE_AFTER_MERGE": "G2-01"},
}

# fields that are design copy (DR wording a designer writes), not claims about what participants said
DESIGN_COPY_KEYS = frozenset({"requirement_text", "core_name", "design_objective", "trigger_context", "system_behavior",
                              "observable_result", "verification", "text", "item", "value"})
QUOTE_RE = re.compile(r"「([^「」]{1,400})」|“([^“”]{1,400})”|『([^『』]{1,400})』")
REF_RE = re.compile(r"(?<![A-Za-z0-9])((?:DR|UR)\d{2,})(?![0-9])")
ADJACENT = 24  # characters around a quote searched for an evidence-ID mention (a text layout window, not a threshold
#               on research data)
_PUNCT = re.compile(r"[\s\W_]+", flags=re.UNICODE)

# ----------------------------------------------------------------- rule amendment CSI-0.2 (draft, 2026-11-20)
# A PROPOSED, versioned amendment (docs/RULE_AMENDMENT_CSI02_20261120.md). Opt-in per run / sandbox through the
# experiment config key `rule_amendment`; every run without it keeps the CSI-0.1 behaviour byte for byte.
AMENDMENT_ID = "CSI-0.2-DRAFT-20261120"
AMENDMENT_LABEL = "AMD-0.2"                    # suffix of the packet rules label
AMENDMENT_PACKET_LABEL = "CSI-0.2-DRAFT"       # the only form that goes into task inputs (no 8-digit run, see transfer guard)
AMENDMENT_STATUS = "proposed_not_ratified"
ATTR_PROXIMITY, ATTR_EVIDENCE = "proximity", "evidence_aware"
STRONG_LINK_MIN = 5       # R-E: a QFD link supplies goal evidence for meaningfulness only from this strength up
SENTENCE_END = "。！？!?；;\n"
_GAP = re.compile(r"^[\s、，,/及和與()（）\[\]【】：:]*$")          # between the IDs of one citation group
_ADJACENT_TAIL = re.compile(r"^[\s：:()（）\[\]【】]*$")                  # between a citation and its quotation


def amendment_on(config: dict | None) -> bool:
    return (config or {}).get("rule_amendment") == AMENDMENT_ID


def attribution_mode(config: dict | None) -> str:
    """R-A: how a quoted span is tied to an evidence ID. CSI-0.1 runs keep the proximity window. Handbook v0.10.8
    (RD-V0108-20261121) uses the evidence-aware attribution by default: the six DEV2 quote-to-ID findings were verified
    against the interview evidence as proximity-window false positives (attribution_audit.py)."""
    if amendment_on(config) or (config or {}).get("handbook_rules") == "v0.10.8":
        return ATTR_EVIDENCE
    return ATTR_PROXIMITY


def _id_chain(segment: str, rx, aliases: dict) -> list:
    """The group of evidence-ID mentions that ends `segment` ONLY IF nothing but whitespace, a colon or a bracket
    follows it (the ID stands directly in front of the quotation: 'S10-0024「…」', '（E1）「…」'). IDs of one group are
    joined by separators ('、' ',' brackets). Anything else between the ID and the quote ('E1 說「…」', '（E1）與「…」',
    '（E1）、「…」') means the ID is not a claim about this quote. Returns full evidence IDs in reading order."""
    ms = list(rx.finditer(segment))
    if not ms or not _ADJACENT_TAIL.match(segment[ms[-1].end():]):
        return []
    grp, first = [ms[-1]], ms[-1]
    for mm in reversed(ms[:-1]):
        if _GAP.match(segment[mm.end():first.start()]):
            grp.insert(0, mm)
            first = mm
        else:
            break
    return [aliases[m.group(1)] for m in grp]


def attributed_ids(node: str, start: int, end: int, rx, aliases: dict) -> list:
    """R-A, evidence-aware attribution of the quote node[start:end] (no character window). Two tiers:
    (1) an evidence-ID group standing DIRECTLY in front of the quotation is an explicit claim ('S10-0024「…」'): the
        quotation must occur in it, else it is misattributed (a swap such as 'E1「a」，E2「b」' is caught);
    (2) every other way of writing a citation ('P08 說「…」（E1）', '「…」（E1、E2）', 'E1 說「…」', several quotes sharing
        one group, '（E1）與「…」（E2）') is read at the sentence: the quotation is attributed when it occurs in any evidence
        item cited in its own sentence (sentence = up to 。！？；; or a line break). A neighbouring sentence's ID is never
        taken. Returns the IDs the caller compares with the items that contain the quotation; [] when there is none (the
        caller then falls back to the CSI-0.1 window)."""
    if rx is None:
        return []
    head = node[max(0, start - 400):start]
    cut = max((head.rfind(c) for c in SENTENCE_END), default=-1)
    head_sentence = head[cut + 1:]
    direct = _id_chain(head_sentence, rx, aliases)
    if direct:
        return sorted(set(direct))
    tail = node[end:end + 600]
    stop = min((i for i in (tail.find(c) for c in SENTENCE_END) if i >= 0), default=len(tail))
    ids = {aliases[m.group(1)] for m in rx.finditer(head_sentence + "\x00" + tail[:stop])}
    return sorted(ids)


def is_csi(config: dict | None) -> bool:
    return (config or {}).get("csi_rules") == CSI_VERSION


def packet_rules(config: dict | None) -> str:
    """The label of `_packet_rules_base`, plus `+IND1` for a run with independent participant ratings (engine 0.31.0;
    packets of every other run stay byte-identical)."""
    label = _packet_rules_base(config)
    from .rating_input import is_independent
    label = f"{label}+IND1" if is_independent(config) else label
    from . import r3_count_cap  # engine 0.35.0: a run with the shared count cap adds +CAP1 (hard 10 / 20 at generation)
    label = f"{label}+CAP1" if r3_count_cap.enabled_tag(config) else label
    from . import r3_need_rule  # engine 0.41.0: a COV1 config adds +COV1 (coverage check instead of a core judgement)
    label = f"{label}+COV1" if r3_need_rule.enabled_tag(config) else label
    from . import r3_idstab  # engine 0.44.0: an IDS1 config adds +IDS1 (UR / DR identifier stability; both conditions)
    label = f"{label}+IDS1" if r3_idstab.enabled_tag(config) else label
    from . import r3_b1_general  # engine 0.39.1: a B1-GEN2 config adds +GEN2 (evidence-contradiction terms; B1 prompts only)
    label = f"{label}+GEN2" if r3_b1_general.enabled_tag(config) else label
    label = f"{label}+GEN4" if r3_b1_general.enabled_tag4(config) else label
    from . import r3_qfd_rule  # engine 0.42.0: a QFD1 config adds +QFD1 (stage-2 uncertainty / zero / assumption / DR-limit rule)
    label = f"{label}+QFD1" if r3_qfd_rule.enabled_tag(config) else label
    label = f"{label}+GEN5" if r3_b1_general.enabled_tag5(config) else label
    label = f"{label}+GEN6" if r3_b1_general.enabled_tag6(config) else label  # engine 0.43.0: B1-GEN6 stable UR ids / user differences
    return f"{label}+GEN7" if r3_b1_general.enabled_tag7(config) else label  # engine 0.44.0: B1-GEN7 conflict levels / context re-execution


def _packet_rules_base(config: dict | None) -> str:
    """Rule-set label carried by a task packet: 'v0.10' / 'v0.10.7' as before, 'v0.10.7+CSI-0.1-20261118' for a
    CSI run (so packets of earlier runs stay byte-identical)."""
    from .rules_v0107 import rules_of
    base = rules_of(config)
    label = f"{base}+{CSI_VERSION}" if is_csi(config) else base
    label = f"{label}+{AMENDMENT_LABEL}" if is_csi(config) and amendment_on(config) else label
    label = f"{label}+R-v0.10.10" if (config or {}).get("rules_overlay") == "v0.10.10" else label  # engine 0.12.0
    from . import rules_r3
    from . import r3_gov
    label = f"{label}+R3" if rules_r3.is_r3(config) else label  # engine 0.17.0 (R3 B5): R3 method audit fields
    if rules_r3.is_r3(config) and r3_gov.is_v1(config):  # engine 0.26.0; 0.27.0: +GOV2; 0.29.0: v3 adds +GOV3
        from .r3_v2 import is_v2
        from .r3_v3 import is_v3
        if is_v3(config):  # ENG-S2-01 (engine version set at integration): the opt-in governed revision_log channel adds +RLOG1
            from .r3_revlog import enabled as rlog1
            return f"{label}+GOV1+GOV2+GOV3+RLOG1" if rlog1(config) else f"{label}+GOV1+GOV2+GOV3"
        return f"{label}+GOV1+GOV2" if is_v2(config) else f"{label}+GOV1"
    return label


def packet_is_csi(rules_version: str | None) -> bool:
    return bool(rules_version) and ("+" + CSI_VERSION) in rules_version


def packet_is_amended(rules_version: str | None) -> bool:
    return bool(rules_version) and ("+" + AMENDMENT_LABEL) in rules_version


STAGE3_KEYS = ("dimension_rationales", "abstain_diagnoses")
DR_DETAIL_CSI_KEYS = ("dr_type", "depends_on", "design_assumptions")


# ----------------------------------------------------------------- P0-2 provenance
def provenance_class(item: dict | None) -> str:
    """participant_primary / research_team_synthesis / unspecified for an evidence item. AI-derived text never
    enters the evidence store, so 'ai_derived' only labels agent outputs (never an evidence item)."""
    if not isinstance(item, dict):
        return "unspecified"
    et = item.get("evidence_type")
    if et == "researcher_inference" or item.get("source_id") == FORM_SOURCE_ID:
        return "research_team_synthesis"
    if et in PRIMARY_TYPES:
        return "participant_primary"
    return "unspecified"


def need_clue_evidence(case_id: str, need_clues: list, existing_ids: set) -> list:
    """P0-1/P0-2: the form's research-team need clues as citable evidence items, labelled research-team synthesis
    (evidence_type researcher_inference, source FORM). Text is the clue as the research team submitted it; nothing
    is added or rephrased. The participant evidence a clue cites stays where it is (listed in source_locator)."""
    out = []
    for i, c in enumerate(need_clues or []):
        if not isinstance(c, dict) or not (c.get("text") or "").strip():
            continue
        cid = str(c.get("clue_id") or f"C{i + 1:02d}")
        eid = re.sub(r"[^0-9A-Za-z_-]", "_", f"E-FORM-{cid}")
        if eid in existing_ids:
            continue
        cites = [x for x in c.get("evidence_ids") or [] if isinstance(x, str)]
        out.append({"evidence_id": eid, "case_id": case_id, "source_id": FORM_SOURCE_ID, "source_type": "other",
                     "evidence_type": "researcher_inference", "participant_id": None,
                     "context_id": c.get("context_id"), "text": c["text"].strip(),
                     "source_locator": f"FORM:preliminary_findings.need_clues[{i}]"
                                       + (f" (cites {', '.join(cites)})" if cites else ""),
                     "consent_status": "approved_for_processing", "status": "ready", "pii_flags": []})
    return out


# ----------------------------------------------------------------- P0-3 quotations
def _norm(text: str) -> str:
    return _PUNCT.sub("", unicodedata.normalize("NFKC", text or "")).lower()


def evidence_aliases(evidence: dict) -> dict:
    """Short ID forms an agent uses in prose (e.g. 'S10-0024' for 'E-SRC-INT-S10-0024') -> full evidence ID.
    An alias is kept only when it is unique in the case."""
    seen: dict = {}
    for eid in evidence:
        parts = eid.split("-")
        cands = {eid}
        for k in range(1, len(parts)):
            tail = "-".join(parts[k:])
            if "-" in tail:
                cands.add(tail)
        for a in cands:
            seen.setdefault(a, set()).add(eid)
    return {a: next(iter(ids)) for a, ids in seen.items() if len(ids) == 1}


def _alias_re(aliases: dict):
    """One regex over every alias, longest first, bounded so that 'E1' never matches inside 'E12' or 'XE1'."""
    if not aliases:
        return None
    alt = "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
    return re.compile(rf"(?<![A-Za-z0-9_-])({alt})(?![A-Za-z0-9_])")


def _mentioned_ids(text: str, aliases: dict, rx=None) -> list:
    rx = rx if rx is not None else _alias_re(aliases)
    if rx is None:
        return []
    return sorted({aliases[t] for t in rx.findall(text or "")})


def _split_span(span: str) -> list:
    parts = re.split(r"…+|\.\.\.+|⋯+", span)
    return [p for p in (_norm(x) for x in parts) if len(p) >= 2]


INTERNAL_TEXT_KEYS = ("text", "requirement_text", "core_name")


def internal_texts(*payloads) -> list:
    """The system's own wording (UR / candidate texts, DR texts and core names) in the given outputs: a quoted span
    that repeats it refers to a UR or DR, not to a participant."""
    out = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in INTERNAL_TEXT_KEYS and isinstance(v, str):
                    out.append(_norm(v))
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    for p in payloads:
        walk(p)
    return [x for x in out if x]


def quote_findings(payload, evidence: dict, *, skip_keys=DESIGN_COPY_KEYS, internal=None,
                   attribution: str = ATTR_PROXIMITY) -> list:
    """Every quoted span in an agent output's prose fields, checked against the case evidence texts.

    A span next to an evidence-ID mention (within ADJACENT characters) is attributed: it must occur in one of the
    mentioned items (else QUOTE_SOURCE_MISATTRIBUTED when it occurs elsewhere, QUOTE_NOT_IN_EVIDENCE when it
    occurs nowhere). An unattributed span is checked against the enclosing record's evidence_ids and then the
    whole case; when it occurs nowhere it is recorded as QUOTE_UNATTRIBUTED_NOT_FOUND (info: it may be design
    copy or a label). Returns [(code, subject, message, evidence_ids, content)]."""
    aliases = evidence_aliases(evidence)
    rx = _alias_re(aliases)
    norm_ev = {eid: _norm(e.get("text")) for eid, e in evidence.items()}
    own = internal_texts(payload) + list(internal or [])
    out = []

    def where(span_parts):
        return [eid for eid, t in norm_ev.items() if all(p in t for p in span_parts)]

    def visit(node, path, record_ids, subject):
        if isinstance(node, dict):
            ids = [x for x in node.get("evidence_ids") or [] if isinstance(x, str)] or record_ids
            subj = (node.get("need_id") or node.get("requirement_id") or node.get("candidate_id")
                    or node.get("context_id") or subject)
            if node.get("requirement_id") and node.get("need_id"):
                subj = f"{node['requirement_id']}|{node['need_id']}"
            for k, v in node.items():
                if k in skip_keys or k in ("evidence_ids", "_meta"):
                    continue
                visit(v, f"{path}.{k}", ids, subj)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                visit(v, f"{path}[{i}]", record_ids, subject)
        elif isinstance(node, str):
            for m in QUOTE_RE.finditer(node):
                span = next(g for g in m.groups() if g is not None)
                parts = _split_span(span)
                if not parts:
                    continue
                window = node[max(0, m.start() - ADJACENT):m.end() + ADJACENT]
                cited = _mentioned_ids(window, aliases, rx)
                found = where(parts)
                if attribution == ATTR_EVIDENCE and found:   # R-A: the citation attached to this quote, not a window
                    cited = attributed_ids(node, m.start(), m.end(), rx, aliases) or cited
                if not found and all(any(pp in o for o in own) for pp in parts):
                    continue  # repeats a UR / DR wording of the system: a reference, not a participant quotation
                content = {"field": path, "quote": span, "cited": cited, "record_evidence": list(record_ids)}
                if cited:
                    if any(c in found for c in cited):
                        continue
                    if found:
                        out.append(("QUOTE_SOURCE_MISATTRIBUTED", subject,
                                    f"{path}: 「{span}」 is attributed to {cited} but occurs only in {found[:5]}",
                                    sorted(set(cited) | set(found[:5])), content))
                    else:
                        out.append(("QUOTE_NOT_IN_EVIDENCE", subject,
                                    f"{path}: 「{span}」 is attributed to {cited} but occurs in no case evidence text "
                                    "(a quotation is never written from memory or paraphrased inside quote marks)",
                                    cited, content))
                elif not found:
                    out.append(("QUOTE_UNATTRIBUTED_NOT_FOUND", subject,
                                f"{path}: quoted 「{span}」 (no evidence ID next to it) is not in any case evidence "
                                "text; if it is meant as a participant's words it must be verbatim and cited",
                                list(record_ids)[:5], content))
    visit(payload, "$", [], "output")
    return out


# ----------------------------------------------------------------- P0-6 references / dependencies
DR_TEXT_FIELDS = ("requirement_text",)
DR_DETAIL_FIELDS = ("core_name", "design_objective", "trigger_context", "system_behavior", "observable_result",
                    "verification", "open_points")


def reference_findings(requirements: list, dr_details: list, active_drs: set, active_urs: set,
                       excluded_drs: set, excluded_urs: set) -> list:
    """DR text, detail fields and structured depends_on that name an inactive or unknown DR / UR.
    Returns [(code, subject, message, content)]. Only DRs of the active set are checked."""
    details = {d.get("requirement_id"): d for d in dr_details or [] if isinstance(d, dict)}
    out = []
    for r in requirements:
        rid = r.get("requirement_id")
        if rid not in active_drs:
            continue
        hits: dict = {}
        texts = [("requirement_text", r.get("requirement_text"))]
        d = details.get(rid) or {}
        texts += [(f"dr_details.{k}", d.get(k)) for k in DR_DETAIL_FIELDS]
        for field, t in texts:
            for ref in REF_RE.findall(t or ""):
                if ref == rid:
                    continue
                if ref.startswith("DR") and ref not in active_drs:
                    hits.setdefault(ref, []).append(field)
                elif ref.startswith("UR") and ref not in active_urs:
                    hits.setdefault(ref, []).append(field)
        if hits:
            def kind(x):
                if x in excluded_drs or x in excluded_urs:
                    return "excluded"
                return "not in this case"
            desc = "; ".join(f"{x} ({kind(x)}) in {', '.join(sorted(set(f)))}" for x, f in sorted(hits.items()))
            out.append(("DR_REFERENCE_INVALID", rid,
                        f"{rid} refers to {desc}. The dependency it states cannot be traced or implemented. Not "
                        "waivable: revise the DR wording (targeted G2 revision) to remove or replace the dependency, "
                        "or return the referenced item to the active set through its own gate.",
                        {"requirement_id": rid, "invalid_refs": {x: sorted(set(f)) for x, f in hits.items()}}))
        dep = [x for x in d.get("depends_on") or [] if isinstance(x, str)]
        bad = [x for x in dep if x not in active_drs or x == rid]
        if bad:
            out.append(("DR_DEPENDS_ON_INVALID", rid,
                        f"{rid} depends_on {bad}: not active DRs of this case (excluded or unknown) or itself",
                        {"requirement_id": rid, "depends_on": dep, "invalid": bad}))
    return out


def dependency_graph(requirements: list, dr_details: list, active_drs: set) -> dict:
    """DR -> {depends_on: [...], source: 'structured' | 'text_reference'} for the active set. A text reference is
    an inference from the wording (labelled as such), never a confirmed dependency."""
    details = {d.get("requirement_id"): d for d in dr_details or [] if isinstance(d, dict)}
    g = {}
    for r in requirements:
        rid = r.get("requirement_id")
        if rid not in active_drs:
            continue
        d = details.get(rid) or {}
        if isinstance(d.get("depends_on"), list):
            g[rid] = {"depends_on": sorted(x for x in d["depends_on"] if x in active_drs and x != rid),
                      "source": "structured"}
            continue
        refs = set()
        # the DR's own description and behaviour only: a mention in open_points ("disagreement with DRxx, see
        # conflicts") is not a dependency
        for t in (r.get("requirement_text"), d.get("system_behavior")):
            refs |= {x for x in REF_RE.findall(t or "") if x.startswith("DR") and x != rid and x in active_drs}
        g[rid] = {"depends_on": sorted(refs), "source": "text_reference" if refs else "none"}
    return g


# ----------------------------------------------------------------- P0-5 DR change impact
def positive_links(requirements: list, need_ids: set) -> dict:
    out: dict = {}
    for r in requirements:
        for rel in r.get("relations") or []:
            s = rel.get("strength")
            if rel.get("need_id") in need_ids and isinstance(s, int) and not isinstance(s, bool) and s > 0:
                out.setdefault(rel["need_id"], set()).add(r.get("requirement_id"))
    return out


def coverage_impact(env: dict, need_ids: set, active_drs: set, removed_drs: set) -> list:
    """Per approved UR, what a DR exclusion / suspension changed. Returns [(code, ur, message, content)]:
    UR_UNADDRESSED_AFTER_DR_CHANGE when no active DR keeps r > 0 to it, COVERAGE_RECHECK_REQUIRED when it kept
    some but lost one that carried its response (claimed status full or partial)."""
    links = positive_links(env.get("requirements") or [], need_ids)
    cov = {c.get("need_id"): c for c in env.get("coverage") or [] if isinstance(c, dict)}
    out = []
    for nid in sorted(need_ids):
        had = links.get(nid, set())
        lost = sorted(had & removed_drs)
        if not lost:
            continue
        kept = sorted(had & active_drs)
        c = cov.get(nid) or {}
        claimed = c.get("status")
        sup = [x for x in c.get("supporting_requirement_ids") or [] if isinstance(x, str)]
        # engine 0.9.1: a DR named only for a sub-aspect also carried this UR's response
        sup += [r for a in c.get("aspect_coverage") or [] if isinstance(a, dict)
                for r in a.get("supporting_requirement_ids") or [] if isinstance(r, str) and r not in sup]
        content = {"need_id": nid, "claimed_status": claimed, "lost_drs": lost, "remaining_drs": kept,
                   "claimed_supporting": sup}
        if not kept:
            out.append(("UR_UNADDRESSED_AFTER_DR_CHANGE", nid,
                        f"{nid}: every DR with r > 0 to it ({lost}) left the active set; it is now unaddressed "
                        f"(claimed '{claimed}'). The UR stays in the matrix; a person records the gap and its "
                        "disposition (add or restore a DR, defer, or scope exception). Accepting records an "
                        "approved exception, not a resolution.", content))
        elif claimed in ("full", "partial") and set(sup) & set(lost):
            out.append(("COVERAGE_RECHECK_REQUIRED", nid,
                        f"{nid}: claimed '{claimed}' through {sup}; {sorted(set(sup) & set(lost))} left the active set "
                        f"and {kept} remain. The claimed status was judged with DRs that are gone, so it must be "
                        "re-judged (full / partial / unaddressed / uncertain) from the remaining DRs.", content))
    return out


def effective_coverage(env: dict, need_ids: set, active_drs: set) -> dict:
    """P1-4: claimed coverage vs coverage recomputed from active DRs only. Engine never upgrades a status:
    'recomputed' is 'unaddressed' when no active DR has r > 0, 'needs_recheck' when a claimed supporting DR is
    inactive, otherwise the claimed status (partial stays partial)."""
    links = positive_links(env.get("requirements") or [], need_ids)
    cov = {c.get("need_id"): c for c in env.get("coverage") or [] if isinstance(c, dict)}
    out = {}
    for nid in sorted(need_ids):
        c = cov.get(nid) or {}
        claimed = c.get("status")
        sup = [x for x in c.get("supporting_requirement_ids") or [] if isinstance(x, str)]
        active_sup = sorted(links.get(nid, set()) & active_drs)
        gone = sorted(x for x in sup if x not in active_drs)
        if not active_sup:
            rec = "unaddressed"
        elif gone and claimed in ("full", "partial"):
            rec = "needs_recheck"
        elif claimed in ("full", "partial", "unaddressed", "uncertain"):
            rec = claimed
        else:
            rec = "unresolved"
        aspects = _effective_aspects(c, links.get(nid, set()), active_drs)
        if aspects and rec == "full":  # engine 0.9.1: never full while a sub-aspect is not fully covered
            recs = {a["recomputed"] for a in aspects.values()}
            if recs & {"needs_recheck"}:
                rec = "needs_recheck"
            elif recs - {"full"}:
                rec = "partial"
        out[nid] = {"claimed": claimed, "recomputed": rec, "active_supporting": active_sup, "inactive_claimed": gone,
                    "gap": c.get("gap"), "disposition_proposal": c.get("disposition_proposal")}
        if aspects:
            out[nid]["aspects"] = aspects
    return out


def _effective_aspects(c: dict, linked: set, active_drs: set) -> dict:
    """Per sub-aspect (coverage.aspect_coverage, engine 0.9.1): claimed vs recomputed from active DRs only.
    A sub-aspect whose every claimed supporting DR left the active set is 'unaddressed'; one that lost only some
    is 'needs_recheck'. The engine never upgrades a status."""
    out = {}
    for x in c.get("aspect_coverage") or []:
        if not isinstance(x, dict) or not isinstance(x.get("aspect_id"), str):
            continue
        claimed = x.get("status")
        sup = [r for r in x.get("supporting_requirement_ids") or [] if isinstance(r, str)]
        act = sorted(r for r in sup if r in active_drs and r in linked)
        gone = sorted(r for r in sup if r not in active_drs)
        if claimed in ("full", "partial") and not act:
            rec = "unaddressed"
        elif gone and claimed in ("full", "partial"):
            rec = "needs_recheck"
        elif claimed in ("full", "partial", "unaddressed", "uncertain"):
            rec = claimed
        else:
            rec = "unresolved"
        out[x["aspect_id"]] = {"claimed": claimed, "recomputed": rec, "active_supporting": act,
                               "inactive_claimed": gone, "gap": x.get("gap")}
    return out


COVERAGE_GROUP = {"full": "fully_addressed", "partial": "partially_addressed", "unaddressed": "unaddressed",
                  "uncertain": "unresolved", "needs_recheck": "unresolved", "unresolved": "unresolved", None: "unresolved"}
COVERAGE_GROUP_ZH = {"fully_addressed": "完整回應", "partially_addressed": "部分回應", "unaddressed": "未回應",
                     "unresolved": "未定（待重判或證據不足）"}


# ----------------------------------------------------------------- P1-1 / P1-3 DR quality facts
def relation_ur_evidence_findings(env: dict, needs: dict, active_drs: set) -> list:
    """RELATION_EVIDENCE_NOT_FROM_UR: a relation reason that cites only the DR's evidence, none of the UR's."""
    out = []
    for nt in env.get("relation_notes") or []:
        if not isinstance(nt, dict):
            continue
        rid, nid = nt.get("requirement_id"), nt.get("need_id")
        if rid not in active_drs or nid not in needs:
            continue
        cited = {x for x in nt.get("evidence_ids") or [] if isinstance(x, str)}
        own = set(needs[nid].get("evidence_ids") or [])
        if cited and not (cited & own):
            out.append(("RELATION_EVIDENCE_NOT_FROM_UR", f"{rid}|{nid}",
                        f"{rid}|{nid}: the relation reason cites {sorted(cited)}, none of which is evidence of {nid}; "
                        "the Evidence -> UR -> DR chain is not shown for this cell", sorted(cited), nt))
    return out


def dr_quality_findings(env: dict, active_drs: set, need_ids: set) -> list:
    """P1-3 / P1-12 structural facts about DRs: spec values without a basis, identical positive relation
    profiles, DRs with no r >= 7 (no UR they mainly answer: a proposed design solution), missing dr_type.
    Returns [(code, severity, subject, message, waivable, content)]."""
    out = []
    reqs = [r for r in env.get("requirements") or [] if r.get("requirement_id") in active_drs]
    details = {d.get("requirement_id"): d for d in env.get("dr_details") or [] if isinstance(d, dict)}
    for rid in sorted(active_drs):
        d = details.get(rid)
        if d is None:
            continue
        if d.get("dr_type") not in DR_TYPES:
            out.append(("DR_TYPE_MISSING", "return", rid, f"{rid} dr_details.dr_type must be one of {DR_TYPES} "
                        "(proposed design solution / cross-functional requirement / project constraint)", False, d))
        for i, s in enumerate(d.get("specification_items") or []):
            if not isinstance(s, dict) or s.get("value") in (None, ""):
                continue
            src, ev = s.get("source"), [x for x in s.get("evidence_ids") or [] if isinstance(x, str)]
            if src == "design_derivation" and not ev and not (s.get("basis") or "").strip():
                out.append(("SPEC_VALUE_WITHOUT_BASIS", "escalate", rid,
                            f"{rid} specification item {i + 1} ({(s.get('item') or '')[:40]}) sets value "
                            f"{s.get('value')!r} as a design derivation with no evidence and no stated basis: it is "
                            "a design assumption, never a formal hard specification", True, s))
    profiles: dict = {}
    for r in reqs:
        prof = tuple(sorted((rel.get("need_id"), rel.get("strength")) for rel in r.get("relations") or []
                            if rel.get("need_id") in need_ids and isinstance(rel.get("strength"), int)
                            and rel.get("strength") > 0))
        if prof:
            profiles.setdefault(prof, []).append(r["requirement_id"])
        if not any(isinstance(rel.get("strength"), int) and rel.get("strength") >= 7
                   for rel in r.get("relations") or [] if rel.get("need_id") in need_ids):
            out.append(("DR_NO_PRIMARY_RESPONSE", "info", r["requirement_id"],
                        f"{r['requirement_id']} has no UR with r >= 7 (candidate anchor 'the DR's main function "
                        "answers the UR'): it is a proposed design solution or supporting condition; its design "
                        "assumptions need evidence", False, None))
    for prof, ids in profiles.items():
        if len(ids) > 1:
            out.append(("DR_RELATION_PROFILE_DUPLICATE", "info", "~".join(sorted(ids)),
                        f"{sorted(ids)} have identical positive relation profiles {list(prof)}: check for redundant "
                        "DRs (semantic QC / person)", False, None))
    return out


# ----------------------------------------------------------------- P1-5 importance
def importance_findings(proposals: list, need_versions: dict) -> list:
    """IMPORTANCE_ANCHOR_MISMATCH and IMPORTANCE_STALE_AFTER_MERGE.
    need_versions: UR -> stage1/needs version of its last merge / revision (from the G1 adjudication chain);
    a proposal records the stage1 version it read in `needs_version` (engine stamp)."""
    out = []
    for p in proposals or []:
        if not isinstance(p, dict):
            continue
        nid, sc, anc = p.get("need_id"), p.get("candidate_score"), p.get("rubric_anchor")
        if sc is not None and anc not in (None, "") and str(anc).strip() != str(sc):
            out.append(("IMPORTANCE_ANCHOR_MISMATCH", nid, f"{nid}: candidate_score {sc} but rubric_anchor "
                        f"{anc!r}; the score must be the level of the anchor applied", p))
        last = need_versions.get(nid)
        read = p.get("needs_version")
        if last is not None and isinstance(read, int) and read < last:
            out.append(("IMPORTANCE_STALE_AFTER_MERGE", nid, f"{nid} was merged or revised in stage1/needs v{last}, "
                        f"after this k candidate (read v{read}); a merged UR is a new UR and is re-assessed from its "
                        "own evidence (never the maximum, mean or sum of earlier values)", p))
    return out


# ----------------------------------------------------------------- P1-7 / P0-4 SOC
def soc_findings(env: dict, active_drs: set) -> list:
    """SOC_RATIONALE_INCOMPLETE (a rated dimension without a mechanism record) and SOC_ABSTAIN_DIAGNOSIS_MISSING
    (a null dimension without a diagnosis). Returns [(code, subject, message, content)]."""
    dims = ("comprehensibility", "manageability", "meaningfulness")
    rats = {}
    for x in env.get("dimension_rationales") or []:
        if isinstance(x, dict):
            rats[(x.get("requirement_id"), x.get("dimension"))] = x
    diag = {}
    for x in env.get("abstain_diagnoses") or []:
        if isinstance(x, dict):
            for d in x.get("dimensions") or []:
                diag[(x.get("requirement_id"), d)] = x
    out = []
    for a in env.get("assessments") or []:
        rid = a.get("requirement_id")
        if rid not in active_drs:
            continue
        ratings = a.get("ratings") or {}
        missing_rat, missing_diag = [], []
        for d in dims:
            if ratings.get(d) is None:
                g = diag.get((rid, d))
                if g is None or g.get("reason") not in ABSTAIN_REASONS:
                    missing_diag.append(d)
            else:
                r = rats.get((rid, d))
                if r is None or not (r.get("mechanism") or "").strip() or not (r.get("rationale") or "").strip() \
                        or r.get("basis") not in SOC_BASIS:
                    missing_rat.append(d)
        if missing_rat:
            out.append(("SOC_RATIONALE_INCOMPLETE", rid, f"{rid}: rated dimensions {missing_rat} have no "
                        "dimension_rationales record with a support mechanism, a basis "
                        f"({'/'.join(SOC_BASIS)}) and a rationale", a))
        if missing_diag:
            out.append(("SOC_ABSTAIN_DIAGNOSIS_MISSING", rid, f"{rid}: dimensions {missing_diag} are null without an "
                        f"abstain_diagnoses record ({'/'.join(ABSTAIN_REASONS)})", a))
    return out


# ----------------------------------------------------------------- amendment CSI-0.2: SOC meaningfulness (R-B..R-F)
SOC_ENDPOINTS = (1, 7)   # SOP 03: the endpoints need a case-evidence inspection by a person


def goal_evidence_chain(requirements: list, needs: list) -> dict:
    """R-E. Per DR: the evidence a QFD link may supply as USER evidence for meaningfulness.
    strong = evidence of URs linked with strength >= STRONG_LINK_MIN; weak = evidence reachable only through a link of
    strength 1-3. A QFD relation is a design hypothesis: a weak link never makes evidence about another need into
    evidence for this DR's meaningfulness. Returns {requirement_id: {"strong": set, "weak": set, "links": {UR: r}}}."""
    ev_of = {n.get("need_id"): set(n.get("evidence_ids") or []) for n in needs or []}
    out = {}
    for r in requirements or []:
        links = {x.get("need_id"): x.get("strength") for x in r.get("relations") or [] if (x.get("strength") or 0) > 0}
        strong = {e for u, st in links.items() if st >= STRONG_LINK_MIN for e in ev_of.get(u, ())}
        weak = {e for u, st in links.items() if st < STRONG_LINK_MIN for e in ev_of.get(u, ())} - strong
        out[r.get("requirement_id")] = {"strong": strong, "weak": weak, "links": links}
    return out


def soc_amendment_findings(env: dict, active_drs: set, chain: dict, review_drs=()) -> list:
    """Amendment CSI-0.2 checks on a stage-3 envelope. Never writes, rates or fills anything.
    Returns [(code, subject, message, content, severity, waivable)].
      SOC_MEANINGFULNESS_BASIS            R-C  meaningfulness rated on `design_mechanism` (SOP 03: a stated goal / value /
                                               importance / reflective engagement is required; otherwise abstain)
      SOC_MEANINGFULNESS_EVIDENCE_WEAK    R-E  rated on evidence reachable only through a weak QFD link (r < 5)
      SOC_MEANINGFULNESS_EVIDENCE_OFFCHAIN R-E rated on evidence outside the DR's chain
      SOC_ENDPOINT_REVIEW                 R-B  a rating of 1 or 7 (a person inspects the case evidence)
      SOC_HUMAN_REVIEW_FLAG               a DR the researcher listed for human review (soc_human_review_drs)"""
    out = []
    rats = {(x.get("requirement_id"), x.get("dimension")): x for x in env.get("dimension_rationales") or []
            if isinstance(x, dict)}
    flagged = set(review_drs or [])
    for a in env.get("assessments") or []:
        rid = a.get("requirement_id")
        if rid not in active_drs:
            continue
        ratings = a.get("ratings") or {}
        for d, v in ratings.items():
            if v in SOC_ENDPOINTS:
                out.append(("SOC_ENDPOINT_REVIEW", rid, f"{rid}: {d} = {v} is a scale endpoint; SOP 03 requires a "
                            "person to inspect the case evidence before it is used", a, "escalate", True))
        me = rats.get((rid, "meaningfulness"))
        if ratings.get("meaningfulness") is not None and me:
            if me.get("basis") == "design_mechanism":
                out.append(("SOC_MEANINGFULNESS_BASIS", rid, f"{rid}: meaningfulness is rated on basis design_mechanism; "
                            "amendment R-C: without a participant-stated goal, value, importance or reflective "
                            "engagement (or a provided use-context goal) the dimension is null with an abstain "
                            "diagnosis, never a rating", me, "return", False))
            c = chain.get(rid) or {"strong": set(), "weak": set()}
            cited = set(me.get("evidence_ids") or [])
            weak = sorted(cited & c["weak"])
            off = sorted(cited - c["strong"] - c["weak"])
            if weak:
                out.append(("SOC_MEANINGFULNESS_EVIDENCE_WEAK", rid, f"{rid}: meaningfulness cites {weak}, reachable "
                            "only through a weak QFD link (strength < 5); amendment R-E: a QFD relation is a design "
                            "hypothesis, not user evidence for this DR - abstain or have a person decide", me,
                            "return", False))
            if off:
                out.append(("SOC_MEANINGFULNESS_EVIDENCE_OFFCHAIN", rid, f"{rid}: meaningfulness cites {off}, which "
                            "are not on this DR's chain", me, "return", False))
        if rid in flagged:
            out.append(("SOC_HUMAN_REVIEW_FLAG", rid, f"{rid}: the researcher listed this DR for human review of its "
                        "meaningfulness (amendment CSI-0.2); no rating is accepted automatically", a, "escalate", True))
    return out


def abstain_summary(env: dict, rid: str) -> list:
    out = []
    for x in env.get("abstain_diagnoses") or []:
        if isinstance(x, dict) and x.get("requirement_id") == rid:
            out.append({"dimensions": x.get("dimensions"), "reason": x.get("reason"), "missing": x.get("missing"),
                        "note": x.get("note")})
    return out
