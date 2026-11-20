import glob, json, os, re, sys
base = r"C:\Users\YueLiao\.claude\projects\c--Users-YueLiao-Downloads-mountain-SP-SMPF-MAS"
files = sorted(glob.glob(os.path.join(base, "**", "*.jsonl"), recursive=True))
loose = re.compile(r"\bgit\b[^\n]{0,80}\bpush\b|\bpush\b[^\n]{0,40}\borigin\b")
n_tool = 0; hits = []
for f in files:
    sid = os.path.relpath(f, base)[:60]
    with open(f, encoding="utf-8", errors="replace") as fh:
        for ln, line in enumerate(fh, 1):
            if "push" not in line: continue
            try: o = json.loads(line)
            except Exception: continue
            c = (o.get("message") or {}).get("content")
            if not isinstance(c, list): continue
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    n_tool += 1
                    inp = b.get("input") or {}
                    s = json.dumps(inp, ensure_ascii=False)
                    if loose.search(s):
                        hits.append((o.get("timestamp", ""), sid, ln, b.get("name"), s[:200]))
print("jsonl files scanned:", len(files))
print("tool_use blocks whose input mentions push:", len(hits))
for h in sorted(hits):
    print(h)
