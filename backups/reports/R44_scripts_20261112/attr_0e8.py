import json, re
f = r"C:\Users\YueLiao\.claude\projects\c--Users-YueLiao-Downloads-mountain-SP-SMPF-MAS\0e8a74d9-09b6-4a8e-9b43-72ba013c53e2.jsonl"
rows = []
for ln, line in enumerate(open(f, encoding="utf-8", errors="replace"), 1):
    try: o = json.loads(line)
    except Exception: continue
    c = (o.get("message") or {}).get("content")
    if isinstance(c, list):
        for b in c:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                cmd = (b.get("input") or {}).get("command") or ""
                if re.search(r"smpf_mas\s+(start|run|ui|new|create)|SYN_E_SPEAKING|8765|run_in_background", cmd + json.dumps(b.get("input"))):
                    rows.append((o.get("timestamp", ""), ln, b.get("name"), cmd[:260].replace("\n", " ⏎ "), (b.get("input") or {}).get("run_in_background")))
first = None
for ln, line in enumerate(open(f, encoding="utf-8", errors="replace"), 1):
    try: o = json.loads(line)
    except Exception: continue
    if o.get("timestamp"):
        first = o["timestamp"]; break
print("session first timestamp:", first)
for r in rows[:12]:
    print(r)
