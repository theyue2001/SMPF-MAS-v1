"""R3 governance v1 in the B1 workflow (engine 0.26.0, R3-CANDIDATE-RULES-v1; RD-R3-GOV-SHEET-20261202).

The B1 side of r3_gov: the version history of each gate (C-8), the check before every automatic return (budgets,
S1 / S2 / S3, T03), the person decisions (C-9 constraints and their amendment, C-10c confirmations, C-11
adjudication, the budget extension) and what the requests show. Only an `r3_ruleset: v1` run of condition B1 calls
anything here; condition A has no runtime human intervention (spec 3.7) and uses r3_gov through baseline.py.
"""
from __future__ import annotations

from . import evaluation_mode, r3_gov, r3_lifecycle
from .util import now_iso, sha256_obj

STAGE_OF = {"G1": "stage1", "G2": "stage2"}
NEW_INFO = ("new_evidence", "constraint_change", "explicit_tradeoff", "repeat_same_direction")
EXTENSION_INFO = ("new_evidence", "constraint_change", "explicit_tradeoff")


class GovRefusal(ValueError):
    pass


def applies(run, gate: str) -> bool:
    return r3_gov.is_v1(run.ctx.config) and run.ctx.condition_id == "B1" and gate in STAGE_OF


def _params(run):
    from .r3_audit import params
    return params(run.ctx.config)


def _gov(st: dict, gate: str) -> dict:
    return st.setdefault("gov", {}).setdefault(gate, {"history": [], "extension": None})


def run_total(st: dict) -> int:
    from . import r3_stage_budget  # engine 0.42.0 (BUD1): G3 / G4 content revision rounds count in the run total
    return sum(len([h for h in g.get("history") or [] if h.get("origin") != "initial"])
               for g in (st.get("gov") or {}).values()) + r3_stage_budget.extra_run_rounds(st)


def _subjects(env: dict) -> list:
    drs = sorted(r.get("requirement_id") for r in env.get("requirements") or [] if r.get("requirement_id"))
    pairs = set()
    for k in ("dr_conflicts", "roof"):
        for x in env.get(k) or []:
            if isinstance(x, dict) and x.get("requirement_a") and x.get("requirement_b"):
                pairs.add("roof:" + "~".join(sorted((x["requirement_a"], x["requirement_b"]))))
    return drs + sorted(pairs)


def _qc_classes(qc, version: int) -> dict:
    recs = qc._qc_records("G2")
    out = {}
    for r in recs:
        if (r.get("subject_ref") or {}).get("version") == version:
            for x in r.get("change_classifications") or []:
                out[x["subject"]] = x["verdict"]
    return out


def states_of(env: dict, summary: dict | None) -> dict:
    """{subject: fingerprints} of a stage-2 output, with the categories and constraint statuses of its check."""
    summ = summary or {}
    cats = summ.get("categories") or {}
    cons = summ.get("constraints") or []
    out = {}
    for s in _subjects(env):
        drs = set(s[5:].split("~")) if s.startswith("roof:") else {s}
        ok = {c["constraint_id"]: c["status"] for c in cons
              if r3_gov.selector_drs(c["selector"]) & drs}
        fp = r3_gov.fingerprints(env, s, cats, ok)
        out[s] = {k: fp[k] for k in ("state", "label", "design", "evidence", "text")}
    return out


def record_check(run, st: dict, gate: str, report: dict, qc) -> None:
    """After every G1 / G2 check of B1: one history entry per checked version (a re-check of the same version after a
    person's decision updates it). Stage 2 also gets subject states, change classes and adjudication snapshots."""
    stage = STAGE_OF[gate]
    key = r3_lifecycle.STAGE_KEYS[stage]
    entry = qc.mem.get_entry(key) or {}
    env, ver = entry.get("payload") or {}, entry.get("version")
    gov = _gov(st, gate)
    hist = gov["history"]
    pend = (st.get("gov_pending") or {}).pop(gate, None) or {}
    concerns = r3_gov.open_concerns(stage, report["issues"])
    summ = (report.get("summary") or {}).get("r3_governance_v1") if stage == "stage2" else None
    fps = states_of(env, summ) if stage == "stage2" else {}
    states = {s: fp["state"] for s, fp in fps.items()}
    if hist and hist[-1]["version"] == ver:
        hist[-1].update(concerns=concerns, states=states, fps=fps)
    else:
        prev = hist[-1] if hist else None
        p = _params(run)
        qcv = _qc_classes(qc, ver) if stage == "stage2" and p["qc_change_classification"] else {}
        changes = {s: r3_gov.change_classes((prev or {}).get("fps", {}).get(s) if prev else None, fp, qcv.get(s))
                   for s, fp in fps.items()}
        hist.append({"version": ver, "origin": pend.get("origin") or ("initial" if not hist else "unknown"),
                     "ref": pend.get("ref"), "named_concerns": pend.get("named_concerns") or [],
                     "scope_concerns": pend.get("scope_concerns") or [], "rejected": pend.get("rejected") or {},
                     "new_information": pend.get("new_information"), "concerns": concerns, "states": states,
                     "fps": fps, "changes": changes, "content_sha": r3_lifecycle.content_sha(env), "at": now_iso()})
    trig = r3_gov.triggers(hist, _params(run))
    if trig:
        hist[-1]["triggers"] = trig
    from . import r3_b1_general
    if r3_b1_general.level(run.ctx.config) >= 8:  # engine 0.45.0 (B1-GEN8, GOV-03): new / repeated / resolved per version
        from . import r3_gov8
        hist[-1]["convergence"] = r3_gov8.convergence_record(st, gate, ver, report["issues"], env, run.ctx.config)
    run.ctx.log.event("r3_gov_round", gate_id=gate, agent_id="coordinator", status=hist[-1]["origin"],
                      details={"version": ver, "origin": hist[-1]["origin"], "concerns": concerns[:30],
                               "changes": {s: c for s, c in (hist[-1].get("changes") or {}).items()
                                           if c and c != ["initial"]},
                               "triggers": trig, "ruleset_id": r3_gov.ruleset_label(run.ctx.config),
                               **({"convergence": hist[-1]["convergence"]} if hist[-1].get("convergence") else {})})
    if summ:  # C-11: log when an adjudication first holds (the checker re-derives that version from its reports)
        seen = set(st.setdefault("gov_adjudicated", []))
        for a in summ.get("adjudications") or []:
            if a["state"] == "adjudicated" and a["adjudication_id"] not in seen:
                st["gov_adjudicated"].append(a["adjudication_id"])
                run.ctx.log.event("r3_adjudication_effective", gate_id=gate, agent_id="coordinator",
                                  status="adjudicated", details={"adjudication_id": a["adjudication_id"],
                                                                 "pair": a["pair"], "version": ver})


def _ret_concerns(stage: str, ret: list) -> list:
    return sorted({r3_gov.concern(stage, i["code"], i["subject"]) for i in ret})


def t02_stuck(hist: list, p: dict) -> set:
    """D04 T02 / S3 (spec 2.5): the concerns open over `stagnation_rounds` consecutive automatic rounds when the latest
    round made no substantive progress."""
    win = []
    for h in reversed(hist):
        win.insert(0, h)
        if h.get("origin") not in r3_gov.AUTO_ORIGINS:
            break
    n = p["stagnation_rounds"]
    if len(win) >= n + 1 and not r3_gov.progressed(hist, p):
        stuck = set(win[-(n + 1)]["concerns"])
        for h in win[-n:]:
            stuck &= set(h["concerns"])
        return stuck
    return set()


def stalled_concerns(run, st: dict, gate: str) -> set:
    """Engine 0.41.0 (B1-GEN4, researcher's instruction of 2026-12-16): a concern that stagnated (T02) is stalled on its
    own; it keeps its handling and its blocking state, is not revised again while it stays open, and does not stop the
    revision of concerns that do not depend on it. Sticky: recorded at the version it stalled and dropped only when the
    concern is no longer open. The global stops (budgets, hard ceilings, content cycle T03, S1 / S2) are not affected."""
    hist = _gov(st, gate)["history"]
    sticky = st.setdefault("gov_stalled", {}).setdefault(gate, {})
    if not hist:
        return set()
    for c in t02_stuck(hist, _params(run)):
        sticky.setdefault(c, hist[-1].get("version"))
    open_now = set(hist[-1].get("concerns") or [])
    for c in [c for c in sticky if c not in open_now]:
        sticky.pop(c)
    return set(sticky)


def isolated_concerns(run, st: dict, gate: str, issues: list | None = None) -> dict:
    """Engine 0.45.0 (B1-GEN8, GOV-01): {concern: reason} of the concerns that reached their OWN revision limit - the
    per-issue limit (`budget_concern_auto`, 3 automatic rounds) or the per-subject state-entry cap. Such a concern is not
    returned again; it does not stop the revision of the others. The gate and run budgets are not touched. Empty below
    level 8."""
    from . import r3_b1_general
    if r3_b1_general.level(run.ctx.config) < 8:
        return {}
    p = _params(run)
    gov = _gov(st, gate)
    b = r3_gov.budget(gov["history"], p, gov.get("extension"), run_total(st), gate)
    out = {}
    for c, n in sorted(b["concern_auto"].items()):
        if n >= b["concern_auto_cap"]:
            out[c] = f"per-issue limit: {n} automatic rounds (limit {b['concern_auto_cap']})"
    stage = STAGE_OF[gate]
    for k, n in sorted(b["state_entries"].items()):
        subj = k.split("=", 1)[0]
        if n >= b["state_entries_cap"]:
            for i in issues or []:
                if i.get("resolution") == "open" and i.get("severity") != "info" and i.get("subject") == subj:
                    out.setdefault(r3_gov.concern(stage, i["code"], i["subject"]),
                                   f"per-issue limit: {subj} entered the same state {n} times (limit {b['state_entries_cap']})")
    return out


def auto_return(run, st: dict, gate: str, report: dict, ret: list) -> tuple[bool, dict]:
    """Before an automatic return (spec 2.4, 2.5): budgets, S1 / S2, the S3 stagnation (T02) and the content cycle
    (T03). False = stop the automatic revision; governance escalates to a person."""
    p = _params(run)
    stage = STAGE_OF[gate]
    gov = _gov(st, gate)
    hist = gov["history"]
    ext = gov.get("extension")
    total = run_total(st)
    b = r3_gov.budget(hist, p, ext, total, gate)
    from . import r3_b1_general
    if r3_b1_general.level(run.ctx.config) >= 3:  # engine 0.40.0 (B1-GEN3 item 10): the window counts rounds without progress
        b = dict(b, window_auto_raw=b["window_auto"],
                 window_auto=r3_b1_general.window_without_progress(st, gate, hist, r3_gov.AUTO_ORIGINS))
    run_cap = min(p["budget_run"] + int((ext or {}).get("rounds") or 0), p["budget_run_max"])
    reasons = []
    trig = (hist[-1].get("triggers") if hist else None) or []
    for t in trig:
        reasons.append(f"{t['trigger']} on {t['subject']}" + (f" (= v{t['equals_version']})" if t.get("equals_version")
                                                              else f" (rejected at v{t.get('rejected_at')})"))
    rc = _ret_concerns(stage, ret)
    iso = isolated_concerns(run, st, gate, ret) if r3_b1_general.level(run.ctx.config) >= 8 else {}
    impl = sorted({(i.get("detail") or {}).get("adjudication_id") for i in ret
                   if i["code"] == "R3_ADJUDICATION_NOT_EFFECTIVE"} - {None})
    impl_only = bool(impl) and all(i["code"] == "R3_ADJUDICATION_NOT_EFFECTIVE" for i in ret)
    if impl_only:
        for aid in impl:
            used = sum(1 for h in hist if h.get("origin") == "adjudication_impl" and h.get("ref") == aid)
            if used >= p["adjudication_impl_rounds"]:
                reasons.append(f"adjudication {aid}: {used} implementation rounds used (limit "
                               f"{p['adjudication_impl_rounds']})")
    else:
        if b["window_auto"] >= b["window_cap"]:
            reasons.append(f"budget: {b['window_auto']} consecutive automatic rounds (limit {b['window_cap']})")
        if iso and rc and all(c in iso for c in rc):  # GOV-01: nothing is left to return
            reasons.append("per-issue limit: every concern to return is isolated (" + "; ".join(sorted(iso)[:3]) + ")")
        for c in rc:
            if c in iso:  # engine 0.45.0 (GOV-01): a concern at its own limit is isolated, it never stops the others
                continue
            if b["concern_auto"].get(c, 0) >= b["concern_auto_cap"]:
                reasons.append(f"budget: {c} had {b['concern_auto'][c]} automatic rounds (limit {b['concern_auto_cap']})")
            subj = r3_gov.concern_subject(c)
            if r3_gov.max_state_entries(b, subj) >= b["state_entries_cap"]:
                reasons.append(f"budget: {subj} entered the same state {r3_gov.max_state_entries(b, subj)} times")
        if b["gate_total"] >= b["gate_cap"]:
            reasons.append(f"budget: {b['gate_total']} revision rounds at {gate} (limit {b['gate_cap']})")
        if total >= run_cap:
            reasons.append(f"budget: {total} revision rounds in the run (limit {run_cap})")
        n = p["stagnation_rounds"]
        stuck = t02_stuck(hist, p)
        if r3_b1_general.level(run.ctx.config) >= 4:  # engine 0.41.0 (B1-GEN4): a stalled concern stops only its own revision
            stalled = stalled_concerns(run, st, gate)
            stuck = (stuck | stalled) & set(rc)  # still being returned although stalled: the global stop applies
        if stuck:
            reasons.append(f"T02 (S3): {sorted(stuck)[:5]} open over {n} rounds without substantive progress")
        if r3_b1_general.level(run.ctx.config) >= 8:  # GOV-03: only a limit the researcher set can stop the revision
            from . import r3_gov8
            why = r3_gov8.convergence_stop(st, gate, run.ctx.config)
            if why:
                reasons.append(why)
        if p["cycle_detection"] and len(hist) >= 3 and hist[-1]["content_sha"] in \
                {h["content_sha"] for h in hist[:-2]} and hist[-1]["content_sha"] != hist[-2]["content_sha"]:
            reasons.append("T03: the content returns to an earlier version")
    if b["gate_total"] >= b["gate_max"] or total >= p["budget_run_max"]:
        reasons.append(f"hard ceiling: gate {b['gate_total']}/{b['gate_max']}, run {total}/{p['budget_run_max']}")
    info = {"budget": {k: v for k, v in b.items() if k != "state_entries"}, "triggers": trig, "reasons": reasons,
            "return_concerns": rc}
    if r3_b1_general.level(run.ctx.config) >= 4:
        info["stalled_concerns"] = sorted((st.get("gov_stalled") or {}).get(gate) or {})
    if iso:
        info["isolated_concerns"] = dict(iso)
    if not reasons:
        st.setdefault("gov_pending", {})[gate] = {"origin": "adjudication_impl" if impl_only else "auto_return",
                                                  "ref": impl[0] if impl_only else None, "scope_concerns": rc}
    return not reasons, info


def unlock_scope(scope: dict, report: dict, stage: str, env: dict) -> dict:
    """The subjects a C-9 lock protects stay outside an automatic revision's scope (spec 3.6)."""
    locked = ((report.get("summary") or {}).get("r3_governance_v1") or {}).get("locked_subjects") or []
    if not locked or scope.get("allowed_items") == "ALL":
        return scope
    items = set()
    for s in locked:
        items |= r3_lifecycle.subject_items(stage, s, env) or set()
    out = dict(scope)
    out["allowed_items"] = [x for x in scope.get("allowed_items") or [] if x not in items]
    out["dependent_items"] = [x for x in scope.get("dependent_items") or [] if x not in items]
    out["locked_items"] = sorted(items)
    return out


# ---------------------------------------------------------------- person decisions
def _authority(dec: dict, req: dict) -> dict:
    sim = evaluation_mode.is_simulated_decision(dec)
    return {"reviewer_id": dec["reviewer_id"], "reviewer_role": dec["reviewer_role"],
            "rank": r3_gov.rank(dec["reviewer_role"], sim), "simulated": sim,
            "recorded_by": (dec.get("provenance") or {}).get("recorded_by"),
            "decision_ref": f"{req['request_id']}@{dec.get('decided_at')}"}


def _allowed_subjects(req: dict, env: dict, config) -> set:
    items = set()
    for i in req.get("issues") or []:
        its = r3_lifecycle.subject_items("stage2", i["subject"], env)
        if its:
            items |= its
    items |= r3_lifecycle.dependencies("stage2", set(items), env)
    out = set()
    for x in items:
        out.add(x)
        if x.startswith("PAIR:"):
            out |= r3_lifecycle.pair_sides(x)
    return out


def person_plan(run, st: dict, req: dict, dec: dict, open_ids: dict) -> dict:
    """Validate the v1 parts of a person's decision before anything is written (raises GovRefusal)."""
    from .agents.quality import QualityChecker
    from .r3_audit import core_map
    from .views import approved_needs, current_approval
    p = _params(run)
    gate = req["gate_id"]
    pay = dec.get("payload") or {}
    auth = _authority(dec, req)
    qc = QualityChecker(run.ctx)
    entry = qc.mem.get_entry("stage2/requirements") or {}
    env2, ver2 = entry.get("payload") or {}, entry.get("version") or 0
    human = run.ctx.memory.view("human")
    allc = dict(human.get(r3_gov.KEY) or {})
    excl = set((run.coord.mem.get("workflow/exclusions") or {}).get("G2") or [])
    cons = r3_gov.active(allc, excl)
    needs = {n["need_id"]: n for n in approved_needs(qc.mem)}
    usable, _ = qc.usable_evidence()
    offered = {e["evidence_id"] for e in usable}
    plan = {"constraints": [], "amend": [], "withdraw": [], "adjudication": None, "extension": None,
            "unconfirm": [], "window_resets": [], "origin": None, "version": ver2,
            "clarifications": [], "authorizations": [], "declines": []}
    from . import r3_v2
    if r3_v2.is_v2(run.ctx.config):  # engine 0.27.0: C4 decisions on UR content, the scope-expansion decline
        _v2_plan(run, plan, req, dec, pay, auth, open_ids, qc, needs, offered)
    if auth["rank"] < 1:
        if any(pay.get(k) for k in ("constraints", "amend_constraints", "withdraw_constraints", "adjudication",
                                    "budget_extension")) or dec["decision"] == "adjudicate_conflict":
            raise GovRefusal(f"role {dec['reviewer_role']!r} has no authority over C-9 constraints, C-11 "
                             "adjudication or the revision budget (spec section 1)")
    # C-9 new constraints
    if pay.get("constraints") is not None:
        if gate != "G2":
            raise GovRefusal("v1 researcher constraints select stage-2 subjects (G2 requests)")
        if auth["simulated"] and not p["simulated_constraints_allowed"]:
            raise GovRefusal("simulated constraints are switched off (simulated_constraints_allowed)")
        recs, probs = r3_gov.validate_constraints(pay["constraints"], _allowed_subjects(req, env2, run.ctx.config),
                                                  env2, set(needs), offered, auth)
        if probs:
            raise GovRefusal("constraints refused: " + "; ".join(probs[:6]))
        for r in recs:
            r.update(window_start=ver2 + 1, source={"type": "runtime_decision", "request_id": req["request_id"]})
        plan["constraints"] = recs
    # C-9 amendments and withdrawals (spec 3.3, 3.4)
    for kind, field in (("amend", "amend_constraints"), ("withdraw", "withdraw_constraints")):
        for x in pay.get(field) or []:
            cid = (x or {}).get("constraint_id") if isinstance(x, dict) else None
            c = allc.get(cid)
            if c is None or c.get("status") in r3_gov.INACTIVE:
                raise GovRefusal(f"{field}: {cid!r} is not an active constraint")
            ca = c.get("authority") or {}
            if auth["simulated"] and not ca.get("simulated"):
                raise GovRefusal(f"{cid}: a simulated decision never amends or withdraws a person's constraint")
            if auth["rank"] < int(ca.get("rank") or 3) or (auth["rank"] == 2 and c["kind"] not in r3_gov.DESIGNATED_KINDS):
                raise GovRefusal(f"{cid}: {dec['reviewer_role']!r} lacks the authority of its author "
                                 f"({ca.get('reviewer_role')!r})")
            if not isinstance(x.get("reason"), str) or not x["reason"].strip():
                raise GovRefusal(f"{field}: {cid} needs a reason")
            if kind == "amend":
                body = {"selector": x.get("selector", c["selector"]), "kind": x.get("kind", c["kind"]),
                        "value": x.get("value", c.get("value")), "text": x.get("text") or c["text"]}
                allowed = r3_gov._subjects_of(c["selector"]) | _allowed_subjects(req, env2, run.ctx.config)
                recs, probs = r3_gov.validate_constraints([body], allowed, env2, set(needs), offered, auth)
                if probs:
                    raise GovRefusal(f"amend {cid}: " + "; ".join(probs))
                recs[0].update(window_start=ver2, amends=cid,
                               source={"type": "runtime_decision", "request_id": req["request_id"]})
                plan["amend"].append((cid, x["reason"], recs[0]))
            else:
                plan["withdraw"].append((cid, x["reason"]))
    touched = {a[0] for a in plan["amend"]} | {w[0] for w in plan["withdraw"]}
    # spec 3.4: a person decision never silently overrides an active constraint
    if dec["decision"] == "accept":
        named = [open_ids[i] for i in dec.get("issue_ids") or [] if i in open_ids]
        for iss in named:
            bad = [c["constraint_id"] for c in r3_gov.conflicting(iss, cons) if c["constraint_id"] not in touched]
            if bad:
                raise GovRefusal(f"{iss['code']} {iss['subject']}: accepting it contradicts researcher constraints "
                                 f"{bad}; name them in amend_constraints / withdraw_constraints of the same decision "
                                 "(C-9: a decision never silently overrides a constraint)")
            if iss["code"] in ("R3_SELF_DOWNGRADE", "R3_SELF_RECLASSIFY", "R3_SELF_UNTAG", "R3_TAGGED_ASSUMPTION_CONFIRM"):
                drs = set(iss["subject"][5:].split("~")) if iss["subject"].startswith("roof:") else {iss["subject"]}
                plan["window_resets"] += [c["constraint_id"] for c in cons if c["kind"] == "no_auto_downgrade"
                                          and r3_gov.selector_drs(c["selector"]) & drs]
            if iss["code"] == "R3_ADJUDICATION_IMPLEMENTATION_CONFIRM" and (auth["rank"] < 3 or auth["simulated"]):
                raise GovRefusal("only the researcher confirms an adjudication's implementation (C-11, D-10)")
        tac = [i for i in named if i["code"] == "R3_TAGGED_ASSUMPTION_CONFIRM"]
        if tac:
            if auth["simulated"]:
                raise GovRefusal("C-10c: a simulated confirmation is refused (mandatory review category or harm)")
            confs = {(x.get("requirement_id"), x.get("assumption_id")): x for x in pay.get("assumption_confirmations")
                     or [] if isinstance(x, dict)}
            flagged = {(f.get("subject") or "").split("/")[0] for f in qc._latest_qc_findings("G2")
                       if f.get("code") in r3_gov.QC_SAFEGUARD}
            blocks = []
            for iss in tac:
                body = iss.get("detail") or {}
                rid = body.get("requirement_id") or iss["subject"]
                for a in body.get("assumptions") or []:
                    x = confs.get((rid, a.get("assumption_id")))
                    if x is None or not all(isinstance(x.get(k), bool) for k in
                                            ("safeguard_adequate", "residual_acceptable", "meaningful_evaluable")):
                        raise GovRefusal(f"C-10c: {rid}/{a.get('assumption_id')} needs assumption_confirmations "
                                         "{requirement_id, assumption_id, safeguard_adequate, residual_acceptable, "
                                         "meaningful_evaluable} (true/false each)")
                    if rid in flagged and not (isinstance(x.get("qc_response"), str) and x["qc_response"].strip()):
                        raise GovRefusal(f"C-10c: the semantic QC questioned {rid}'s safeguard; answer it in "
                                         "qc_response")
                    if not (x["safeguard_adequate"] and x["residual_acceptable"] and x["meaningful_evaluable"]):
                        blocks.append((rid, a.get("assumption_id"), x))
            if blocks:
                plan["unconfirm"] = [i["issue_id"] for i in tac if (i.get("detail") or {}).get("requirement_id")
                                     in {b[0] for b in blocks}]
                for rid, aid, x in blocks:
                    body = {"selector": {"dr": rid, "assumptions": [aid]}, "kind": "treat_as_material_block",
                            "value": None, "text": (x.get("note") or "C-10c: not confirmed").strip()}
                    recs, probs = r3_gov.validate_constraints([body], {rid}, env2, set(needs), offered, auth)
                    if probs:
                        raise GovRefusal("; ".join(probs))
                    recs[0].update(window_start=ver2, source={"type": "c10c_no", "request_id": req["request_id"]})
                    plan["constraints"].append(recs[0])
    # C-8 budget of a person's return (spec 2.4)
    if dec["decision"] == "request_revision":
        gov = _gov(st, gate)
        stage = STAGE_OF[gate]
        ext = pay.get("budget_extension")
        cur_ext = gov.get("extension")
        if ext is not None:
            from . import r3_stage_budget
            if r3_stage_budget.enabled(run.ctx.config):  # engine 0.42.0 (BUD1): the gate allowance is its hard ceiling
                raise GovRefusal("BUD1: each gate has its own fixed revision allowance (G1 6, G2 6, G3 2, G4 0; run 14); "
                                 "a budget extension is not offered")
            if cur_ext:
                raise GovRefusal(f"{gate} already had its one budget extension ({cur_ext.get('request_id')})")
            if auth["rank"] < 3 or auth["simulated"]:
                raise GovRefusal("only the researcher extends the revision budget (simulated decisions never do)")
            if not isinstance(ext, dict) or ext.get("new_information") not in EXTENSION_INFO \
                    or not isinstance(ext.get("note"), str) or not ext["note"].strip():
                raise GovRefusal(f"budget_extension needs new_information in {list(EXTENSION_INFO)} and a note")
            if ext["new_information"] == "constraint_change" and not (plan["constraints"] or touched):
                raise GovRefusal("budget_extension 'constraint_change' needs constraints, amendments or withdrawals "
                                 "in the same decision")
            plan["extension"] = {"rounds": p["budget_extension_rounds"], "new_information": ext["new_information"],
                                 "note": ext["note"].strip(), "request_id": req["request_id"], "at": now_iso()}
        eff_ext = plan["extension"] or cur_ext
        hist = gov["history"]
        b = r3_gov.budget(hist, p, eff_ext, run_total(st), gate)
        run_cap = min(p["budget_run"] + int((eff_ext or {}).get("rounds") or 0), p["budget_run_max"])
        named_issues = [open_ids[i] for i in dec.get("issue_ids") or [] if i in open_ids] or \
            [i for i in req.get("issues") or [] if i.get("severity") != "info"]
        named = sorted({r3_gov.concern(stage, i["code"], i["subject"]) for i in named_issues})
        terminal = ("named confirmation, C-10c, C-11 adjudicate_conflict, explicitly_not_evaluate, amend / withdraw "
                    "a constraint, new authorised evidence, or the researcher stops the run")
        if b["gate_total"] >= b["gate_cap"] or run_total(st) >= run_cap:
            raise GovRefusal(f"C-8 budget: {b['gate_total']} rounds at {gate} (cap {b['gate_cap']}), {run_total(st)} "
                             f"in the run (cap {run_cap}); a plain request_revision is no longer offered"
                             + ("" if eff_ext else " (one budget extension per gate is possible)") + f". Options: {terminal}")
        bonus = 1 if plan["extension"] or cur_ext else 0
        hit = []
        for c in named:
            subj = r3_gov.concern_subject(c)
            if b["concern_human"].get(c, 0) >= b["concern_human_cap"] + bonus:
                hit.append(f"{c}: {b['concern_human'][c]} person returns")
            if r3_gov.max_state_entries(b, subj) >= b["state_entries_cap"] + bonus:
                hit.append(f"{c}: entered the same state {r3_gov.max_state_entries(b, subj)} times")
        if hit:
            raise GovRefusal(f"C-8 budget: {hit}; a plain request_revision on these concerns is no longer offered. "
                             f"Options: {terminal}, or the one budget extension of {gate}")
        flagged = {t["subject"] for h in hist for t in h.get("triggers") or []}
        if any(r3_gov.concern_subject(c) in flagged for c in named) and pay.get("new_information") not in NEW_INFO:
            raise GovRefusal(f"C-8: S1 / S2 fired on these concerns; record payload.new_information, one of "
                             f"{list(NEW_INFO)} (a record, not a restriction of the choice)")
        cur = (hist[-1].get("states") if hist else None) or {}
        subs = set()
        for c in named:
            s = r3_gov.concern_subject(c)
            subs.add(s)
            if s.startswith("roof:"):
                subs |= set(s[5:].split("~"))
        plan["origin"] = {"origin": "person_return", "ref": req["request_id"], "named_concerns": named,
                          "rejected": {s: [cur[s]] for s in sorted(subs) if s in cur},
                          "new_information": pay.get("new_information")}
    # C-11 adjudication (spec 5)
    if dec["decision"] == "adjudicate_conflict":
        if gate != "G2":
            raise GovRefusal("adjudicate_conflict is a G2 decision")
        if auth["rank"] < 3 and not auth["simulated"]:
            raise GovRefusal("C-11: only the researcher adjudicates a need trade-off (D-10)")
        adj = pay.get("adjudication")
        pair = (adj or {}).get("pair") if isinstance(adj, dict) else None
        pair = r3_gov.pair_key(*pair.split("~", 1)) if isinstance(pair, str) and "~" in pair else None
        if not pair or not any(i["code"] in r3_gov.R08_HIGH + ("R3_ADJUDICATION_STALE",)
                               and i["subject"] in (f"roof:{pair}", f"roof:{pair.split('~')[1]}~{pair.split('~')[0]}")
                               for i in req.get("issues") or []):
            raise GovRefusal("adjudication.pair must be a DR pair with an open R08 high issue in this request")
        ap1 = current_approval(qc.mem, "G1")
        env1 = qc.mem.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else {}
        pre = r3_gov.prefill(env2, pair, needs, core_map(env1, run.ctx.config))
        allr = dict(human.get(r3_gov.ADJ_KEY) or {})
        earlier = sum(1 for a in allr.values() if a.get("pair") == pair)
        probs = r3_gov.validate_adjudication(adj, pre, offered, cons, auth["simulated"], p, earlier)
        acks = {x.get("constraint_id"): x.get("action") for x in adj.get("constraints_ack") or [] if isinstance(x, dict)}
        for cid, act in acks.items():
            if act in ("amend", "withdraw") and cid not in touched:
                probs.append(f"constraints_ack says {act} {cid}: put it in amend_constraints / withdraw_constraints")
        if probs:
            raise GovRefusal("adjudication refused: " + "; ".join(probs[:8]))
        rec = {"pair": pair, "prefill": pre, "selected_alternative": adj["selected_alternative"].strip(),
               "rationale": adj["rationale"].strip(), "need_fulfillment": adj["need_fulfillment"],
               "residual_risks": adj["residual_risks"], "mandatory_reviews": sorted(set(adj["mandatory_reviews"])),
               "revalidation_conditions": list(pre["standard_revalidation"]) + list(adj.get("revalidation_conditions")
                                                                                   or []),
               "researcher_alternatives": list(adj.get("researcher_alternatives") or []),
               "evidence": {"added_ids": sorted(set((adj.get("evidence") or {}).get("added_ids") or []))},
               "constraints_ack": adj.get("constraints_ack") or [], "implementation": adj["implementation"],
               "decided_by": {k: auth[k] for k in ("reviewer_id", "reviewer_role", "simulated", "recorded_by")}
               | {"request_id": req["request_id"], "decided_at": dec.get("decided_at")},
               "status": "adjudication_pending", "base_version": ver2}
        rec["adjudication_id"] = r3_gov.safe_id("ADJ-", [pair, rec["decided_by"], rec["selected_alternative"]])
        if auth["simulated"]:
            rec["label"] = "SIMULATED adjudication (DEVELOPMENT, D-11): not a person's trade-off"
        made = []
        for body in r3_gov.constraints_from(rec):
            recs, cprobs = r3_gov.validate_constraints(
                [body], r3_gov._subjects_of({"pair": pair}), env2, set(needs), offered, auth)
            if cprobs:
                raise GovRefusal("adjudication constraints: " + "; ".join(cprobs))
            recs[0].update(window_start=ver2 + (1 if adj["implementation"] == "revise" else 0),
                           source={"type": "adjudication", "adjudication_id": rec["adjudication_id"]})
            made.append(recs[0])
        plan["constraints"] += made
        rec["constraint_ids"] = [c["constraint_id"] for c in made]
        plan["adjudication"] = rec
        if adj["implementation"] == "revise":
            plan["origin"] = {"origin": "adjudication_impl", "ref": rec["adjudication_id"],
                              "named_concerns": [r3_gov.concern("stage2", "R3_CONFLICT_HIGH", f"roof:{pair}")]}
    return plan


def _v2_plan(run, plan: dict, req: dict, dec: dict, pay: dict, auth: dict, open_ids: dict, qc, needs: dict,
             offered: set) -> None:
    """Engine 0.27.0 (R3-CANDIDATE-RULES-v2, B1): validate C4 payloads and scope declines before anything is written."""
    from . import r3_v2
    from .r3_audit import core_map
    from .views import current_approval
    gate = req["gate_id"]
    entry1 = qc.mem.get_entry("stage1/needs") or {}
    env1 = entry1.get("payload") or {}
    if gate == "G1":
        active = {n.get("need_id"): n for n in env1.get("needs") or [] if isinstance(n, dict)
                  and n.get("status") != "abstain"}
    else:
        active = needs
    crit = qc.mem.get("input/core_need_criteria") or []
    clar, auths, probs = r3_v2.validate_ur_content_payload(pay, gate, crit, active, offered, auth)
    if probs:
        raise GovRefusal("; ".join(probs[:6]))
    plan["clarifications"], plan["authorizations"] = clar, auths
    if pay.get("scope_declines") is not None:
        if dec["decision"] != "accept":
            raise GovRefusal("scope_declines go with an accept that names the declined R3_SCOPE_EXPANSION_REQUEST "
                             "issues; a decline is never a revision")
        named = set(dec.get("issue_ids") or [])
        ids = {x.get("issue_id") for x in pay["scope_declines"] if isinstance(x, dict)}
        if not ids <= named:
            raise GovRefusal(f"scope_declines {sorted(ids - named)} must also be named in issue_ids")
        stage_env = env1 if gate == "G1" else (qc.mem.get_entry("stage2/requirements") or {}).get("payload") or {}
        ap1 = current_approval(qc.mem, "G1")
        g1env = qc.mem.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else env1
        recs, dprobs = r3_v2.validate_scope_declines(pay, gate, req, open_ids, stage_env, core_map(g1env, run.ctx.config),
                                                     set(active), auth)
        if dprobs:
            raise GovRefusal("scope decline refused: " + "; ".join(dprobs[:6]))
        for r in recs:
            r["decided_at"] = dec.get("decided_at")
        plan["declines"] = recs


def apply_plan(run, st: dict, req: dict, dec: dict, plan: dict) -> None:
    """Write what person_plan validated (after the decision itself is stored)."""
    human = run.ctx.memory.view("human")
    gate = req["gate_id"]
    _v2_apply(run, human, req, dec, plan)
    allc = dict(human.get(r3_gov.KEY) or {})
    changed = False
    for cid, reason, new in plan["amend"]:
        allc[cid] = dict(allc[cid], status="amended", history=list(allc[cid].get("history") or [])
                         + [{"event": "amended", "by": dec["reviewer_id"], "request_id": req["request_id"],
                             "reason": reason, "new_constraint_id": new["constraint_id"], "at": now_iso()}])
        allc[new["constraint_id"]] = new
        changed = True
    for cid, reason in plan["withdraw"]:
        allc[cid] = dict(allc[cid], status="withdrawn", history=list(allc[cid].get("history") or [])
                         + [{"event": "withdrawn", "by": dec["reviewer_id"], "request_id": req["request_id"],
                             "reason": reason, "at": now_iso()}])
        changed = True
    for c in plan["constraints"]:
        allc[c["constraint_id"]] = c
        changed = True
    for cid in sorted(set(plan["window_resets"])):
        if cid in allc and allc[cid].get("status") not in r3_gov.INACTIVE:
            allc[cid] = dict(allc[cid], window_start=plan["version"],
                             history=list(allc[cid].get("history") or [])
                             + [{"event": "lowering_confirmed_by_person", "by": dec["reviewer_id"],
                                 "request_id": req["request_id"], "version": plan["version"], "at": now_iso()}])
            changed = True
    if changed:
        human.put(r3_gov.KEY, allc)
        run.ctx.log.event("r3_constraints_recorded", gate_id=gate, agent_id="coordinator", status="recorded",
                          reviewer_role=dec["reviewer_role"],
                          details={"request_id": req["request_id"],
                                   "new": [c["constraint_id"] for c in plan["constraints"]],
                                   "amended": [a[0] for a in plan["amend"]], "withdrawn": [w[0] for w in plan["withdraw"]],
                                   "window_resets": sorted(set(plan["window_resets"])),
                                   "simulated": evaluation_mode.is_simulated_decision(dec)})
    if plan["adjudication"]:
        allr = dict(human.get(r3_gov.ADJ_KEY) or {})
        for k, a in list(allr.items()):  # a re-adjudication of the same pair supersedes the earlier one (kept)
            if a.get("pair") == plan["adjudication"]["pair"] and a.get("status") not in ("revoked", "superseded"):
                allr[k] = dict(a, status="superseded", superseded_by=plan["adjudication"]["adjudication_id"])
        allr[plan["adjudication"]["adjudication_id"]] = plan["adjudication"]
        human.put(r3_gov.ADJ_KEY, allr)
        run.ctx.log.event("r3_adjudication_recorded", gate_id=gate, agent_id="coordinator",
                          status="adjudication_pending", reviewer_role=dec["reviewer_role"],
                          details={"adjudication_id": plan["adjudication"]["adjudication_id"],
                                   "pair": plan["adjudication"]["pair"],
                                   "implementation": plan["adjudication"]["implementation"],
                                   "constraint_ids": plan["adjudication"]["constraint_ids"]})
    if plan["extension"]:
        _gov(st, gate)["extension"] = plan["extension"]
        run.ctx.log.event("r3_budget_extended", gate_id=gate, agent_id="coordinator", status="extended",
                          reviewer_role=dec["reviewer_role"], details=plan["extension"])
    if plan["origin"]:
        st.setdefault("gov_pending", {})[gate] = plan["origin"]


def _v2_apply(run, human, req: dict, dec: dict, plan: dict) -> None:
    """Engine 0.27.0: store the C4 records and the declines (researcher decisions, not evidence)."""
    from . import r3_v2
    gate = req["gate_id"]
    for key, items, idk in (("human/criterion_clarifications", plan.get("clarifications"), "clarification_id"),
                            ("human/design_inference_authorizations", plan.get("authorizations"), "authorization_id"),
                            (r3_v2.DECLINE_KEY, plan.get("declines"), "decline_id")):
        if not items:
            continue
        cur = dict(human.get(key) or {})
        for x in items:
            cur[x[idk]] = dict(x, request_id=req["request_id"], decided_by=dict(x.get("decided_by") or {},
                                                                                 reviewer_id=dec["reviewer_id"],
                                                                                 reviewer_role=dec["reviewer_role"]))
        human.put(key, cur)
        run.ctx.log.event("r3_v2_decision_recorded", gate_id=gate, agent_id="coordinator", status="recorded",
                          reviewer_role=dec["reviewer_role"],
                          details={"request_id": req["request_id"], "key": key, "ids": [x[idk] for x in items],
                                   "ruleset_id": r3_gov.ruleset_label(run.ctx.config)})


def request_info(run, st: dict, gate: str) -> dict:
    """What a v1 B1 request shows besides its issues: the concern history and the budget (spec 2.5)."""
    p = _params(run)
    gov = _gov(st, gate)
    hist = gov["history"]
    b = r3_gov.budget(hist, p, gov.get("extension"), run_total(st), gate)
    return {"ruleset_id": r3_gov.ruleset_label(run.ctx.config), "budget": b,
            "history": [{k: h.get(k) for k in ("version", "origin", "ref", "named_concerns", "concerns", "changes",
                                               "triggers", "new_information")} for h in hist[-12:]]}
