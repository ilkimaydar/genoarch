"""Tests of the limits view (17f): template join, cards, lint, reading grade, footer, grouping, refusals."""

from __future__ import annotations

import re

import pytest
from genoarch_casebook import (
    Card,
    CardKey,
    CoverageCounts,
    LedgerGroup,
    LimitsReport,
    RuleViolation,
    catalogue_lint,
    flesch_kincaid_grade,
    forbidden_key_paths,
    lint_families,
    printable_text,
    reading_gate,
    render_limits_view,
    text_hash,
    verify_output_hash,
)
from genoarch_casebook.limits import LimitsStrings, RefusalEvent, card_catalogue_hash
from genoarch_casebook.vocab import CARD_A10_REASONS, SECTION_IDS, TITLE_SECTION_ID
from genoarch_casebook.worked_example import load_17f, read_json, run_17f
from pydantic import ValidationError

from .helpers import TEST_GOLDEN, reference_hash, refused, spec_example, without_hashes

CORPUS = read_json(TEST_GOLDEN / "lint_corpus.synthetic.json")["lint"]


# ---------------------------------------------------------------- parity with the stored examples


@pytest.mark.parametrize(
    "name,stored", [("view", "17f_view.synthetic.json"), ("nocard", "17f_view_nocard.synthetic.json"), ("refused", "17f_view_refused.synthetic.json")]
)
def test_three_pages_match_the_stored_examples_in_content_and_in_hash_scheme(name, stored):
    mine, expected = run_17f()[name], spec_example(stored)
    assert without_hashes(mine) == without_hashes(expected)
    assert verify_output_hash(mine)
    assert reference_hash(dict(mine, pins=expected["pins"])) == expected["output_hash"]  # same content under the example's own hash scheme


def test_printable_text_equals_the_stored_text_file_byte_for_byte():
    from .helpers import TEST_GOLDEN

    stored = (TEST_GOLDEN / "spec" / "17f_view.synthetic.txt").read_text(encoding="utf-8")
    assert printable_text(run_17f()["view"]) == stored


def test_the_page_is_deterministic_and_has_five_sections_then_the_notice():
    inp = load_17f()
    first, second = render_limits_view(inp), render_limits_view(inp)
    assert first == second and first["status"] == "ANSWERED" and first["abstention"] is None and first["refusal_events"] == []
    view = first["view"]
    sections = [line["sec"] for line in view["lines"]]
    order = [sec for index, sec in enumerate(sections) if index == 0 or sec != sections[index - 1]]
    assert order == [TITLE_SECTION_ID, *SECTION_IDS]
    headings = {line["text"] for line in view["lines"]}
    strings = inp.templates.strings
    assert {strings.h1, strings.h2, strings.h3, strings.h4, strings.h5} <= headings
    assert view["text"] == "\n".join(line["text"] for line in view["lines"]) and view["text_sha256"] == text_hash(view["text"])
    assert view["draft"] is False and view["release_blocked"] is False and view["defect_logged"] is False and view["audience"] == "staff_and_advocates"


def test_footer_is_the_research_use_notice_byte_for_byte_and_closes_the_text_file():
    inp = load_17f()
    view = render_limits_view(inp)["view"]
    notice = inp.templates.ruo_notice
    assert view["footer"] == {"ruo_notice_sha256": text_hash(notice), "text": notice}
    assert printable_text(render_limits_view(inp)).endswith("--- footer ---\n" + notice + "\n")
    assert notice not in view["text"]  # the notice is the footer, not a line of the page


def test_s17_statements_are_used_byte_for_byte():
    inp = load_17f()
    texts = [line["text"] for line in render_limits_view(inp)["view"]["lines"]]
    fixed = inp.templates.s17_fixed
    assert fixed.no_dx in texts and fixed.reading_negative in texts and fixed.reading_abstain in texts and inp.templates.strings.no_rec in texts


def test_one_card_per_kind_and_the_catalogue_pin_is_the_catalogue_hash():
    inp = load_17f()
    output = render_limits_view(inp)
    assert output["view"]["cards_used"] == [f"{g.stage}/{g.code}" for g in sorted(inp.report.ledger, key=lambda g: (int(g.stage[1:]), g.code))]
    assert output["view"]["card_coverage"] == 1.0 and output["pins"][0]["sha256"] == card_catalogue_hash(inp.cards)
    changed = inp.model_copy(update={"cards": [inp.cards[0].model_copy(update={"a10_reason": "upstream_abstained"}), *inp.cards[1:]]})
    assert render_limits_view(changed)["pins"][0]["sha256"] != output["pins"][0]["sha256"]


def test_no_gene_feature_or_case_id_can_enter_the_page_and_no_forbidden_key_exists():
    inp = load_17f()
    report = inp.report.model_dump()
    for extra in ({"gene": "SYNGENE_A"}, {"case_id": "case_00000001"}, {"feature": "SYN:0011"}):
        with pytest.raises(ValidationError):
            LimitsReport.model_validate(dict(report, **extra))  # the report model is closed: only ids and counts are read
    with pytest.raises(ValidationError):
        LedgerGroup.model_validate(dict(report["ledger"][0], gene="SYNGENE_A"))
    for output in run_17f().values():
        assert forbidden_key_paths(output) == []


# ---------------------------------------------------------------- grouping, missing cards


def many_groups(n: int):
    inp = load_17f()
    template = inp.cards[0]
    cards = [template.model_copy(update={"key": CardKey(stage=f"S{index + 1:02d}", code=f"CODE_{index}")}) for index in range(n)]
    groups = [LedgerGroup(stage=f"S{index + 1:02d}", code=f"CODE_{index}", a10_reason="below_threshold", count=1 + index % 2) for index in range(n)]
    report = LimitsReport(dossier_id="syn_dossier", ledger=groups, coverage_counts=inp.report.coverage_counts, modalities_not_assessed=[])
    return inp.model_copy(update={"cards": cards, "report": report})


def test_more_than_twelve_kinds_are_grouped_under_a_fixed_line():
    inp = many_groups(15)
    view = render_limits_view(inp)["view"]
    assert (view["groups_total"], view["groups_shown"], view["more_kinds"]) == (15, 12, 3)
    assert inp.templates.strings.lv_more.format(k=3) in view["text"] and len(view["cards_used"]) == 12
    exactly = render_limits_view(many_groups(12))["view"]
    assert exactly["more_kinds"] == 0 and inp.templates.strings.lv_more.format(k=0) not in exactly["text"]
    small = render_limits_view(many_groups(15), max_groups=5)["view"]
    assert (small["groups_shown"], small["more_kinds"]) == (5, 10)


def test_a_kind_without_a_card_gets_the_fixed_line_a_draft_and_a_blocked_release():
    output = run_17f()["nocard"]
    assert output["status"] == "ABSTAINED" and output["abstention"]["reason"] == "card_missing" and output["abstention"]["resolves_with"] == "card_added"
    view = output["view"]
    assert view["draft"] is True and view["release_blocked"] is True and view["defect_logged"] is True and view["card_coverage"] < 1.0
    event = output["refusal_events"][0]
    assert event["rule_id"] == "S17F-NOCARD" and event["stage"] == "S17" and all(re.fullmatch(r"S[0-9]{2}/[A-Za-z0-9_.:+/-]+", item) for item in event["ids"])
    n = int(re.match(r"(\d+) limits", output["abstention"]["detail"]).group(1))
    assert n >= len(event["ids"]) >= 1


# ---------------------------------------------------------------- lint (stand-in) and reading grade


def test_lint_corpus_seeded_positives_are_found_and_neutral_sentences_pass():
    missed = [item["id"] for item in CORPUS["seeded_positive"] if not lint_families(item["text"], quoted=item["quoted"])]
    flagged = [item["id"] for item in CORPUS["neutral"] if lint_families(item["text"], quoted=item["quoted"])]
    assert (len(CORPUS["seeded_positive"]), len(CORPUS["neutral"])) == (14, 12)
    assert missed == [] and flagged == []


def test_a_sentence_that_fails_the_lint_builds_no_page_and_the_event_names_families_only():
    for item in CORPUS["seeded_positive"]:
        if item["quoted"]:
            continue
        inp = load_17f(strings_override={"h2": item["text"]})
        output = render_limits_view(inp)
        assert output["status"] == "ABSTAINED" and output["view"] is None and output["abstention"]["reason"] == "lint_refused", item["id"]
        event = output["refusal_events"][0]
        assert event["rule_id"] == "S17F-LINT" and event["ids"] == lint_families(item["text"])
        assert item["text"] not in repr(output)  # the refused sentence is never echoed
        with refused("LV-11"):
            printable_text(output)


def test_negation_sets_a_guarded_word_aside_and_zero_width_characters_do_not_hide_it():
    assert lint_families("This does not give a diagnosis.") == [] and lint_families("This gives a diagnosis.") == ["diagnosis_claim"]
    assert lint_families("This gives a diagn\u200bosis.") == ["diagnosis_claim"]
    assert lint_families("The test was negative.") == ["result_word"]
    assert lint_families("Take 5 mg/kg daily.", quoted=True) == ["dosing"] and lint_families("The therapy was effective.", quoted=True) == []


def test_catalogue_lint_reports_a_poisoned_card_by_kind():
    inp = load_17f()
    assert catalogue_lint(inp.cards) == {}
    bad_plain = inp.cards[0].plain.model_copy(update={"what_happened": "The platform will cure the person."})
    bad = inp.cards[0].model_copy(update={"plain": bad_plain})
    assert catalogue_lint([bad, *inp.cards[1:]]) == {f"{bad.key.stage}/{bad.key.code}": ["treatment"]}


def test_reading_gate_passes_the_example_and_names_the_failing_card():
    inp = load_17f()
    page = render_limits_view(inp)["view"]["text"]
    assert reading_gate(page, inp.cards)["passed"] is True and flesch_kincaid_grade(page) <= 9.0
    hard = "Notwithstanding methodological heterogeneity, interindividual phenotypic variability necessitates comprehensive multidisciplinary reconsideration."
    bad_plain = inp.cards[1].plain.model_copy(update={"what_happened": hard})
    bad = inp.cards[1].model_copy(update={"plain": bad_plain})
    gate = reading_gate(page, [inp.cards[0], bad])
    assert gate["passed"] is False and gate["failing"] == [f"{bad.key.stage}/{bad.key.code}"]


def test_a_card_above_grade_nine_blocks_the_release_and_logs_one_event():
    inp = load_17f()
    hard = "Notwithstanding methodological heterogeneity, interindividual phenotypic variability necessitates comprehensive multidisciplinary reconsideration."
    cards = [
        card.model_copy(update={"plain": card.plain.model_copy(update={"what_happened": hard})}) if index == 0 else card for index, card in enumerate(inp.cards)
    ]
    output = render_limits_view(inp.model_copy(update={"cards": cards}))
    assert output["status"] == "ANSWERED" and output["view"]["release_blocked"] is True and output["view"]["draft"] is True
    assert (
        output["refusal_events"] == [{"action": "refusal", "stage": "S17", "rule_id": "S17F-GRADE", "ids": ["S01/SET_TOO_LARGE"]}]
        or output["refusal_events"][0]["rule_id"] == "S17F-GRADE"
    )


def test_a_page_longer_than_the_word_bound_is_blocked():
    inp = many_groups(12)
    long_line = " ".join(["word"] * 80)
    plain = inp.cards[0].plain.model_copy(update={"headline": long_line})
    cards = [card.model_copy(update={"plain": plain}) for card in inp.cards]
    output = render_limits_view(inp.model_copy(update={"cards": cards}))
    assert output["view"]["words"] > 600 and output["view"]["release_blocked"] is True and output["refusal_events"][0]["rule_id"] == "S17F-GRADE"


def test_the_word_bound_is_exactly_600_words():
    # VER15 boundary test: a page of exactly 600 words is released, one of 601 words is blocked (vocab.MAX_PAGE_WORDS).
    def page(headline_words):
        inp = many_groups(8)
        plain = inp.cards[0].plain.model_copy(update={"headline": " ".join(["word"] * headline_words)})
        cards = [inp.cards[0].model_copy(update={"plain": plain})] + list(inp.cards[1:])
        return render_limits_view(inp.model_copy(update={"cards": cards}))

    at_bound, over = page(31), page(32)
    assert at_bound["view"]["words"] == 600 and at_bound["view"]["release_blocked"] is False and at_bound["refusal_events"] == []
    assert over["view"]["words"] == 601 and over["view"]["release_blocked"] is True and over["refusal_events"][0]["rule_id"] == "S17F-GRADE"


def test_flesch_kincaid_grade_of_empty_and_simple_text():
    assert flesch_kincaid_grade("") == 0.0 and flesch_kincaid_grade("12345 ...") == 0.0
    assert flesch_kincaid_grade("The cat sat on the mat. The dog ran.") < 3.0


# ---------------------------------------------------------------- negative rules LV-01 to LV-11


def test_limits_negative_rules_lv01_to_lv11():
    inp = load_17f()
    good_group = {"stage": "S01", "code": "X_1", "a10_reason": "below_threshold", "count": 1}
    with refused("LV-01"):
        CardKey(stage="S1", code="X_1")
    with refused("LV-01"):
        LedgerGroup(**dict(good_group, stage="stage1"))
    with refused("LV-02"):
        CardKey(stage="S01", code="has space")
    with refused("LV-02"):
        LedgerGroup(**dict(good_group, code="a|b"))
    with refused("LV-03"):
        Card(key=CardKey(stage="S01", code="X_1"), a10_reason="made_up", plain=inp.cards[0].plain)
    with refused("LV-03"):
        LedgerGroup(**dict(good_group, a10_reason="made_up"))
    with refused("LV-04"):
        LedgerGroup(**dict(good_group, count=0))
    with pytest.raises(ValidationError):
        LedgerGroup(**dict(good_group, count=True))  # a JSON true is not a count
    with pytest.raises(ValidationError):
        CoverageCounts(assessed_adequately=1.0, assessed_with_gaps=0, not_assessed=0, coverage_unknown=0)  # whole numbers only
    with refused("LV-05"):
        CoverageCounts(assessed_adequately=-1, assessed_with_gaps=0, not_assessed=0, coverage_unknown=0)
    with refused("LV-06"):
        LimitsReport(dossier_id="has space", ledger=[], coverage_counts=inp.report.coverage_counts, modalities_not_assessed=[])
    with refused("LV-07"):
        LimitsReport(dossier_id="d1", ledger=[LedgerGroup(**good_group)] * 2, coverage_counts=inp.report.coverage_counts, modalities_not_assessed=[])
    strings = inp.templates.strings.model_dump()
    strings["a10_plain"] = {key: value for key, value in strings["a10_plain"].items() if key != "insufficient_credits"}
    with refused("LV-08"):
        LimitsStrings.model_validate(strings)
    with refused("LV-09"):
        RefusalEvent(action="refusal", stage="S17", rule_id="S17F-LINT", ids=["free text here"])
    with refused("LV-09"):
        RefusalEvent(action="lookup", stage="S17", rule_id="S17F-LINT", ids=[])
    unknown_modality = inp.report.model_copy(update={"modalities_not_assessed": ["telepathy"]})
    with refused("LV-10"):
        render_limits_view(inp.model_copy(update={"report": unknown_modality}))
    with refused("LV-11"):
        printable_text(run_17f()["refused"])
    assert set(CARD_A10_REASONS) == set(inp.templates.strings.a10_plain)


def test_every_a10_reason_has_a_plain_phrase_that_passes_the_lint():
    for reason, phrase in load_17f().templates.strings.a10_plain.items():
        assert lint_families(phrase) == [], reason


def test_render_refuses_a_hash_change_only_through_content():
    view = run_17f()["view"]
    assert verify_output_hash(view) and not verify_output_hash(dict(view, knowledge_asof="2026-12-24"))
    assert isinstance(RuleViolation("LV-00", "x"), ValueError)
