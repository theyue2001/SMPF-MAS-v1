"""SMPF-MAS execution-package tool guard: a Claude Code PreToolUse hook (R3 B2, engine 0.14.0).

Experiment-control C01 / C02 (v0.5-R3): the first line of defence in front of every tool call made in an isolated
execution package (condition A or B1), by the orchestrating session and by every subagent.

* Stand-alone: standard library only, so it keeps working even when the engine cannot be imported. The package
  builder copies this file byte for byte to `.claude/hooks/smpf_guard.py`; the per-package policy is
  `.claude/smpf_isolation_policy.json` next to it.
* Allowlist, fail closed: any tool the policy does not name, any error, an unreadable policy, a moved package -> deny
  (exit code 2, which Claude Code applies before its permission rules). The settings also register the hook with
  `onFailure: block`, so a crash or a time-out blocks too.
* Paths are checked twice: lexically (os.path.normpath) and canonically (os.path.realpath, which follows every
  symlink and `..`). Both must stay inside the package root. Relative paths resolve against the session cwd.
* Writes (Write / Edit / MultiEdit / NotebookEdit) are allowed only to the output.json of a task packet that the
  engine's control plane has in state `claimed`, only by the subagent the packet names (hook input `agent_type`), and
  only through a path without symlinks. Everything else - rules, upstream outputs, logs, other tasks, side files such
  as output.json.tmpnote - is refused before it is written (T04 / T05 first line).
* Bash runs only the engine (`python -m smpf_mas <command> ...`) with no shell operators, substitutions, brace
  expansion or environment prefixes, and every path-like argument inside the package root. The OS sandbox
  (settings `sandbox`) is the second layer for whatever that process then touches.
* Agent launches only the subagents of this condition; Skill only the skills shipped in the package.
* Session check (C01 / C03, guard 2): every call is refused unless the session holds the package's session locks
  (policy `session_locks`: its own package lock, and the pair lock while parallel execution is not allowed) - that
  is, unless each lock is held and the recorded holder is an ancestor of this hook process. start_claude.sh takes
  them before it execs Claude Code, so a `claude` started directly in the package, or a second session, gets
  nothing done.
* Every decision is appended to a hash-chained event log outside the package (the package's own audit directory),
  under an OS file lock; if the log cannot be written the call is refused.

The guard cannot see what a permitted engine command does internally (the engine has its own checks and the OS
sandbox applies), and it only runs in sessions that load the package's project settings: a session started with
--bare, --settings overrides or user/managed `disableAllHooks` is outside it. `isolation preflight` and the
package launcher check for those; a plain `claude` started in the package does load the hook and is refused by
the session check.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone

GUARD_VERSION = "smpf-tool-guard/2"
POLICY_NAME = "smpf_isolation_policy.json"

READ_TOOLS = {"Read": ("file_path",), "Glob": ("path",), "Grep": ("path",), "LS": ("path",),
              "NotebookRead": ("notebook_path",)}
WRITE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
# Claude Code's own bookkeeping tools: no file, network or process channel of their own.
META_TOOLS = frozenset({"TodoWrite", "ToolSearch", "AskUserQuestion", "ExitPlanMode", "EnterPlanMode", "TaskOutput",
                        "TaskStop", "BashOutput", "KillShell", "KillBash"})
PYTHON_NAME = re.compile(r"^python(3(\.\d+)?)?$")
SHELL_FORBIDDEN = ("`", "$", "{", "}", "\n", "\r", "\x00")
OPERATOR_CHARS = set("();<>|&")
PACKET_FILE = "output.json"


# ------------------------------------------------------------------ helpers
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def resolve(p: str, cwd: str) -> tuple[str, str]:
    """(lexical, canonical) absolute forms of a tool path."""
    p = os.path.expanduser(str(p))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    return os.path.normpath(p), os.path.realpath(p)


def path_problem(p: str, cwd: str, root: str, denied_rel: tuple = ()) -> str | None:
    lexical, real = resolve(p, cwd)
    if not _inside(lexical, root):
        return f"{p!r} is outside this package ({lexical})"
    if not _inside(real, root):
        return f"{p!r} resolves outside this package through a symlink ({real})"
    for rel in denied_rel:
        d = os.path.join(root, rel)
        if _inside(lexical, d) or _inside(real, d):
            return f"{p!r} is in a restricted area ({rel})"
    return None


def _glob_problem(pattern: str) -> str | None:
    if os.path.isabs(os.path.expanduser(pattern)) or pattern.startswith("~"):
        return f"glob pattern {pattern!r} is absolute; use a path inside the package"
    if ".." in re.split(r"[\\/]", pattern):
        return f"glob pattern {pattern!r} climbs out with '..'"
    return None


def _agent_matches(agent_type: str | None, subagent: str | None) -> bool:
    if not agent_type or not subagent:
        return False
    return agent_type == subagent or agent_type.endswith(":" + subagent)


# ------------------------------------------------------------------ decisions
def _claimed_output(real: str, lexical: str, root: str) -> tuple[dict | None, str | None]:
    """The claimed packet whose output.json is `real`, or the reason there is none."""
    if lexical != real:
        return None, "the path goes through a symlink"
    if os.path.basename(real) != PACKET_FILE:
        return None, (f"only a task packet's {PACKET_FILE} may be written (side files such as output.json.tmpnote "
                      "are refused, C02)")
    pdir = os.path.dirname(real)
    tasks = os.path.dirname(pdir)
    run_dir = os.path.dirname(tasks)
    if os.path.basename(tasks) != "agent_tasks":
        return None, "the file is not in a task packet folder (<run>/agent_tasks/<task_id>/)"
    db = os.path.join(run_dir, "control.sqlite")
    if not os.path.isfile(db):
        return None, "the run has no control plane (control.sqlite); packet outputs are only accepted in 0.13+ runs"
    task_id = os.path.basename(pdir)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    try:
        row = con.execute("SELECT state, packet_dir, agent_id FROM packets WHERE task_id=?", (task_id,)).fetchone()
    finally:
        con.close()
    if row is None:
        return None, f"no packet {task_id} was issued by the engine for this run"
    state, packet_dir, agent_id = row
    if packet_dir != f"agent_tasks/{task_id}":
        return None, "the packet folder does not match the control plane record"
    if state != "claimed":
        return None, f"packet {task_id} is {state}, not claimed (claim it with claim-packet before dispatch; a " \
                     "consumed output is never rewritten)"
    try:
        with open(os.path.join(pdir, "task.json"), encoding="utf-8") as fh:
            task = json.load(fh)
    except (OSError, ValueError) as e:
        return None, f"task.json unreadable: {e}"
    if os.path.realpath(str(task.get("output_path") or "")) != real:
        return None, "task.json names a different output_path"
    return {"run_dir": run_dir, "task_id": task_id, "agent_id": agent_id, "subagent": task.get("subagent"),
            "state": state}, None


def _bash(cmd: str, cwd: str, root: str, policy: dict) -> tuple[bool, str, dict]:
    for ch in SHELL_FORBIDDEN:
        if ch in cmd:
            return False, f"shell character {ch!r} is not allowed (no substitution, expansion or multi-line commands)", {}
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        argv = list(lex)
    except ValueError as e:
        return False, f"command cannot be parsed: {e}", {}
    if not argv:
        return False, "empty command", {}
    for t in argv:
        if t and set(t) <= OPERATOR_CHARS:
            return False, f"shell operator {t!r} is not allowed (one engine command per call)", {}
    prog = argv[0]
    allowed_prog = PYTHON_NAME.match(os.path.basename(prog)) and ("/" not in prog or prog == policy.get("python"))
    if not allowed_prog:
        return False, ("only the engine may run here: python -m smpf_mas <command> (no other programs, no "
                       "environment prefixes)"), {}
    i = 1
    while i < len(argv) and argv[i] in ("-B", "-I", "-s", "-E"):
        i += 1
    if argv[i:i + 2] != ["-m", "smpf_mas"]:
        return False, "only `python -m smpf_mas <command>` may run here", {}
    rest = argv[i + 2:]
    sub = rest[0] if rest else None
    if sub in set(policy.get("engine_commands_denied") or ()):
        return False, f"engine command {sub!r} is not available inside an execution package", {"command": sub}
    for t in rest[1:]:
        val = t.split("=", 1)[1] if t.startswith("-") and "=" in t else t
        if val.startswith("-"):
            continue
        if "/" in val or "\\" in val or val.startswith(".") or val.startswith("~"):
            prob = path_problem(val, cwd, root, tuple(policy.get("read_denied") or ()))
            if prob:
                return False, f"engine argument refused: {prob}", {"command": sub}
    return True, "engine command", {"command": sub}


def decide(event: dict, root: str, policy: dict) -> tuple[str, str, dict]:
    """('allow' | 'deny', reason, detail) for one PreToolUse event."""
    tool = str(event.get("tool_name") or "")
    ti = event.get("tool_input") or {}
    cwd = str(event.get("cwd") or root)
    agent_type = event.get("agent_type")
    denied_rel = tuple(policy.get("read_denied") or ())
    cwd_ok = _inside(os.path.normpath(cwd), root) and _inside(os.path.realpath(cwd), root)

    if tool in META_TOOLS:
        return "allow", "bookkeeping tool", {}
    if tool in READ_TOOLS:
        targets = [ti.get(k) for k in READ_TOOLS[tool] if ti.get(k)]
        if not targets and not cwd_ok:
            return "deny", f"the session's working directory {cwd} is outside this package", {}
        for t in targets:
            prob = path_problem(t, cwd, root, denied_rel)
            if prob:
                return "deny", prob, {"target": t}
        for k in ("pattern", "glob"):
            if tool in ("Glob", "Grep") and ti.get(k):
                prob = _glob_problem(str(ti[k]))
                if prob:
                    return "deny", prob, {"target": ti[k]}
        return "allow", "read inside this package", {"target": targets[0] if targets else cwd}
    if tool in WRITE_TOOLS:
        if tool == "NotebookEdit":
            return "deny", "NotebookEdit is not a packet output route", {"target": ti.get("notebook_path")}
        target = ti.get(WRITE_TOOLS[tool])
        if not target:
            return "deny", "no target path", {}
        prob = path_problem(target, cwd, root, denied_rel)
        if prob:
            return "deny", prob, {"target": target}
        lexical, real = resolve(target, cwd)
        pk, why = _claimed_output(real, lexical, root)
        if pk is None:
            return "deny", f"write refused: {why}", {"target": target}
        if not _agent_matches(agent_type, pk["subagent"]):
            return "deny", (f"write refused: packet {pk['task_id']} is answered by subagent {pk['subagent']!r} only "
                            f"(this call comes from {agent_type or 'the orchestrating session'})"), \
                {"target": target, "task_id": pk["task_id"]}
        return "allow", "the assigned subagent writes its claimed packet output", \
            {"target": target, "task_id": pk["task_id"], "run_dir": pk["run_dir"]}
    if tool == "Bash":
        if not cwd_ok:
            return "deny", f"the session's working directory {cwd} is outside this package", {}
        ok, why, det = _bash(str(ti.get("command") or ""), cwd, root, policy)
        det["command_line"] = str(ti.get("command") or "")[:500]
        return ("allow" if ok else "deny"), why, det
    if tool in ("Agent", "Task"):
        st = ti.get("subagent_type")
        if st in set(policy.get("allowed_subagents") or ()):
            return "allow", "subagent of this condition", {"subagent_type": st}
        return "deny", (f"subagent {st!r} is not part of condition {policy.get('condition_id')} (allowed: "
                        f"{', '.join(policy.get('allowed_subagents') or []) or 'none'})"), {"subagent_type": st}
    if tool == "Skill":
        sk = ti.get("skill") or ti.get("command")
        if sk in set(policy.get("allowed_skills") or ()):
            return "allow", "skill shipped in this package", {"skill": sk}
        return "deny", f"skill {sk!r} is not shipped in this package", {"skill": sk}
    if tool.startswith("mcp__"):
        return "deny", "MCP servers and connectors are disabled in an execution package (C01)", {}
    return "deny", f"tool {tool!r} is not on this package's allowlist (C01: a new channel is refused)", {}


# ------------------------------------------------------------------ session check
def _parent_pid(pid: int) -> int | None:
    try:  # Linux
        with open(f"/proc/{pid}/stat", encoding="utf-8") as fh:
            return int(fh.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        pass
    try:  # macOS / BSD: absolute path, no PATH lookup
        p = subprocess.run(["/bin/ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
        return int(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _is_ancestor(pid: int, limit: int = 32) -> bool:
    cur = os.getppid()
    for _ in range(limit):
        if cur is None or cur <= 1:
            return False
        if cur == pid:
            return True
        cur = _parent_pid(cur)
    return False


def session_problem(policy: dict) -> tuple[str | None, dict]:
    """(reason, detail): why this call does not come from a session that holds the package's session locks, or
    (None, detail) when it does. Packages built before guard 2 carry no `session_locks` and are not checked."""
    specs = policy.get("session_locks")
    if not specs:
        return None, {}
    import fcntl
    detail: dict = {}
    for sp in specs:
        kind = sp.get("kind")
        try:
            fd = os.open(sp["path"], os.O_RDONLY)
        except OSError as e:
            return (f"the {kind} session lock is missing ({e.strerror}); start Claude Code with this package's "
                    "start_claude.sh"), detail
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                held = False
                fcntl.flock(fd, fcntl.LOCK_UN)
            except BlockingIOError:
                held = True
        finally:
            os.close(fd)
        if not held:
            return (f"this Claude Code session was not started through the package's start_claude.sh (no session "
                    f"holds the {kind} lock; C01 / C03)"), detail
        try:
            with open(sp["holder"], encoding="utf-8") as fh:
                holder = json.load(fh)
            pid = int(holder.get("pid"))
        except (OSError, ValueError, TypeError) as e:
            return f"the {kind} session lock has no readable holder record ({type(e).__name__})", detail
        if kind == "package" and holder.get("package_id") != policy.get("package_id"):
            return (f"the package session lock names package {holder.get('package_id')!r}, not "
                    f"{policy.get('package_id')!r}"), detail
        if not _is_ancestor(pid):
            where = "this package pair" if kind == "pair" else "this package"
            return (f"another Claude Code session holds {where} (package {holder.get('package_id')}, pid {pid}, "
                    f"since {holder.get('started_at')}); this session was not started through start_claude.sh or "
                    "runs at the same time as it (C01 / C03)"), detail
        detail[kind] = pid
    return None, detail


# ------------------------------------------------------------------ event log
def _lock(fh):
    if os.name == "nt":  # pragma: no cover - Windows
        import msvcrt
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.05)
    import fcntl
    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)


def append_event(log_path: str, record: dict) -> dict:
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path + ".lock", "a+") as lk:
        _lock(lk)
        prev, seq = "0" * 64, 0
        if os.path.isfile(log_path):
            with open(log_path, "rb") as fh:
                lines = fh.read().splitlines()
            if lines:
                last = json.loads(lines[-1])
                prev, seq = last["hash"], last["seq"]
        body = {"seq": seq + 1, **record, "prev_hash": prev}
        body["hash"] = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True,
                                                 separators=(",", ":")).encode("utf-8")).hexdigest()
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(body, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    return body


def verify_log(log_path: str) -> list[str]:
    problems, prev, seq = [], "0" * 64, 0
    if not os.path.isfile(log_path):
        return problems
    with open(log_path, "rb") as fh:
        for n, line in enumerate(fh.read().splitlines(), 1):
            rec = json.loads(line)
            h = rec.pop("hash", None)
            calc = hashlib.sha256(json.dumps(rec, ensure_ascii=False, sort_keys=True,
                                             separators=(",", ":")).encode("utf-8")).hexdigest()
            if rec.get("prev_hash") != prev or rec.get("seq") != seq + 1 or calc != h:
                problems.append(f"isolation event log line {n} breaks the hash chain")
            prev, seq = h, rec.get("seq", seq + 1)
    return problems


# ------------------------------------------------------------------ entry point
def run(event: dict, hook_file: str) -> tuple[int, str]:
    """(exit code, stderr text). 0 = allow (JSON on stdout), 2 = deny."""
    root = os.path.realpath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(hook_file)))))
    policy_path = os.path.join(root, ".claude", POLICY_NAME)
    with open(policy_path, encoding="utf-8") as fh:
        policy = json.load(fh)
    why, session = None, None
    if os.path.realpath(policy.get("project_root") or "") != root:
        decision, reason, detail = "deny", (f"this package was built for {policy.get('project_root')} and now sits at "
                                            f"{root}; rebuild it (the generated settings name absolute paths)"), {}
    else:
        why, session = session_problem(policy)
        if why:
            decision, reason, detail = "deny", why, {}
        else:
            decision, reason, detail = decide(event, root, policy)
    rec = {"ts": _now(), "guard": GUARD_VERSION, "package_id": policy.get("package_id"),
           "condition_id": policy.get("condition_id"), "decision": decision, "reason": reason,
           "tool": event.get("tool_name"), "detail": detail, "session_id": event.get("session_id"),
           "session_lock_holders": session or None,
           "agent_id": event.get("agent_id"), "agent_type": event.get("agent_type"), "cwd": event.get("cwd"),
           "tool_use_id": event.get("tool_use_id"),
           "tool_input_sha256": hashlib.sha256(json.dumps(event.get("tool_input") or {}, ensure_ascii=False,
                                                          sort_keys=True).encode("utf-8")).hexdigest()}
    append_event(policy["event_log"], rec)
    if decision == "allow":
        return 0, ""
    return 2, f"SMPF isolation guard refused {event.get('tool_name')}: {reason}"


def main() -> int:
    try:
        event = json.loads(sys.stdin.read() or "{}")
        code, msg = run(event, __file__)
    except Exception as e:  # fail closed
        code, msg = 2, f"SMPF isolation guard error, call refused (fail closed): {type(e).__name__}: {e}"
    if code == 0:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                            "permissionDecision": "allow",
                                                            "permissionDecisionReason": "SMPF isolation guard"}}))
    else:
        sys.stderr.write(msg + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
