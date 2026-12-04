#!/usr/bin/env python3
"""R-P2 (INC-20261204-01): hard output gate for verification scripts that handle protected evidence files.

Wrap any command; the gate buffers its stdout/stderr and prints NOTHING if any line is unsafe:

    python3 tools/guards/output_gate.py [options] -- <command> [args...]
    <command> | python3 tools/guards/output_gate.py --stdin [options]

A line is unsafe when
  1. it is longer than --max-line characters (default 120), or
  2. a sliding window of --min-fragment characters (default 8) of its normalised text matches a fragment of a text
     field of a protected file (the gate loads those files in memory, keeps only SHA-256 hashes of the windows, and
     never prints them), or
  3. in strict mode (default) a token is not a count, hash, evidence-id, path, boolean/status word, a 'key:'/'key='
     label, or an allow-listed word (--allow-words FILE; a short default list of Chinese labels is built in).
On an unsafe line the gate prints only 'OUTPUT GATE ABORT: line <n>: <reason>' (never the line) to stderr, nothing to
stdout, and exits 3. The gate is a net for accidents; it does not replace the read guard (evidence_read_guard.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

DEFAULT_ALLOW = {
    "ok", "pass", "passed", "fail", "failed", "true", "false", "null", "none", "yes", "no", "count", "counts", "total",
    "hits", "hit", "match", "mismatch", "files", "file", "bytes", "sha256", "hash", "checked", "broken", "duplicate",
    "duplicates", "evidence", "items", "item", "status", "error", "errors", "warnings", "blocking", "participants",
    "sources", "ids", "id", "of", "and", "ms", "bundle", "manifest", "summary", "confirmation", "source",
    "證據", "則", "筆", "位", "受訪者", "斷鏈", "重複", "通過", "失敗", "相符", "不符", "計數", "雜湊", "命中", "檢查",
    "總計", "項", "個", "份", "來源", "沒有", "無", "有",
}
ID_RE = re.compile(r"^(?:E-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3,6}|(?:SRC|SYN|UR|DR|CTX|REQ|RUN|INC)[-_A-Za-z0-9]*\d+|S\d{2})$")
HEX_RE = re.compile(r"^[0-9a-fA-F]{8,128}$")
NUM_RE = re.compile(r"^[+-]?\d+(?:[.,]\d+)?%?$")
PATH_RE = re.compile(r"^[A-Za-z0-9_./~:+@=\-]{1,160}$")
KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]{0,40}[:=]$")
STRIP = "\"'()[]{}<>,;|"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if not (ch.isspace() or unicodedata.category(ch).startswith("P")))


def windows(text: str, w: int):
    if len(text) < w:
        return
    for i in range(len(text) - w + 1):
        yield text[i:i + w]


def strings_of(obj, out: list):
    if isinstance(obj, dict):
        for v in obj.values():
            strings_of(v, out)
    elif isinstance(obj, list):
        for v in obj:
            strings_of(v, out)
    elif isinstance(obj, str):
        out.append(obj)


MIN_FREE_TEXT = 20  # fallback (non-bundle JSON): only strings at least this long count as participant text


def auto_protected_files(root: Path) -> list:
    """Decision #16: evidence-bearing files found under `root` by pattern (nothing is read here, only listed), so the
    command line and wrapper scripts do not have to name any protected path."""
    out = []
    base = root / "data" / "intake"
    if base.is_dir() and not base.is_symlink():
        # bundles only: the research_intake file has no interview text (attachments are referenced by file name);
        # its strings are project metadata, and loading them makes ordinary words in test output look like evidence.
        for pat in ("*bundle*.json",):
            out += [str(p) for p in sorted(base.rglob(pat)) if p.is_file() and not p.is_symlink()]
    return out


def load_fragments(paths, w: int) -> set:
    hs: set = set()
    for p in paths:
        raw = Path(p).read_text(encoding="utf-8", errors="replace")
        texts: list = []
        try:
            obj = json.loads(raw)
            # Decision #16: a standardized research bundle carries participant text only in original_evidence[].text.
            # Every other string (field values such as evidence types, context names, schema words) is metadata and
            # would turn ordinary test names into false positives, so only the text fields are loaded.
            if isinstance(obj, dict) and isinstance(obj.get("original_evidence"), list):
                texts = [e["text"] for e in obj["original_evidence"] if isinstance(e, dict) and isinstance(e.get("text"), str)]
            else:
                strings_of(obj, texts)
                texts = [t for t in texts if len(t.strip()) >= MIN_FREE_TEXT]  # fallback: long free text only
        except Exception:
            texts = raw.splitlines()
        for t in texts:
            ts = t.strip()
            if ID_RE.match(ts) or HEX_RE.match(ts) or NUM_RE.match(ts):   # identifiers and hashes are what the gate lets through
                continue
            n = norm(t)
            if len(n) >= w:
                for win in windows(n, w):
                    hs.add(hashlib.sha256(win.encode("utf-8")).digest()[:12])
    return hs


def _path_ok(t: str) -> bool:
    if not PATH_RE.match(t) or len(t) > 160:
        return False
    for seg in t.split("/"):
        if not seg:
            continue
        if len(seg) > 60 or not re.match(r"^[A-Za-z0-9_.~:@+=-]+$", seg):
            return False
        if len(seg) > 20 and not re.search(r"[_.-]", seg):   # long run of letters/digits: looks like encoded data
            return False
    return True


def token_ok(tok: str, allow: set, _depth: int = 0) -> bool:
    t = tok.strip(STRIP)
    if not t:
        return True
    if KEY_RE.match(t):
        return True
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_.\-]{0,40})[:=](.+)$", t)
    if m and _depth == 0 and not t.startswith(("http:", "https:")):
        return token_ok(m.group(2), allow, 1)
    t2 = t.rstrip(":=")
    if NUM_RE.match(t2) or HEX_RE.match(t2) or ID_RE.match(t2):
        return True
    if t2.lower() in allow or t2 in allow:
        return True
    if "/" in t2 and _path_ok(t2):
        return True
    if _path_ok(t2) and "." in t2 and not t2.endswith(".") and re.search(r"\.[A-Za-z0-9]{1,6}$", t2):
        return True
    if all(c in "-=_*#.:" for c in t2):
        return True
    return False


def check(lines: list, frags: set, w: int, max_line: int, strict: bool, allow: set):
    for i, line in enumerate(lines, 1):
        if len(line) > max_line:
            return i, f"line longer than {max_line} characters"
        if frags:
            n = norm(line)
            for win in windows(n, w):
                if hashlib.sha256(win.encode("utf-8")).digest()[:12] in frags:
                    return i, "contains a fragment of a protected evidence text field"
        if strict:
            for tok in line.split():
                if not token_ok(tok, allow):
                    return i, "token outside the strict whitelist (counts, hashes, evidence ids, paths, labels)"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--max-line", type=int, default=120)
    ap.add_argument("--min-fragment", type=int, default=8)
    ap.add_argument("--protected", action="append", default=[], help="protected file whose text fields are loaded (hashed in memory)")
    ap.add_argument("--auto-protected", action="store_true",
                    help="also load the evidence-bearing files found under the current directory by pattern")
    ap.add_argument("--allow-words", help="file with one allowed word per line")
    ap.add_argument("--mode", choices=["strict", "length"], default="strict")
    ap.add_argument("--stdin", action="store_true", help="filter stdin instead of running a command")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    allow = set(DEFAULT_ALLOW)
    if a.allow_words:
        allow |= {w.strip() for w in Path(a.allow_words).read_text(encoding="utf-8").splitlines() if w.strip()}
    prot = list(a.protected) + (auto_protected_files(Path.cwd()) if a.auto_protected else [])
    frags = load_fragments(prot, a.min_fragment) if prot else set()
    if a.stdin:
        data = sys.stdin.read()
        rc = 0
    else:
        cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
        if not cmd:
            sys.stderr.write("OUTPUT GATE: no command given\n")
            return 2
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        data = p.stdout + (("\n" + p.stderr) if p.stderr else "")
        rc = p.returncode
    lines = data.splitlines()
    bad = check(lines, frags, a.min_fragment, a.max_line, a.mode == "strict", allow)
    if bad:
        sys.stderr.write(f"OUTPUT GATE ABORT: line {bad[0]}: {bad[1]}\n")
        return 3
    sys.stdout.write(data if data.endswith("\n") or not data else data + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
