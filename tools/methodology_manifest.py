"""P0: methodology-invariance manifest (read-only).

Hashes every file the SMPF methodology lives in, and the source of the engine pieces that must
not change (scoring, Gate decision logic, non-QC prompt sections). `build` writes a JSON baseline;
`check` re-hashes and reports every difference. Nothing is ever written to the project or the
v0.10 package.

  python -B tools/methodology_manifest.py build --out manifest.json [--package-dir DIR]
  python -B tools/methodology_manifest.py check --manifest manifest.json [--package-dir DIR]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE_FOLDERS = ["00_Data_Intake", "01_Project_Brief", "02_SMPF_Method_Rules", "03_QFD_SOC_Scoring",
                   "04_Agent_Roles_and_Permissions", "05_Workflow_and_Stage_Gates",
                   "06_Data_Schemas_and_Evidence", "07_Pilot_Cases", "08_Evaluation_Protocol"]
PACKAGE_ROOT_FILES = ["CLAUDE.md", "README.md", "DECISION_REGISTER.md", "CHANGELOG_v09.md", "CHANGELOG_v010.md",
                      "PACKAGE_COMPLETENESS.json"]
# engine files that carry the formulas / ranking logic: byte-identical required
ENGINE_FROZEN = ["smpf_mas/scoring.py", "smpf_mas/calc.py", "smpf_mas/sensitivity.py"]
# (file, function) whose source decides a Gate outcome: AST-normalised source hash
GATE_FUNCS = [("smpf_mas/agents/quality.py", n) for n in
              ("_finish", "check_g1", "check_g2", "check_g3", "check_g4")]
# prompt sections that carry method wording; the semantic_qc section is the only one allowed to change
PROMPT_FILE = "smpf_mas/prompts/tasks.md"
PROMPT_FROZEN_SECTIONS = ["context_analysis", "structure_needs", "revise_needs", "translate_qfd",
                          "revise_requirements", "evaluate_soc"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def file_hashes(base: Path) -> dict:
    out = {}
    for folder in PACKAGE_FOLDERS:
        for p in sorted((base / folder).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                out[p.relative_to(base).as_posix()] = sha(p.read_bytes())
    for name in PACKAGE_ROOT_FILES + [p.name for p in base.glob("SMPF-MAS*.docx")]:
        p = base / name
        if p.is_file():
            out[name] = sha(p.read_bytes())
    return out


def func_hash(path: Path, name: str):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return sha(ast.dump(node, annotate_fields=True, include_attributes=False).encode())
    return None


def prompt_sections(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", text)
    return {p.split("\n", 1)[0].strip(): sha(("## " + p).encode()) for p in parts[1:]}


def build(root: Path, package_dir: Path) -> dict:
    return {
        "package_files": file_hashes(root),
        "package_files_vs_original": ({k: (v == file_hashes(package_dir).get(k)) for k, v in file_hashes(root).items()}
                                      if package_dir else None),
        "engine_frozen_files": {f: sha((root / f).read_bytes()) for f in ENGINE_FROZEN if (root / f).exists()},
        "gate_function_ast": {f"{f}::{n}": func_hash(root / f, n) for f, n in GATE_FUNCS},
        "prompt_sections": {k: v for k, v in prompt_sections(root / PROMPT_FILE).items()},
        "schema_gate_report": sha((root / "smpf_mas/schemas/gate_report.schema.json").read_bytes()),
    }


def compare(base: dict, now: dict) -> list[str]:
    diffs = []
    for k, v in base["package_files"].items():
        if now["package_files"].get(k) != v:
            diffs.append(f"package file changed or missing: {k}")
    for k in now["package_files"]:
        if k not in base["package_files"]:
            diffs.append(f"package file added: {k}")
    for sect in ("engine_frozen_files", "gate_function_ast"):
        for k, v in base[sect].items():
            if now[sect].get(k) != v:
                diffs.append(f"{sect}: {k}")
    for k in PROMPT_FROZEN_SECTIONS:
        if base["prompt_sections"].get(k) != now["prompt_sections"].get(k):
            diffs.append(f"frozen prompt section changed: {k}")
    return diffs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["build", "check"])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--package-dir", default=None, help="original v0.10 folder (byte-compare, read-only)")
    ap.add_argument("--out")
    ap.add_argument("--manifest")
    a = ap.parse_args(argv)
    root = Path(a.root)
    pkg = Path(a.package_dir) if a.package_dir else None
    now = build(root, pkg)
    if a.mode == "build":
        Path(a.out).write_text(json.dumps(now, indent=1, sort_keys=True), encoding="utf-8")
        orig = now["package_files_vs_original"]
        print(f"written {a.out}: {len(now['package_files'])} package files"
              + (f", identical to original {sum(orig.values())}/{len(orig)}" if orig else ""))
        return 0
    base = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    diffs = compare(base, now)
    # the semantic_qc prompt section and the gate_report schema may change; report them, do not fail
    info = [f"semantic_qc prompt section {'changed' if base['prompt_sections'].get('semantic_qc') != now['prompt_sections'].get('semantic_qc') else 'unchanged'}",
            f"gate_report schema {'changed' if base['schema_gate_report'] != now['schema_gate_report'] else 'unchanged'}"]
    for d in diffs:
        print("DIFF", d)
    for i in info:
        print("info", i)
    print("METHODOLOGY INVARIANT" if not diffs else f"FAIL: {len(diffs)} difference(s)")
    return 0 if not diffs else 1


if __name__ == "__main__":
    sys.exit(main())
