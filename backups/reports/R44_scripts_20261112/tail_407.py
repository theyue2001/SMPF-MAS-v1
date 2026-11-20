import json, re
f = r"C:\Users\YueLiao\.claude\projects\c--Users-YueLiao-Downloads-mountain-SP-SMPF-MAS\407c0080-b01f-46b2-9a04-27ddd2a1844c.jsonl"
mask = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|://[^@/\s]*@)")
rows = []
with open(f, encoding="utf-8", errors="replace") as fh:
    for ln, line in enumerate(fh, 1):
        try:
            o = json.loads(line)
        except Exception:
            continue
        rows.append((ln, o))
print("total lines", len(rows))
def show(ln, o, limit=900):
    msg = o.get("message") or {}
    role = msg.get("role") or o.get("type")
    c = msg.get("content")
    out = []
    if isinstance(c, str):
        out.append(("text", c))
    elif isinstance(c, list):
        for b in c:
            if not isinstance(b, dict): continue
            t = b.get("type")
            if t == "text": out.append(("text", b.get("text", "")))
            elif t == "tool_use": out.append(("tool_use:" + str(b.get("name")), json.dumps(b.get("input"), ensure_ascii=False)))
            elif t == "tool_result":
                cc = b.get("content")
                if isinstance(cc, list):
                    cc = " ".join(x.get("text", "") for x in cc if isinstance(x, dict))
                out.append(("tool_result", str(cc)))
    for k, v in out:
        print(f"[{ln}] {o.get('timestamp','')} {role}/{k}: {mask.sub('***', v.replace(chr(10), ' ⏎ ')[:limit])}")
# full commit command at line 49 (tail only)
for ln, o in rows:
    if ln == 49:
        c = (o.get("message") or {}).get("content")
        for b in c:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                cmd = (b.get("input") or {}).get("command", "")
                print("LINE49 COMMAND LENGTH", len(cmd))
                print("contains 'git push':", "git push" in cmd)
                print(mask.sub("***", cmd[-700:]))
print("---- last 12 entries")
for ln, o in rows[-12:]:
    show(ln, o, 700)
