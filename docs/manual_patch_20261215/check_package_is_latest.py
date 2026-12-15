#!/usr/bin/env python3
"""Read-only readiness check before a development package (e.g. the AC B1 full-case test) is used: does the package carry the
engine, prompts, config and manuals of the latest development version? Prints PASS / FAIL lines only (no case or evidence text).

  /opt/miniconda3/bin/python3 docs/manual_patch_20261215/check_package_is_latest.py <build_dir> <condition: A|B1> [--repo <repo>] [--config <config file>]

<build_dir> is the folder that holds BUILD_RECORD.json. Not a research mechanism or a new gate: it only compares file hashes and
version records the package already contains with the checkout it was built from; it changes nothing.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

MIN_ENGINE = (0, 37, 0)
PROMPTS = ("smpf_mas/prompts/rules_r3_cap1.md", "smpf_mas/agents/backends.py", "smpf_mas/exports/pdf.py",
           "smpf_mas/exports/xlsx_qh.py", "smpf_mas/exports/qh_view.py", "smpf_mas/baseline.py", "smpf_mas/workflow.py")
MANUALS = ("02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md",)
MANUAL_BY_COND = {"A": "02_SMPF_Method_Rules/R3_02_單一LLM操作規則.md", "B1": "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"}


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("build_dir")
    ap.add_argument("condition", choices=("A", "B1"))
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parents[2]), help="checkout the package should be built from")
    ap.add_argument("--config", default=None, help="config the run must use (relative to the repo); default: A configs/r3_dev_ra3_20261215.json, B1 configs/r3_dev_b1_ac_20261215.json")
    a = ap.parse_args()
    repo, build = Path(a.repo), Path(a.build_dir)
    a.config = a.config or ("configs/r3_dev_ra3_20261215.json" if a.condition == "A" else "configs/r3_dev_b1_ac_20261215.json")
    rec = json.loads((build / "BUILD_RECORD.json").read_text(encoding="utf-8"))
    pkg = (rec.get("packages") or {}).get(a.condition)
    bad = []

    def line(ok, what):
        print(("PASS  " if ok else "FAIL  ") + what)
        if not ok:
            bad.append(what)

    if not pkg:
        print(f"FAIL  no {a.condition} package in this build")
        return 2
    ev = tuple(int(x) for x in str(rec.get("engine_version", "0")).split(".")[:3] if x.isdigit())
    line(ev >= MIN_ENGINE, f"engine version of the package {rec.get('engine_version')} (needs >= 0.37.0)")
    src = rec.get("source") or {}
    head = git(repo, "rev-parse", "HEAD")
    anc = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", "9dd9f30", src.get("commit", "x")],
                         capture_output=True).returncode == 0
    line(anc, f"built from a commit that contains the 0.37.0 commit 9dd9f30 (package commit {str(src.get('commit'))[:7]}, repo HEAD {head[:7]})")
    line(src.get("dirty") is False, "built from a clean checkout (no uncommitted changes)")
    root = Path(pkg["project_root"])
    for rel in PROMPTS:
        line(sha(root / rel) == sha(repo / rel) and sha(repo / rel) is not None, f"package copy equals repo file: {rel}")
    cfg_in = root / a.config
    line(cfg_in.is_file() and sha(cfg_in) == sha(repo / a.config), f"package config equals repo config: {a.config}")
    if cfg_in.is_file():
        cfg = json.loads(cfg_in.read_text(encoding="utf-8"))
        line(bool(cfg.get("count_cap")), "config carries the shared 10/20 cap (CAP1 prompt text active)")
        a_keys = [k for k in ("r3_a_handover", "r3_a_last_valid_version", "r3_candidate_params") if k in cfg]
        if a.condition == "A":
            line(cfg.get("r3_a_handover") == "R-A2" and cfg.get("r3_a_last_valid_version") is True, "A-only keys present for condition A")
        else:
            line(not a_keys, f"no A-only key in the B1 config (R-A2, last valid version, A revision budgets); found: {a_keys or 'none'}")
    # the package may place a manual under another name (the condition manual sits at the package top level)
    pkg_md = {sha(q) for d in (root, root / "02_SMPF_Method_Rules", root / "共同分析規則") if d.is_dir() for q in d.glob("*.md")}
    for rel in MANUALS + (MANUAL_BY_COND[a.condition],):
        line(sha(repo / rel) in pkg_md, f"package carries the current text of the manual: {rel}")
    print("RESULT:", "READY" if not bad else f"NOT READY ({len(bad)} problem(s))")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
