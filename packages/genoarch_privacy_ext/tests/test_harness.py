"""F3-13: the recall harness (AT-1, AT-2, AT-3, language abstention, chunk boundary). Every text is invented by the generators."""

from __future__ import annotations

import pytest
from genoarch_privacy import EMPTY_TABLE, generate_notes, make_context, synthetic_label_table
from genoarch_privacy_ext import harness

from ._helpers import request

STEP_OFFSETS = range(-40, 6, 5)


@pytest.fixture(scope="module")
def ctx():
    return make_context(table=synthetic_label_table())


@pytest.fixture(scope="module")
def notes():
    return generate_notes()


def test_bound_reproduces_the_two_numbers_the_specification_quotes():
    assert harness.bound(299, 299)["lower_bound_95"] == pytest.approx(0.990, abs=5e-4)
    assert harness.bound(59, 59)["lower_bound_95"] == pytest.approx(0.950, abs=5e-4)
    assert harness.bound(0, 0)["lower_bound_95"] is None


def test_each_pattern_class_has_at_least_299_spans_and_a_lower_bound_at_the_floor(ctx):
    result = harness.pattern_class_recall(ctx)
    assert tuple(result) == harness.PATTERN_CLASSES
    for name, row in result.items():
        assert row["n"] >= harness.PER_CLASS, name
        assert row["lower_bound_95"] >= harness.FLOOR_PATTERN, (name, row)


def test_a_detector_that_removes_nothing_fails_the_pattern_floor():
    """The harness can fail: with every detector list empty the recall of the same cases is not at the floor."""
    blind = make_context(table=EMPTY_TABLE)
    cases = harness.pattern_class_cases(20)
    flags = harness.removed_flags([(f"c{i}", "plain words only " * 3, [(0, 5)]) for i, _ in enumerate(cases)], blind)
    assert not any(flag[0] for flag in flags)
    assert harness.bound(0, len(flags))["lower_bound_95"] == 0.0


def test_pattern_cases_are_deterministic_and_carry_no_at_sign_in_the_source():
    one, two = harness.pattern_class_cases(5), harness.pattern_class_cases(5)
    assert [c.text for c in one] == [c.text for c in two]
    assert {c.cls for c in one} == set(harness.PATTERN_CLASSES)
    assert all(c.text[c.start : c.end] for c in one)


def test_ocr_noise_keeps_the_length_and_is_deterministic_and_rate_zero_is_the_identity():
    text = "Seen on 2026-03-14 at Block 5B by Dr SOLB. Phone 0100 1010."
    assert len(harness.ocr_noise(text, 0.5)) == len(text)
    assert harness.ocr_noise(text, 0.5) == harness.ocr_noise(text, 0.5)
    assert harness.ocr_noise(text, 0.5) != text
    assert harness.ocr_noise(text, 0.0) == text
    assert harness.ocr_noise(text, 0.5, index=1) != harness.ocr_noise(text, 0.5, index=2)


def test_noisy_notes_keep_the_true_offsets(notes):
    noisy = harness.noisy_notes(notes[:30])
    assert [len(n.text) for n in noisy] == [len(n.text) for n in notes[:30]]
    assert [n.truth for n in noisy] == [n.truth for n in notes[:30]]


def test_name_groups_report_n_removed_and_a_bound_for_names_places_and_organisations(ctx, notes):
    result = harness.name_group_recall(notes[:400], ctx)  # a slice keeps the test short; the gate report uses all notes
    assert set(result) == {"names", "places", "orgs"}
    for group in result.values():
        assert group["n"] >= harness.NAME_FLOOR_N
        assert 0 <= group["removed"] <= group["n"]
        assert group["lower_bound_95"] <= group["recall"]


def test_the_floor_check_says_none_for_an_empty_group_and_compares_the_bound_otherwise():
    assert harness.at_least_known_floor({"lower_bound_95": None}, 0.95) is None
    assert harness.at_least_known_floor({"lower_bound_95": 0.96}, 0.95) is True
    assert harness.at_least_known_floor({"lower_bound_95": 0.94}, 0.95) is False


def test_text_in_another_language_or_with_look_alike_letters_abstains_and_carries_no_text(ctx, notes):
    texts = [n.text for n in notes if n.stratum == "standard"][:4]
    result = harness.language_abstention(
        texts, lambda body, lang: request(body, step="E3", payload="text") | {"texts": [{"id": "note_1", "lang": lang, "text": body}]}, ctx
    )
    assert result["requests"] == len(texts) * (len(harness.LANGUAGE_TAGS) + 1)
    assert result["blocked_without_text"] == result["requests"]


def test_eponym_guard_keeps_every_syndrome_and_gene_name_and_removes_the_surnames_after_a_name_context(ctx):
    cases = harness.eponym_cases(synthetic_label_table())
    result = harness.eponym_guard_check(cases, ctx)
    assert result["notes"] == 200
    assert result["kept_spans"] == 400
    assert result["kept_spans_altered"] == 0
    assert result["context_surnames"] == 100
    assert result["context_surnames_removed"] == result["context_surnames"]


def test_the_eponym_check_can_fail_when_the_guard_table_is_empty():
    """Negative control: the same notes against a context with no label table alter the names the guard should keep."""
    cases = harness.eponym_cases(synthetic_label_table())
    blind = harness.eponym_guard_check(cases, make_context(table=EMPTY_TABLE))
    assert blind["kept_spans_altered"] > 0


def test_a_table_without_the_heads_gives_no_eponym_notes():
    assert harness.eponym_cases(EMPTY_TABLE) == []


def test_chunk_boundary_text_with_spaces_finds_the_address_whole_at_every_position(ctx):
    result = harness.chunk_boundary_check(ctx, offsets=STEP_OFFSETS)  # every fifth position keeps the test short; the default tries all 46
    assert result["size"] == 20000
    assert result["positions"] == len(STEP_OFFSETS)
    assert result["found_whole"] == result["positions"]
    assert result["blocked_before_scanning"] is False


def test_chunk_boundary_unbroken_text_can_split_an_address_but_assess_refuses_that_text_first(ctx):
    """A limit to report: the chunker has no overlap, so one unbroken run can cut an address; the language check refuses such text before any scan."""
    result = harness.chunk_boundary_check(ctx, spaced=False, offsets=STEP_OFFSETS)
    assert result["found_whole"] < result["positions"]
    assert result["blocked_before_scanning"] is True
