import glob, json, os, re, sys
d = r"C:\Users\YueLiao\.claude\projects\c--Users-YueLiao-Downloads-mountain-SP-SMPF-MAS"
mask = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|://[^@/\s]*@)")
rows_cmd, rows_user = [], []
for f in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
    sid = os.path.basename(f)[:8]
    with open(f, encoding="utf-8", errors="replace") as fh:
        for ln, line in enumerate(fh, 1):
            if "push" not in line and "git commit" not in line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            ts = o.get("timestamp", "")
            msg = o.get("message") or {}
            content = msg.get("content")
            role = msg.get("role") or o.get("type")
            if isinstance(content, list):
                for b in content:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use":
                        cmd = (b.get("input") or {}).get("command") or ""
                        if re.search(r"git\s+(-C\s+\S+\s+)?(push|commit)", cmd):
                            rows_cmd.append((ts, sid, ln, b.get("name"), mask.sub("***", cmd.replace("\n", " ⏎ ")[:260])))
                    elif b.get("type") == "text" and role == "user":
                        t = b.get("text") or ""
                        for m in re.finditer(r"(?i)\bpush", t):
                            s = max(0, m.start() - 110); e = min(len(t), m.end() + 130)
                            rows_user.append((ts, sid, ln, mask.sub("***", t[s:e].replace("\n", " ⏎ "))))
            elif isinstance(content, str) and role == "user":
                for m in re.finditer(r"(?i)\bpush", content):
                    s = max(0, m.start() - 110); e = min(len(content), m.end() + 130)
                    rows_user.append((ts, sid, ln, mask.sub("***", content[s:e].replace("\n", " ⏎ "))))
print("== git push/commit tool calls ==")
for r in sorted(rows_cmd):
    print(r)
print("== user-text mentions of push ==", len(rows_user))
seen = set()
for r in sorted(rows_user):
    key = (r[1], r[3][:80])
    if key in seen:
        continue
    seen.add(key)
    print(r)
