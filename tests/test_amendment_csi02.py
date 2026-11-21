"""Proposed rule amendment CSI-0.2 (draft 2026-11-20, engine 0.9.7; not ratified): R-A evidence-aware quotation
attribution, R-B..R-F SOC meaningfulness rules, config / prompt / sandbox wiring. No model is called.

The six false positives are the real QUOTE_SOURCE_MISATTRIBUTED findings of run RUN-20261120T055101-834433
(case DEV2_AC_INTERVIEW8): the wording below is that of the agents' outputs, the evidence texts are the participants'."""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import ENGINE_VERSION, csi, sandbox
from smpf_mas.agents.backends import compose_prompt
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import validate_config

from tests.helpers import SYN_CONFIG
from tests.test_csi_p0 import CSIFlow

PREFIX = "E-SRC-INT01-"
TEXTS = {
    "0025": "預先處理\n優先處理較重的部分\n自動整理",
    "0027": "希望能有不必全面處理的做法，只針對甲區做小範圍的處理",
    "0031": "有時候會偏冷",
    "0033": "我覺得不需要，比較喜歡簡單的功能",
    "0034": "我覺得不需要，我自己的狀況我自己清楚",
    "0037": "白天不在，到之前會先用手機開啟，到了就已經很舒服",
    "0040": "有，用手機開啟",
    "0041": "就是先準備好,因為以前的沒有這個，換了新的之後，每次到達都覺得很舒適，感覺不錯,",
    "0042": "我覺得會，還是會有點擔心",
    "0050": "我應該會覺得擔心，好像機器在看著我",
    "0059": "對我來說未必需要自動設定的功能，可能出自個人使用的經驗，常常會自己改設定",
    "0064": "有時早上會偏冷 有時會偏熱 天氣變化時會不舒服 常常不知道什麼時候要保養就容易出問題",
    "0067": "可以依情況自動調整 可以提醒保養",
}
EV = {PREFIX + k: {"evidence_id": PREFIX + k, "evidence_type": "survey_response", "text": f"問題：x\n回答：{v}"}
      for k, v in TEXTS.items()}
I = lambda n: PREFIX + n  # noqa: E731

# (label, field text as the agent wrote it)
FALSE_POSITIVES = [
    ("Q1 G1 conflicts[0]",
     "受訪者偏好相反：P01 認為便利（E-SRC-INT01-0033、E-SRC-INT01-0034）；P04 表示不需要、比較喜歡簡單的功能並說"
     "「我自己的狀況我自己清楚」（E-SRC-INT01-0033、E-SRC-INT01-0034），P07 因常自己變更設定而未必需要（E-SRC-INT01-0059）。"),
    ("Q2 G1 UR12 support_note",
     "P03 自述希望高溫處優先降溫，以及「只針對甲區做小範圍的處理」（E-SRC-INT01-0025、E-SRC-INT01-0027）。"),
    ("Q3 G2 UR09 rationale",
     "P05 平日回家前會用手機開冷氣，「到了就已經很舒服」（E-SRC-INT01-0037、E-SRC-INT01-0040）。"
     "P05 還拿「以前的沒有這個」時的情況對照，說換新機後「每次到達都覺得很舒適」，而且「感覺不錯」（E-SRC-INT01-0041）。"),
    ("Q4 G2 UR15 rationale",
     "P04 在不滿意之處說「有時候會偏冷」（E-SRC-INT01-0031）。P08 說「有時會偏熱」，而且「天氣變化時會不舒服」"
     "（E-SRC-INT01-0064），並希望冷氣「可以依情況自動調整」（E-SRC-INT01-0067）。"),
    ("Q5 G2 UR17 rationale",
     "P04 表示不需要智慧化功能，「比較喜歡簡單的功能」（E-SRC-INT01-0033），也說「我自己的狀況我自己清楚」"
     "（E-SRC-INT01-0034）。P07 表示「未必需要自動設定的功能」，因為自己「常常會自己改設定」（E-SRC-INT01-0059）。"),
    ("Q6 G2 UR18 rationale",
     "P05 對冷氣蒐集資料表示「還是會有點擔心」（E-SRC-INT01-0042）。P06 說「我應該會覺得擔心」，因為"
     "「好像機器在看著我」（E-SRC-INT01-0050）。"),
]
SHORT = {"E33": {"evidence_id": "E33", "text": "我自己的狀況我自己清楚"},
         "E34": {"evidence_id": "E34", "text": "比較喜歡簡單的功能"},
         "E35": {"evidence_id": "E35", "text": "常常會自己改設定"}}


def codes(findings):
    return [x[0] for x in findings]


def find(text, ev=EV, mode=csi.ATTR_EVIDENCE):
    return csi.quote_findings({"proposals": [{"need_id": "UR01", "rationale": text}]}, ev, attribution=mode)


class TestAttributionFalsePositives(unittest.TestCase):
    def test_the_six_real_false_positives_are_flagged_by_csi01_and_clean_under_the_amendment(self):
        for label, text in FALSE_POSITIVES:
            with self.subTest(label):
                self.assertIn("QUOTE_SOURCE_MISATTRIBUTED", codes(find(text, mode=csi.ATTR_PROXIMITY)), label)
                self.assertEqual([x for x in codes(find(text)) if x != "QUOTE_UNATTRIBUTED_NOT_FOUND"], [], label)

    def test_every_quote_of_the_six_texts_is_checked_not_skipped(self):
        # the same texts with one word of one quotation changed must be caught (so a clean result is not a skipped check)
        for label, text in FALSE_POSITIVES:
            with self.subTest(label):
                import re
                first = re.search(r"「([^」]{4,})」", text)
                broken = text.replace(first.group(1), first.group(1)[:-1] + "，其實不是這樣")
                self.assertIn("QUOTE_NOT_IN_EVIDENCE", codes(find(broken)), label)

    def test_default_mode_is_the_unchanged_csi01_proximity_window(self):
        for _, text in FALSE_POSITIVES:
            p = {"proposals": [{"need_id": "UR01", "rationale": text}]}
            self.assertEqual(csi.quote_findings(p, EV), csi.quote_findings(p, EV, attribution=csi.ATTR_PROXIMITY))
        self.assertEqual(csi.attribution_mode({}), csi.ATTR_PROXIMITY)
        self.assertEqual(csi.attribution_mode({"csi_rules": csi.CSI_VERSION}), csi.ATTR_PROXIMITY)
        self.assertEqual(csi.attribution_mode({"rule_amendment": csi.AMENDMENT_ID}), csi.ATTR_EVIDENCE)


class TestGenuineAttributionErrors(unittest.TestCase):
    def test_quote_followed_by_the_wrong_citation_is_flagged(self):
        f = find(f"P04 說「我自己的狀況我自己清楚」（{I('0033')}）。")
        self.assertEqual(codes(f), ["QUOTE_SOURCE_MISATTRIBUTED"])
        self.assertEqual(f[0][3], sorted([I("0033"), I("0034")]))

    def test_quote_with_the_wrong_id_in_front_is_flagged(self):
        self.assertEqual(codes(find(f"{I('0033')}「我自己的狀況我自己清楚」")), ["QUOTE_SOURCE_MISATTRIBUTED"])
        self.assertEqual(codes(find(f"{I('0034')}「我自己的狀況我自己清楚」")), [])

    def test_a_neighbouring_sentences_id_is_not_taken(self):
        text = "E34 說了。P04 說「比較喜歡簡單的功能」（E35）。"          # the quote is in E34, cited in the previous sentence
        p = {"r": text}
        self.assertEqual(codes(csi.quote_findings(p, SHORT, attribution=csi.ATTR_EVIDENCE)), ["QUOTE_SOURCE_MISATTRIBUTED"])
        self.assertEqual(csi.quote_findings(p, SHORT, attribution=csi.ATTR_PROXIMITY), [])   # CSI-0.1 was lenient here

    def test_id_in_front_belongs_to_its_own_quote_not_to_the_next_one(self):
        # x is in E34 only; E33 is cited in front of it, E34 sits in front of the next quote -> x is misattributed
        text = "E33「比較喜歡簡單的功能」，E34「我自己的狀況我自己清楚」"
        f = csi.quote_findings({"r": text}, SHORT, attribution=csi.ATTR_EVIDENCE)
        self.assertEqual([(x[0], x[4]["quote"]) for x in f],
                         [("QUOTE_SOURCE_MISATTRIBUTED", "比較喜歡簡單的功能"),
                          ("QUOTE_SOURCE_MISATTRIBUTED", "我自己的狀況我自己清楚")])
        ok = "E34「比較喜歡簡單的功能」，E33「我自己的狀況我自己清楚」"
        self.assertEqual(csi.quote_findings({"r": ok}, SHORT, attribution=csi.ATTR_EVIDENCE), [])

    def test_fabricated_quotation_is_still_not_in_evidence(self):
        self.assertEqual(codes(csi.quote_findings({"r": "「根本不存在的一句話」（E33）"}, SHORT,
                                                  attribution=csi.ATTR_EVIDENCE)), ["QUOTE_NOT_IN_EVIDENCE"])

    def test_a_concept_label_without_a_citation_stays_a_note_not_an_error(self):
        text = f"受訪者對「依使用情形自動調整設定」的看法不一致。P01（{I('0033')}）認為便利。"
        self.assertEqual(codes(find(text)), ["QUOTE_UNATTRIBUTED_NOT_FOUND"])

    def test_layouts_that_a_first_version_of_the_rule_wrongly_flagged_in_real_outputs(self):
        """Found by running the rule over every stored output of two real runs (19 new false positives): a closing
        citation followed by a connector, 'ID 說「…」', and several quotations sharing one group."""
        for text in (
                # the source of the second quote is cited after it, the first quote's group is followed by '與'
                f"P01 的「也能幫我節省支出」（{I('0067')}）與「費用還是偏高」（{I('0064')}）。",
                f"P04 表示「我自己的狀況我自己清楚」（{I('0034')}）與「比較喜歡簡單的功能」（{I('0033')}）。",
                # a verb between ID and quote; the same sentence also names another item
                f"{I('0034')} 只說「我自己的狀況我自己清楚」，{I('0033')} 談單一化。",
                f"{I('0033')} 說「比較喜歡簡單的功能」；{I('0034')} 說「我自己的狀況我自己清楚」，{I('0059')} 也提到。",
                # several quotes, each with its own group, listed with 、
                f"例如「比較喜歡簡單的功能」（{I('0033')}）、「我自己的狀況我自己清楚」（{I('0034')}）。"):
            texts = {I("0064"): "費用還是偏高", I("0067"): "也能幫我節省支出"}
            ev = dict(EV)
            for k, v in texts.items():
                ev[k] = {"evidence_id": k, "text": v}
            with self.subTest(text[:30]):
                self.assertEqual([x for x in codes(csi.quote_findings({"r": text}, ev, attribution=csi.ATTR_EVIDENCE))
                                  if x != "QUOTE_UNATTRIBUTED_NOT_FOUND"], [], text)

    def test_chain_helpers(self):
        aliases = csi.evidence_aliases(EV)
        rx = csi._alias_re(aliases)
        # no ID directly in front: the sentence's IDs are returned (tier 2), a neighbouring sentence's are not
        text = f"上一句（{I('0050')}）。說「甲」（{I('0033')}、{I('0034')}），再說（{I('0059')}）。"
        s = text.index("「")
        e = text.index("」") + 1
        self.assertEqual(csi.attributed_ids(text, s, e, rx, aliases), [I("0033"), I("0034"), I("0059")])
        # an ID group directly in front is an explicit claim (tier 1) and nothing else counts
        text = f"{I('0033')}、{I('0034')}「甲」，再說（{I('0059')}）。"
        self.assertEqual(csi.attributed_ids(text, text.index("「"), text.index("」") + 1, rx, aliases),
                         [I("0033"), I("0034")])
        # a verb or connector between ID and quote is not "directly in front"
        text = f"{I('0033')} 說「甲」。"
        self.assertEqual(csi.attributed_ids(text, text.index("「"), text.index("」") + 1, rx, aliases), [I("0033")])
        self.assertEqual(csi.attributed_ids("沒有任何編號「甲」。", 6, 9, rx, aliases), [])


# ----------------------------------------------------------------- R-B..R-F SOC meaningfulness
def reqs():
    def r(rid, rels):
        return {"requirement_id": rid, "relations": [{"need_id": n, "strength": s} for n, s in rels.items()]}
    return [r("DR01", {"UR01": 9, "UR17": 1}), r("DR10", {"UR12": 9, "UR07": 3}), r("DR04", {"UR06": 7, "UR05": 1})]


NEEDS = [{"need_id": "UR01", "evidence_ids": ["E1"]}, {"need_id": "UR17", "evidence_ids": ["E17"]},
         {"need_id": "UR12", "evidence_ids": ["E12"]}, {"need_id": "UR07", "evidence_ids": ["E7"]},
         {"need_id": "UR06", "evidence_ids": ["E6"]}, {"need_id": "UR05", "evidence_ids": ["E5"]}]


def soc_env(me_basis="participant_statement", me_ev=("E1",), me_value=4, comp=5):
    a = [{"requirement_id": "DR01", "ratings": {"comprehensibility": comp, "manageability": 4, "meaningfulness": me_value},
          "status": "proposed"}]
    rats = [{"requirement_id": "DR01", "dimension": d, "mechanism": "m", "basis": "participant_statement",
             "evidence_ids": ["E1"], "rationale": "r"} for d in ("comprehensibility", "manageability")]
    if me_value is not None:
        rats.append({"requirement_id": "DR01", "dimension": "meaningfulness", "mechanism": "m", "basis": me_basis,
                     "evidence_ids": list(me_ev), "rationale": "r"})
    return {"assessments": a, "dimension_rationales": rats, "abstain_diagnoses": []}


class TestSocAmendment(unittest.TestCase):
    chain = csi.goal_evidence_chain(reqs(), NEEDS)

    def run_checks(self, env, review=()):
        return csi.soc_amendment_findings(env, {"DR01"}, self.chain, review)

    def test_chain_splits_strong_and_weak_qfd_links(self):
        self.assertEqual(self.chain["DR01"]["strong"], {"E1"})
        self.assertEqual(self.chain["DR01"]["weak"], {"E17"})
        self.assertEqual(self.chain["DR10"]["strong"], {"E12"})
        self.assertEqual(self.chain["DR10"]["weak"], {"E7"})
        self.assertEqual(self.chain["DR04"]["weak"], {"E5"})
        self.assertEqual(csi.STRONG_LINK_MIN, 5)

    def test_clean_rating_on_strong_link_evidence_has_no_finding(self):
        self.assertEqual(self.run_checks(soc_env()), [])

    def test_r_c_design_mechanism_never_supports_meaningfulness(self):
        f = self.run_checks(soc_env(me_basis="design_mechanism"))
        self.assertEqual(codes(f), ["SOC_MEANINGFULNESS_BASIS"])
        self.assertEqual((f[0][4], f[0][5]), ("return", False))

    def test_r_e_weak_link_evidence_is_not_user_evidence_for_this_dr(self):
        f = self.run_checks(soc_env(me_ev=("E1", "E17")))
        self.assertEqual(codes(f), ["SOC_MEANINGFULNESS_EVIDENCE_WEAK"])
        self.assertEqual((f[0][4], f[0][5]), ("return", False))
        self.assertEqual(codes(self.run_checks(soc_env(me_ev=("E-OTHER",)))), ["SOC_MEANINGFULNESS_EVIDENCE_OFFCHAIN"])

    def test_abstention_is_preserved_and_never_flagged_as_a_missing_rating(self):
        env = soc_env(me_value=None)
        env["assessments"][0]["status"] = "abstain"
        env["abstain_diagnoses"] = [{"requirement_id": "DR01", "dimensions": ["meaningfulness"],
                                     "reason": "missing_evidence", "missing": "stated goal", "note": None}]
        self.assertEqual(self.run_checks(env), [])
        self.assertEqual(csi.soc_findings(env, {"DR01"}), [])      # the CSI-0.1 check is satisfied too

    def test_r_b_endpoints_need_a_person(self):
        f = self.run_checks(soc_env(comp=7))
        self.assertEqual(codes(f), ["SOC_ENDPOINT_REVIEW"])
        self.assertEqual((f[0][4], f[0][5]), ("escalate", True))
        self.assertEqual(codes(self.run_checks(soc_env(comp=1))), ["SOC_ENDPOINT_REVIEW"])

    def test_listed_drs_are_flagged_for_human_review_without_changing_anything(self):
        env = soc_env()
        before = copy.deepcopy(env)
        f = self.run_checks(env, review=["DR01", "DR10"])
        self.assertEqual(codes(f), ["SOC_HUMAN_REVIEW_FLAG"])          # DR10 is not an active DR of this envelope
        self.assertEqual((f[0][4], f[0][5]), ("escalate", True))
        self.assertEqual(env, before)                                  # nothing rated, filled or edited

    def test_inactive_drs_are_not_checked(self):
        self.assertEqual(csi.soc_amendment_findings(soc_env(comp=7), set(), self.chain), [])


# ----------------------------------------------------------------- config / packet / prompt
class TestConfigPacketPrompt(unittest.TestCase):
    def cfg(self, **over):
        c = read_json(SYN_CONFIG)
        c.update(handbook_rules="v0.10.7", config_id="T-AMD", **over)
        return c

    def test_amendment_needs_csi_and_review_list_needs_amendment(self):
        with self.assertRaises(ValueError):
            validate_config(self.cfg(rule_amendment=csi.AMENDMENT_ID))
        with self.assertRaises(ValueError):
            validate_config(self.cfg(csi_rules=csi.CSI_VERSION, soc_human_review_drs=["DR01"]))
        with self.assertRaises(ValueError):
            validate_config(self.cfg(csi_rules=csi.CSI_VERSION, rule_amendment="CSI-0.9-OTHER"))
        ok = validate_config(self.cfg(csi_rules=csi.CSI_VERSION, rule_amendment=csi.AMENDMENT_ID,
                                      soc_human_review_drs=["DR10", "DR14"]))
        self.assertTrue(csi.amendment_on(ok))

    def test_packet_label_and_prompt(self):
        plain = self.cfg(csi_rules=csi.CSI_VERSION)
        amended = self.cfg(csi_rules=csi.CSI_VERSION, rule_amendment=csi.AMENDMENT_ID)
        self.assertEqual(csi.packet_rules(plain), "v0.10.7+CSI-0.1-20261118")
        self.assertEqual(csi.packet_rules(amended), "v0.10.7+CSI-0.1-20261118+AMD-0.2")
        self.assertTrue(csi.packet_is_csi(csi.packet_rules(amended)) and csi.packet_is_amended(csi.packet_rules(amended)))
        self.assertFalse(csi.packet_is_amended(csi.packet_rules(plain)))
        text0, v0 = compose_prompt("soc_evaluator", "evaluate_soc", csi.packet_rules(plain))
        text1, v1 = compose_prompt("soc_evaluator", "evaluate_soc", csi.packet_rules(amended))
        self.assertNotIn("Rule amendment CSI-0.2", text0)
        self.assertTrue(text1.startswith(text0))                    # the amendment only adds text at the end
        for needle in ("Explicit 1-7 anchors", "R-C.", "R-D.", "R-E.", "R-F.", "goal_evidence_ids", "+amd02"[:0]):
            self.assertIn(needle, text1)
        self.assertIn("+amd02", v1)
        self.assertNotIn("amd02", v0)
        # the proposed text never touches tasks it is not written for
        t_other, _ = compose_prompt("need_structurer", "structure_needs", csi.packet_rules(amended))
        t_other0, _ = compose_prompt("need_structurer", "structure_needs", csi.packet_rules(plain))
        self.assertEqual(t_other, t_other0)

    def test_engine_version_is_bumped(self):
        self.assertGreaterEqual(tuple(int(x) for x in ENGINE_VERSION.split(".")), (0, 9, 7))


# ----------------------------------------------------------------- integration: amended run and sandbox
class TestAmendedRun(CSIFlow):
    def _to_g3(self, **over):
        case, run, folder = self.start(**over)
        for _ in range(10):
            st = self._drain(run, folder)
            if st["status"] != "awaiting_human":
                break
            req = run.requests()[0]
            if req["gate_id"] == "G1":
                self.decide(run, "accept")
                continue
            if req["gate_id"] == "G2" and "importance_review" in req["required_inputs"]:
                self.decide(run, "provide_input", payload={"importance_review": [
                    {"need_id": u, "action": "accept"} for u in ("UR01", "UR02", "UR03")]})
                continue
            if req["gate_id"] == "G3":
                break
            review_until_blocked(run, case, max_rounds=1)
        return case, run, folder

    def soc_packets(self, run):
        return sorted(Path(run.ctx.backend.dir).glob("*evaluate_soc*/task.json"))

    def g3_codes(self, run):
        req = [r for r in run.requests() if r["gate_id"] == "G3"][-1]
        return {i["code"] for i in req["issues"]}

    def test_amended_run_gets_amended_packets_and_the_meaningfulness_check(self):
        case, run, folder = self._to_g3(rule_amendment=csi.AMENDMENT_ID, soc_human_review_drs=["DR01"])
        packets = self.soc_packets(run)
        self.assertTrue(packets)
        pk = read_json(packets[0])
        self.assertTrue(pk["handbook_rules"].endswith("+AMD-0.2"))
        self.assertIn("Rule amendment CSI-0.2", pk["instructions"])
        sa = pk["inputs"]["soc_amendment"]
        self.assertEqual(sa["amendment_id"], csi.AMENDMENT_PACKET_LABEL)
        self.assertNotRegex(json.dumps(pk["inputs"], ensure_ascii=False), r"\d{8}")   # the transfer guard would block it
        self.assertEqual(sa["human_review_drs"], ["DR01"])
        self.assertTrue(sa["per_dr"])
        codes_ = self.g3_codes(run)
        # the test double rates meaningfulness on basis design_mechanism: R-C returns it, non-waivably
        self.assertIn("SOC_MEANINGFULNESS_BASIS", codes_)
        self.assertIn("SOC_HUMAN_REVIEW_FLAG", codes_)
        run.close()

    def test_a_run_without_the_amendment_is_unchanged(self):
        case, run, folder = self._to_g3()
        codes_ = self.g3_codes(run)
        self.assertFalse({c for c in codes_ if c.startswith("SOC_MEANINGFULNESS") or c in (
            "SOC_HUMAN_REVIEW_FLAG", "SOC_ENDPOINT_REVIEW")})
        pks = self.soc_packets(run)
        self.assertTrue(pks)
        self.assertFalse(read_json(pks[0])["handbook_rules"].endswith("AMD-0.2"))
        run.close()


class TestSandboxAmendment(CSIFlow):
    def _fork(self):
        case, run, folder = self.to_g2()
        parent = run.run_dir
        run.close()
        rec = sandbox.fork(parent, purpose="CSI-0.2 pilot (test)", decision_id="RD-TEST-AMD", approved_by="researcher-test")
        return parent, Path(rec["sandbox_dir"])

    def test_applies_only_to_a_sandbox_and_leaves_history_and_parent_untouched(self):
        parent, sb = self._fork()
        tree_parent = sandbox.tree_hashes(parent)
        db_before = sandbox.core_hashes(sb)["memory.sqlite"]
        rec = sandbox.apply_rule_amendment(sb, decision_id="RD-TEST-AMD", approved_by="researcher-test",
                                           human_review_drs=["DR10", "DR14", "DR10"])
        cfg = read_json(sb / "run.json")["config"]
        self.assertEqual(cfg["rule_amendment"], csi.AMENDMENT_ID)
        self.assertEqual(cfg["soc_human_review_drs"], ["DR10", "DR14"])
        self.assertTrue(rec["not_a_g3_approval"] and rec["not_formal_evaluation"])
        self.assertEqual(sandbox.core_hashes(sb)["memory.sqlite"], db_before)       # stored outputs / decisions untouched
        self.assertEqual(sandbox.tree_hashes(parent), tree_parent)                  # parent byte-identical
        self.assertEqual(sandbox.verify_log(sb), (True, []))
        self.assertEqual(sandbox.verify_log(parent), (True, []))
        last = [json.loads(x) for x in (sb / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()][-1]
        self.assertEqual(last["event_type"], "sandbox_rule_amendment_applied")
        self.assertEqual(read_json(sb / sandbox.AMENDMENT_FILE)["decision_id"], "RD-TEST-AMD")
        self.assertIsNone(read_json(parent / "run.json")["config"].get("rule_amendment"))
        with self.assertRaises(sandbox.SandboxError):                                # only once
            sandbox.apply_rule_amendment(sb, decision_id="RD-TEST-AMD", approved_by="x")

    def test_refused_for_a_formal_run_a_non_researcher_and_a_missing_decision(self):
        parent, sb = self._fork()
        with self.assertRaises(sandbox.SandboxError):
            sandbox.apply_rule_amendment(parent, decision_id="RD-X", approved_by="x")
        with self.assertRaises(sandbox.SandboxError):
            sandbox.apply_rule_amendment(sb, decision_id="RD-X", approved_by="x", approver_role="assistant")
        with self.assertRaises(sandbox.SandboxError):
            sandbox.apply_rule_amendment(sb, decision_id="", approved_by="x")
        self.assertNotIn("rule_amendment", read_json(sb / "run.json")["config"])
        self.assertIsNone(read_json(parent / "run.json")["config"].get("rule_amendment"))


class TestSandboxSocHumanReview(CSIFlow):
    """0.9.8: P1 human SOC rating review switched on in a sandbox only, traced, once, formal runs untouched."""
    _fork = TestSandboxAmendment._fork

    def test_switches_on_in_a_sandbox_only_traced_and_once(self):
        parent, sb = self._fork()
        tree_parent = sandbox.tree_hashes(parent)
        db_before = sandbox.core_hashes(sb)["memory.sqlite"]
        rec = sandbox.enable_soc_human_rating_review(sb, decision_id="RD-TEST-SIM", approved_by="researcher-test",
                                                     purpose="development test simulation")
        self.assertEqual(read_json(sb / "run.json")["config"]["soc_human_rating_review_decision_id"], "RD-TEST-SIM")
        self.assertTrue(rec["not_a_g3_approval"] and rec["not_formal_evaluation"])
        self.assertEqual(sandbox.core_hashes(sb)["memory.sqlite"], db_before)      # nothing stored is rewritten
        self.assertEqual(sandbox.tree_hashes(parent), tree_parent)                 # parent byte-identical
        self.assertEqual(sandbox.verify_log(sb), (True, []))
        last = [json.loads(x) for x in (sb / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()][-1]
        self.assertEqual(last["event_type"], "sandbox_soc_human_review_enabled")
        self.assertEqual(read_json(sb / sandbox.SOC_REVIEW_FILE)["purpose"], "development test simulation")
        self.assertIsNone(read_json(parent / "run.json")["config"].get("soc_human_rating_review_decision_id"))
        with self.assertRaises(sandbox.SandboxError):                               # only once
            sandbox.enable_soc_human_rating_review(sb, decision_id="RD-TEST-SIM", approved_by="x", purpose="again")

    def test_refused_for_a_formal_run_a_non_researcher_and_missing_fields(self):
        parent, sb = self._fork()
        with self.assertRaises(sandbox.SandboxError):
            sandbox.enable_soc_human_rating_review(parent, decision_id="RD-X", approved_by="x", purpose="p")
        with self.assertRaises(sandbox.SandboxError):
            sandbox.enable_soc_human_rating_review(sb, decision_id="RD-X", approved_by="x", purpose="p",
                                                   approver_role="assistant")
        for kw in ({"decision_id": "", "approved_by": "x", "purpose": "p"},
                   {"decision_id": "RD-X", "approved_by": "x", "purpose": " "}):
            with self.assertRaises(sandbox.SandboxError):
                sandbox.enable_soc_human_rating_review(sb, **kw)
        self.assertNotIn("soc_human_rating_review_decision_id", read_json(sb / "run.json")["config"])
        self.assertIsNone(read_json(parent / "run.json")["config"].get("soc_human_rating_review_decision_id"))


if __name__ == "__main__":
    unittest.main()
