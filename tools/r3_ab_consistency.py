"""R3 B8: A / B1 consistency of the shared rules and prompts (hash table, read-only).

Under rule revision R3 the two conditions must receive the same substantive rules (v0.11 CLAUDE.md: "Both share
substantive rules"). For every task both conditions perform, the composed instructions of A (single LLM) and of the
B1 agent must be byte-identical once the B1 role specification is taken out (the role split is the experimental
difference). A's self-check must carry the same R3 QC criteria as B1's semantic QC. The researcher's package templates
must give both conditions the same common analysis rules. Prints a JSON table of SHA-256 values; exit 1 on a mismatch.

    python tools/r3_ab_consistency.py [--out table.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from smpf_mas.agents.backends import PKG, compose_prompt  # noqa: E402
from smpf_mas.agents.roles import role_spec_text  # noqa: E402

R3_RULES = "v0.10.8+R-v0.10.10+R3"  # packet_rules() of an R3 config (v0.10.8 + v0.10.10 overlay + R3)
SHARED = {"context_analysis": "context_analyst", "structure_needs": "need_structurer", "translate_qfd": "qfd_translator"}
TEMPLATES = ROOT / "configs" / "isolation" / "templates"


def sha(t) -> str:
    return hashlib.sha256(t if isinstance(t, bytes) else t.encode("utf-8")).hexdigest()


def without_role(text: str, agent_id: str) -> str:
    role = role_spec_text(agent_id, True)
    block = f"\n\n# Role specification (04_Agent_Roles_and_Permissions)\n{role}"
    return text.replace(block, "", 1) if role else text


def r3_section(text: str) -> str:
    m = re.search(r"# R3 common analysis rules.*", text, flags=re.S)
    return m.group(0).split("\n\n# CSI-0.1")[0] if m else ""


def table() -> dict:
    rows, ok = [], True
    for task, agent in SHARED.items():
        a, _ = compose_prompt("single_llm", task, R3_RULES)
        b, _ = compose_prompt(agent, task, R3_RULES)
        same = a == without_role(b, agent)
        ok &= same
        rows.append({"task": task, "A": sha(a), "B1_without_role": sha(without_role(b, agent)),
                     "B1_role_spec": sha(role_spec_text(agent, True)), "identical": same})
    a_chk, _ = compose_prompt("single_llm", "self_check", R3_RULES)
    b_qc, _ = compose_prompt("quality_checker", "semantic_qc", R3_RULES)
    qc = r3_section(b_qc)
    crit = qc.split("\n", 1)[1] if qc else ""
    same_qc = bool(crit) and crit.strip().split("\n\n")[0] in a_chk
    ok &= same_qc
    rows.append({"task": "self_check (A) / semantic_qc (B1)", "B1_r3_criteria": sha(crit),
                 "A_contains_B1_criteria": same_qc})
    tmpl = {}
    for p in sorted((TEMPLATES / "A" / "共同分析規則").rglob("*")):
        if p.is_file():
            rel = p.relative_to(TEMPLATES / "A").as_posix()
            q = TEMPLATES / "B1" / rel
            same = q.is_file() and q.read_bytes() == p.read_bytes()
            ok &= same
            tmpl[rel] = {"sha256": sha(p.read_bytes()), "identical_in_B1": same}
    live = ROOT / "02_SMPF_Method_Rules" / "00_兩組共同分析規則_R3.md"
    common_doc = {"path": live.relative_to(ROOT).as_posix(), "present": live.is_file(),
                  "sha256": sha(live.read_bytes()) if live.is_file() else None}
    if live.is_file():
        tpl = TEMPLATES / "A" / "共同分析規則" / "01_兩組共同分析規則.md"
        common_doc["equals_template_copy"] = tpl.is_file() and tpl.read_bytes() == live.read_bytes()
        ok &= common_doc["equals_template_copy"]
    return {"rules_version": R3_RULES, "prompts": rows, "templates_common_rules": tmpl,
            "package_common_rules": common_doc, "rules_r3_md": sha((PKG / "prompts" / "rules_r3.md").read_bytes()),
            "consistent": ok}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    t = table()
    text = json.dumps(t, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if t["consistent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
