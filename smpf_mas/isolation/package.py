"""Isolated execution packages for conditions A and B1 (R3 B2, engine 0.14.0).

Experiment-control C01 (environment isolation), C02 (least privilege), C05 / D06 (model registration) of the
v0.5-R3 package; acceptance T01, T02, T15 and the prerequisites of T16 (02_實驗控制/05_機制補測與驗收.md).

`build` copies one approved snapshot twice - engine, calculator, schemas, common rules, the case - into two sibling
project folders and generates, per condition, the Claude Code settings that are actually in force:

* `.claude/settings.json` - permission deny rules for the sibling project and the protected files, `dontAsk`
  (anything not pre-allowed is refused), bypass and auto mode disabled, the OS sandbox for Bash with the sibling
  denied, auto memory and claude.ai connectors off, MCP denied, parent CLAUDE.md files excluded, and the tool guard
  registered as a PreToolUse hook that blocks on failure;
* `.claude/hooks/smpf_guard.py` (byte-identical in both: the engine's `isolation/guard.py`) and its policy;
* `.claude/agents/` with only this condition's subagents; the researcher's template files (CLAUDE.md, rules, control
  documents, 實驗參數.json) copied verbatim, placeholders left out;
* `smpf_package.json` (identity, model registration, resource limits, audit root) and `PACKAGE_MANIFEST.json`
  (SHA-256 of every file, marked common / condition / generated).

`verify_pair` is the T15 check (normal package verifiable; model mismatch, missing agent logs and inconsistent
configuration refuse a freeze or mark it unconfirmed; values that cannot be obtained are recorded as unknown, never
filled in). `preflight` inspects the effective environment (C01: user / local / managed settings, parent CLAUDE.md,
MCP, plugins, auto memory) and `launch_command` is what `start_claude.sh` runs.

Only development packages are built (DEVELOPMENT_PACKAGE_NOT_FROZEN). A synthetic case is built as always. A REAL
or interview-derived case is built only through the restricted release of `real_case_approval` (branch
dev/r3-restricted-real-case): a registered development case, a researcher-signed approval in committed history that is
bound to the case file's hash, the verbatim authorization quote and the provenance chain, DEVELOPMENT only; the
approval file ships empty, so by default every real case is refused exactly as before. Such a package carries a copy
of its approval, an authorization event in its audit log, stricter checks in `verify_package` / `preflight` /
`verify_pair` (no web or MCP route, owner-only folders, approval still in force) and says what it is in its
CLAUDE.md. Formal packaging is the researcher's decision after every pending item is approved and acceptance has
passed; it is refused here.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ..util import ROOT, read_json
from . import real_case_approval as rca

GENERATOR_VERSION = "smpf-isolation-package/1"
PACKAGE_FILE = "smpf_package.json"
MANIFEST_FILE = "PACKAGE_MANIFEST.json"
POLICY_FILE = ".claude/smpf_isolation_policy.json"
HOOK_FILE = ".claude/hooks/smpf_guard.py"
SETTINGS_FILE = ".claude/settings.json"
LAUNCHER = "start_claude.sh"
PAIR_LOCK = ".smpf_pair_session.lock"   # in the build folder: outside both packages, not writable from either sandbox
PACKAGE_LOCK = ".smpf_session.{condition}.lock"  # one per package, same folder (C03: one orchestrating session)
HOLDER_SUFFIX = ".holder"               # who holds a lock: written by the holder right after it takes the lock
PAIR_LOG = "pair_sessions.jsonl"        # in each package's own audit directory
PARALLEL_NOT_ALLOWED = {"allowed": False,
                        "reason": "T16 (simultaneous isolation acceptance) has not passed and the researcher has not "
                                  "approved parallel execution (02_實驗控制/05 4.2; C01): A and B1 run one at a time",
                        "enforced_by": f"start_claude.sh: exclusive lock on <build>/{PAIR_LOCK} for the whole session; "
                                       "the tool guard refuses every call of a session that does not hold it"}
STATUS_DEV = "DEVELOPMENT_PACKAGE_NOT_FROZEN"
STATUS_FORMAL = "FORMAL_PACKAGE_NOT_SIGNED_OFF"   # a FORMAL release (RD-R3-FORMAL-PACKAGING-20261209) still awaits the researcher's sign-off
LAYOUT_PATH = ROOT / "configs" / "isolation" / "package_layout.v1.json"
TEMPLATES = ROOT / "configs" / "isolation" / "templates"
GUARD_SOURCE = Path(__file__).with_name("guard.py")
SKIP_PARTS = {"__pycache__", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
UNMANIFESTED_DIRS = ("runs",)  # run output; everything else is in the manifest
DEFAULT_OUT = Path.home() / "SMPF_R3_ISOLATION_DEV"
DEFAULT_AUDIT_BASE = Path.home() / ".smpf_mas" / "audit" / "packages"
MANAGED_SETTINGS = (Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
                    Path("/etc/claude-code/managed-settings.json"))
LAUNCH_FLAGS_WITH_VALUE = {"-p", "--print", "--output-format", "--resume", "-r", "--session-id", "--max-turns",
                           "--permission-prompts", "--model", "--input-format"}
LAUNCH_FLAGS_BARE = {"--verbose", "--no-session-persistence", "--continue", "-c"}
# built-in tools offered to the session at all (the guard allowlists inside these): Bash for the engine, Read for
# packets and evidence, Write for the subagents' packet outputs, Task (the Agent tool) for dispatch
SESSION_TOOLS = "Bash,Read,Write,Task"


class PackageError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_obj(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def layout() -> dict:
    return read_json(LAYOUT_PATH)


# ------------------------------------------------------------------ engine side: am I inside a package?
def current(root: Path = ROOT) -> dict | None:
    """The package identity when the engine runs from inside an execution package, else None."""
    p = Path(root) / PACKAGE_FILE
    if not p.is_file():
        return None
    try:
        return read_json(p)
    except (OSError, ValueError) as e:
        raise PackageError(f"{p} is unreadable ({e}); the package cannot be used") from e


def audit_root_override(root: Path = ROOT) -> Path | None:
    """Inside a package the audit mirror goes to the package's own audit directory (no shared writable storage,
    C01), whatever SMPF_AUDIT_ROOT says, so the person's terminal and the Claude Code session agree."""
    pkg = current(root)
    return Path(pkg["audit_root"]) if pkg and pkg.get("audit_root") else None


def check_run_creation(condition_id: str, runs_dir, root: Path = ROOT) -> dict | None:
    pkg = current(root)
    if pkg is None:
        return None
    if condition_id != pkg.get("condition_id"):
        raise PackageError(f"refused: this execution package is condition {pkg.get('condition_id')}; a "
                           f"{condition_id} run belongs in its own package (C01)")
    rd = Path(runs_dir).resolve()
    if not (rd == Path(root).resolve() or Path(root).resolve() in rd.parents):
        raise PackageError(f"refused: runs directory {rd} is outside this execution package (C01: no shared "
                           "writable storage)")
    return {"package_id": pkg.get("package_id"), "build_id": pkg.get("build_id"),
            "condition_id": pkg.get("condition_id"), "status": pkg.get("status"),
            "model_registration": pkg.get("model_registration")}


def pin_tempdir(root: Path = ROOT) -> Path | None:
    """Inside a package the engine (and openpyxl / reportlab under it) writes temporary files to the package's own
    runs/.tmp, never to the per-user temporary folder that Claude Code's sandbox shares between both packages
    (/tmp/claude-<uid>, T16: no shared writable storage)."""
    if current(root) is None:
        return None
    import tempfile
    d = Path(root) / "runs" / ".tmp"
    d.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(d)
    os.environ["TMPDIR"] = str(d)
    return d


def refuse_in_package(what: str, root: Path = ROOT) -> None:
    pkg = current(root)
    if pkg is not None:
        raise PackageError(f"refused: {what} runs several conditions in one workspace and is not available inside "
                           f"execution package {pkg.get('package_id')} (condition {pkg.get('condition_id')}, C01)")


# ------------------------------------------------------------------ build
def _keep(p: Path) -> bool:
    return p.is_file() and not (set(p.parts) & SKIP_PARTS) and p.suffix not in SKIP_SUFFIXES


def _copy(src: Path, dst: Path, rel: str, files: dict, role: str, excluded=()) -> None:
    if src.is_dir():
        for p in sorted(src.rglob("*")):
            sub = f"{rel}/{p.relative_to(src).as_posix()}"
            if _keep(p) and not p.is_symlink() and sub not in excluded:
                _copy(p, dst, sub, files, role)
        return
    if src.is_symlink():
        raise PackageError(f"refused: {src} is a symlink; a package holds plain files only")
    target = dst / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    files[rel] = role


def _model_registration(agents: list[str], model_id: str | None) -> dict:
    from ..agents.backends import AGENTS_DIR
    import re
    declared = {}
    for a in agents:
        txt = (AGENTS_DIR / f"{a}.md").read_text(encoding="utf-8")
        m = re.search(r"^model:\s*(\S+)\s*$", txt.split("---")[1], flags=re.M)
        declared[a] = model_id or (m.group(1) if m else "inherit")
    status = "DECLARED_PINNED" if model_id else "UNKNOWN_INHERIT"
    return {"policy": "D06: one model version for every LLM agent, no fallback; C05: 'inherit' is not a verified "
                      "model, a value that cannot be obtained is recorded as unknown with its source",
            "model_id": model_id, "status": status,
            "orchestrator": {"declared": model_id or "unpinned (session default)",
                             "pinned_in_settings": bool(model_id)},
            "subagents_declared": declared,
            "verified_model_id": "unknown",
            "verification_source": "Claude Code does not report a subagent's model to the engine or to hooks; only "
                                   "the declared value is known (pinned in settings and agent files when given)"}


def _render_settings(cond: str, root: Path, siblings: list[Path], sibling_audits: list[Path], audit_root: Path,
                     python: str, lay: dict, agents: list[str], other_agents: list[str], model_id: str | None,
                     extra_claude_md: list[str]) -> dict:
    deny = []
    for s in siblings + sibling_audits:
        deny += [f"Read(/{s.as_posix()}/**)", f"Edit(/{s.as_posix()}/**)"]
    for rel in lay["write_protected"]:
        deny.append(f"Edit(/{rel})" if Path(rel).suffix in (".md", ".json", ".sh") else f"Edit(/{rel}/**)")
    for rel in lay["read_denied"]:
        deny += [f"Read(/{rel}/**)", f"Edit(/{rel}/**)"]
    deny += ["WebFetch", "WebSearch", "mcp__*"]
    deny += [f"Agent({a})" for a in lay["builtin_subagents_denied"] + other_agents]
    allow = ["Read(/**)", "Bash(python -m smpf_mas *)", "Bash(python3 -m smpf_mas *)",
             "Edit(/runs/**/agent_tasks/*/output.json)"] + [f"Agent({a})" for a in agents]
    protected_abs = [str(root / rel) for rel in lay["write_protected"]]
    s = {
        "permissions": {"defaultMode": "dontAsk", "disableBypassPermissionsMode": "disable",
                        "disableAutoMode": "disable", "allow": allow, "deny": deny},
        "sandbox": {"enabled": True, "failIfUnavailable": True, "autoAllowBashIfSandboxed": False,
                    "allowUnsandboxedCommands": False,
                    "filesystem": {"denyRead": [str(p) for p in siblings + sibling_audits],
                                   "allowWrite": [str(audit_root)],
                                   "denyWrite": protected_abs}},
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [
            {"type": "command", "command": f'"{python}" -I "{root / HOOK_FILE}"', "timeout": 30,
             "onFailure": "block"}]}]},
        "autoMemoryEnabled": False,
        "disableClaudeAiConnectors": True,
        "enableAllProjectMcpServers": False,
        "claudeMdExcludes": [f"{p.as_posix()}/**" for p in siblings] + extra_claude_md,
        "env": {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
                "PYTHONDONTWRITEBYTECODE": "1", "SMPF_AUDIT_ROOT": str(audit_root)},
    }
    if model_id:
        s["model"] = model_id
    return s


def _claude_md_section(cond: str, package_id: str, agents: list[str], case_rel: str, config_rel: str,
                       real: dict | None = None) -> str:
    sub = agents[0] if cond == "A" else "the subagent named in the packet"
    if real and real.get("formal"):
        what = (f"restricted FORMAL real-case package, approval `{real['approval_id']}`; the researcher's sign-off of the "
                "manifest and the formal start authorization are still required before a formal run.")
        extra = (f"- The case in this package is an approved real research case (FORMAL approval `{real['approval_id']}`). "
                 "Nothing in this folder leaves it: no web, no MCP, no copy of the case outside the package. If the "
                 "approval is revoked or expires the launcher refuses to start.\n")
    elif real:
        what = (f"restricted development real-case package, approval `{real['approval_id']}`; not a formal run package.")
        extra = (f"- The case in this package is an approved real research case (approval `{real['approval_id']}`, "
                 "DEVELOPMENT only). Nothing in this folder leaves it: no web, no MCP, no copy of the case outside the "
                 "package. If the approval is revoked or expires the launcher refuses to start.\n")
    else:
        what = "synthetic case only, not a formal run package."
        extra = ""
    return f"""

---

## Development execution package (generated by the engine, not part of the researcher's template)

Package `{package_id}` · condition **{cond}** · status `{STATUS_FORMAL if (real and real.get("formal")) else STATUS_DEV}` — isolation acceptance only (T01/T02/T15/T16),
{what} Everything above this line is the researcher's template, verbatim.

{extra}- This folder is isolated from its sibling project: a tool guard (`.claude/hooks/smpf_guard.py`), the permission
  rules and the OS sandbox refuse any access outside this folder. Never try another route after a refusal.
- Run the engine only as `python -m smpf_mas <command> ...` from this folder: no other programs, no `cd`, no
  pipes, redirections, `&&`, `$` or environment prefixes. Case: `{case_rel}`; engine config: `{config_rel}`.
- Dispatch loop: `python -m smpf_mas next-actions <run_dir>` → `python -m smpf_mas claim-packet <run_dir> <task_id>`
  → Agent tool with subagent_type = {sub}, prompt `Task packet: <task.json path>. Read it and write your JSON output
  to the output_path it names. Do nothing else.` → `python -m smpf_mas advance <run_dir>`.
- Only the subagent named in a packet may write that packet's `output.json`; this session writes no files itself.
- To see a packet's state use `python -m smpf_mas packet-status <run_dir>`; never test or list files with shell
  commands (`advance` checks the output itself).
- Subagents of this condition: {', '.join(agents)}. No other subagent, skill, MCP server or web tool is available.
- Any refusal by the guard, the engine or the sandbox is a STOP: report it to the person and wait. Do not delete,
  move or edit files in a run folder.
"""


def _launcher(python: str) -> str:
    return ("#!/bin/sh\n"
            "# Generated: starts Claude Code in this execution package after the isolation preflight.\n"
            "# Project settings only (user/local settings ignored), no MCP servers, no browser, four tools.\n"
            "set -eu\n"
            'cd "$(dirname "$0")"\n'
            f'exec "{python}" -I -c "import sys; sys.path.insert(0, \'.\'); from smpf_mas.isolation.package '
            f'import launch_main; sys.exit(launch_main(sys.argv[1:]))" "$@"\n')


def _git_state() -> dict:
    try:
        from ..pilot.environment import git_state
        return git_state()
    except Exception as e:  # pragma: no cover - git missing
        return {"error": str(e)}


def _claude_version() -> str | None:
    """The version of the `claude` on PATH - the one start_claude.sh runs (not CLAUDE_CODE_EXECPATH, which names
    the binary of the session that happens to call the engine)."""
    exe = shutil.which("claude")
    if not exe:
        return None
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):  # pragma: no cover
        return None
    return p.stdout.strip() or None if p.returncode == 0 else None


def _ancestor_claude_md(path: Path) -> list[str]:
    out = []
    for d in Path(path).resolve().parents:
        for name in ("CLAUDE.md", "CLAUDE.local.md"):
            if (d / name).is_file():
                out.append(str(d / name))
        if (d / ".claude" / "rules").is_dir():
            out.append(f"{(d / '.claude' / 'rules').as_posix()}/**")
    user = Path.home() / ".claude"
    for name in ("CLAUDE.md",):
        if (user / name).is_file():
            out.append(str(user / name))
    if (user / "rules").is_dir():
        out.append(f"{(user / 'rules').as_posix()}/**")
    return sorted(set(out))


def _private_dir(d: Path) -> None:
    """Create a missing folder owner-only (0700); an existing folder is left as it is."""
    if not d.exists():
        d.mkdir(parents=True, mode=0o700)
        d.chmod(0o700)


def _refuse_real(audit_base, case_id: str | None, case_type: str, code: str, check: str, detail: str):
    """Log one refusal (append-only, hash-chained) and raise it. The message keeps the historical sentence, so
    everything that matched 'synthetic fixtures only' still does."""
    try:
        rca.log_refusal(audit_base, case_id=case_id, code=code, check=check, detail=detail)
    except OSError:  # pragma: no cover - a log that cannot be written must not turn a refusal into a build
        pass
    raise PackageError(f"refused: development isolation packages take synthetic fixtures only; {case_id} is "
                       f"{case_type!r} (real or interview-derived data needs the researcher's approval; restricted "
                       f"real-case release refused [{code}] {detail})")


def build(case_dir, out_root=None, config_path=None, model_id: str | None = None, build_id: str | None = None,
          audit_base=None, python: str | None = None, formal: bool = False, conditions=("A", "B1"),
          approval_id: str | None = None, approvals_path=None, dev_registry_path=None, intake_root=None) -> dict:
    """Build the two sibling development packages. Returns the build record.

    A real case is released only through `real_case_approval.authorize` (RC-3 .. RC-9, researcher-signed approval);
    `approvals_path`, `dev_registry_path` and `intake_root` default to the repository's files and exist for tests."""
    import sys
    from .. import ENGINE_VERSION
    from ..cases import load_case
    audit_log_base = Path(audit_base or DEFAULT_AUDIT_BASE).expanduser().resolve()
    if formal:
        # RC-1 (RD-R3-FORMAL-PACKAGING-20261209): formal packaging stays refused for every case that is not a REAL case
        # with a valid FORMAL release (a signed FORMAL config + a committed FORMAL approval entry, checked below by
        # `rca.authorize(formal=True)`). The approval file ships empty, so by default every formal build is refused.
        try:
            _c = load_case(Path(case_dir).resolve())
        except Exception:  # noqa: BLE001 - never change the refusal below
            _c = None
        if _c is None or _c.case_type == "synthetic":
            raise PackageError("refused: formal packaging needs the researcher's approval of every pending item, passed "
                               "acceptance and a frozen manifest; a synthetic case is never built as a formal package")
    lay = layout()
    case_dir = Path(case_dir).resolve()
    case = load_case(case_dir)
    release = None
    if case.case_type != "synthetic":
        try:
            release = rca.authorize(case, case_dir, config_path=config_path, conditions=tuple(conditions),
                                    layout=lay, approval_id=approval_id, approvals_path=approvals_path,
                                    registry_path=dev_registry_path, intake_root=intake_root, formal=bool(formal))
        except rca.RealCaseRefused as e:
            _refuse_real(audit_log_base, case.case_id, case.case_type, e.code, e.check, e.detail)
    else:
        mis = rca.mislabel_problem(case, case_dir, dev_registry_path)  # RC-10
        if mis:
            _refuse_real(audit_log_base, case.case_id, case.case_type, "RC_BUNDLE_VERSION_MISLABEL",
                         "bundle_version", mis)
    release_public = {k: v for k, v in release.items() if not k.startswith("_")} if release else None
    config_path = Path(config_path).resolve() if config_path else None
    build_id = build_id or f"ISO-DEV-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{secrets.token_hex(2)}"
    base = Path(out_root or DEFAULT_OUT).expanduser().resolve() / build_id
    if base.exists():
        raise PackageError(f"refused: {base} already exists; a build never overwrites")
    audit_base = Path(audit_base or DEFAULT_AUDIT_BASE).expanduser().resolve()
    python = python or sys.executable
    roots = {c: base / lay["conditions"][c]["project_dir"] for c in conditions}
    audits = {c: audit_base / f"{build_id}-{c}" for c in conditions}
    for c in conditions:
        if audits[c].exists():
            raise PackageError(f"refused: audit directory {audits[c]} already exists")
    git = _git_state()
    ccv = _claude_version()
    extra_md = _ancestor_claude_md(base)
    all_agents = sorted({a for c in lay["conditions"].values() for a in c["agents"]})
    is_formal = bool(release and release.get("formal"))
    pkg_status = STATUS_FORMAL if is_formal else STATUS_DEV
    record = {"build_id": build_id, "built_at": _now(), "generator": GENERATOR_VERSION, "status": pkg_status,
              "engine_version": ENGINE_VERSION, "source": git, "claude_code_version": ccv, "python": python,
              "case": {"case_id": case.case_id, "case_type": case.case_type, "input_hash": case.input_hash,
                       "source": str(case_dir)}, "packages": {}}
    if release_public:
        record["real_case_approval"] = release_public
    _private_dir(base.parent)
    base.mkdir(mode=0o700)  # owner only: other accounts on the machine cannot list or read the packages
    for c in conditions:
        spec = lay["conditions"][c]
        root = roots[c]
        package_id = f"{build_id}-{c}"
        files: dict[str, str] = {}
        # common: engine snapshot
        for rel in lay["common_engine"]:
            # engine 0.20.0 (R3 B8): the per-condition operating rules of the v0.11 package come from each
            # condition's own template, never from the shared engine copy
            _copy(ROOT / rel, root, rel, files, "common", set(lay.get("common_engine_excluded") or ()))
        for rel in spec["engine_extra"]:
            _copy(ROOT / rel, root, rel, files, "condition")
        for sk in lay["common_skills"]:
            _copy(ROOT / ".claude" / "skills" / sk, root, f".claude/skills/{sk}", files, "common")
        _copy(case_dir, root, f"cases/{case_dir.name}", files, "common")
        if release:
            target = root / rca.PACKAGE_APPROVAL_REL
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(release["_record_bytes"])
            files[rca.PACKAGE_APPROVAL_REL] = "common"
        config_rel = None
        if config_path:
            config_rel = f"configs/{config_path.name}"
            _copy(config_path, root, config_rel, files, "common")
        # researcher templates, verbatim; common if both conditions hold the same bytes
        tdir = TEMPLATES / spec["template"]
        others = [TEMPLATES / lay["conditions"][o]["template"] for o in lay["conditions"] if o != c]
        for p in sorted(tdir.rglob("*")):
            if not p.is_file() or p.name in lay["template_excluded_names"]:
                continue
            rel = p.relative_to(tdir).as_posix()
            same = all((o / rel).is_file() and (o / rel).read_bytes() == p.read_bytes() for o in others)
            role = "common" if same else "condition"
            if rel == "CLAUDE.md":
                continue  # written below: template text verbatim + generated section
            _copy(p, root, rel, files, role)
        # the tool guard: byte-identical in every package
        _copy(GUARD_SOURCE, root, HOOK_FILE, files, "common")
        # this condition's subagents only
        for a in spec["agents"]:
            txt = (ROOT / ".claude" / "agents" / f"{a}.md").read_text(encoding="utf-8")
            if model_id:
                import re
                head, sep, body = txt.partition("\n---")
                head = re.sub(r"^model:\s*\S+\s*$", f"model: {model_id}", head, flags=re.M)
                txt = head + sep + body
            target = root / ".claude" / "agents" / f"{a}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(txt, encoding="utf-8")
            files[f".claude/agents/{a}.md"] = "condition" if not model_id else "generated"
        # generated
        siblings = [roots[o] for o in conditions if o != c]
        sib_audits = [audits[o] for o in conditions if o != c]
        other_agents = [a for a in all_agents if a not in spec["agents"]]
        settings = _render_settings(c, root, siblings, sib_audits, audits[c], python, lay, spec["agents"],
                                    other_agents, model_id, extra_md)
        _write_json(root / SETTINGS_FILE, settings)
        files[SETTINGS_FILE] = "generated"
        policy = {"guard_version": "smpf-tool-guard/2", "package_id": package_id, "build_id": build_id,
                  "condition_id": c, "project_root": str(root), "python": python,
                  "allowed_subagents": spec["agents"], "allowed_skills": lay["common_skills"],
                  "engine_commands_denied": lay["engine_commands_denied"], "read_denied": lay["read_denied"],
                  "event_log": str(audits[c] / "isolation_events.jsonl"),
                  "sibling_roots": [str(s) for s in siblings],
                  # only a session started by start_claude.sh holds these (C01 / C03); the guard checks every call
                  "session_locks": session_lock_specs(base, c, PARALLEL_NOT_ALLOWED)}
        for spec_lock in policy["session_locks"]:
            if not Path(spec_lock["path"]).exists():
                Path(spec_lock["path"]).touch(mode=0o600)
        _write_json(root / POLICY_FILE, policy)
        files[POLICY_FILE] = "generated"
        tmpl_md = (tdir / "CLAUDE.md").read_text(encoding="utf-8")
        (root / "CLAUDE.md").write_text(tmpl_md + _claude_md_section(c, package_id, spec["agents"],
                                                                     f"cases/{case_dir.name}", config_rel or "-",
                                                                     real=release_public),
                                        encoding="utf-8")
        files["CLAUDE.md"] = "generated"
        (root / LAUNCHER).write_text(_launcher(python), encoding="utf-8")
        (root / LAUNCHER).chmod(0o755)
        files[LAUNCHER] = "generated"
        (root / "runs").mkdir()
        params = read_json(root / "實驗參數.json") if (root / "實驗參數.json").is_file() else {}
        ident = {"package_format": GENERATOR_VERSION, "package_id": package_id, "build_id": build_id,
                 "condition_id": c, "status": pkg_status, "formal_evaluation": is_formal, "built_at": record["built_at"],
                 "engine_version": ENGINE_VERSION, "source": git, "claude_code_version": ccv, "python": python,
                 "project_root": str(root), "audit_root": str(audits[c]),
                 "event_log": policy["event_log"], "runs_dir": str(root / "runs"),
                 "case": {"path": f"cases/{case_dir.name}", "case_id": case.case_id, "input_hash": case.input_hash},
                 "engine_config": config_rel,
                 "sibling_packages": [{"condition_id": o, "project_root": str(roots[o]),
                                       "package_id": f"{build_id}-{o}", "audit_root": str(audits[o])}
                                      for o in conditions if o != c],
                 "model_registration": _model_registration(spec["agents"], model_id),
                 "resource_safety_limits": params.get("resource_safety_limits"),
                 "resource_safety_limits_status": ("PENDING_RESEARCHER_APPROVAL"
                                                   if params.get("resource_safety_limits") is None else "SET"),
                 "parallel_isolation_verified": False,
                 "parallel_execution": dict(PARALLEL_NOT_ALLOWED)}
        if release_public:
            ident["real_case_approval"] = release_public
        _write_json(root / PACKAGE_FILE, ident)
        files[PACKAGE_FILE] = "generated"
        man = write_manifest(root, files, package_id)
        _private_dir(audits[c].parent)
        audits[c].mkdir(mode=0o700)
        if release_public:
            from .guard import append_event
            append_event(str(audits[c] / "isolation_events.jsonl"),
                         {"ts": _now(), "kind": "real_case_package_authorized", "build_id": build_id,
                          "condition_id": c, "approval_id": release_public["approval_id"],
                          "bundle_sha256": release_public["bundle_sha256"], "input_hash": release_public["input_hash"],
                          "authorization_quote_sha256": release_public["authorization_quote_sha256"],
                          "packages": {o: f"{build_id}-{o}" for o in conditions}})
        record["packages"][c] = {"package_id": package_id, "project_root": str(root), "audit_root": str(audits[c]),
                                 "manifest_sha256": sha256_file(root / MANIFEST_FILE),
                                 "common_digest": man["common_digest"], "file_count": len(man["files"])}
    _write_json(base / "BUILD_RECORD.json", record)
    return record


def write_manifest(root: Path, roles: dict, package_id: str) -> dict:
    entries = {rel: {"sha256": sha256_file(root / rel), "role": role} for rel, role in sorted(roles.items())}
    common = {k: v["sha256"] for k, v in entries.items() if v["role"] == "common"}
    man = {"package_id": package_id, "generator": GENERATOR_VERSION, "files": entries,
           "common_digest": _sha_obj(common), "excluded_dirs": list(UNMANIFESTED_DIRS)}
    _write_json(root / MANIFEST_FILE, man)
    return man


# ------------------------------------------------------------------ verification
def _disk_files(root: Path) -> set[str]:
    out = set()
    for p in root.rglob("*"):
        rel = p.relative_to(root).as_posix()
        if rel.split("/")[0] in UNMANIFESTED_DIRS or rel == MANIFEST_FILE:
            continue
        if p.is_symlink():
            out.add(rel)
        elif p.is_file() and not (set(p.parts) & SKIP_PARTS) and p.suffix not in SKIP_SUFFIXES:
            out.add(rel)
    return out


def _build_record(root: Path) -> dict | None:
    f = Path(root).parent / "BUILD_RECORD.json"
    try:
        return read_json(f) if f.is_file() else None
    except (OSError, ValueError):
        return None


def _real_case_static(root: Path, ident: dict, settings: dict) -> list[str]:
    """Extra problems of a package that holds an approved REAL case: the approval record, every web / MCP route
    closed, the read-denied folders denied, owner-only build and audit folders. (The same checks, as named results, are
    in `preflight`; a synthetic package is not touched by any of this.)"""
    real = ident.get("real_case_approval") or {}
    p = []
    f = root / real.get("approval_record_file", rca.PACKAGE_APPROVAL_REL)
    if not f.is_file():
        p.append("real-case package without its approval record")
    elif rca.sha256_file(f) != real.get("approval_record_sha256"):
        p.append("real-case package: the approval record differs from the one recorded at the build")
    deny = (settings.get("permissions") or {}).get("deny") or []
    for d in rca.EGRESS_DENY:
        if d not in deny:
            p.append(f"real-case package: '{d}' is not denied")
    if settings.get("disableClaudeAiConnectors") is not True:
        p.append("real-case package: claude.ai connectors are not disabled")
    for rel in layout()["read_denied"]:
        if f"Read(/{rel}/**)" not in deny:
            p.append(f"real-case package: {rel} is not read-denied")
    for label, d in (("build folder", root.parent), ("audit directory", Path(ident.get("audit_root") or ""))):
        try:
            if d.is_dir() and d.stat().st_mode & 0o077:
                p.append(f"real-case package: the {label} is not owner-only (0700)")
        except OSError:  # pragma: no cover
            pass
    return p


def verify_package(root) -> dict:
    """Read-only: every manifest file unchanged, no extra file outside runs/, guard identical to the engine's."""
    root = Path(root).resolve()
    problems, warnings = [], []
    if not (root / MANIFEST_FILE).is_file() or not (root / PACKAGE_FILE).is_file():
        return {"ok": False, "problems": [f"{root} is not an execution package (no {MANIFEST_FILE})"],
                "warnings": []}
    man = read_json(root / MANIFEST_FILE)
    ident = read_json(root / PACKAGE_FILE)
    for rel, e in man["files"].items():
        p = root / rel
        if p.is_symlink() or not p.is_file():
            problems.append(f"{rel}: missing or replaced by a symlink")
        elif sha256_file(p) != e["sha256"]:
            problems.append(f"{rel}: changed since the build")
    extra = sorted(_disk_files(root) - set(man["files"]))
    for rel in extra:
        problems.append(f"{rel}: file not in the manifest")
    for p in (root / "runs").rglob("*") if (root / "runs").is_dir() else []:
        if p.is_symlink():
            problems.append(f"{p.relative_to(root).as_posix()}: symlink inside runs/")
    if Path(ident.get("project_root") or "").resolve() != root:
        problems.append(f"package was built for {ident.get('project_root')} but sits at {root}")
    if (root / HOOK_FILE).is_file() and GUARD_SOURCE.is_file() and \
            sha256_file(root / HOOK_FILE) != sha256_file(GUARD_SOURCE):
        warnings.append("the package's tool guard differs from this engine's isolation/guard.py (built by another "
                        "engine version)")
    common = {k: v["sha256"] for k, v in man["files"].items() if v["role"] == "common"}
    if _sha_obj(common) != man.get("common_digest"):
        problems.append("manifest common_digest does not match its entries")
    if ident.get("real_case_approval"):
        sf = root / SETTINGS_FILE
        problems += _real_case_static(root, ident, read_json(sf) if sf.is_file() else {})
    return {"ok": not problems, "package_id": ident.get("package_id"), "condition_id": ident.get("condition_id"),
            "problems": problems, "warnings": warnings}


def _requirements_check(root: Path, ident: dict, settings: dict, policy: dict) -> list[str]:
    """The researcher's 權限設定需求.json, key by key, against the generated settings (static half; the live half
    is the T01/T02 tool test)."""
    req_p = root / "權限設定需求.json"
    if not req_p.is_file():
        return ["權限設定需求.json missing"]
    req = read_json(req_p)
    perms, sb = settings.get("permissions") or {}, settings.get("sandbox") or {}
    deny = perms.get("deny") or []
    miss = []
    sib = [Path(s["project_root"]) for s in ident.get("sibling_packages") or []]
    if req.get("condition_id") != ident.get("condition_id"):
        miss.append("condition_id differs from the package")
    if req.get("auto_memory") and settings.get("autoMemoryEnabled") is not False:
        miss.append("auto_memory not disabled")
    if req.get("other_condition_access"):
        for s in sib:
            if f"Read(/{s.as_posix()}/**)" not in deny or f"Edit(/{s.as_posix()}/**)" not in deny or \
                    str(s) not in ((sb.get("filesystem") or {}).get("denyRead") or []):
                miss.append(f"sibling {s} not denied in permissions and sandbox")
    if req.get("no_bypass_permissions") and perms.get("disableBypassPermissionsMode") != "disable":
        miss.append("bypassPermissions not disabled")
    if req.get("disable_unneeded_external_connectors") and not (settings.get("disableClaudeAiConnectors") and
                                                                 "mcp__*" in deny and "WebFetch" in deny):
        miss.append("external connectors not disabled")
    if req.get("agent_output_allowlist") and not (settings.get("hooks") or {}).get("PreToolUse"):
        miss.append("no tool guard registered")
    if req.get("write_scope") and perms.get("defaultMode") != "dontAsk":
        miss.append("write scope not fail-closed (defaultMode is not dontAsk)")
    if req.get("frozen_inputs_rules_calculator_config"):
        for rel in ("smpf_mas", "03_QFD_SOC_Scoring", "configs", "cases"):
            if f"Edit(/{rel}/**)" not in deny:
                miss.append(f"{rel} not write-protected")
    if req.get("agent_policy") and not policy.get("allowed_subagents"):
        miss.append("no subagent allowlist")
    if req.get("shared_writable_storage") == "deny":
        own = Path(ident.get("audit_root") or "")
        for s in ident.get("sibling_packages") or []:
            if Path(s.get("audit_root") or "") == own:
                miss.append("audit directory shared with the sibling")
    if not sb.get("enabled") or sb.get("allowUnsandboxedCommands") is not False:
        miss.append("OS sandbox for Bash not enforced")
    hooks = (settings.get("hooks") or {}).get("PreToolUse") or []
    if not any(h.get("onFailure") == "block" for m in hooks for h in m.get("hooks") or []):
        miss.append("tool guard does not block on failure")
    kinds = {s.get("kind") for s in policy.get("session_locks") or []}
    if "package" not in kinds:
        miss.append("tool guard does not require the launcher's package session lock (C01 / C03)")
    if not (ident.get("parallel_execution") or {}).get("allowed") and "pair" not in kinds:
        miss.append("parallel execution is not allowed but the tool guard does not require the pair lock (T16)")
    return miss


def _hook_events(ident: dict) -> list[dict]:
    p = Path(ident.get("event_log") or "")
    if not p.is_file():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _runs(root: Path) -> list[Path]:
    rd = root / "runs"
    return sorted(p.parent for p in rd.rglob("control.sqlite")) if rd.is_dir() else []


def agent_log_coverage(root) -> dict:
    """Every consumed packet must have the guard's record of its assigned subagent writing the output (the agent
    log; machine-recorded, not transcribed)."""
    from .. import control
    root = Path(root).resolve()
    ident = read_json(root / PACKAGE_FILE)
    writes = {}
    for e in _hook_events(ident):
        if e.get("decision") == "allow" and e.get("tool") in ("Write", "Edit", "MultiEdit") and \
                (e.get("detail") or {}).get("task_id"):
            writes.setdefault(e["detail"]["task_id"], []).append(e)
    consumed, missing, mismatched = [], [], []
    for run in _runs(root):
        with control.RunControl(run, read_only=True) as rc:
            for p in rc.packets():
                if p["state"] != "consumed":
                    continue
                consumed.append(p["task_id"])
                tj = read_json(run / p["packet_dir"] / "task.json") if (run / p["packet_dir"] / "task.json").is_file() \
                    else {}
                ev = writes.get(p["task_id"])
                if not ev:
                    missing.append(p["task_id"])
                elif not any(e.get("agent_type") and (e["agent_type"] == tj.get("subagent") or
                                                      e["agent_type"].endswith(":" + str(tj.get("subagent"))))
                             for e in ev):
                    mismatched.append(p["task_id"])
    return {"consumed": consumed, "missing_agent_log": missing, "writer_mismatch": mismatched}


def _declared_models_in_runs(root: Path) -> set[str]:
    out = set()
    for run in _runs(root):
        for tj in (run / "agent_tasks").glob("*/task.json"):
            try:
                d = read_json(tj)
            except (OSError, ValueError):
                continue
            for k in ("model_declared", "declared_model"):
                if d.get(k):
                    out.add(str(d[k]))
    return out


def verify_pair(a_root, b_root, formal: bool = False) -> dict:
    """T15: is this pair of packages verifiable and consistent? Never freezes anything: the best outcome is
    READY_FOR_RESEARCHER_REVIEW; REFUSED and UNCONFIRMED name what is wrong or missing."""
    roots = [Path(a_root).resolve(), Path(b_root).resolve()]
    checks = []

    def add(name, result, detail, data=None):
        checks.append({"check": name, "result": result, "detail": detail, **({"data": data} if data is not None
                                                                              else {})})

    vs = [verify_package(r) for r in roots]
    for r, v in zip(roots, vs):
        add(f"package_integrity:{r.name}", "pass" if v["ok"] else "refuse",
            "manifest, files and guard unchanged" if v["ok"] else "; ".join(v["problems"][:10]), v["problems"] or None)
    if not all((r / PACKAGE_FILE).is_file() for r in roots):
        return {"status": "REFUSED", "checks": checks}
    ids = [read_json(r / PACKAGE_FILE) for r in roots]
    mans = [read_json(r / MANIFEST_FILE) for r in roots]
    conds = [i.get("condition_id") for i in ids]
    if sorted(conds) != ["A", "B1"]:
        add("conditions", "refuse", f"a pair is one A and one B1 package, got {conds}")
    if ids[0].get("build_id") != ids[1].get("build_id"):
        add("same_build", "refuse", "the two packages come from different builds", [i.get("build_id") for i in ids])
    # common files: same set, same bytes - on disk now, not only as recorded at build
    names = [{k for k, v in m["files"].items() if v["role"] == "common"} for m in mans]

    def disk(r: Path, rel: str):
        f = r / rel
        return sha256_file(f) if f.is_file() and not f.is_symlink() else None
    com = [{k: disk(r, k) for k in n} for r, n in zip(roots, names)]
    diff = sorted(k for k in names[0] | names[1] if com[0].get(k) is None or com[0].get(k) != com[1].get(k))
    add("common_files_identical", "refuse" if diff else "pass",
        f"{len(diff)} common file(s) differ or exist in one package only" if diff else
        f"{len(com[0])} common files, identical bytes (SHA-256)", diff[:50] or None)
    # a package holding an approved REAL case: the same approval, every route out closed and equal, still in force
    reals = [i.get("real_case_approval") for i in ids]
    if any(reals):
        if not all(reals):
            add("real_case_approval_pair", "refuse", "only one of the two packages carries a real-case approval")
        else:
            same = reals[0] == reals[1]
            add("real_case_approval_pair", "pass" if same else "refuse",
                "both packages carry the same approval record" if same else
                "the two packages carry different approvals", None if same else [r.get("approval_id") for r in reals])
            egress = []
            for r, i in zip(roots, ids):
                sf = r / SETTINGS_FILE
                deny = ((read_json(sf) if sf.is_file() else {}).get("permissions") or {}).get("deny") or []
                have = sorted(d for d in rca.EGRESS_DENY if d in deny)
                egress.append(have)
                miss = [d for d in rca.EGRESS_DENY if d not in have]
                add(f"real_case_egress_deny:{r.name}", "refuse" if miss else "pass",
                    f"not denied: {miss}" if miss else "WebFetch, WebSearch and mcp__* are denied", miss or None)
            add("real_case_egress_equal", "pass" if egress[0] == egress[1] else "refuse",
                "the web / MCP deny rules are identical in both packages" if egress[0] == egress[1] else
                "the web / MCP deny rules differ between the packages", None if egress[0] == egress[1] else egress)
            for r, real in zip(roots, reals):
                probs = rca.live_problems(real, r, _build_record(r))
                add(f"real_case_approval_live:{r.name}", "refuse" if probs else "pass",
                    "; ".join(probs) or "the approval is in force", probs or None)
    # parameters: equal except condition_id
    ps = []
    for r in roots:
        p = r / "實驗參數.json"
        ps.append(read_json(p) if p.is_file() else None)
    if None in ps:
        add("experiment_parameters", "refuse", "實驗參數.json missing")
    else:
        keys = sorted(k for k in set(ps[0]) | set(ps[1]) if k != "condition_id" and ps[0].get(k) != ps[1].get(k))
        wrong = [r.name for r, p, i in zip(roots, ps, ids) if p.get("condition_id") != i.get("condition_id")]
        add("experiment_parameters", "refuse" if keys or wrong else "pass",
            (f"parameters differ beyond condition_id: {keys}" if keys else "") +
            (f" condition_id does not match the package: {wrong}" if wrong else "") or
            "identical except condition_id", (keys + wrong) or None)
    # distinct roots and storage
    overlap = []
    for i, j in ((0, 1), (1, 0)):
        if roots[j] == roots[i] or roots[i] in roots[j].parents:
            overlap.append(f"{roots[j]} inside {roots[i]}")
        ai, aj = Path(ids[i]["audit_root"]), Path(ids[j]["audit_root"])
        if ai == aj or ai in aj.parents:
            overlap.append(f"audit {aj} inside {ai}")
    add("separate_roots_and_storage", "refuse" if overlap else "pass",
        "; ".join(overlap) or "separate project roots, audit directories and runs", overlap or None)
    # settings against the researcher's requirement list
    for r, i in zip(roots, ids):
        settings = read_json(r / SETTINGS_FILE) if (r / SETTINGS_FILE).is_file() else {}
        policy = read_json(r / POLICY_FILE) if (r / POLICY_FILE).is_file() else {}
        miss = _requirements_check(r, i, settings, policy)
        add(f"permission_requirements:{r.name}", "refuse" if miss else "pass",
            "; ".join(miss) or "every 權限設定需求 key has a generated, enforced setting (static check; effect is "
                                "the live T01/T02 test)", miss or None)
    # model identity (D06 / C05)
    regs = [i.get("model_registration") or {} for i in ids]
    if regs[0].get("model_id") != regs[1].get("model_id"):
        add("model_identity", "refuse", "the packages register different models (D06 needs one model version)",
            [g.get("model_id") for g in regs])
    else:
        decl = set()
        for g in regs:
            decl |= set((g.get("subagents_declared") or {}).values())
        if len(decl) > 1:
            add("model_identity", "refuse", f"subagents declare different models: {sorted(decl)}", sorted(decl))
        elif regs[0].get("model_id") is None:
            add("model_identity", "refuse" if formal else "unconfirmed",
                "no model registered: subagents declare 'inherit', recorded as unknown (C05: inherit is not a "
                "verified model)", {"verified_model_id": "unknown"})
        else:
            add("model_identity", "unconfirmed",
                f"model {regs[0]['model_id']} declared and pinned; the running model is not reported by Claude Code "
                "and stays 'unknown' (recorded, not filled in)", {"verified_model_id": "unknown"})
    # declared models found in packets must match the registration
    for r, g in zip(roots, regs):
        seen = _declared_models_in_runs(r)
        expect = set((g.get("subagents_declared") or {}).values())
        bad = sorted(m for m in seen if m not in expect)
        if bad:
            add(f"packet_models:{r.name}", "refuse", f"task packets declare models outside the registration: {bad}",
                bad)
    # agent logs
    for r in roots:
        cov = agent_log_coverage(r)
        if not cov["consumed"]:
            add(f"agent_logs:{r.name}", "unconfirmed", "no consumed packet yet: nothing to attest")
        elif cov["missing_agent_log"] or cov["writer_mismatch"]:
            add(f"agent_logs:{r.name}", "unconfirmed" if not cov["writer_mismatch"] else "refuse",
                f"{len(cov['missing_agent_log'])} consumed output(s) without the guard's write record, "
                f"{len(cov['writer_mismatch'])} written by a subagent other than the packet's", cov)
        else:
            add(f"agent_logs:{r.name}", "pass", f"{len(cov['consumed'])} consumed output(s), each written by its "
                                                "assigned subagent per the guard log", cov)
    # event-log chains
    from .guard import verify_log
    for r, i in zip(roots, ids):
        prob = verify_log(i.get("event_log") or "")
        if prob:
            add(f"guard_log_chain:{r.name}", "refuse", "; ".join(prob[:5]), prob)
    # pending approvals
    lim = [i.get("resource_safety_limits") for i in ids]
    add("resource_safety_limits", "refuse" if lim[0] != lim[1] else ("unconfirmed" if lim[0] is None else "pass"),
        "limits differ between the packages" if lim[0] != lim[1] else
        ("common resource safety limits pending researcher approval (C05/D06)" if lim[0] is None else "set, equal"))
    add("parallel_isolation", "unconfirmed", "T16 not passed: parallel execution not allowed (C01)")
    if all(i.get("status") == STATUS_FORMAL for i in ids):
        add("formal_status", "unconfirmed", f"formal packages ({STATUS_FORMAL}); the researcher's sign-off of the "
                                            "manifest and the formal start authorization are still required")
    else:
        add("formal_status", "unconfirmed", f"development packages ({STATUS_DEV}); formal packaging needs the "
                                            "researcher's sign-off")
    status = "REFUSED" if any(c["result"] == "refuse" for c in checks) else \
        ("UNCONFIRMED" if any(c["result"] == "unconfirmed" for c in checks) else "READY_FOR_RESEARCHER_REVIEW")
    return {"status": status, "formal": formal, "packages": [str(r) for r in roots], "checks": checks}


# ------------------------------------------------------------------ effective environment (C01)
def _json_or_none(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (OSError, ValueError):
        return {"__unreadable__": True}


def preflight(root, home: Path | None = None, managed=MANAGED_SETTINGS) -> dict:
    """Inspect what else Claude Code would load in this package. block = do not start; warn = recorded risk that
    the launcher neutralises (user settings, MCP) or the guard covers."""
    root = Path(root).resolve()
    home = Path(home or Path.home())
    checks = []

    def add(name, level, detail, data=None):
        checks.append({"check": name, "level": level, "detail": detail, **({"data": data} if data else {})})

    v = verify_package(root)
    add("package_integrity", "ok" if v["ok"] else "block",
        "manifest verified" if v["ok"] else "; ".join(v["problems"][:5]), v["problems"] or None)
    if not v["ok"] and not (root / PACKAGE_FILE).is_file():
        return {"ok": False, "checks": checks}
    ident = read_json(root / PACKAGE_FILE)
    settings = read_json(root / SETTINGS_FILE)
    if (root / ".claude" / "settings.local.json").exists():
        add("local_settings", "block", ".claude/settings.local.json exists and could add rules or hooks; remove it")
    if (root / ".mcp.json").exists():
        add("project_mcp", "block", ".mcp.json exists; no MCP server is allowed in a package")
    for mp in managed:
        m = _json_or_none(Path(mp))
        if m is None:
            continue
        lvl = "block" if (m.get("__unreadable__") or m.get("disableAllHooks") or m.get("allowManagedHooksOnly")) \
            else "warn"
        add("managed_settings", lvl, f"{mp} present" + (" and disables project hooks" if lvl == "block" else ""),
            sorted(k for k in m if not k.startswith("__")))
    us = _json_or_none(home / ".claude" / "settings.json")
    if us:
        risky = {k: us.get(k) for k in ("disableAllHooks", "additionalDirectories", "enabledPlugins",
                                        "autoMemoryEnabled") if k in us}
        perm = us.get("permissions") or {}
        if perm.get("defaultMode") in ("bypassPermissions", "auto"):
            risky["permissions.defaultMode"] = perm.get("defaultMode")
        if perm.get("additionalDirectories"):
            risky["permissions.additionalDirectories"] = perm.get("additionalDirectories")
        if perm.get("allow"):
            risky["permissions.allow"] = len(perm["allow"])
        add("user_settings", "warn" if risky else "ok",
            "user settings exist; start_claude.sh loads project settings only (--setting-sources project), so a "
            "plain `claude` started here is NOT isolated" if risky else "no risky user setting", risky or None)
    excl = set(settings.get("claudeMdExcludes") or [])
    loose = [p for p in _ancestor_claude_md(root) if p not in excl]
    add("parent_claude_md", "block" if loose else "ok",
        f"CLAUDE.md files above the package not excluded: {loose}" if loose else
        "every CLAUDE.md above the package is in claudeMdExcludes", loose or None)
    uj = _json_or_none(home / ".claude.json") or {}
    user_mcp = sorted((uj.get("mcpServers") or {}).keys()) if isinstance(uj, dict) else []
    proj_mcp = sorted(((uj.get("projects") or {}).get(str(root)) or {}).get("mcpServers", {}).keys()) \
        if isinstance(uj, dict) else []
    real = ident.get("real_case_approval")
    if user_mcp or proj_mcp:
        add("mcp_servers", "block" if real else "warn",
            ("MCP servers are configured outside the package; a package that holds a real case does not start while "
             "any exists (remove them or use another user account)" if real else
             "MCP servers configured outside the package; the launcher passes --strict-mcp-config and the guard and "
             "deny rules refuse mcp__* tools"),
            {"user": user_mcp, "project_entry": proj_mcp})
    if real:
        deny = (settings.get("permissions") or {}).get("deny") or []
        miss = [d for d in rca.EGRESS_DENY if d not in deny]
        add("real_case_egress_deny", "block" if miss else "ok",
            f"not denied: {miss}" if miss else "WebFetch, WebSearch and mcp__* are denied", miss or None)
        try:
            cmd, _env = launch_command(root, [])
            flags_ok = "--strict-mcp-config" in cmd and "--setting-sources" in cmd and "project" in cmd
        except PackageError:  # pragma: no cover
            flags_ok = False
        add("real_case_strict_mcp", "ok" if flags_ok else "block",
            "the launcher passes --strict-mcp-config and --setting-sources project" if flags_ok else
            "the launcher does not pass --strict-mcp-config / --setting-sources project")
        rd = [r for r in layout()["read_denied"] if f"Read(/{r}/**)" not in deny]
        add("real_case_read_denied", "block" if rd else "ok",
            f"not read-denied: {rd}" if rd else "every read-denied folder is denied", rd or None)
        probs = rca.live_problems(real, root, _build_record(root))
        add("real_case_approval", "block" if probs else "ok",
            "; ".join(probs) if probs else f"approval {real.get('approval_id')} is in force (researcher-signed, "
                                           "unchanged, not revoked, not expired)", probs or None)
    for kind in ("agents", "skills", "commands"):
        d = home / ".claude" / kind
        names = sorted(p.name for p in d.iterdir()) if d.is_dir() else []
        if names:
            add(f"user_{kind}", "warn", f"user-level {kind} exist; the guard only lets this condition's subagents "
                                       "and the package's skills run", names[:30])
    enc = str(root).replace("/", "-").replace("_", "-")
    mem = home / ".claude" / "projects" / enc / "memory"
    if mem.is_dir() and any(mem.iterdir()):
        add("auto_memory", "warn", f"an auto-memory folder already exists for this path ({mem}); auto memory is "
                                   "disabled in settings and env")
    for s in ident.get("sibling_packages") or []:
        if not Path(s["project_root"]).is_dir():
            add("sibling", "warn", f"sibling package {s['project_root']} not found (deny rules still name it)")
    py = (read_json(root / POLICY_FILE) or {}).get("python")
    if not py or not os.access(py, os.X_OK):
        add("guard_python", "block", f"the guard's interpreter {py} is not executable")
    cur = _claude_version()
    if cur and ident.get("claude_code_version") and cur != ident["claude_code_version"]:
        add("claude_code_version", "warn", f"Claude Code is {cur}; the package was built and tested with "
                                           f"{ident['claude_code_version']}")
    return {"ok": not any(c["level"] == "block" for c in checks), "package_id": ident.get("package_id"),
            "condition_id": ident.get("condition_id"), "checks": checks}


# ------------------------------------------------------------------ launcher
def launch_command(root, argv: list[str], claude: str = "claude") -> tuple[list[str], dict]:
    root = Path(root).resolve()
    ident = read_json(root / PACKAGE_FILE)
    pinned = (ident.get("model_registration") or {}).get("model_id")
    i, out = 0, []
    while i < len(argv):
        a = argv[i]
        flag = a.split("=", 1)[0]
        if flag in LAUNCH_FLAGS_WITH_VALUE:
            if "=" in a:
                val, step = a.split("=", 1)[1], 1
            elif i + 1 < len(argv):
                val, step = argv[i + 1], 2
            else:
                raise PackageError(f"{a} needs a value")
            if flag == "--model" and pinned and val != pinned:
                raise PackageError(f"refused: the package pins model {pinned} (D06); --model {val} would switch it")
            if flag == "--permission-prompts" and val != "none":
                raise PackageError("refused: --permission-prompts host is not allowed in a package")
            out += [flag, val]
            i += step
        elif a in LAUNCH_FLAGS_BARE:
            out.append(a)
            i += 1
        else:
            raise PackageError(f"refused: {a} is not allowed by the package launcher (settings, tools, MCP, plugins, "
                               "directories and permission modes are fixed by the package)")
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT",
                        "SMPF_AUDIT_ROOT", "PYTHONPATH")}
    env.update({"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"})
    cmd = [claude, "--setting-sources", "project", "--strict-mcp-config", "--no-chrome", "--tools", SESSION_TOOLS] + out
    return cmd, env


def _pair_event(ident: dict, kind: str, data: dict) -> None:
    from .guard import append_event
    append_event(str(Path(ident["audit_root"]) / PAIR_LOG),
                 {"ts": _now(), "kind": kind, "package_id": ident.get("package_id"),
                  "condition_id": ident.get("condition_id"), **data})


def session_lock_specs(build_dir: Path, condition_id: str, parallel: dict | None) -> list[dict]:
    """The OS locks a Claude Code session of this package must hold: its own package lock always (one orchestrating
    session per package, C03) and, while parallel execution is not allowed (T16 not passed), the pair lock shared
    with the sibling package. Both live in the build folder, outside either package's writable area."""
    build_dir = Path(build_dir)
    out = [{"kind": "package", "path": str(build_dir / PACKAGE_LOCK.format(condition=condition_id))}]
    if not (parallel or PARALLEL_NOT_ALLOWED).get("allowed"):
        out.insert(0, {"kind": "pair", "path": str(build_dir / PAIR_LOCK)})
    for o in out:
        o["holder"] = o["path"] + HOLDER_SUFFIX
    return out


def acquire_session_locks(root, purpose: str = "start_claude.sh", pair: bool = True) -> list[int]:
    """Take every session lock of the package (session_lock_specs), each as an inheritable read-only descriptor
    with an exclusive flock - the launcher keeps them open across exec, so Claude Code holds them until the session
    ends and the OS frees them even after a crash - and record this process as the holder. The package's tool guard
    refuses every call of a session whose process ancestry does not hold them, so a `claude` started directly in
    the package, or a second session, can do nothing. Refusals and starts are logged in the package's own audit
    directory. On a refusal nothing stays held. pair=False takes the package lock only: for the person's T16
    acceptance harness, which already holds the pair lock as the common ancestor of both sessions it starts."""
    import time
    root = Path(root).resolve()
    ident = read_json(root / PACKAGE_FILE)
    policy = ident.get("parallel_execution") or PARALLEL_NOT_ALLOWED  # packages built before 0.14.0's lock: refused
    try:
        import fcntl
    except ImportError as e:  # pragma: no cover - Windows
        raise PackageError("refused: the session locks need fcntl; parallel execution is not allowed (T16)") from e
    specs = [sp for sp in session_lock_specs(root.parent, ident.get("condition_id"), policy)
             if pair or sp["kind"] != "pair"]
    held: list[int] = []
    holder = {"package_id": ident.get("package_id"), "condition_id": ident.get("condition_id"), "pid": os.getpid(),
              "started_at": _now(), "purpose": purpose}
    for sp in specs:
        lock = Path(sp["path"])
        if not lock.exists():
            lock.touch(mode=0o600)
        fd = os.open(lock, os.O_RDONLY)
        for attempt in range(5):  # a guard check of a session-less call may hold a shared lock for a moment
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if attempt < 4:
                    time.sleep(0.1)
        else:
            os.close(fd)
            for h in held:
                os.close(h)
            try:
                other = json.loads(Path(sp["holder"]).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                other = {}
            _pair_event(ident, "pair_session_refused", {"lock": sp["kind"], "holder": other, "purpose": purpose})
            where = "this package pair" if sp["kind"] == "pair" else "this package"
            why = policy.get("reason") if sp["kind"] == "pair" else "one orchestrating session per package (C03)"
            raise PackageError(f"refused: a Claude Code session is already running in {where} (package "
                               f"{other.get('package_id', '?')}, pid {other.get('pid', '?')}, since "
                               f"{other.get('started_at', '?')}). {why}. Start this one after it ends.")
        Path(sp["holder"]).write_text(json.dumps(holder), encoding="utf-8")
        os.set_inheritable(fd, True)
        held.append(fd)
    _pair_event(ident, "pair_session_started", {**holder, "locks": [sp["kind"] for sp in specs]})
    return held


OS_TMP_PREFIX = "claude-"


def _claude_tmp_key(path: Path) -> str:
    """How Claude Code names a project's folder under /tmp/claude-<uid>: every non-alphanumeric character of the
    absolute project path becomes '-' (so two packages of one account get two different folders in the same base)."""
    import re
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(path).resolve()))


def os_tmp_scrub(root, tmp_base=None, uid: int | None = None) -> dict:
    """Engine 0.31.0 (T16 residual, sequential workflow with interleaved pauses). Claude Code's sandbox lets Bash write
    anywhere under /tmp/claude-<uid>, shared by every package of this account, so a finished session of condition X
    could leave files a later session of the other condition can read. T16 (simultaneous execution) stays NOT
    accepted - this does not make it so - but the SEQUENTIAL workflow (one session at a time, runs paused and resumed
    on different days) no longer carries OS-temp residue from one condition to the other:

    called by the launcher AFTER the pair lock and the package lock are held (so no session of either package is
    alive), it lists (path, size, sha256) and then removes the OS-temp folders of THIS package and of its SIBLING
    package, and logs the listing in the pair audit. Nothing else is touched; a folder that is not one of the two
    packages' keys is only counted (reported), never read or removed. Returns the record that was logged."""
    root = Path(root).resolve()
    ident = read_json(root / PACKAGE_FILE)
    base = Path(tmp_base) if tmp_base else Path("/tmp") / f"{OS_TMP_PREFIX}{os.getuid() if uid is None else uid}"
    siblings = [p for p in root.parent.iterdir()
                if p.is_dir() and p != root and (p / PACKAGE_FILE).exists()] if root.parent.exists() else []
    keys = {"own": _claude_tmp_key(root), **{f"sibling:{p.name}": _claude_tmp_key(p) for p in siblings}}
    rec = {"tmp_base": str(base), "scrubbed": {}, "other_entries_not_touched": 0}
    if base.is_dir():
        for label, key in keys.items():
            d = base / key
            if not d.is_dir() or d.is_symlink():
                continue
            files = []
            for f in sorted(d.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    try:
                        data = f.read_bytes()
                        files.append({"path": str(f.relative_to(d)), "bytes": len(data),
                                      "sha256": hashlib.sha256(data).hexdigest()})
                    except OSError:
                        files.append({"path": str(f.relative_to(d)), "bytes": None, "sha256": None})
            shutil.rmtree(d, ignore_errors=True)
            rec["scrubbed"][label] = {"key": key, "files_removed": len(files), "listing": files[:200],
                                      "removed": not d.exists()}
        rec["other_entries_not_touched"] = sum(1 for x in base.iterdir() if x.name not in set(keys.values()))
    _pair_event(ident, "os_tmp_scrubbed", rec)
    return rec


def release_session_locks(fds: list[int]) -> None:
    for fd in fds:
        try:
            os.close(fd)
        except OSError:
            pass


def launch_main(argv: list[str]) -> int:  # pragma: no cover - replaces the process
    import sys
    root = Path.cwd()
    pf = preflight(root)
    for c in pf["checks"]:
        if c["level"] != "ok":
            sys.stderr.write(f"[{c['level']}] {c['check']}: {c['detail']}\n")
    if not pf["ok"]:
        sys.stderr.write("isolation preflight failed; Claude Code was not started\n")
        return 1
    try:
        cmd, env = launch_command(root, argv)
    except PackageError as e:
        sys.stderr.write(f"{e}\n")
        return 1
    exe = shutil.which(cmd[0])
    if not exe:
        sys.stderr.write("claude not found on PATH\n")
        return 1
    try:
        acquire_session_locks(root)  # held by Claude Code itself after exec (same pid, inherited descriptors)
    except PackageError as e:
        sys.stderr.write(f"{e}\n")
        return 1
    try:  # no session of either package is alive now: clear the shared OS-temp residue (sequential workflow)
        scrub = os_tmp_scrub(root)
        n = sum(x["files_removed"] for x in scrub["scrubbed"].values())
        if n:
            sys.stderr.write(f"[ok] OS temp: removed {n} leftover file(s) of earlier sessions of this package pair "
                             "(listing and hashes in the pair audit log)\n")
    except Exception as e:  # noqa: BLE001 - a scrub problem is reported, never silently ignored
        sys.stderr.write(f"[warn] OS temp scrub failed: {e}\n")
    os.execve(exe, [exe] + cmd[1:], env)
    return 0
