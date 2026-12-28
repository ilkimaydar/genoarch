"""The composed status (S17 section 4.2, rule `monotone_downgrade_v1`): exhaustive over the stage-state combinations, monotone, never a number."""

from __future__ import annotations

import itertools

from genoarch_report import get_template_set
from genoarch_report.compose import STATUS_RANK, compose_verdict
from genoarch_report.constants import DOWNGRADE_S06, DOWNGRADE_S07, RULE_ID
from genoarch_report.inputs import parse_views, stage_map, validate_input

from ._helpers import assemble, built, codes, dump, envelope, load_input

S05_STATES = [
    ("answered", True, None, [1, 2]),
    ("answered_no_carry", True, None, []),
    ("below_threshold_carry", False, "below_threshold", [1, 2]),
    ("below_threshold_no_carry", False, "below_threshold", []),
    ("calibration_void_carry", False, "calibration_void", [1, 2]),
    ("nota_leads", False, "nota_leads", [1, 2]),
]
S06_STATES = ["plausible", "implausible", "unassessable", "skipped"]
S07_STATES = ["corroborated", "contradicted", "discordant", "weakly_against", "uninformative", "not_testable", None]


def views_for(s05, s06, s07):
    """Views for one combination, built by editing the synthetic example's S05, S06 and S07 payloads."""
    name, answered, why, carry = s05
    raw = load_input()
    p5 = envelope(raw, "S05")["payload"]
    p5["gate"].update({"answered": answered, "withheld_because": why})
    p5["carry_forward"] = carry
    top_gene = p5["hypotheses"][0]["gene_symbol"]
    env6 = envelope(raw, "S06")
    if s06 == "skipped":
        env6["status"] = "SKIPPED"
        env6["payload"] = {"verdicts": []}
    else:
        for item in env6["payload"]["verdicts"]:
            if item["gene"] == top_gene:
                item["verdict"] = s06
    p7 = envelope(raw, "S07")["payload"]
    if s07 is None:
        p7["candidates"] = [c for c in p7["candidates"] if c.get("rank") != 1]
    else:
        for cand in p7["candidates"]:
            if cand.get("rank") == 1:
                cand["label"] = s07
    inp, refusals = validate_input(raw)
    assert inp is not None, refusals
    views, refusals = parse_views(stage_map(inp))
    assert views is not None, refusals
    return views


def s05_only(s05):
    """The status S05's gate alone allows, written out here independently of the implementation."""
    _, answered, why, carry = s05
    if answered:
        return "answered"
    return "candidate" if carry and why in ("below_threshold", "calibration_void") else "abstained"


# S17 section 4.2, written out here and not imported: an oracle built from the constants it tests cannot fail when a constant is wrong (VER14-F03).
S06_LOWERS = frozenset({"implausible"})
S07_LOWERS = frozenset({"contradicted", "discordant"})


def expected(s05, s06, s07):
    ceiling = s05_only(s05)
    if ceiling == "answered" and (s06 in S06_LOWERS or s07 in S07_LOWERS):
        return "candidate"
    return ceiling


def test_the_downgrade_sets_are_the_ones_the_spec_names():
    assert DOWNGRADE_S06 == S06_LOWERS and DOWNGRADE_S07 == S07_LOWERS


COMBINATIONS = list(itertools.product(S05_STATES, S06_STATES, S07_STATES))


def test_the_grid_is_six_by_four_by_seven():
    assert len(COMBINATIONS) == 6 * 4 * 7 == 168


def test_the_composed_status_matches_the_rule_and_never_exceeds_the_s05_only_status_in_any_combination():
    for s05, s06, s07 in COMBINATIONS:
        comp = compose_verdict(views_for(s05, s06, s07))
        ceiling = s05_only(s05)
        assert comp.status == expected(s05, s06, s07), (s05[0], s06, s07, comp.status)
        assert STATUS_RANK[comp.status] <= STATUS_RANK[ceiling], (s05[0], s06, s07)
        assert comp.answer_withheld == (comp.status != "answered")


def test_a_downgrade_is_always_attributed_to_a_stage_and_nothing_else_downgrades():
    for s05, s06, s07 in COMBINATIONS:
        comp = compose_verdict(views_for(s05, s06, s07))
        if comp.downgraded_by:
            assert comp.downgraded_by[0] in ("S06", "S07") and s05_only(s05) == "answered" and comp.status == "candidate"
        else:
            assert comp.status == s05_only(s05)


def test_no_stage_below_the_gate_can_raise_the_status():
    for s05 in S05_STATES:
        if s05_only(s05) == "answered":
            continue
        for s06, s07 in itertools.product(S06_STATES, S07_STATES):
            assert compose_verdict(views_for(s05, s06, s07)).status == s05_only(s05)


def test_the_status_carries_no_number_and_claims_no_guarantee():
    d = dump(built())
    assert d["verdict"]["rule"] == RULE_ID == "monotone_downgrade_v1"
    assert d["verdict"]["composed_guarantee"] == "none_claimed"
    assert not {"p", "probability", "score", "confidence", "posterior"} & set(d["verdict"])
    assert not any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in d["verdict"].values())


def test_s05_withheld_below_threshold_with_carry_forward_is_a_candidate_and_the_message_is_the_template_text():
    def withheld(raw):
        gate = envelope(raw, "S05")["payload"]["gate"]
        gate.update({"answered": False, "withheld_because": "below_threshold", "confidence": 0.6})
        envelope(raw, "S08")["payload"]["cascade_status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["status"] = "ABSTAINED"
        envelope(raw, "S05")["status"] = "ABSTAINED"

    report, refusals = assemble(withheld)
    assert report is not None, [(r.code, r.message) for r in refusals]
    assert report.verdict.status == "candidate" and report.verdict.answer_withheld
    raw = load_input()
    details = "; ".join(item["detail"] for item in envelope(raw, "S05")["payload"]["next_evidence"])
    assert report.verdict.message == get_template_set().render(
        "verdict.withheld", gene="GENE_A", disease="SYNTH:0001", p1="0.6", tau="0.78", alpha="0.1", next_evidence=details
    )
    assert report.verdict.downgraded_by is None


def test_nota_leads_is_abstained_with_the_nota_message():
    def nota(raw):
        envelope(raw, "S05")["payload"]["gate"].update({"answered": False, "withheld_because": "nota_leads"})
        envelope(raw, "S05")["status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["cascade_status"] = "ABSTAINED"
        envelope(raw, "S08")["payload"]["status"] = "ABSTAINED"

    report, refusals = assemble(nota)
    assert report is not None, [(r.code, r.message) for r in refusals]
    assert report.verdict.status == "abstained"
    details = "; ".join(item["detail"] for item in envelope(load_input(), "S05")["payload"]["next_evidence"])
    assert report.verdict.message == get_template_set().render("verdict.nota", next_evidence=details)


def test_s05_answered_s06_plausible_s07_corroborated_stays_answered_and_adds_no_number():
    def agree(raw):
        for cand in envelope(raw, "S07")["payload"]["candidates"]:
            if cand.get("rank") == 1:
                cand["label"] = "corroborated"

    report = built(agree)
    assert report.verdict.status == "answered" and not report.verdict.answer_withheld
    assert [s.stage for s in report.verdict.supports] == ["S06", "S07"]
    assert all(isinstance(c, str) for c in (report.verdict.message,))


def test_s08_reading_s05_only_is_listed_as_a_limit_when_the_composed_status_is_lower():
    d = dump(built())
    assert any(e["code"] == "s08_reads_s05_only" for e in d["abstention_ledger"])

    def agree(raw):
        for cand in envelope(raw, "S07")["payload"]["candidates"]:
            if cand.get("rank") == 1:
                cand["label"] = "corroborated"

    assert not any(e["code"] == "s08_reads_s05_only" for e in dump(built(agree))["abstention_ledger"])


def test_a_gate_that_is_missing_while_hypotheses_exist_is_refused_not_guessed():
    def no_gate(raw):
        envelope(raw, "S05")["payload"]["gate"] = None

    report, refusals = assemble(no_gate)
    assert report is None and codes(refusals)
