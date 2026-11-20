import json, re
f = r"C:\Users\YueLiao\.claude\projects\c--Users-YueLiao-Downloads-mountain-SP-SMPF-MAS\c78dcfcb-44a2-4eae-982b-ef8eeab324c5.jsonl"
mask = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|://[^@/\s]*@)")
rows = []
with open(f, encoding="utf-8", errors="replace") as fh:
    for ln, line in enumerate(fh, 1):
        try: o = json.loads(line)
        except Exception: continue
        rows.append((ln, o))
print("total lines", len(rows))
def text_of(o):
    msg = o.get("message") or {}
    c = msg.get("content"); out = []
    if isinstance(c, str): out.append(("text", c))
    elif isinstance(c, list):
        for b in c:
            if not isinstance(b, dict): continue
            t = b.get("type")
            if t == "text": out.append(("text", b.get("text", "")))
            elif t == "tool_use": out.append(("tool_use:" + str(b.get("name")), json.dumps(b.get("input"), ensure_ascii=False)))
            elif t == "tool_result":
                cc = b.get("content")
                if isinstance(cc, list): cc = " ".join(x.get("text", "") for x in cc if isinstance(x, dict))
                out.append(("tool_result", str(cc)))
    return (msg.get("role") or o.get("type")), out
print("---- mentions of github/remote/origin (any role)")
n = 0
for ln, o in rows:
    role, out = text_of(o)
    for k, v in out:
        if re.search(r"(?i)github|git remote|origin", v):
            n += 1
            if n <= 14:
                i = re.search(r"(?i)github|git remote|origin", v).start()
                print(f"[{ln}] {o.get('timestamp','')} {role}/{k}: {mask.sub('***', v[max(0,i-120):i+200].replace(chr(10),' ⏎ '))}")
print("matches", n)
print("---- last 8 entries")
for ln, o in rows[-8:]:
    role, out = text_of(o)
    for k, v in out:
        print(f"[{ln}] {o.get('timestamp','')} {role}/{k}: {mask.sub('***', v[:500].replace(chr(10),' ⏎ '))}")
