#!/usr/bin/env python3
"""R-P1 (INC-20261204-01): Claude Code PreToolUse guard against reading participant-evidence files.

Reads the PreToolUse hook JSON on stdin and prints a deny decision when a Read / Grep / Glob / Bash / MCP tool
call would open a protected file (see protected_paths.json). It works on PATHS only: it never opens any file.

What it can and cannot do (honest scope, see docs/R3_PREVENTIVE_CONTROLS_20261204.md):
* file tools (Read, Grep, Glob): resolved path (lexical and symlink-resolved) against the protected patterns; a Grep
  rooted at an ancestor of a protected directory is refused (it would walk into it).
* Bash: static analysis of the command string (operators, `cd`, leading VAR=value assignments, `$VAR`, `~`, `..`,
  globs, braces, `bash -c` / `sh -c` strings, `$(...)`, backticks, `find -exec`, xargs). Content-reading programs
  that reference a protected path are refused. A command that BUILDS a path at run time (string concatenation inside
  python, a variable set by a previous process, base64-decoded names) cannot be resolved statically: that is a
  residual gap that only an OS-level control (sandbox denyRead, file permissions, moving the data) closes.
* anything else (MCP file tools): every string value of the tool input is checked against the same patterns.
Exit code is always 0; the decision is in the JSON printed to stdout. An internal error prints a deny (fail closed).
"""
from __future__ import annotations

import glob as _glob
import json
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "protected_paths.json"

# programs that print or copy file CONTENT (or can be told to)
READERS = {
    "cat", "head", "tail", "sed", "awk", "gawk", "mawk", "less", "more", "most", "strings", "xxd", "od", "hexdump",
    "hd", "base64", "base32", "grep", "egrep", "fgrep", "rg", "ag", "ack", "sort", "uniq", "cut", "tr", "paste",
    "tee", "cp", "mv", "rsync", "tar", "zip", "unzip", "gzip", "gunzip", "zcat", "bzip2", "xz", "jq", "yq", "python",
    "python3", "python3.12", "perl", "ruby", "node", "php", "lua", "nl", "fold", "fmt", "column", "diff", "cmp",
    "comm", "split", "dd", "curl", "wget", "scp", "sftp", "nc", "ln", "source", ".", "eval", "exec", "sqlite3", "bat",
    "vi", "vim", "nano", "emacs", "open", "pbcopy", "script", "zgrep", "rev", "tac", "expand", "unexpand", "iconv",
    "shuf", "pr", "csplit", "install", "ditto", "cpio", "7z", "7za", "openssl", "gpg",
}
# programs that report names, sizes, hashes or counts only
SAFE = {
    "ls", "stat", "wc", "shasum", "sha256sum", "sha1sum", "sha512sum", "md5", "md5sum", "test", "[", "du", "file",
    "which", "echo", "printf", "pwd", "true", "false", "date", "mkdir", "touch", "rmdir", "basename", "dirname",
    "readlink", "realpath", "id", "whoami", "uname", "df", "sleep", "env", "export", "unset", "set", ":", "mktemp",
}
GIT_SUMMARY_FLAGS = {"--stat", "--name-only", "--name-status", "--numstat", "--shortstat", "--dirstat", "-s",
                     "--no-patch", "--quiet", "--check", "--summary", "--raw", "--oneline-no-patch"}
GIT_PATCH_LOG_FLAGS = {"-p", "--patch", "-u", "-G", "-S", "--cc", "-c", "-m", "--patch-with-stat", "--full-diff"}
GIT_ALWAYS_SAFE = {"status", "branch", "rev-parse", "rev-list", "ls-files", "ls-tree", "worktree", "config",
                   "remote", "tag", "describe", "log", "show-ref", "for-each-ref", "merge-base", "symbolic-ref",
                   "check-ignore", "sparse-checkout", "update-index", "fsck", "gc", "prune", "count-objects",
                   "commit", "add", "reset", "checkout", "switch", "merge", "stash", "init", "version"}
COPIERS = {"cp", "mv", "rsync", "tar", "zip", "ditto", "cpio", "7z", "7za", "scp", "sftp", "install", "ln", "dd"}
RECURSIVE_ALWAYS = {"rg", "ag", "ack"}
INTERPRETERS = ("python", "perl", "ruby", "node", "php", "lua", "bash", "sh", "zsh", "dash")
SEP_RE = re.compile(r"(\|\||&&|;|\||&|\n)")


# ---------------------------------------------------------------------------------------------- config
def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def glob_to_regex(g: str) -> re.Pattern:
    out = []
    for ch in g:
        out.append(".*" if ch == "*" else re.escape(ch))
    return re.compile("^" + "".join(out) + "$")


class Protected:
    def __init__(self, cfg: dict):
        self.globs = [glob_to_regex(g) for g in cfg["protected_globs"]]
        self.roots = [glob_to_regex(g) for g in cfg["protected_roots"]]
        self.root_suffixes = [g[2:] if g.startswith("*/") else g for g in cfg["protected_roots"]]
        self.tokens = list(cfg["protected_tokens"])
        self.strict_unresolved = bool(cfg.get("strict_unresolved", False)) or os.environ.get("SMPF_GUARD_STRICT") == "1"

    def is_protected_path(self, p: str) -> bool:
        return any(rx.match(p) for rx in self.globs)

    def is_root(self, p: str) -> bool:
        p = p.rstrip("/")
        return any(rx.match(p) for rx in self.roots)

    def is_ancestor_of_root(self, p: str, _skip_links: bool = False) -> bool:
        """p is a directory that contains a protected root (a recursive search from p would walk into it)."""
        p = p.rstrip("/")
        if not p or not os.path.isdir(p):
            return False
        for suf in self.root_suffixes:
            if _glob.glob(os.path.join(p, suf)):
                return True
        depth0 = p.count("/")
        seen = 0
        for dirpath, dirnames, _ in os.walk(p, followlinks=False):
            if dirpath.count("/") - depth0 >= 4:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "Library", "__pycache__")]
            for d in dirnames:
                seen += 1
                full = dirpath + "/" + d
                if self.is_root(full):
                    return True
                if not _skip_links and os.path.islink(full) and self._link_hits(full):
                    return True
            if seen > 5000:
                break
        return False

    def _link_hits(self, full: str) -> bool:
        """A symlink inside a walked tree: does its target hold, or sit inside, protected evidence?"""
        rp = os.path.realpath(full)
        if rp == full:
            return False
        if self.is_root(rp) or self.is_protected_path(rp):
            return True
        if os.path.isdir(rp):
            return self.is_ancestor_of_root(rp, _skip_links=True) or self.holds_protected(rp, _skip_links=True)
        return False

    def holds_protected(self, p: str, _skip_links: bool = False) -> bool:
        """p is a directory (inside a protected root or not) that holds at least one protected file (bounded walk).
        Symlinks met on the way are resolved one level (a find -follow / grep -R / cp -L would cross them)."""
        p = p.rstrip("/")
        if not p or not os.path.isdir(p):
            return False
        depth0 = p.count("/")
        seen = 0
        for dirpath, dirnames, filenames in os.walk(p, followlinks=False):
            if dirpath.count("/") - depth0 >= 8:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__")]
            for f in filenames:
                seen += 1
                full = dirpath + "/" + f
                if self.is_protected_path(full):
                    return True
                if not _skip_links and os.path.islink(full) and self.is_protected_path(os.path.realpath(full)):
                    return True
            for d in dirnames:
                seen += 1
                full = dirpath + "/" + d
                if not _skip_links and os.path.islink(full) and self._link_hits(full):
                    return True
            if seen > 40000:
                break
        return False

    def token_hit(self, s: str) -> bool:
        return any(t in s for t in self.tokens)


# ---------------------------------------------------------------------------------------------- paths
def _variants(p: str, cwd: str) -> list:
    p = os.path.expanduser(os.path.expandvars(p))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    lex = os.path.normpath(p)
    real = os.path.realpath(p)
    return [lex, real] if lex != real else [lex]


def path_is_protected(prot: Protected, p: str, cwd: str) -> bool:
    return any(prot.is_protected_path(v) for v in _variants(p, cwd))


def expand_braces(s: str, limit: int = 200) -> list:
    m = re.search(r"\{([^{}]*,[^{}]*)\}", s)
    if not m:
        return [s]
    out = []
    for alt in m.group(1).split(","):
        out.extend(expand_braces(s[:m.start()] + alt + s[m.end():], limit))
        if len(out) > limit:
            break
    return out[:limit]


def token_paths(tok: str, cwd: str, env: dict) -> list:
    """All concrete paths a shell word could stand for (static expansion; best effort)."""
    t = tok
    for k, v in env.items():
        t = t.replace("${%s}" % k, v).replace("$%s" % k, v)
    t = os.path.expanduser(os.path.expandvars(t))
    outs = []
    for w in expand_braces(t):
        base = w if os.path.isabs(w) else os.path.join(cwd, w)
        if any(c in w for c in "*?["):
            try:
                outs.extend(_glob.glob(base, recursive=True)[:500])
            except Exception:
                pass
            outs.append(base)  # the pattern text itself
        else:
            outs.append(base)
    return outs


# ---------------------------------------------------------------------------------------------- bash
def split_segments(cmd: str) -> list:
    segs = []
    for part in SEP_RE.split(cmd):
        if part in ("||", "&&", ";", "|", "&", "\n") or not part.strip():
            continue
        segs.append(part.strip())
    return segs


def inner_commands(cmd: str) -> list:
    out = [m.group(1) for m in re.finditer(r"\$\(([^()]*)\)", cmd)]
    out += [m.group(1) for m in re.finditer(r"`([^`]*)`", cmd)]
    out += [m.group(1) for m in re.finditer(r"<\(([^()]*)\)", cmd)]
    return out


def analyse_bash(prot: Protected, cmd: str, cwd: str, depth: int = 0) -> str | None:
    """Return a reason string if the command must be refused, else None."""
    if depth > 4:
        return "command nesting too deep to analyse"
    env: dict = {}
    cur = cwd
    ref_seen = False   # an earlier segment of this command listed or named a protected path (names can be piped on)
    for inner in inner_commands(cmd):
        r = analyse_bash(prot, inner, cur, depth + 1)
        if r:
            return r
    for seg in split_segments(cmd):
        try:
            words = shlex.split(seg, posix=True)
        except ValueError:
            words = seg.split()
        # leading assignments
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            k, v = words[0].split("=", 1)
            env[k] = v
            words = words[1:]
        if not words:
            continue
        prog = os.path.basename(words[0])
        args = words[1:]
        if prog == "cd" and args:
            nd = os.path.normpath(os.path.join(cur, os.path.expanduser(args[0])))
            cur = nd
            continue
        # the sanctioned wrapper
        if prog.startswith("python") and args and os.path.basename(args[0]) == "output_gate.py":
            # the gate is sanctioned only in its strict form: a weakened gate is treated like any other program
            weak = False
            for i, a in enumerate(args):
                if a == "--mode" and i + 1 < len(args) and args[i + 1] != "strict":
                    weak = True
                if a == "--max-line" and i + 1 < len(args) and (not args[i + 1].isdigit() or int(args[i + 1]) > 300):
                    weak = True
                if a == "--min-fragment" and i + 1 < len(args) and (not args[i + 1].isdigit() or int(args[i + 1]) < 8):
                    weak = True
                if a == "--stdin":
                    weak = True  # `X | gate --stdin`: X itself was analysed as its own segment
            if not weak:
                continue
        if prog in ("bash", "sh", "zsh", "dash") and "-c" not in args and ref_seen and \
                not any(not a.startswith("-") for a in args):
            return f"{prog}: commands piped into a shell come from a segment that names protected evidence paths"
        if prog in ("bash", "sh", "zsh", "dash") and "-c" in args:
            i = args.index("-c")
            if i + 1 < len(args):
                r = analyse_bash(prot, args[i + 1], cur, depth + 1)
                if r:
                    return r
            continue
        if prog == "xargs" and ref_seen:
            tail_prog = next((os.path.basename(a) for a in args if not a.startswith("-")), "")
            if tail_prog in READERS or tail_prog in COPIERS or tail_prog not in SAFE:
                return "xargs: file names that point into protected evidence are piped into a content-reading program"
        if prog == "xargs" or prog == "env" or prog == "nohup" or prog == "time" or prog == "sudo" or prog == "command":
            r = analyse_bash(prot, " ".join(shlex.quote(a) for a in args if not a.startswith("-")), cur, depth + 1)
            if r:
                return r
            continue
        if prog == "find":
            if "-exec" in args or "-execdir" in args or "-ok" in args:
                i = next(i for i, a in enumerate(args) if a in ("-exec", "-execdir", "-ok"))
                tail = []
                for a in args[i + 1:]:
                    if a in (";", "\\;", "+"):
                        break
                    tail.append(a)
                roots = [a for a in args[:i] if not a.startswith("-")]
                hit_root = any(path_is_protected(prot, p, cur) or prot.token_hit(a) or _dir_hits_root(prot, p, cur)
                               for a in roots for p in token_paths(a, cur, env))
                r = analyse_bash(prot, " ".join(shlex.quote(a) for a in tail), cur, depth + 1)
                if r:
                    return r
                if hit_root:
                    return "find -exec over a protected path"
            else:
                roots = [a for a in args if not a.startswith(("-", "!", "(", ")"))]
                if any(path_is_protected(prot, p, cur) or prot.token_hit(a) or _dir_hits_root(prot, p, cur)
                       for a in roots for p in token_paths(a, cur, env)):
                    ref_seen = True
            continue
        if prog == "git":
            r = _git(prot, args, cur, env)
            if r:
                return r
            continue
        # classify the path-like words of this segment
        refs = False
        for a in args:
            if a.startswith("-") and "=" not in a:
                continue
            if "=" in a and not a.startswith("/"):       # --flag=value, if=value (dd), of=value, key=path
                a = a.split("=", 1)[1]
            for p in token_paths(a, cur, env):
                if path_is_protected(prot, p, cur):
                    refs = True
            if prot.token_hit(a) or prot.token_hit(os.path.expandvars(a)):
                refs = True
        for a in words[0:1]:
            if prot.token_hit(a):
                refs = True
        # recursive readers / copiers rooted at or above a protected directory walk into it
        dir_args = []
        for a in args:
            if a.startswith("-") and "=" not in a:
                continue
            for p in token_paths(a, cur, env):
                if os.path.isdir(p):
                    dir_args.append(p)
        recursive = prog in RECURSIVE_ALWAYS or (
            prog in ("grep", "egrep", "fgrep", "zgrep") and any(
                a in ("--recursive", "-R", "--dereference-recursive") or (re.match(r"^-[A-Za-z]*[rR][A-Za-z]*$", a) is not None)
                for a in args))
        if recursive:
            roots_to_check = dir_args or [cur]
            if any(_dir_hits_root(prot, d, cur) for d in roots_to_check):
                return f"{prog}: a recursive search rooted at or above a protected evidence directory"
        if prog in COPIERS and any(_dir_hits_root(prot, d, cur) for d in dir_args):
            return f"{prog}: copies a directory tree that contains protected evidence"
        # a script file that names a protected path is only allowed through the output gate
        if prog.startswith(INTERPRETERS) and args:
            script = next((a for a in args if not a.startswith("-") and a not in ("<", "<<", "<<<")), None)
            if script and os.path.basename(script) != "output_gate.py":
                sp = script if os.path.isabs(script) else os.path.join(cur, script)
                try:
                    if os.path.isfile(sp) and os.path.getsize(sp) <= 400_000 and not path_is_protected(prot, sp, cur):
                        src = Path(sp).read_text(encoding="utf-8", errors="ignore")
                        if prot.token_hit(src) or embedded_hit(prot, src, os.path.dirname(sp), {}):
                            return f"{prog}: the script {os.path.basename(sp)} names a protected evidence path; run it through tools/guards/output_gate.py"
                except OSError:
                    pass
        if not refs and embedded_hit(prot, seg, cur, env):
            refs = True
        if prog in SAFE and refs:
            ref_seen = True
        if prot.strict_unresolved and prog in READERS and not prog.startswith(INTERPRETERS):
            for a in args:
                if re.search(r"\$[A-Za-z_{(]|`", a) and not a.startswith("-"):
                    return f"{prog}: path built from an unresolved shell variable or substitution (strict mode)"
        if prog in READERS or (prog not in SAFE):
            if refs:
                return f"{prog}: references a protected evidence path"
            # interpreters with inline code mentioning a protected token
            if prog.startswith(("python", "perl", "ruby", "node", "php", "lua")):
                code = " ".join(args)
                if prot.token_hit(code):
                    return f"{prog}: inline code mentions a protected path"
    return None


EMB_RE = re.compile(r"""['"]([^'"\n]{2,400})['"]|((?:~|\.{0,2})/[^\s'"`;|&<>(){}]+)""")


def embedded_hit(prot: "Protected", text: str, cwd: str, env: dict) -> bool:
    """A path written inside inline code / a quoted string (python -c "open('...')", heredoc bodies) that resolves
    (symlinks, '..', variables, globs) to a protected file."""
    for m in EMB_RE.finditer(text):
        c = m.group(1) or m.group(2)
        for cand in [c] + c.split():
            if "/" not in cand and "." not in cand:
                continue
            for p in token_paths(cand, cwd, env):
                if path_is_protected(prot, p, cwd):
                    return True
    return False


def _dir_hits_root(prot: Protected, d: str, cwd: str) -> bool:
    for v in _variants(d, cwd):
        if prot.is_root(v) or prot.is_protected_path(v) or prot.is_ancestor_of_root(v) or prot.holds_protected(v):
            return True
    return False


def _git(prot: Protected, args: list, cwd: str, env: dict) -> str | None:
    args = list(args)
    # skip global options
    while args and args[0].startswith("-"):
        if args[0] in ("-C", "-c", "--git-dir", "--work-tree") and len(args) > 1:
            args = args[2:]
        else:
            args = args[1:]
    if not args:
        return None
    sub = args[0]
    rest = args[1:]
    joined = " ".join(rest)
    if prot.token_hit(joined):
        if sub not in ("status", "ls-files", "ls-tree", "check-ignore", "rev-parse", "update-index", "add",
                       "commit", "reset", "sparse-checkout", "worktree"):
            return f"git {sub}: references a protected evidence path"
    if sub in ("cat-file",):
        if not any(f in rest for f in ("-t", "-s", "-e")):
            return "git cat-file prints object content (only -t/-s/-e are allowed)"
        return None
    if sub in ("grep", "blame", "archive", "bundle", "format-patch", "annotate", "fast-export", "show-index"):
        return f"git {sub} can print tracked evidence content"
    if sub in ("show", "diff", "difftool", "whatchanged", "range-diff", "diff-tree", "diff-index", "diff-files",
               "restore", "stash"):
        if sub == "stash" and not (rest and rest[0] == "show"):
            return None
        if sub == "restore" and "--stdout" not in rest:
            return None
        if not (set(rest) & GIT_SUMMARY_FLAGS):
            return f"git {sub} without a summary flag (--stat/--name-only/...) prints a patch that may hold evidence text"
        return None
    if sub == "log":
        if set(rest) & GIT_PATCH_LOG_FLAGS and not (set(rest) & GIT_SUMMARY_FLAGS):
            return "git log with a patch flag may print evidence text"
        return None
    return None


# ---------------------------------------------------------------------------------------------- tools
def deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "R-P1 evidence read guard (INC-20261204-01): " + reason +
                                   ". Participant evidence text must not be read, printed or transmitted before the "
                                   "ethics authorization is verified; use Evidence IDs, counts and hashes via "
                                   "tools/guards/output_gate.py."}}


def decide(payload: dict, prot: Protected) -> dict | None:
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    if tool == "Read":
        fp = ti.get("file_path") or ""
        if fp and path_is_protected(prot, fp, cwd):
            return deny("Read of a protected evidence path")
        return None
    if tool == "Grep":
        root = ti.get("path") or cwd
        for v in _variants(root, cwd):
            if prot.is_protected_path(v) or prot.is_root(v) or prot.is_ancestor_of_root(v) or prot.holds_protected(v):
                return deny("Grep rooted at or above a protected evidence directory (narrow the path to a code or "
                            "documentation folder)")
        g = ti.get("glob") or ""
        if g and prot.token_hit(g):
            return deny("Grep glob targets protected evidence files")
        return None
    if tool == "Glob":
        pat = ti.get("pattern") or ""
        root = ti.get("path") or cwd
        cands = [pat if os.path.isabs(pat) else os.path.join(root, pat)]
        for c in cands:
            if prot.token_hit(c) and any(prot.is_protected_path(v) for v in _variants(c.replace("**", "x").replace("*", "x"), cwd)):
                return deny("Glob pattern targets protected evidence files")
        return None
    if tool == "Bash":
        r = analyse_bash(prot, ti.get("command") or "", cwd)
        return deny(r) if r else None
    # any other tool (MCP file tools etc.): every string value is a candidate path
    stack = [ti]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
        elif isinstance(x, str) and x:
            if path_is_protected(prot, x, cwd) or (len(x) < 400 and prot.token_hit(x) and "/" in x):
                return deny(f"{tool}: tool input references a protected evidence path")
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        prot = Protected(load_config())
        res = decide(payload, prot)
    except Exception as e:  # fail closed
        res = deny(f"guard error ({type(e).__name__}); refusing to proceed")
    if res:
        sys.stdout.write(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
