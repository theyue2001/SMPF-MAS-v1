import sys
from pathlib import Path
root = Path(sys.argv[1])

def edit(rel, pairs):
    p = root / rel; raw = p.read_bytes(); crlf = b"\r\n" in raw
    s = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old[:60], s.count(old))
        s = s.replace(old, new)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))

edit("smpf_mas/agents/quality.py", [
("""    def _finding_issues(self, gate, rec) -> list:
""", """    def same_round_full(self) -> bool:
        \"\"\"0.4.9 candidate (P1, researcher round 19): off unless the run config says so.\"\"\"
        return bool(self.ctx.config.get("qc_same_round_full"))

    def _round_records(self, gate, ref) -> list:
        \"\"\"Completed reviews of exactly this subject, oldest first (impact review, then the full one).\"\"\"
        return [r for r in self._qc_records(gate) if r.get("subject_ref") == ref and r.get("status") == "completed"]

    def _finding_issues(self, gate, rec) -> list:
"""),
("""            if self._open_findings(gate, latest):
                return latest  # impact or pre-0.4.5 review with open findings: the person decides first
            scope, checklist, impact = "full", qc_scope.checklist_items(gate, payload), None
            trigger = "pre_approval_full_review"
""", """            open_now = bool(self._open_findings(gate, latest))
            p1 = open_now and self.same_round_full() and latest.get("scope") == "impact"
            if open_now and not p1:
                return latest  # impact or pre-0.4.5 review with open findings: the person decides first
            scope, checklist, impact = "full", qc_scope.checklist_items(gate, payload), None
            # P1: an impact review that raised findings is followed, in the same round, by the full review
            # the gate needs anyway; the person then decides on both reviews' findings at once
            trigger = "same_round_full_review" if p1 else "pre_approval_full_review"
"""),
("""        if status == "completed" and not self.qualifies_for_approval(rec) and not self._open_findings(gate, rec):
            return self.semantic_review(gate)  # Q-3: clean impact review -> the complete pre-approval review
""", """        if status == "completed" and not self.qualifies_for_approval(rec) and (
                not self._open_findings(gate, rec) or (self.same_round_full() and scope == "impact")):
            return self.semantic_review(gate)  # Q-3: impact review -> the complete review (P1: also with findings)
"""),
("""        out = self._finding_issues(gate, rec)
        if not self.qualifies_for_approval(rec) and not self._open_findings(gate, rec):
""", """        out = self._finding_issues(gate, rec)
        if self.same_round_full():  # P1: the impact review's findings of this same version stay open issues
            seen = {i["issue_id"] for i in out}
            for earlier in self._round_records(gate, ref):
                if earlier is rec or earlier.get("scope") != "impact" or earlier == rec:
                    continue
                out = [i for i in self._finding_issues(gate, earlier) if i["issue_id"] not in seen] + out
                seen |= {i["issue_id"] for i in out}
        if not self.qualifies_for_approval(rec) and not self._open_findings(gate, rec):
"""),
])

edit("smpf_mas/issue_groups.py", [
("""def group_issues(issues: list[dict]) -> list[dict]:""", """def same_cause_sets(members: list[dict]) -> list[list[str]]:
    \"\"\"P1 (presentation only): issues that carry the same code and subject - the same finding raised by the
    impact review and again by the full review of one round. Every issue keeps its own issue_id, Evidence IDs
    and decision; nothing is merged or waived. Deterministic; sets of two or more only.\"\"\"
    by: dict[tuple, list] = {}
    for m in members:
        by.setdefault((m.get("code"), m.get("subject")), []).append(m["issue_id"])
    return [sorted(v) for _, v in sorted(by.items(), key=lambda kv: (str(kv[0][1]), str(kv[0][0]))) if len(v) > 1]


def group_issues(issues: list[dict]) -> list[dict]:"""),
("""                    "evidence_ids": sorted(set().union(*(r["evidence"] for r in refs))),
                    "shared": sorted({x for m in members for x in links[m["issue_id"]]}),
                    "issues": members})""", """                    "evidence_ids": sorted(set().union(*(r["evidence"] for r in refs))),
                    "shared": sorted({x for m in members for x in links[m["issue_id"]]}),
                    "same_cause": same_cause_sets(members),
                    "issues": members})"""),
("""        L.append("")
        if hist_rows:""", """        L.append("")
        if g["same_cause"]:
            L += ["**同一原因（同代碼、同主體；僅呈現合併）**：每個議題仍保留自己的 issue ID 與 Evidence ID，逐項決定，引擎不合併、不豁免："]
            L += ["- " + "、".join(f"`{x}`" for x in ids) for ids in g["same_cause"]] + [""]
        if hist_rows:"""),
("""        out.append({k: g[k] for k in ("group_id", "issue_ids", "drs", "urs", "evidence_ids", "shared")}""",
 """        out.append({k: g[k] for k in ("group_id", "issue_ids", "drs", "urs", "evidence_ids", "shared", "same_cause")}"""),
])
print("patched")
