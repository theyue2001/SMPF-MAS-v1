"""Semantic backends for the LLM-capable roles. No network access, no SDK,
no API keys: the project runs entirely inside a Claude Code subscription.

* ClaudeCodeTaskBackend - file exchange with Claude Code subagents
      (.claude/agents/smpf-*.md). The engine writes a task packet
      (instructions + selective inputs + output schema); the main Claude Code
      session dispatches the named subagent, which writes output.json; the
      engine then ingests and validates it. Until then the run pauses in
      status 'awaiting_agent'.
* FileBackend   - pre-authored structured outputs (synthetic fixtures or
                  human-authored files); provenance recorded on every output.
* NullBackend   - no semantic capability; agents abstain (nothing fabricated).

Claude Code itself is an external AI service: packets are only written when the
case authorises external AI processing and every evidence item passes the
consent / status / identifier guards.
"""
from __future__ import annotations

import copy
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .. import evidence as ev
from ..schema import get_schema
from ..util import PKG, ROOT, SPEC_DIRS, now_iso, read_json, sha256_obj, sha256_text, spec_file
from .roles import role_spec_text

TASKS = ("context_analysis", "structure_needs", "revise_needs", "translate_qfd", "revise_requirements", "evaluate_soc",
         "semantic_qc", "assess_importance",  # assess_importance: v0.10.7 runs only (need structurer, G2-01)
         "self_check", "self_revise_needs", "self_revise_requirements")  # engine 0.18.0: R3 condition A only
TASK_SOP = {
    "structure_needs": "01_雙層需求分類SOP.md",
    "revise_needs": "01_雙層需求分類SOP.md",
    "self_revise_needs": "01_雙層需求分類SOP.md",
    "translate_qfd": "02_QFD需求轉譯SOP.md",
    "revise_requirements": "02_QFD需求轉譯SOP.md",
    "self_revise_requirements": "02_QFD需求轉譯SOP.md",
    "evaluate_soc": "03_SOC心理支持評估SOP.md",
}
SUBAGENTS = {
    "context_analyst": "smpf-context-analyst",
    "need_structurer": "smpf-need-structurer",
    "qfd_translator": "smpf-qfd-translator",
    "soc_evaluator": "smpf-soc-evaluator",
    "quality_checker": "smpf-quality-checker",
    "single_llm": "smpf-single-llm",
}
AGENTS_DIR = ROOT / ".claude" / "agents"


@dataclass
class AgentTask:
    agent_id: str
    task: str
    case_id: str
    inputs: dict
    authorization: dict
    attempt: int = 1
    revision_notes: list = field(default_factory=list)
    # full evidence records behind inputs["evidence"]; used by guards, never sent
    source_evidence: list = field(default_factory=list)
    # independent replicate index (classification-stability check); 1 = canonical
    replicate: int = 1
    # handbook rule set of the run (0.6.0, RD-V0107-20261117); "v0.10" = legacy packets, byte-identical
    rules_version: str = "v0.10"


@dataclass
class BackendResult:
    payload: object | None
    model_version: str
    prompt_version: str
    provenance: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    notes: list = field(default_factory=list)
    error: str | None = None


class ExternalTransferBlocked(RuntimeError):
    pass


class AgentExecutionFailed(Exception):
    """Engine 0.9.2: a stage-1 agent call produced no usable output (blocked by the transfer guard, failed, or empty).
    It is an execution failure, never a stage output: nothing is written to the stage key, no gate runs on it and no
    human request is opened for it."""

    def __init__(self, agent_id: str, task: str, reason: str, provenance: str | None = None,
                 input_hash: str | None = None):
        super().__init__(f"{agent_id} {task}: {reason}")
        self.agent_id, self.task, self.reason = agent_id, task, reason
        self.provenance, self.input_hash = provenance, input_hash


def execution_failure_reason(result, items_key: str = "needs") -> str | None:
    """None when the backend result is a usable stage output; otherwise why it is an execution failure."""
    if result.provenance == "blocked":
        return result.error or "external transfer blocked"
    payload = result.payload
    if payload is None:
        return "no output: " + ("; ".join(result.notes + ([result.error] if result.error else [])) or "empty response")
    if not isinstance(payload, dict) or not payload.get(items_key):
        return f"empty output: no {items_key}"
    return None


class AgentTaskPending(Exception):
    """Raised when a Claude Code subagent has not yet answered a task packet."""

    def __init__(self, info: dict, all_info: list | None = None):
        super().__init__(f"waiting for {info['subagent']} on {info['task_id']}")
        self.info = info
        self.all_info = all_info or [info]  # several packets may be outstanding (replicates)

    @classmethod
    def combine(cls, pendings: list) -> "AgentTaskPending":
        infos = [i for p in pendings for i in p.all_info]
        return cls(infos[0], infos)


# ----------------------------------------------------------------- prompts
def _task_section(task: str) -> str:
    text = (PKG / "prompts" / "tasks.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {task}\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    return m.group(1).strip() if m else ""


def _rules_section(task: str, name: str = "rules_v0107.md") -> str:
    """Task section of the handbook v0.10.7 rules (prompts/rules_v0107.md) or, with `name`, of the v0.10.8 rules
    (prompts/rules_v0108.md), plus its `## common` section; '' when the task has none."""
    text = (PKG / "prompts" / name).read_text(encoding="utf-8")
    m = re.search(rf"^## {task}\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    common = re.search(r"^## common\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    if not m:
        return ""
    return "\n\n".join(x for x in ((common.group(1).strip() if common else ""), m.group(1).strip()) if x)


# engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121): the v0.10.7 sentences on the UR limit are rewritten in v0.10.8
# packets so that no agent ever sees a UR count limit (v0.10.7 packets keep them byte for byte)
V0108_TEXT_OVERRIDES = (
    ("This run follows the researcher's handbook v0.10.7.",
     "This run follows the researcher's handbook v0.10.7 as amended by v0.10.8."),
    ("Quantity limits are a design decision of this study to keep the house of quality workable: at most 20 formal URs "
     "and at most 25 DRs per case, with no minimum (12 URs or 18 DRs is fine; never pad).",
     "Handbook v0.10.8: there is NO limit on the number of formal URs and NO limit on the number of DRs; there is no "
     "minimum (never pad)."),
    ("At most 25 DRs: never merge independent purposes to fit; if more than 25 remain, keep them and say why in "
     "`uncertainties` (the researcher decides).",
     "There is no DR count limit (handbook v0.10.8): never merge independent purposes to reach any number."),
    ("Do not integrate to reach 20.", "Never integrate to reach any number."),
    ("7. Limit: if more than 20 formal URs remain after reasonable integration, keep them all and explain in `limit_note` "
     "which needs cannot be integrated further and why; otherwise `limit_note: null`.",
     "7. Limit: handbook v0.10.8 has no UR count limit; set `limit_note: null`."),
    ("If an exclusion changes whether more than 20 URs remain, update `limit_note` (null when 20 or fewer remain).",
     "`limit_note` stays null (no UR count limit in handbook v0.10.8)."),
)


def _v0108_text(text: str) -> str:
    for old, new in V0108_TEXT_OVERRIDES:
        text = text.replace(old, new)
    return text


def csi_packet(rules_version: str | None) -> bool:
    return bool(rules_version) and "+CSI-" in rules_version


def _csi_section(task: str) -> str:
    """Task section of the CSI-0.1 rules (prompts/rules_csi.md) plus its `## common` section; '' when none."""
    text = (PKG / "prompts" / "rules_csi.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {task}\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    common = re.search(r"^## common\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    if not m:
        return ""
    return "\n\n".join(x for x in ((common.group(1).strip() if common else ""), m.group(1).strip()) if x)


AMENDED_TASKS = ("evaluate_soc", "semantic_qc")   # tasks that carry the proposed amendment CSI-0.2 text


def amended_packet(rules_version: str | None) -> bool:
    return bool(rules_version) and "+AMD-0.2" in rules_version


def _amendment_section(task: str) -> str:
    """Task section of the proposed rule amendment CSI-0.2 (prompts/rules_amendment.md) plus its `## common`; '' if none."""
    text = (PKG / "prompts" / "rules_amendment.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {task}\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    common = re.search(r"^## common\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
    parts = [(common.group(1).strip() if common else ""), (m.group(1).strip() if m else "")]
    return "\n\n".join(x for x in parts if x)


def compose_prompt(agent_id: str, task: str, rules_version: str = "v0.10") -> tuple[str, str]:
    """Instructions = common rules + task section + role spec file + task SOP
    (+ the handbook v0.10.7 rules for runs that use them, 0.6.0).
    Version = sha of the composed text, so any wording change is traceable."""
    parts = [(PKG / "prompts" / "common.md").read_text(encoding="utf-8"),
             f"# Task: {task}\n{_task_section(task)}"]
    if task in SELF_REVISE_STAGE_TASK:  # the stage task's own instructions, then the self-revision rules
        parts[1] = f"# Task: {task}\n{_task_section(task)}\n\n# Stage task being revised: " \
                   f"{SELF_REVISE_STAGE_TASK[task]}\n{_task_section(SELF_REVISE_STAGE_TASK[task])}"
    r3 = "+R3" in (rules_version or "")  # engine 0.20.0 (R3 B8): R3 packets take the live v0.11 / R3 package texts
    role = role_spec_text(agent_id, r3)
    if role:
        parts.append(f"# Role specification (04_Agent_Roles_and_Permissions)\n{role}")
    if task in TASK_SOP:
        parts.append("# Method SOP (02_SMPF_Method_Rules)\n"
                     + spec_file(f"{SPEC_DIRS['method'].name}/{TASK_SOP[task]}", r3).read_text(encoding="utf-8"))
    label = TASK_PROMPT_LABEL.get(task, "v3")
    base_rules = (rules_version or "v0.10").split("+")[0]
    stage_task = task  # engine 0.18.0: A's self-revision / self-check take the rule sections of RULES_TASK
    task = RULES_TASK.get(task, task)
    if base_rules in ("v0.10.7", "v0.10.8"):
        extra = _rules_section(task)
        if extra and base_rules == "v0.10.8":
            extra = _v0108_text(extra)
        if extra:
            parts.append("# Handbook v0.10.7 rules (researcher handbook 2026-11-17, RD-V0107-20261117). Where they "
                         "differ from the role specification or SOP above, these rules take precedence.\n" + extra)
            label = f"{label}+r0107"
    if base_rules == "v0.10.8":  # engine 0.10.0 (RD-V0108-20261121): v0.10.8 changes on top of v0.10.7
        extra = _rules_section(task, "rules_v0108.md")
        if extra:
            parts.append("# Handbook v0.10.8 rules (researcher instruction 2026-11-21, RD-V0108-20261121). They "
                         "add to and, where they differ, take precedence over every rule above (in particular there is "
                         "NO limit on the number of URs).\n" + extra)
            label = f"{label}+r0108"
    if rules_version and "+R-v0.10.10" in rules_version:  # engine 0.12.0 (RD-V01010-20261122): R01-R14 overlay
        extra = _rules_section(task, "rules_v01010.md")
        if extra:
            parts.append("# Handbook v0.10.10-dev rules R01-R14 (researcher instruction 2026-11-22, RD-V01010-20261122). "
                         "They add to the rules above; no formula, anchor, weight or threshold changes, and there is no "
                         "limit on the number of URs or DRs.\n" + extra)
            label = f"{label}+r01010"
    if gov_packet(rules_version):  # engine 0.26.0: R3-CANDIDATE-RULES-v1 (C-8 .. C-11), both conditions alike
        extra = _rules_section(task, "rules_r3_gov_v1.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_gov_v1.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# R3 candidate rules v1 (R3-CANDIDATE-RULES-v1, RD-R3-GOV-SHEET-20261202). In this run they "
                         "REPLACE R05 rule 2 and rule 7 of the R3 common analysis rules where they differ, and add to "
                         "every other rule; no formula, scale, weight, ranking or permission changes.\n" + extra)
            label = f"{label}+gov1"
    if gov2_packet(rules_version):  # engine 0.27.0: R3-CANDIDATE-RULES-v2, both conditions alike
        extra = _rules_section(task, "rules_r3_gov_v2.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_gov_v2.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# R3 candidate rules v2 (R3-CANDIDATE-RULES-v2, RD-R3-B12C-S-20261203, RD-R3-B12C-TERM-20261203). "
                         "They add to the v1 rules above and take precedence where they differ; no formula, scale, "
                         "weight, ranking or permission changes.\n" + extra)
            label = f"{label}+gov2"
    if gov3_packet(rules_version):  # engine 0.29.0: R3-CANDIDATE-RULES-v3 (D-17), both conditions alike
        extra = _rules_section(task, "rules_r3_gov_v3.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_gov_v3.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# R3 candidate rules v3 (R3-CANDIDATE-RULES-v3, RD-R3-D17-20261203: the D-17 consolidated "
                         "review). They add to the v1 and v2 rules above and take precedence where they differ; no "
                         "formula, scale, weight, ranking or permission changes.\n" + extra)
            label = f"{label}+gov3"
    if rlog1_packet(rules_version):  # ENG-S2-01 (engine version set at integration): the governed revision_log channel, both conditions alike
        extra = _rules_section(task, "rules_r3_rlog1.md")
        if extra:
            parts.append("# Revision log of a regeneration (RD-R3-ENG-S2-01-20261204). It adds to the v3 rules above; no "
                         "rule code, formula, scale, weight, ranking or permission changes.\n" + extra)
            label = f"{label}+rlog1"
    if r3_packet(rules_version):  # engine 0.17.0 (R3 B5): R3-R01..R08 method audit fields, both conditions alike
        extra = _rules_section(task, "rules_r3.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# R3 common analysis rules R01-R03, R05-R08 (experiment 2 control v0.5-R3 / handbook v0.11 R3, "
                         "RD-R3-SHEET-20261130). They add to the rules above and take precedence where they differ; no "
                         "formula, scale, weight or threshold changes. Importance k and SOC ratings come only from the "
                         "users' consensus (R09); never propose them.\n" + extra)
            label = f"{label}+r3"
    if ind1_packet(rules_version):  # engine 0.31.0: D03 / Step 5 / Step 10 revision + workload planning targets
        extra = _rules_section(task, "rules_r3_ind1.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_ind1.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# IND1: independent participant ratings and workload planning targets (researcher revision "
                         "2026-12-12). They REPLACE every statement above that k or SOC ratings come from a user "
                         "consensus and every statement that there is no size guide for the number of URs or DRs; no "
                         "formula, scale, weight, ranking or permission changes.\n" + extra)
            label = f"{label}+ind1"
    if cap1_packet(rules_version):  # engine 0.35.0: the shared 10 / 20 cap as a HARD limit at generation, both conditions
        extra = _rules_section(task, "rules_r3_cap1.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_cap1.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# CAP1: the shared count limit (researcher instruction 2026-12-15). It REPLACES every statement "
                         "above that there is no limit on the number of URs or DRs, and every statement that about 10 "
                         "URs / about 20 DRs are only planning targets and never a limit; no formula, scale, weight, "
                         "ranking, check item or threshold changes.\n" + extra)
            label = f"{label}+cap1"
    if cov1_packet(rules_version):  # engine 0.41.0: requirement coverage check instead of a core-need judgement, both conditions
        extra = _rules_section(task, "rules_r3_cov1.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_cov1.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# COV1: requirement coverage check (researcher instruction 2026-12-16). It REPLACES every "
                         "statement above about a core need (R06 core status, `core_need`, registered core-need "
                         "criteria, never dropping a core need), about merging or trading off needs to meet the UR "
                         "limit and every statement that a person reviews or confirms a candidate left out of the "
                         "formal URs (`not_carried`); no formula, scale, weight, ranking, check item, threshold or mandatory safety control "
                         "changes.\n" + extra)
            label = f"{label}+cov1"
    if ids1_packet(rules_version):  # engine 0.44.0: UR / DR identifier stability, both conditions
        extra = _rules_section(task, "rules_r3_ids1.md")
        if extra:
            parts.append("# IDS1: identifier stability (researcher instruction 2026-12-17). It adds to the rules above and "
                         "takes precedence where it differs; no formula, scale, weight, ranking, check item, threshold, "
                         "budget or permission changes.\n" + extra)
            label = f"{label}+ids1"
    if gen2_packet(rules_version):  # engine 0.39.1: B1-GEN2 terms of an evidence contradiction (B1 prompts only)
        extra = _rules_section(stage_task, "rules_r3_gen2.md")  # the stage task itself: A's self_check never maps onto the QC section
        if extra:
            parts.append("# GEN2: terms of an evidence contradiction (researcher instruction 2026-12-16). They clarify "
                         "the existing `conflicts` rule above and take precedence where they differ; no field, check "
                         "item, threshold, budget, formula, scale, weight, ranking or permission changes.\n" + extra)
            label = f"{label}+gen2"
    if gen4_packet(rules_version):  # engine 0.41.0: B1-GEN4 revision authority of the domain agent (B1 prompts only)
        extra = _rules_section(stage_task, "rules_r3_gen4.md")
        if extra:
            parts.append("# GEN4: revision authority of the domain agent (researcher instruction 2026-12-16). It "
                         "extends what you may change in a revision (the revision scope rule above) and takes "
                         "precedence where it differs; no field, check item, threshold, budget, formula, scale, weight, "
                         "ranking or permission to change the research scope changes.\n" + extra)
            label = f"{label}+gen4"
    if qfd1_packet(rules_version):  # engine 0.42.0: QFD1 stage-2 rule, both conditions
        extra = _rules_section(task, "rules_r3_qfd1.md")
        if stage_task == "self_check":
            own = re.search(r"^## self_check\n(.*?)(?=^## |\Z)", (PKG / "prompts" / "rules_r3_qfd1.md").read_text(
                encoding="utf-8"), flags=re.S | re.M)
            extra = "\n\n".join(x for x in (extra, own.group(1).strip() if own else "") if x)
        if extra:
            parts.append("# QFD1: stage-2 rule (researcher instruction 2026-12-16). It clarifies how roof uncertainty, "
                         "zero ratings, negative effects, design assumptions and the DR limit are handled and takes "
                         "precedence where it differs from the statements above; no formula, scale, weight, ranking, "
                         "check item, threshold or mandatory safety / privacy / accessibility / regulatory control "
                         "changes.\n" + extra)
            label = f"{label}+qfd1"
    if gen5_packet(rules_version):  # engine 0.42.0: B1-GEN5 revision authority of the domain agent in stage 2 (B1 prompts only)
        extra = _rules_section(stage_task, "rules_r3_gen5.md")
        if extra:
            parts.append("# GEN5: revision authority of the domain agent in stage 2 (researcher instruction 2026-12-16). "
                         "It extends what you may change in a revision (the revision scope rule above) and takes "
                         "precedence where it differs; no field, check item, threshold, budget, formula, scale, weight, "
                         "ranking or permission to change the approved user needs or the research scope changes.\n" + extra)
            label = f"{label}+gen5"
    if gen6_packet(rules_version):  # engine 0.43.0: B1-GEN6 stable UR ids, a difference of users is not a conflict (B1 prompts only)
        extra = _rules_section(stage_task, "rules_r3_gen6.md")
        if extra:
            parts.append("# GEN6: stable need ids and differences of users (researcher instruction 2026-12-17). It "
                         "sharpens GEN2 and GEN4 above and takes precedence where it differs; no field, check item, "
                         "threshold, budget, formula, scale, weight, ranking, permission or safety / evidence standard "
                         "changes.\n" + extra)
            label = f"{label}+gen6"
    if gen7_packet(rules_version):  # engine 0.44.0: B1-GEN7 conflict levels, controlled context-analysis re-execution (B1 prompts only)
        extra = _rules_section(stage_task, "rules_r3_gen7.md")
        if extra:
            parts.append("# GEN7: conflict levels and the controlled re-execution of the context analysis (researcher "
                         "instruction 2026-12-17). It sharpens GEN2 and GEN6 above and takes precedence where it differs; "
                         "no field, check item, threshold, budget, formula, scale, weight, ranking, permission or safety / "
                         "evidence standard changes.\n" + extra)
            label = f"{label}+gen7"
    if csi_packet(rules_version):  # engine 0.8.0: CSI-0.1 rules (RD-CSI-20261118) for runs that use them
        extra = _csi_section(task)
        if extra:
            parts.append("# CSI-0.1 rules (researcher instruction 2026-11-18, RD-CSI-20261118; development trial). "
                         "They add to the rules above and never change a formula, an anchor or a threshold.\n" + extra)
            label = f"{label}+csi01"
        if amended_packet(rules_version) and task in AMENDED_TASKS:  # proposed amendment CSI-0.2 (not ratified)
            parts.append("# Rule amendment CSI-0.2 (PROPOSED 2026-11-20, not ratified; pilot / development only). "
                         "It adds to the rules above.\n" + _amendment_section(task))
            label = f"{label}+amd02"
    text = "\n\n".join(parts)
    return text, f"{agent_id}/{stage_task}@{label}+{sha256_text(text)[:10]}"


# prompt label per task; the suffix after '+' is the hash of the composed text either way.
# semantic_qc v4 (engine 0.4.5, RD-Q2-20261109): stage-specific checklist + per-item coverage ledger.
# semantic_qc v5 (engine 0.4.8, RD-QCA-20261111): qc-checklist-2 design-detail evidence / hypothesis check.
TASK_PROMPT_LABEL = {"semantic_qc": "v5"}


def declared_subagent_model(subagent: str) -> str:
    """The `model:` declared in .claude/agents/<subagent>.md (what Claude Code was
    told to use). Claude Code does not let a subagent report its exact model."""
    p = AGENTS_DIR / f"{subagent}.md"
    if not p.exists():
        return "undeclared"
    m = re.search(r"^model:\s*(\S+)\s*$", p.read_text(encoding="utf-8").split("---")[1], flags=re.M)
    return m.group(1) if m else "inherit"


# ----------------------------------------------------------------- output schemas
_DROP = {"$schema", "$id", "title", "description", "minimum", "maximum", "minLength",
         "minItems", "uniqueItems", "pattern"}


def _sanitize(schema: dict) -> dict:
    """Readable output contract for a subagent: closed objects, no type lists.
    Numeric/string constraints are still enforced by handoff.validate."""
    s = {k: copy.deepcopy(v) for k, v in schema.items() if k not in _DROP}
    if isinstance(s.get("type"), list):
        types, enum = s.pop("type"), s.pop("enum", None)
        # engine 0.26.2 (build12b): an object-or-null field keeps its fields on the object alternative (before, the
        # object alternative was closed with no fields, so only null or {} could be written)
        obj = {k: s.pop(k) for k in ("properties", "required") if k in s} if "object" in types else {}
        alts = []
        for t in types:
            alt = {"type": t}
            if enum is not None and t != "null":
                alt["enum"] = [e for e in enum if e is not None]
            if t == "object":
                alt.update(obj)
            alts.append(alt)
        s["anyOf"] = alts
    if "properties" in s:
        s["properties"] = {k: _sanitize(v) for k, v in s["properties"].items()}
    if isinstance(s.get("items"), dict):
        s["items"] = _sanitize(s["items"])
    if "anyOf" in s:
        s["anyOf"] = [_sanitize(a) if isinstance(a, dict) else a for a in s["anyOf"]]
    if s.get("type") == "object":
        s["additionalProperties"] = False
        s.setdefault("properties", {})
    return s


CONFLICT_KINDS = ["evidence_contradiction", "interpretation_dispute", "source_disagreement", "other"]
CONFLICT_ITEM = {"type": "object", "properties": {
    "kind": {"enum": CONFLICT_KINDS},
    "description": {"type": "string"},
    "evidence_ids": {"type": "array", "items": {"type": "string"}},
    "subjects": {"type": "array", "items": {"type": "string"}}},
    "required": ["kind", "description", "evidence_ids", "subjects"]}
LEVELS = ["visceral", "behavioral", "reflective"]
CATEGORIES = ["form", "function", "use", "emotion"]


def _envelope(items_key: str | None, item_schema: dict | None, extra: dict | None = None) -> dict:
    props = {"case_id": {"type": "string"},
             "uncertainties": {"type": "array", "items": {"type": "string"}},
             # only real contradictions/disputes; an empty list when there are none
             "conflicts": {"type": "array", "items": CONFLICT_ITEM},
             "status": {"enum": ["proposed", "needs_review", "abstain"]}}
    if items_key:
        props[items_key] = {"type": "array", "items": item_schema}
    props.update(extra or {})
    return {"type": "object", "properties": props, "required": list(props)}


SEMANTIC_QC_CODES = ["EVIDENCE_DOES_NOT_SUPPORT", "RESEARCHER_INFERENCE_AS_USER_VOICE", "CLASSIFICATION_DOUBT",
                     "COMPOUND_NEED", "DUPLICATE_MEANING", "UNSUPPORTED_NEED", "SOLUTION_AS_NEED", "VAGUE_REQUIREMENT",
                     "RELATION_DOUBT", "SOC_RATIONALE_WEAK", "SOC_DERIVED_FROM_CATEGORY", "OTHER"]
# engine 0.26.0 (r3_ruleset v1): C-10 safeguard adequacy, C-9 constraint direction, C-11 adjudication reflection
SEMANTIC_QC_CODES_V1 = SEMANTIC_QC_CODES + ["SAFEGUARD_INADEQUATE", "SAFEGUARD_UNCLEAR", "CONSTRAINT_NOT_REFLECTED",
                                            "ADJUDICATION_NOT_REFLECTED"]


def gov_packet(rules_version: str | None) -> bool:
    """Engine 0.26.0: a packet of an r3_ruleset v1 run (R3-CANDIDATE-RULES-v1); 0.27.0: a v2 packet carries +GOV1+GOV2."""
    return bool(rules_version) and "+GOV1" in rules_version


def gov2_packet(rules_version: str | None) -> bool:
    """Engine 0.27.0: a packet of an r3_ruleset v2 run (R3-CANDIDATE-RULES-v2); 0.29.0: also a v3 packet."""
    return bool(rules_version) and "+GOV2" in rules_version


def gov3_packet(rules_version: str | None) -> bool:
    """Engine 0.29.0: a packet of an r3_ruleset v3 run (R3-CANDIDATE-RULES-v3, D-17)."""
    return bool(rules_version) and "+GOV3" in rules_version


def ind1_packet(rules_version: str | None) -> bool:
    """Engine 0.31.0: a packet of a run with independent participant ratings (config `rating_input_mode`), both conditions."""
    return bool(rules_version) and "+IND1" in rules_version


def cap1_packet(rules_version: str | None) -> bool:
    """Engine 0.35.0: a packet of a run with the shared `count_cap` (hard UR / DR limit at generation), both conditions."""
    return bool(rules_version) and "+CAP1" in rules_version


def cov1_packet(rules_version: str | None) -> bool:
    """Engine 0.41.0: a packet of a run with `r3_need_rule: "COV1"` (coverage check, no core judgement), both conditions."""
    return bool(rules_version) and "+COV1" in rules_version


def qfd1_packet(rules_version: str | None) -> bool:
    """Engine 0.42.0: a packet of a run with `r3_qfd_rule: "QFD1"` (stage-2 uncertainty / zero / assumption / DR-limit rule), both conditions."""
    return bool(rules_version) and "+QFD1" in rules_version


def gen5_packet(rules_version: str | None) -> bool:
    """Engine 0.42.0: a packet of a run configured with `r3_b1_general_routing: "B1-GEN5"` (B1 only)."""
    return bool(rules_version) and "+GEN5" in rules_version


def ids1_packet(rules_version: str | None) -> bool:
    """Engine 0.44.0: a packet of a run with `r3_id_stability: "IDS1"` (UR / DR identifier stability), both conditions."""
    return bool(rules_version) and "+IDS1" in rules_version


def gen7_packet(rules_version: str | None) -> bool:
    """Engine 0.44.0: a packet of a run configured with `r3_b1_general_routing: "B1-GEN7"` (B1 only)."""
    return bool(rules_version) and "+GEN7" in rules_version


def gen6_packet(rules_version: str | None) -> bool:
    """Engine 0.43.0: a packet of a run configured with `r3_b1_general_routing: "B1-GEN6"` (B1 only)."""
    return bool(rules_version) and "+GEN6" in rules_version


def gen4_packet(rules_version: str | None) -> bool:
    """Engine 0.41.0: a packet of a run configured with `r3_b1_general_routing: "B1-GEN4"` (B1 only)."""
    return bool(rules_version) and "+GEN4" in rules_version


def gen2_packet(rules_version: str | None) -> bool:
    """Engine 0.39.1: a packet of a run configured with `r3_b1_general_routing: "B1-GEN2"` (B1 only; A's packets never carry it)."""
    return bool(rules_version) and "+GEN2" in rules_version


def rlog1_packet(rules_version: str | None) -> bool:
    """ENG-S2-01 (engine version set at integration): a packet of a v3 run configured with `r3_revision_log: "RLOG1"` (the governed revision_log
    channel of B1's regeneration, r3_revlog.py); every other packet is byte for byte the same as in 0.29.2."""
    return bool(rules_version) and "+RLOG1" in rules_version


_REVISION_LOG_RLOG1 = {"type": "array", "items": {"type": "object", "properties": {
    "subject": {"type": "string"}, "field": {"type": "string"},
    "change_type": {"enum": ["added", "removed", "changed", "restored", "kept", "other"]},
    "reason": {"type": "string"}},
    "required": ["subject", "field", "change_type", "reason"]}}


def r3_assessments_schema(rules_version: str | None) -> dict:
    """The r3_v2_assessments contract: v2's four lists; a v3 packet adds the four D-17 lists."""
    sch = copy.deepcopy(R3_V2_ASSESSMENTS)
    if gov3_packet(rules_version):
        sch["properties"].update(copy.deepcopy(R3_V3_ASSESSMENTS))
        sch["required"] += list(R3_V3_ASSESSMENTS)
    return sch


_STR = {"type": "string"}
_STRS = {"type": "array", "items": {"type": "string"}}
# engine 0.27.0 (R3-CANDIDATE-RULES-v2): the checker's structured assessments (B1's QC and A's self-check alike)
R3_V2_ASSESSMENTS = {"type": "object", "properties": {
    "segment_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["supports", "partially_supports", "does_not_support", "no_claim",
                                              "contains_claim"]}, "reason": _STR},
        "required": ["item_id", "verdict", "reason"]}},
    "criterion_wording": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "criterion_only_segments": {"type": "array", "items": {"type": "object", "properties": {
            "segment": _STR, "criterion_id": _STR, "criterion_text": _STR},
            "required": ["segment", "criterion_id", "criterion_text"]}}, "reason": _STR},
        "required": ["item_id", "criterion_only_segments", "reason"]}},
    "redesign_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["substantive", "not_substantive", "cannot_judge"]},
        "addressed_reasons": _STRS,
        "changed_elements": {"type": "array", "items": {"enum": ["system_behavior", "trigger_context",
                                                                 "specification_items", "verification_criteria"]}},
        "old_vs_new": {"type": "array", "items": {"type": "object", "properties": {
            "element": {"enum": ["system_behavior", "trigger_context", "specification_items", "verification_criteria"]},
            "old": _STR, "new": _STR}, "required": ["element", "old", "new"]}},
        "need_effect": {"type": "object", "properties": {"text": _STR, "evidence_ids": _STRS},
                        "required": ["text", "evidence_ids"]},
        "residual_risk_comparison": _STR, "same_assumption": {"type": ["boolean", "null"]},
        "removed_capability_confirmed": {"type": "array", "items": {"type": "object", "properties": {
            "item_quote": _STR, "confirmed": {"type": "boolean"}}, "required": ["item_quote", "confirmed"]}}},
        "required": ["item_id", "verdict", "addressed_reasons", "changed_elements", "old_vs_new", "need_effect",
                     "residual_risk_comparison", "same_assumption", "removed_capability_confirmed"]}},
    "scope_decline_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["decline_acceptable", "decline_not_acceptable"]},
        "conditions": {"type": "object", "properties": {
            "core_requirement_unaffected": {"type": "boolean"}, "gap_recorded_accurately": {"type": "boolean"},
            "no_unacceptable_material_risk": {"type": "boolean"}, "evidence_and_reviews_satisfied": {"type": "boolean"}},
            "required": ["core_requirement_unaffected", "gap_recorded_accurately", "no_unacceptable_material_risk",
                         "evidence_and_reviews_satisfied"]},
        "reason": _STR}, "required": ["item_id", "verdict", "conditions", "reason"]}}},
    "required": ["segment_assessments", "criterion_wording", "redesign_assessments", "scope_decline_assessments"]}


# engine 0.29.0 (R3-CANDIDATE-RULES-v3, D-17): the four added assessment lists of a v3 packet
R3_V3_ASSESSMENTS = {
    "prior_claim_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["still_asserted", "removed", "now_supported"]},
        "current_segment": _STR, "reason": _STR}, "required": ["item_id", "verdict", "current_segment", "reason"]}},
    "inference_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["reasonable", "not_reasonable"]}, "reason": _STR},
        "required": ["item_id", "verdict", "reason"]}},
    "coverage_effect_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["full", "partial"]}, "reason": _STR},
        "required": ["item_id", "verdict", "reason"]}},
    "counterevidence_removal_assessments": {"type": "array", "items": {"type": "object", "properties": {
        "item_id": _STR, "verdict": {"enum": ["justified", "not_justified"]}, "reason": _STR},
        "required": ["item_id", "verdict", "reason"]}}}


V0107_ENGINE_STAMPS = ("pair_id", "screen_rule_version", "screened_at")  # written by the engine, not the agent


CSI_DR_DETAIL_KEYS = ("dr_type", "depends_on", "design_assumptions")  # engine 0.8.0: in the contract of CSI runs only
# engine 0.10.0 (handbook v0.10.8): in the contract of v0.10.8 runs only (v0.10.7 packets stay byte-identical)
V0108_UR_DETAIL_KEYS = ("classification_rationale", "justification")
V0108_DR_DETAIL_KEYS = ("functional_objective", "principal_requirement", "verification_criteria", "evidence_basis")
V0108_RELATION_NOTE_KEYS = ("ur_objective", "dr_mechanism", "strength_rationale")
V0108_IMPORTANCE_KEYS = ("unmet_consequences", "frequency_note")
# engine 0.17.0 (R3 B5, RD-R3-SHEET-20261130): R3 method audit fields, in the contract of R3 runs only (packets of every
# other run stay byte-identical); the same keys for the MAS agents and the condition-A single LLM
R3_UR_DETAIL_KEYS = ("core_need",)
R3_DR_DETAIL_KEYS = ("r3_assumption",)
# engine 0.26.0 (r3_ruleset v1, C-10): the assumption-level records replace r3_assumption in v1 packets only
R3_GOV_DR_DETAIL_KEYS = ("r3_justification", "r3_assumptions")
R3_COVERAGE_KEYS = ("improvement",)
R3_NEGATIVE_KEYS = ("need_id",)
R3_STAGE1_KEYS = ("evidence_links", "scope_expansion_requests")
R3_STAGE2_KEYS = ("evidence_links", "dr_conflicts", "scope_expansion_requests")
# engine 0.18.0 (R3 B6): condition A's self-check and self-revision tasks (same single LLM, new packets; A rule ①-⑤)
SELF_REVISE_STAGE_TASK = {"self_revise_needs": "structure_needs", "self_revise_requirements": "translate_qfd"}
# the rule sections a task gets: a self-revision those of the stage task it revises; the self-check the checking
# criteria every rule set states for the semantic check (the same criteria text; A differs from B1 in independence,
# not in criteria)
RULES_TASK = dict(SELF_REVISE_STAGE_TASK, self_check="semantic_qc")


def r3_packet(rules_version: str | None) -> bool:
    return bool(rules_version) and "+R3" in rules_version


def _drop_enum(prop: dict, value: str) -> None:
    if isinstance(prop, dict) and isinstance(prop.get("enum"), list):
        prop["enum"] = [e for e in prop["enum"] if e != value]


def _gate_keys(item: dict, keys: tuple, on: bool) -> None:
    """Make `keys` required (on) or drop them from the contract (off)."""
    if on:
        item["required"] = list(item.get("required") or []) + [k for k in keys if k not in (item.get("required") or [])]
    else:
        item["properties"] = {k: v for k, v in item["properties"].items() if k not in keys}
        item["required"] = [k for k in item.get("required") or [] if k not in keys]


def _v0107_props(envelope: str, keys: tuple, csi: bool = False, v0108: bool = False, r3: bool = False,
                 gov: bool = False, gov2: bool = False, cov1: bool = False) -> dict:
    """v0.10.7 envelope sections for a subagent's output contract, taken from the engine schema. The optional
    CSI-0.1 fields are part of the contract only for a CSI run, the v0.10.8 fields only for a v0.10.8 run, the R3
    fields (engine 0.17.0) only for an R3 run (packets of other runs stay identical)."""
    props = get_schema(envelope)["properties"]
    out = {k: copy.deepcopy(props[k]) for k in keys}
    if out.get("ur_details"):
        _gate_keys(out["ur_details"]["items"], R3_UR_DETAIL_KEYS, r3 and not cov1)  # 0.41.0 (COV1): no core_need
        # engine 0.27.0 (v2, R-8 / C2 / C4): the UR text map, the clarified core basis - only in v2 packets
        item = out["ur_details"]["items"]
        _gate_keys(item, ("r3_text_map",), gov2)
        sub = (item["properties"].get("sub_aspects") or {}).get("items")
        if sub:
            _gate_keys(sub, ("r3_text_map",), gov2)
        cn = item["properties"].get("core_need")
        if cn and not gov2:
            _drop_enum(cn["properties"]["basis"], "registered_criterion_clarified")
            cn["properties"].pop("clarification_ids", None)
    if out.get("candidate_needs") and not r3:
        _drop_enum(out["candidate_needs"]["items"]["properties"]["disposition"], "out_of_scope")
    if out.get("coverage"):
        item = out["coverage"]["items"]
        _gate_keys(item, R3_COVERAGE_KEYS, r3)
        if not r3:
            _drop_enum(item["properties"]["aspect_coverage"]["items"]["properties"]["status"], "out_of_scope")
    if out.get("negative_impacts"):
        _gate_keys(out["negative_impacts"]["items"], R3_NEGATIVE_KEYS, r3)
    dd = out.get("dr_details")
    if dd:
        item = dd["items"]
        spec = item["properties"]["specification_items"]["items"]
        if csi:
            item["required"] = list(item["required"]) + list(CSI_DR_DETAIL_KEYS)
            spec["required"] = list(spec["required"]) + ["basis"]
        else:
            item["properties"] = {k: v for k, v in item["properties"].items() if k not in CSI_DR_DETAIL_KEYS}
            spec["properties"] = {k: v for k, v in spec["properties"].items() if k != "basis"}
        _gate_keys(item, V0108_DR_DETAIL_KEYS, v0108)
        _gate_keys(item, R3_DR_DETAIL_KEYS, r3 and not gov)
        _gate_keys(item, R3_GOV_DR_DETAIL_KEYS, r3 and gov)
        _gate_keys(item, ("redesign",), gov2)  # engine 0.27.0 (v2): D-22 E3, section 3, C6 - only in v2 packets
        ra = (item["properties"].get("r3_assumptions") or {}).get("items")
        if ra and gov2:
            _gate_keys(ra, ("supersedes",), True)
        elif ra:  # v1 packets stay byte-identical (no empty "required" list is added)
            ra["properties"].pop("supersedes", None)
    if out.get("relation_notes"):
        _gate_keys(out["relation_notes"]["items"], V0108_RELATION_NOTE_KEYS, v0108)
    if out.get("ur_details"):
        _gate_keys(out["ur_details"]["items"], V0108_UR_DETAIL_KEYS, v0108)
    rs = out.get("roof_screening")
    if rs:
        item = rs["items"]
        item["properties"] = {k: v for k, v in item["properties"].items() if k not in V0107_ENGINE_STAMPS}
        item["required"] = [k for k in item["required"] if k not in V0107_ENGINE_STAMPS]
    return out


_SELF_REVISION_LOG = {"type": "array", "items": {"type": "object", "properties": {
    "issue_key": {"type": "string"}, "applied": {"type": "boolean"}, "note": {"type": "string"}},
    "required": ["issue_key", "applied", "note"]}}


def llm_output_schema(task: str, rules_version: str = "v0.10") -> dict:
    base = (rules_version or "v0.10").split("+")[0]
    v0107 = base in ("v0.10.7", "v0.10.8")
    v0108 = base == "v0.10.8"
    csi = csi_packet(rules_version)
    r3 = r3_packet(rules_version)
    if task == "assess_importance":  # 0.6.0 (v0.10.7 G2-01): k candidates by the need structurer after G1
        item = copy.deepcopy(get_schema("importance_proposal"))
        _gate_keys(item, V0108_IMPORTANCE_KEYS, v0108)  # 0.10.0: consequences of the unmet need (v0.10.8 only)
        sch = _envelope("proposals", item)
    elif task == "context_analysis":
        base = get_schema("context_analysis_output")
        sch = _envelope(None, None, {
            "context_summaries": base["properties"]["context_summaries"],
            "risks": {"type": "array", "items": {"type": "string"}}})
    elif task in ("structure_needs", "revise_needs", "self_revise_needs"):
        change = {"type": "object", "properties": {"from": {"type": "array", "items": {"type": "string"}},
                                                   "into": {"type": "array", "items": {"type": "string"}},
                                                   "note": {"type": "string"}},
                  "required": ["from", "into", "note"]}
        alt = {"type": "object", "properties": {
            "experience_level": {"type": ["string", "null"], "enum": LEVELS + [None]},
            "design_category": {"type": ["string", "null"], "enum": CATEGORIES + [None]},
            "reason": {"type": "string"}}, "required": ["experience_level", "design_category", "reason"]}
        sch = _envelope("needs", get_schema("structured_need"), {
            "dedup_review": {"type": "object", "properties": {
                "performed": {"type": "boolean"}, "merges": {"type": "array", "items": change},
                "splits": {"type": "array", "items": change}, "note": {"type": ["string", "null"]}},
                "required": ["performed", "merges", "splits", "note"]},
            # every UR whose evidence leaves another PRIMARY classification plausible
            "classification_review": {"type": "array", "items": {"type": "object", "properties": {
                "need_id": {"type": "string"}, "alternatives": {"type": "array", "items": alt}},
                "required": ["need_id", "alternatives"]}}})
        if v0107:  # 0.6.0 (v0.10.7 G1-01/02/04): candidate -> formal UR trace, support type, limit note
            keys = ("candidate_needs", "ur_details", "limit_note") + (("evidence_audit",) if v0108 else ()) \
                + (R3_STAGE1_KEYS if r3 else ())
            for k, v in _v0107_props("stage1_output", keys, v0108=v0108, r3=r3,
                                     gov2=gov2_packet(rules_version), cov1=cov1_packet(rules_version)).items():
                sch["properties"][k] = v
                sch["required"].append(k)
        if task == "self_revise_needs":  # engine 0.18.0 (R3 B6): A's own revision of its stage-1 output
            sch["properties"]["revision_log"] = _SELF_REVISION_LOG
            sch["required"].append("revision_log")
        if task == "revise_needs":  # targeted revision after a G1 human adjudication
            sch["properties"]["revision_log"] = {"type": "array", "items": {"type": "object", "properties": {
                "need_id": {"type": "string"}, "applied": {"type": "boolean"}, "note": {"type": "string"}},
                "required": ["need_id", "applied", "note"]}}
            sch["required"].append("revision_log")
    elif task in ("translate_qfd", "revise_requirements", "self_revise_requirements"):
        extra = {"roof": {"type": "array", "items": get_schema("roof_correlation")},
                 "mandatory_review_tags": {"type": "array", "items": get_schema("mandatory_review_tag")}}
        if task == "translate_qfd" and not v0107:  # 0.5.0 (RD-G2IMP-20261113); v0.10.7: the need structurer proposes k
            extra["importance_proposals"] = {"type": "array", "items": get_schema("importance_proposal")}
        if v0107:  # 0.6.0 (v0.10.7 G2-02/03/04)
            extra.update(_v0107_props("stage2_output", ("dr_details", "relation_notes", "coverage",
                                                        "negative_impacts", "roof_screening")
                                      + (R3_STAGE2_KEYS if r3 else ()), csi=csi, v0108=v0108, r3=r3,
                                      gov=gov_packet(rules_version), gov2=gov2_packet(rules_version)))
        sch = _envelope("requirements", get_schema("qfd_requirement"), extra)
        if task == "self_revise_requirements":  # engine 0.18.0 (R3 B6): A's own revision of its stage-2 output
            sch["properties"]["revision_log"] = _SELF_REVISION_LOG
            sch["required"].append("revision_log")
        if task == "revise_requirements":  # targeted revision after a G2 human decision (E-1)
            sch["properties"]["revision_log"] = {"type": "array", "items": {"type": "object", "properties": {
                "subject": {"type": "string"}, "applied": {"type": "boolean"}, "note": {"type": "string"}},
                "required": ["subject", "applied", "note"]}}
            sch["required"].append("revision_log")
    elif task == "evaluate_soc":
        extra = None
        if csi:  # engine 0.8.0 CSI-0.1 P0-4 / P1-7: per-dimension mechanism records and abstain diagnoses
            props = get_schema("stage3_output")["properties"]
            extra = {k: copy.deepcopy(props[k]) for k in ("dimension_rationales", "abstain_diagnoses")}
        sch = _envelope("assessments", get_schema("soc_assessment"), extra)
    elif task == "self_check":  # engine 0.18.0 (R3 B6): A checks its own stage output (not a QC, not a Gate)
        v2 = gov2_packet(rules_version)  # engine 0.27.0: A's self-check reports the v1 codes too (E7 parity, P1)
        finding = {"type": "object", "properties": {
            "subject": {"type": "string"}, "code": {"enum": SEMANTIC_QC_CODES_V1 if v2 else SEMANTIC_QC_CODES},
            "message": {"type": "string"}, "evidence_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["subject", "code", "message", "evidence_ids"]}
        verdict = {"type": "object", "properties": {
            "item_id": {"type": "string"}, "verdict": {"enum": ["ok", "finding", "not_applicable"]},
            "note": {"type": "string"}}, "required": ["item_id", "verdict"]}
        sch = {"type": "object", "properties": {
            "stage": {"enum": ["stage1", "stage2"]}, "findings": {"type": "array", "items": finding},
            "checklist_results": {"type": "array", "items": verdict}, "status": {"enum": ["completed", "abstain"]}},
            "required": ["stage", "findings", "checklist_results", "status"]}
        if v2:
            sch["properties"]["r3_v2_assessments"] = r3_assessments_schema(rules_version)
            sch["required"].append("r3_v2_assessments")
    elif task == "semantic_qc":
        gov = gov_packet(rules_version)  # engine 0.26.0: v1 codes and the change classification (D-3)
        finding = {"type": "object", "properties": {
            "subject": {"type": "string"}, "code": {"enum": SEMANTIC_QC_CODES_V1 if gov else SEMANTIC_QC_CODES},
            "message": {"type": "string"}, "evidence_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["subject", "code", "message", "evidence_ids"]}
        verdict = {"type": "object", "properties": {  # Q-2 ledger: one entry per inputs.checklist item
            "item_id": {"type": "string"}, "verdict": {"enum": ["ok", "finding", "not_applicable"]},
            "note": {"type": "string"}}, "required": ["item_id", "verdict"]}
        sch = {"type": "object", "properties": {
            "gate_id": {"enum": ["G1", "G2", "G3"]}, "findings": {"type": "array", "items": finding},
            "reviewed_subjects": {"type": "array", "items": {"type": "string"}},
            "checklist_results": {"type": "array", "items": verdict},
            "status": {"enum": ["completed", "abstain"]}},
            "required": ["gate_id", "findings", "reviewed_subjects", "checklist_results", "status"]}
        if gov2_packet(rules_version):  # engine 0.27.0 (v2): the structured assessments of inputs.r3_v2 items
            sch["properties"]["r3_v2_assessments"] = r3_assessments_schema(rules_version)
            sch["required"].append("r3_v2_assessments")
        if gov:
            sch["properties"]["change_classifications"] = {"type": "array", "items": {
                "type": "object", "properties": {"subject": {"type": "string"},
                                                 "verdict": {"enum": ["substantive", "wording"]},
                                                 "reason": {"type": "string"}},
                "required": ["subject", "verdict", "reason"]}}
    else:
        raise ValueError(task)
    if rlog1_packet(rules_version) and task in ("structure_needs", "translate_qfd"):
        sch["properties"]["revision_log"] = copy.deepcopy(_REVISION_LOG_RLOG1)  # optional: a first output has none
    out = _sanitize(sch)
    # optional provenance note; the engine strips it before validating the payload
    out["properties"]["_meta"] = {"type": "object", "additionalProperties": False,
                                  "properties": {"subagent": {"type": "string"}, "notes": {"type": "string"}}}
    return out


# ----------------------------------------------------------------- guards
def transfer_problems(inputs: dict, source_evidence: list, authorization: dict | None) -> list[str]:
    """Every reason the packet inputs may not go to Claude Code, in the order the guard checks them (engine 0.9.2:
    the one check the guard raises on and the G1 pre-check / submission validation report from)."""
    auth = authorization or {}
    out = []
    # research-use authorization, ethics approval and third-party AI usage are researcher-managed outside the system
    # (2026-12-12): only the de-identification flag and the identifier scan below remain
    if not auth.get("deidentified"):
        out.append("case authorization 'deidentified' is not true")
    full = {e["evidence_id"]: e for e in source_evidence}
    for item in inputs.get("evidence", []):
        rec = full.get(item.get("evidence_id"))
        if rec is None:
            out.append(f"evidence {item.get('evidence_id')} has no checked source record")
            continue
        ok, why = ev.usable_for_external_llm(rec, auth)
        if not ok:
            out.append(f"evidence {item.get('evidence_id')}: {why}")
    flags = ev.pii_flags(json.dumps(inputs, ensure_ascii=False))
    if flags:
        out.append(f"possible identifiers in task inputs: {flags}")
    return out


def guard_external_transfer(task: AgentTask) -> None:
    """Claude Code is an external AI service. Refuse before anything is written."""
    problems = transfer_problems(task.inputs, task.source_evidence, task.authorization)
    if problems:
        raise ExternalTransferBlocked(problems[0])


# ----------------------------------------------------------------- backends
class NullBackend:
    spec = {"type": "none"}

    def generate(self, task: AgentTask) -> BackendResult:
        return BackendResult(None, "none", "none", "none",
                             notes=["no semantic backend configured; nothing generated"])


class FileBackend:
    """Reads <dir>/<file>.json, or <stem>.rev<attempt>.json when a revision exists."""
    FILES = {
        "context_analysis": ("context_analysis.json",),
        "structure_needs": ("structured_needs.json",),
        "revise_needs": ("revised_needs.json",),
        "translate_qfd": ("qfd_requirements.json", "roof_correlations.json", "mandatory_review_tags.json",
                          "importance_proposals.json"),
        "assess_importance": ("importance_proposals.json",),
        "revise_requirements": ("revised_requirements.json",),
        "evaluate_soc": ("soc_assessments.json",),
        "semantic_qc": ("semantic_qc.json",),
    }

    def __init__(self, directory, provenance: str):
        if provenance not in ("synthetic_fixture", "human_authored"):
            raise ValueError("provenance must be synthetic_fixture or human_authored")
        self.dir = Path(directory)
        self.provenance = provenance
        self.spec = {"type": "file", "dir": str(self.dir), "provenance": provenance}

    def _pick(self, name: str, attempt: int) -> Path | None:
        stem = name[:-5]
        for n in range(attempt, 1, -1):
            p = self.dir / f"{stem}.rev{n}.json"
            if p.exists():
                return p
        p = self.dir / name
        return p if p.exists() else None

    def generate(self, task: AgentTask) -> BackendResult:
        names = self.FILES[task.task]
        main = self._pick(names[0], task.attempt)
        if main is None:
            return BackendResult(None, f"file:{self.provenance}", "file-backend:no-prompt", self.provenance,
                                 notes=[f"no {names[0]} in {self.dir}; nothing generated"])
        raw = {names[0]: read_json(main)}
        used = [main]
        for aux in names[1:]:
            p = self._pick(aux, task.attempt)
            if p is not None:
                raw[aux] = read_json(p)
                used.append(p)
        digest = sha256_text("".join(p.read_text(encoding="utf-8") for p in used))[:12]
        notes = [f"served from {', '.join(p.name for p in used)}"]
        payload = raw[names[0]]
        if task.task == "translate_qfd":
            reqs = payload["requirements"] if isinstance(payload, dict) else payload
            payload = {"requirements": reqs,
                       "roof": raw.get("roof_correlations.json", []),
                       "mandatory_review_tags": raw.get("mandatory_review_tags.json", [])}
            if "importance_proposals.json" in raw:  # optional: absent = a legacy output with no AI importance
                ip = raw["importance_proposals.json"]
                payload["importance_proposals"] = ip["proposals"] if isinstance(ip, dict) else ip
        if self.provenance == "synthetic_fixture":
            payload, n = _demote_fixture_approvals(payload)
            if n:
                notes.append(f"{n} fixture status 'approved' served as 'proposed' (agents cannot self-approve)")
        return BackendResult(payload, f"file:{self.provenance}:{digest}", "file-backend:no-prompt",
                             self.provenance, notes=notes)


def _demote_fixture_approvals(payload):
    count = 0

    def walk(o):
        nonlocal count
        if isinstance(o, dict):
            if o.get("status") == "approved":
                o["status"] = "proposed"
                count += 1
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    payload = copy.deepcopy(payload)
    walk(payload)
    return payload, count


class ClaudeCodeTaskBackend:
    """Task-packet exchange with Claude Code subagents (no API, no network)."""

    def __init__(self, tasks_dir=None):
        self.dir = Path(tasks_dir) if tasks_dir else None
        self.spec = {"type": "claude_code", "tasks_dir": str(self.dir) if self.dir else None}

    def bind(self, run_dir) -> None:
        """Default packet location: <run_dir>/agent_tasks (isolated per run/condition)."""
        if self.dir is None:
            self.dir = Path(run_dir) / "agent_tasks"
            self.spec["tasks_dir"] = str(self.dir)

    @staticmethod
    def task_id(task: AgentTask) -> str:
        rep = f"__r{task.replicate}" if task.replicate > 1 else ""
        return f"{task.agent_id}__{task.task}__a{task.attempt}__{sha256_obj(task.inputs)[:8]}{rep}"

    def paths(self, task: AgentTask) -> tuple[Path, Path]:
        d = self.dir / self.task_id(task)
        return d / "task.json", d / "output.json"

    def _packet(self, task: AgentTask, task_id: str, out_path: Path, subagent: str, declared: str,
                prompt_version: str, instructions: str) -> dict:
        packet = {"task_id": task_id, "subagent": subagent, "agent_id": task.agent_id,
                  "task": task.task, "case_id": task.case_id, "attempt": task.attempt, "replicate": task.replicate,
                  "created_at": now_iso(),
                  "declared_model": declared, "prompt_version": prompt_version, "instructions": instructions,
                  "revision_notes": task.revision_notes, "inputs": task.inputs,
                  "inputs_hash": sha256_obj(task.inputs), "output_path": str(out_path.resolve()),
                  "output_schema": llm_output_schema(task.task, task.rules_version)}
        if task.rules_version != "v0.10":
            packet["handbook_rules"] = task.rules_version
        return packet

    def _pending(self, task: AgentTask, task_id: str, subagent: str, declared: str, run_dir: Path | None = None,
                 tech_index: int = 1) -> AgentTaskPending:
        d = self.dir / task_id
        info = {"task_id": task_id, "subagent": subagent, "agent_id": task.agent_id, "task": task.task,
                "packet_path": str((d / "task.json").resolve()), "output_path": str((d / "output.json").resolve()),
                "declared_model": declared}
        if run_dir is not None:  # 0.13.0 control plane: a packet is dispatched only after an atomic claim
            info["claim_command"] = f"python -m smpf_mas claim-packet {run_dir} {task_id}"
            info["technical_attempt"] = tech_index
        return AgentTaskPending(info)

    def _generate_controlled(self, task: AgentTask, rc) -> BackendResult:
        """Engine 0.13.0 (R3 B1; C02-C04, D07). The packet is written once and registered; its answer is consumed
        only through control.RunControl.consume (claim, allowlist, path, generation and packet-hash checks, read-only
        snapshot, audit mirror). An unreadable answer is a technical failure: a new technical attempt
        (<task_id>__t2, __t3) is issued instead of an abstention; after MAX_TECHNICAL_RETRIES the run pauses for the
        person (TechnicalRetryExhausted)."""
        from .. import control
        base = self.task_id(task)
        subagent = SUBAGENTS[task.agent_id]
        instructions, prompt_version = compose_prompt(task.agent_id, task.task, task.rules_version)
        declared = declared_subagent_model(subagent)
        meta_base = dict(model_version=f"claude-code:{subagent}:{declared}", prompt_version=prompt_version,
                         provenance="claude_code_subagent")
        chain = rc.chain(base)
        cur = chain[-1] if chain else None
        while True:
            if cur is None or cur["state"] == "rejected_technical":
                idx = 1 if cur is None else cur["tech_index"] + 1
                tid = base if idx == 1 else f"{base}__t{idx}"
                guard_external_transfer(task)  # nothing is written for unauthorised data
                d = self.dir / tid
                packet = self._packet(task, tid, d / "output.json", subagent, declared, prompt_version, instructions)
                if idx > 1:
                    packet["technical_attempt"] = idx
                    packet["technical_retry_of"] = cur["task_id"]
                control.write_packet(rc, d, packet, base_id=base, tech_index=idx, kind="agent_task")
                raise self._pending(task, tid, subagent, declared, rc.run_dir, idx)
            if cur["state"] == "technical_exhausted":
                raise control.TechnicalRetryExhausted(
                    f"{base}: no usable answer after the initial attempt and {control.MAX_TECHNICAL_RETRIES} automatic "
                    f"technical retries (last: {cur['reason']}). The run pauses; the person removes the cause and "
                    f"grants another attempt with `python -m smpf_mas packet-retry {rc.run_dir} {base} --reason ...`.")
            out = rc.run_dir / cur["packet_dir"] / "output.json"
            if cur["state"] in control.LIVE_STATES and not out.exists():
                raise self._pending(task, cur["task_id"], subagent, declared, rc.run_dir, cur["tech_index"])
            res = rc.consume(cur["task_id"])
            if res["status"] == "technical":
                r = rc.reject_technical(cur["task_id"], res["reason"], res["output_sha256"])
                cur = rc.packet(cur["task_id"])
                if r["state"] == "technical_exhausted":
                    continue  # raises TechnicalRetryExhausted above
                continue      # issues the next technical attempt
            raw = res["payload"]
            meta = raw.pop("_meta", None)
            notes = [f"ingested {cur['task_id']}/output.json (sha {sha256_obj(raw)[:12]}; file sha256 "
                     f"{res['output_sha256'][:12]}; {res['status']}; technical attempt {cur['tech_index']})"]
            if meta:
                notes.append(f"subagent meta: {json.dumps(meta, ensure_ascii=False)[:300]}")
            return BackendResult(raw, notes=notes, **meta_base)

    def generate(self, task: AgentTask) -> BackendResult:
        from .. import control
        rc = control.for_tasks_dir(self.dir)
        if rc is not None:
            with rc:
                return self._generate_controlled(task, rc)
        packet_path, out_path = self.paths(task)
        subagent = SUBAGENTS[task.agent_id]
        instructions, prompt_version = compose_prompt(task.agent_id, task.task, task.rules_version)
        declared = declared_subagent_model(subagent)
        if out_path.exists():
            base = dict(model_version=f"claude-code:{subagent}:{declared}", prompt_version=prompt_version,
                        provenance="claude_code_subagent")
            try:
                raw = json.loads(out_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                return BackendResult(None, error=f"{out_path.name} is not valid JSON: {exc}", **base)
            meta = raw.pop("_meta", None) if isinstance(raw, dict) else None
            notes = [f"ingested {out_path.relative_to(self.dir)} (sha {sha256_obj(raw)[:12]})"]
            if meta:
                notes.append(f"subagent meta: {json.dumps(meta, ensure_ascii=False)[:300]}")
            return BackendResult(raw, notes=notes, **base)
        guard_external_transfer(task)  # nothing is written for unauthorised data
        packet = self._packet(task, self.task_id(task), out_path, subagent, declared, prompt_version, instructions)
        packet_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = packet_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, packet_path)
        raise AgentTaskPending({"task_id": packet["task_id"], "subagent": subagent, "agent_id": task.agent_id,
                                "task": task.task, "packet_path": str(packet_path.resolve()),
                                "output_path": packet["output_path"], "declared_model": declared})


def backend_from_spec(spec: dict | None):
    spec = spec or {"type": "none"}
    t = spec.get("type")
    if t == "none":
        return NullBackend()
    if t == "file":
        return FileBackend(spec["dir"], spec["provenance"])
    if t == "claude_code":
        return ClaudeCodeTaskBackend(spec["tasks_dir"])
    raise ValueError(f"unknown backend type {t!r} (API backends are intentionally not supported)")


def timed_generate(backend, task: AgentTask):
    """AgentTaskPending propagates to the coordinator; transfer refusals become abstentions."""
    start = time.perf_counter()
    try:
        result = backend.generate(task)
    except ExternalTransferBlocked as exc:
        result = BackendResult(None, "n/a", "n/a", "blocked", error=f"external transfer blocked: {exc}")
    return result, (time.perf_counter() - start) * 1000.0
