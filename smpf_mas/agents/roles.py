"""Seven runtime agent roles (04/00) plus the condition-A single LLM.

Autonomy and permission differences are enforced, not just described:
  * uses_llm      - whether the role may call a semantic backend at all
  * proposes      - may write candidate domain content (never 'approved')
  * memory ACL    - smpf_mas.memory.ACL (read / write / supplementary retrieve)
  * may_block     - may issue gate decisions
  * may_route     - may change workflow state and open human requests
"""
from __future__ import annotations

from dataclasses import dataclass

from ..util import SPEC_DIRS, spec_file


@dataclass(frozen=True)
class RoleSpec:
    agent_id: str
    name_zh: str
    autonomy: str
    uses_llm: bool
    proposes: bool
    may_block: bool
    may_route: bool
    stage: str | None
    can: str
    cannot: str
    spec_file: str


ROLES: dict[str, RoleSpec] = {r.agent_id: r for r in [
    RoleSpec("context_analyst", "情境分析代理", "anticipatory (預期型)", True, True, False, False,
             "need_structuring", "解讀使用情境與 Evidence 脈絡", "定案分類／補造需求", "context_analyst.md"),
    RoleSpec("need_structurer", "需求結構化代理", "constrained prescriptive (受約束處方型)", True, True, False, False,
             "need_structuring", "形成、分類候選 UR", "無證據新增 UR", "need_structurer.md"),
    RoleSpec("qfd_translator", "QFD 需求轉譯代理", "prescriptive (處方型)", True, True, False, False,
             "qfd_translation", "擬 DR、UR–DR 關係", "改 SOC 或最終排序", "qfd_translator.md"),
    RoleSpec("soc_evaluator", "SOC 評估代理", "constrained prescriptive (受約束處方型)", True, True, False, False,
             "soc_evaluation", "提 1–7 分與證據", "改 UR、DR、公式", "soc_evaluator.md"),
    RoleSpec("prioritizer", "優先排序代理", "reactive / rule-based (反應／規則型)", False, False, False, False,
             "joint_prioritization", "調用固定程式", "自改公式／權重", "prioritizer.md"),
    # Hard checks are deterministic code; the LLM is used only for an advisory
    # semantic review whose findings can escalate but never edit domain content.
    RoleSpec("quality_checker", "品質檢核代理", "supervisory (監督型)", True, False, True, False,
             None, "檢查、阻擋、要求重做", "直接更改領域答案", "quality_checker.md"),
    RoleSpec("coordinator", "協調治理代理", "supervisory + anticipatory (監督＋預期型)", False, False, False, True,
             None, "派送、狀態、權限、人工介入", "自行覆寫專業判斷", "coordinator.md"),
]}

SINGLE_LLM = RoleSpec("single_llm", "單一 LLM 基準", "single generalist (condition A)", True, True, False, False,
                      None, "依序完成四階段結構化輸出", "QC／Gate／協調治理／人工升級（A 條件不具備）", "")


def role_spec_text(agent_id: str, r3: bool = False) -> str:
    """The role specification of 04_Agent_Roles_and_Permissions (engine 0.20.0: the pinned v0.10 text for runs of
    the earlier rule sets, the live package text for R3 runs)."""
    spec = ROLES.get(agent_id)
    if not spec or not spec.spec_file:
        return ""
    return spec_file(f"{SPEC_DIRS['agents'].name}/{spec.spec_file}", r3).read_text(encoding="utf-8")
