"""The closed vocabularies, fixed messages, lints, score arithmetic shim and input shims (SB4-01, SB4-18 stand-ins, SB4-19 G1 to G3)."""

from __future__ import annotations

import pytest
from genoarch_curation import (
    DEFAULT_ROUTES,
    PICKS,
    REFUSAL_CODES,
    RULE_DATES,
    RUO_NOTICE,
    ContractError,
    S03Variant,
    has_sequence_field,
    make_abstention,
    needs_lint_ok,
    note_ok,
    p_bayes,
    points_tier,
    points_to,
    render,
    screen_note,
    strength_label,
    summarise,
)
from genoarch_curation.vocab import (
    DRAFT_CODES,
    ITEM_KINDS,
    LOCATION_CLASSES,
    MESSAGES,
    MOI_VALUES,
    RESOLVES_WITH,
    ROUTES,
    SPLICE_CUTOFFS,
    SPLICE_POINTS,
    STRENGTH_POINTS,
)

FORBIDDEN_WORDS = ("diagnosis", "diagnostic", "pathogenic call for care", "patient-ready", "treatment recommendation")


def test_every_location_class_has_exactly_one_default_route_from_the_closed_list():
    assert set(DEFAULT_ROUTES) == set(LOCATION_CLASSES) and set(DEFAULT_ROUTES.values()) <= set(ROUTES)
    assert DEFAULT_ROUTES["canonical_splice"] == "pvs1_tree" and DEFAULT_ROUTES["deep_intronic"] == "display_only"
    assert [c for c, r in DEFAULT_ROUTES.items() if r == "splice_scoring"] == ["splice_region", "synonymous", "intronic_near"]


def test_the_cutoffs_points_and_dates_are_the_dated_reference_values():
    assert dict(SPLICE_CUTOFFS) == {"pp3_min": 0.2, "bp4_max": 0.1} and dict(SPLICE_POINTS) == {"PP3": 1, "BP4": -1}
    assert dict(RULE_DATES) == {"ellingford2022": "2022-07-19", "walker2023": "2023-06-22", "biesecker2023": "2023-12-15", "rowlands2024": "2024-09-24"}
    assert dict(STRENGTH_POINTS) == {"supporting": 1, "moderate": 2, "strong": 4, "very_strong": 8}
    assert set(DRAFT_CODES) == {"PS2", "PM6", "PM3", "PS4", "PP1", "BS4"} and set(MOI_VALUES) == {"AD", "AR", "XLD", "XLR", "MT"} and "manual" in ITEM_KINDS


def test_every_message_has_a_resolves_with_entry_and_the_other_way_round():
    assert set(MESSAGES) == set(RESOLVES_WITH)
    for code, tokens in RESOLVES_WITH.items():
        assert isinstance(tokens, tuple) and all(t and t == t.lower() and " " not in t for t in tokens), code


def test_no_message_notice_or_pick_uses_a_word_the_scope_guard_forbids():
    for text in list(MESSAGES.values()) + list(PICKS.values()) + list(PICKS) + [RUO_NOTICE]:
        assert not any(w in text.lower() for w in FORBIDDEN_WORDS), text
    assert all(needs_lint_ok(text) for text in list(MESSAGES.values()) + [RUO_NOTICE])  # the texts a person reads never tell anyone to order a test
    assert RUO_NOTICE.startswith("Research use only") and "not a clinical result" in RUO_NOTICE


def test_the_messages_that_the_specification_words_are_used_as_written():
    assert (
        render("LICENCE_DENIED", predictor="spliceai", mode="open_only")
        == "spliceai was not used: its licence allows non-commercial use only and this run is open_only."
    )
    assert render("PREDICTOR_DISCORDANT", a="spliceai", b="pangolin") == "spliceai and pangolin disagree, so computational evidence was set to 0 points."
    assert render("CIRCULAR_INPUT", producer="S09") == "An input produced by S09 was refused because this step feeds that stage."
    assert render("PENDING_NOT_COUNTED", n=3) == "3 evidence items await review and are not counted in this classification."
    with pytest.raises(KeyError):
        render("LICENCE_DENIED", predictor="x")  # a missing field is a programming error, never a silent blank


def test_make_abstention_has_the_s04_shape_and_the_optional_detail():
    a = make_abstention("NO_PREDICTOR_IN_DOMAIN", detail="NO_ROW", location_class="splice_region")
    assert list(a) == ["code", "detail", "message", "resolves_with"] and a["resolves_with"] == ["rna_splicing_result", "byo_scores"]
    assert list(make_abstention("SOURCE_SCHEMA_CHANGED")) == ["code", "message", "resolves_with"]
    with pytest.raises(KeyError):
        make_abstention("NOT_A_CODE")


def test_every_pick_names_what_it_added_and_the_refusal_list_has_no_duplicates():
    assert len(PICKS) >= 10 and all(len(why) > 20 for why in PICKS.values())
    assert len(REFUSAL_CODES) == len(set(REFUSAL_CODES)) == 16


def test_the_points_arithmetic_shim_follows_the_s04_bands():
    assert [strength_label(x) for x in (1, 2, 4, 8, -1, -8, 3.2, 0, None, True)] == [
        "supporting",
        "moderate",
        "strong",
        "very_strong",
        "supporting",
        "very_strong",
        None,
        None,
        None,
        None,
    ]
    assert [points_tier(x) for x in (10, 9, 6, 5, 0, -1, -6, -7, 15)] == ["P", "LP", "LP", "VUS", "VUS", "LB", "LB", "B", "P"]
    assert points_to(4) == {"LP": 2, "LB": -5} and points_to(0) == {"LP": 6, "LB": -1}
    assert p_bayes(0) == pytest.approx(0.1) and p_bayes(8) == pytest.approx((0.1 / 0.9 * 350) / (1 + 0.1 / 0.9 * 350)) and p_bayes(10) >= 0.99
    assert all(p_bayes(a) < p_bayes(a + 1) for a in range(-10, 10))
    s = summarise({"PM2": 1, "PP3": 1}, 2)
    assert s == {"base": {"PM2": 1, "PP3": 1}, "curated_points": 2, "total": 4, "tier": "VUS", "points_to": {"LP": 2, "LB": -5}}


@pytest.mark.parametrize(
    "text",
    [
        "Order testing for the mother.",
        "ORDER a panel",
        "she should be tested",
        "please arrange a visit",
        "undergo surgery",
        "schedule the draw",
        "or\u200bder it",
        "\uff4f\uff52\uff44\uff45\uff52",
        "Ordering more",
    ],
)
def test_the_needs_lint_catches_ordering_words_after_normalisation(text):
    assert needs_lint_ok(text) is False and note_ok(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "Start 5 mg daily.",
        "take 2.5 ML",
        "dose escalation",
        "Design an antisense oligonucleotide",
        "a guide RNA for the site",
        "prescribe it",
        "synthesis route",
        "CRISPR editing",
    ],
)
def test_the_note_lint_also_catches_dose_and_design_wording(text):
    assert note_ok(text) is False


def test_plain_notes_pass_and_the_lint_is_not_a_blanket_refusal():
    for text in ("Count confirmed from the cited table.", "Parentage shown by the kinship check.", "Reviewed the figure legend.", ""):
        assert note_ok(text) is True and needs_lint_ok(text) is True


def test_screen_note_names_the_reason_without_repeating_the_note():
    assert screen_note(None) is None and screen_note("Count confirmed.") is None
    assert screen_note("x" * 281) == "TOO_LONG" and screen_note(5) == "TOO_LONG"
    assert screen_note("Start 5 mg daily.") == "LINT" and screen_note("ACGT" * 6) == "LINT"
    assert screen_note("see " + "@".join(("someone", "example.org"))) == "IDENTIFIER"


def test_the_sequence_check_walks_nested_outputs_and_ignores_short_runs():
    assert has_sequence_field({"a": [{"b": "xx ACGTACGTACGT yy"}]}) is True and has_sequence_field(("ACGUACGUACGU",)) is True
    assert has_sequence_field({"a": "ACGTACGT", "b": 5, "c": None, "d": "A C G T A C G T A C G T"}) is False
    assert has_sequence_field({"ACGTACGTACGTACGT": 1}) is False  # keys are tokens by contract; values are what leak


def test_contract_errors_name_the_field_and_never_repeat_the_value():
    marker = "echo-check-value"
    for bad in (
        {"id": marker, "location_class": "intergenic", "mane_transcript": "T", "build": "GRCh38"},
        {"id": "1-5-A-C", "location_class": marker, "mane_transcript": "T", "build": "GRCh38"},
        {"id": "1-5-A-C", "location_class": "intergenic", "mane_transcript": marker + " x", "build": "GRCh38"},
        {"id": "1-5-A-C", "location_class": "intergenic", "mane_transcript": "T", "build": marker},
    ):
        with pytest.raises(ContractError) as caught:
            S03Variant.from_dict(bad)
        assert marker not in str(caught.value) and caught.value.path.startswith("variant") and caught.value.code
    with pytest.raises(ContractError):
        S03Variant.from_dict("not an object")
    assert S03Variant.from_dict({"id": "1-5-A-C", "gene": None, "location_class": "intergenic", "mane_transcript": "T", "build": "GRCh38"}).gene is None
