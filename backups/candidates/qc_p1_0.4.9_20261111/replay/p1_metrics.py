"""P1 vs original on C's history (read-only): first-find rate, cross-round consistency, LLM runs, human load."""
import json
import sqlite3
import sys
from pathlib import Path

SP = Path(sys.argv[1])
sys.path.insert(0, str(SP / "p1"))
sys.stdout.reconfigure(encoding="utf-8")
from smpf_mas import qc_scope  # noqa: E402

LIVE = SP / "v18/SYN_C/SYN_C_SLEEP_COMPLETE_V2/B1/RUN-20261109T053145-8314ab/memory.sqlite"


def ro(p):
    return sqlite3.connect(f"file:{Path(p).as_posix()}?mode=ro", uri=True)


live = ro(LIVE)


def get(c, key, ver=None):
    q = "select payload from entries where key=? " + ("and version=?" if ver else "order by version desc limit 1")
    r = c.execute(q, (key, ver) if ver else (key,)).fetchone()
    return json.loads(r[0]) if r else None


reqs = {v: get(live, "stage2/requirements", v) for v in range(1, 20)}
n_qc = live.execute("select max(version) from entries where key='gate/G2/semantic_qc'").fetchone()[0]
qcs = {v: get(live, "gate/G2/semantic_qc", v) for v in range(1, n_qc + 1)}
owner = qc_scope.owner


def same(a, b):
    return a == b  # strict item match (a DR finding does not count for its relation cells)


def unchanged(item, v1, v2):
    c1, c2 = qc_scope.item_content("G2", reqs[v1], item), qc_scope.item_content("G2", reqs[v2], item)
    return c1 is not None and c1 == c2


CUT = {8: 217, 16: 320, 17: 334, 18: 348, 19: 362}
res = {}
for k in CUT:
    rc = ro(SP / f"rp/v{k:02d}/run/memory.sqlite")
    recs = [json.loads(r[0]) for r in rc.execute(
        "select payload from entries where key='gate/G2/semantic_qc' order by version")]
    full = next(r for r in reversed(recs) if r.get("scope") == "full" and (r.get("subject_ref") or {}).get("version") == k)
    impact = next(r for r in recs if r.get("scope") == "impact" and (r.get("subject_ref") or {}).get("version") == k)
    # later findings on content unchanged since v_k (the history's own later QCs)
    later = {}
    for v, q in qcs.items():
        sv = (q.get("subject_ref") or {}).get("version") or 0
        if sv > k and q.get("status") == "completed":
            for f in q.get("findings", []):
                if unchanged(f["subject"], k, sv):
                    later.setdefault(f["subject"], []).append(v)
    isub = {f["subject"] for f in impact["findings"]}
    fsub = {f["subject"] for f in full["findings"]}
    vis_o, vis_p = isub, isub | fsub

    def hit(vis, s):
        return any(same(x, s) for x in vis)
    res[k] = {"impact": sorted(isub), "full": sorted(fsub), "later_latent": sorted(later),
              "orig_found": sorted(s for s in later if hit(vis_o, s)), "p1_found": sorted(s for s in later if hit(vis_p, s)),
              "n_later": len(later), "full_verdicts": (full.get("coverage") or {}).get("verdict_by_item") or {},
              "impact_verdicts": (impact.get("coverage") or {}).get("verdict_by_item") or {},
              "issues": len(vis_p) if False else None}

print("== 每個重播版本")
for k, r in res.items():
    print(f"v{k}: 原版當輪看到 {len(r['impact'])} 項；P1 當輪看到 {len(set(r['impact']) | set(r['full']))} 項（影響範圍 {len(r['impact'])} + 完整 {len(r['full'])}）")
    print(f"   此版本之後在未變內容上才提出的項目 {r['n_later']}：{r['later_latent']}")
    print(f"   原版當輪已看到 {len(r['orig_found'])}：{r['orig_found']}；P1 當輪已看到 {len(r['p1_found'])}：{r['p1_found']}")

print("== 影響範圍 vs 完整（同版本、影響範圍內的項目）")
for k, r in res.items():
    iv, fv = r["impact_verdicts"], r["full_verdicts"]
    common = [i for i in iv if i in fv]
    ag = sum(iv[i] == fv[i] for i in common)
    diff = sorted(i for i in common if iv[i] != fv[i])
    print(f"v{k}: 一致 {ag}/{len(common)}；不同 {diff}")

print("== 重播之間的完整審查一致性（兩版之間內容未變的項目）")
ks = [16, 17, 18, 19]
tot = ag = 0
pair_rows = []
for a, b in zip(ks, ks[1:]):
    va, vb = res[a]["full_verdicts"], res[b]["full_verdicts"]
    items = [i for i in va if i in vb and unchanged(i, a, b)]
    g = sum(va[i] == vb[i] for i in items)
    tot += len(items); ag += g
    dis = sorted(i for i in items if va[i] != vb[i])
    pair_rows.append((a, b, len(items), g, dis))
    print(f"v{a}→v{b}: 可比 {len(items)}，一致 {g}，不一致 {dis}")
print(f"合計 {ag}/{tot} = {ag / tot:.3f}（原版 v4 完整審查 311/320 = 0.972）")
# finding-item jaccard among replayed fulls
for a, b in zip(ks, ks[1:]):
    fa, fb = set(res[a]["full"]), set(res[b]["full"])
    print(f"   finding 項目 Jaccard v{a}/v{b}: {len(fa & fb) / len(fa | fb):.3f}  共同 {sorted(fa & fb)}")

out = {str(k): {kk: vv for kk, vv in r.items() if kk not in ("full_verdicts", "impact_verdicts")} for k, r in res.items()}
(SP / "rp/metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
