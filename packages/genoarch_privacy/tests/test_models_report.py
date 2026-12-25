"""PrivacyReport: the contract shape and each cross-field rule RP-01 to RP-10, with a violating report for each."""
import pytest
from genoarch_privacy import assess
from genoarch_privacy.models import REPORT_RULES, PrivacyReport
from pydantic import ValidationError

from ._helpers import TERMS_A, load_example, phenopacket_fields, request


@pytest.fixture(scope="module")
def good(corpus, syn_ctx):
    """A passing report (example A shape) and an abstention (example B shape), as plain dicts."""
    a = load_example("a_pass_reduced")["request"]
    b = load_example("b_abstain_profile_uncovered")["request"]
    return assess(a, corpus=corpus, context=syn_ctx).model_dump(mode="json"), assess(b, corpus=corpus, context=syn_ctx).model_dump(mode="json")


def edit(doc, **changes):
    out = {**doc}
    for key, value in changes.items():
        if "__" in key:
            outer, inner = key.split("__", 1)
            out[outer] = {**out[outer], inner: value}
        else:
            out[key] = value
    return out


def test_valid_reports_round_trip(good):
    for doc in good:
        assert PrivacyReport.model_validate(doc).model_dump(mode="json") == doc


def test_the_pass_report_is_reduced_and_the_abstention_is_not(good):
    assert good[0]["verdict"] == "pass" and good[0]["label"] == "reduced"
    assert good[1]["verdict"] == "abstain" and good[1]["label"] == "identifiable"


def test_rp_01_abstain_exactly_when_verdict_is_abstain(good):
    passing, abstaining = good
    with pytest.raises(ValidationError, match="RP-01"):
        PrivacyReport.model_validate(edit(passing, abstain=abstaining["abstain"]))
    with pytest.raises(ValidationError, match="RP-01"):
        PrivacyReport.model_validate(edit(abstaining, abstain=None))


def test_rp_02_an_abstention_is_identifiable(good):
    with pytest.raises(ValidationError, match="RP-02"):
        PrivacyReport.model_validate(edit(good[1], label="reduced"))


@pytest.mark.parametrize(
    "changes",
    [
        {"verdict": "generalise"},
        {"risk__k_hat": 19, "risk__score": 0.0526},
        {"risk__k_hat": None, "risk__score": 1.0},
        {"risk__public_match": True},
        {"contradictions": ["recorded C1; text x holds 1 identifier"], "effective_class": "C3"},
    ],
)
def test_rp_03_reduced_needs_everything_that_makes_it_true(good, changes):
    with pytest.raises(ValidationError, match="RP-03"):
        PrivacyReport.model_validate(edit(good[0], **changes))


def test_rp_03_reduced_needs_no_residual(good):
    spans = good[0]["spans"] + [{"text_id": "note_1", "start": 300, "end": 305, "cls": "UNRESOLVED", "detector": "rule", "action": "review"}]
    with pytest.raises(ValidationError, match="RP-03"):
        PrivacyReport.model_validate(edit(good[0], spans=spans, risk__direct_residual=1))


def test_rp_04_a_contradiction_means_class_c3(good):
    with pytest.raises(ValidationError, match="RP-04"):
        PrivacyReport.model_validate(edit(good[1], contradictions=["recorded C2 with contains.free_text false; text note_1 holds 7 identifiers"]))


def test_rp_05_spans_must_be_ordered_and_disjoint(good):
    spans = good[0]["spans"]
    swapped = [spans[1], spans[0], *spans[2:]]
    with pytest.raises(ValidationError, match="RP-05"):
        PrivacyReport.model_validate(edit(good[0], spans=swapped))
    overlap = [spans[0], {**spans[1], "start": spans[0]["end"] - 1}, *spans[2:]]
    with pytest.raises(ValidationError, match="RP-05"):
        PrivacyReport.model_validate(edit(good[0], spans=overlap))
    empty = [{**spans[0], "end": spans[0]["start"]}, *spans[1:]]
    with pytest.raises(ValidationError, match="RP-05|greater"):
        PrivacyReport.model_validate(edit(good[0], spans=empty))


def test_rp_06_redacted_ids_unique_and_present_for_every_span(good):
    redacted = good[0]["redacted"]
    with pytest.raises(ValidationError, match="RP-06"):
        PrivacyReport.model_validate(edit(good[0], redacted=redacted + redacted))
    with pytest.raises(ValidationError, match="RP-06"):
        PrivacyReport.model_validate(edit(good[0], redacted=[]))


def test_rp_07_the_message_must_end_with_the_fixed_sentence(good):
    abstain = {**good[1]["abstain"], "message": "No record matches."}
    with pytest.raises(ValidationError, match="RP-07"):
        PrivacyReport.model_validate(edit(good[1], abstain=abstain))


def test_rp_07_resolves_with_may_not_be_empty(good):
    with pytest.raises(ValidationError):
        PrivacyReport.model_validate(edit(good[1], abstain={**good[1]["abstain"], "resolves_with": []}))


@pytest.mark.parametrize("score", [0.5, 0.0, 0.0025, 0.002])
def test_rp_08_the_score_is_one_over_k_hat(good, score):
    with pytest.raises(ValidationError, match="RP-08"):
        PrivacyReport.model_validate(edit(good[0], risk__score=score))


def test_rp_08_a_null_or_zero_k_hat_scores_one(good):
    with pytest.raises(ValidationError, match="RP-08"):
        PrivacyReport.model_validate(edit(good[1], risk__score=0.5))


def test_rp_09_direct_residual_counts_the_review_spans(good):
    with pytest.raises(ValidationError, match="RP-09"):
        PrivacyReport.model_validate(edit(good[1], risk__direct_residual=2))


@pytest.mark.parametrize(
    "code",
    ["PRIV_RISK_ABOVE_TAU", "PRIV_PUBLIC_MATCH", "PRIV_IDENTIFIERS_REMAIN", "PRIV_CLASS_CONTRADICTION"],
)
def test_rp_10_the_code_must_agree_with_the_rest_of_the_report(good, code):
    """The uncovered abstention (k_hat 0, no residual, no contradiction, no public match) cannot carry any of these codes."""
    abstain = {**good[1]["abstain"], "code": code}
    with pytest.raises(ValidationError, match="RP-10"):
        PrivacyReport.model_validate(edit(good[1], abstain=abstain))


def test_rp_10_uncovered_needs_k_hat_zero(good):
    with pytest.raises(ValidationError, match="RP-10"):
        PrivacyReport.model_validate(edit(good[1], risk__k_hat=5, risk__score=0.2))


@pytest.mark.parametrize(
    "changes",
    [
        {"effective_class": "C4"}, {"verdict": "maybe"}, {"label": "de_identified"}, {"label": "safe"}, {"risk__tau": 0.03}, {"risk__corpus_id": "has space"},
        {"risk__k_hat": -1}, {"risk__score": 1.5},
        {"spans": [{"text_id": "note_1", "start": 0, "end": 5, "cls": "FOO", "detector": "rule", "action": "replace"}]},
        {"spans": [{"text_id": "note_1", "start": 0, "end": 5, "cls": "NAME", "detector": "llm", "action": "replace"}]},
        {"spans": [{"text_id": "note_1", "start": 0, "end": 5, "cls": "NAME", "detector": "rule", "action": "delete"}]},
        {"field_actions": [{"path": "/a", "action": "erase", "rule": "x"}]}, {"extra": 1},
    ],
)
def test_shape_constraints_reject_their_violations(good, changes):
    with pytest.raises(ValidationError):
        PrivacyReport.model_validate(edit(good[0], **changes))


def test_resources_may_only_say_ner_off(good):
    resources = {**good[0]["resources"], "ner": "on"}
    with pytest.raises(ValidationError):
        PrivacyReport.model_validate(edit(good[0], resources=resources))


def test_the_ner_detector_value_is_in_the_contract_even_though_this_package_never_emits_it(good):
    spans = [{"text_id": "note_1", "start": 0, "end": 5, "cls": "NAME", "detector": "ner", "action": "replace"}]
    report = PrivacyReport.model_validate(edit(good[0], spans=spans, redacted=good[0]["redacted"]))
    assert report.spans[0].detector == "ner"


def test_every_report_rule_is_covered_above():
    assert set(REPORT_RULES) == {f"RP-{n:02d}" for n in range(1, 11)}


def test_a_report_from_a_scored_request_is_valid(corpus, syn_ctx):
    report = assess(request(None, payload="hpo", fields=phenopacket_fields(TERMS_A)), corpus=corpus, context=syn_ctx)
    assert PrivacyReport.model_validate(report.model_dump(mode="json")) == report
