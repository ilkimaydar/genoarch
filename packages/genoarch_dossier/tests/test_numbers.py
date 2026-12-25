import dataclasses
from decimal import Decimal

import pytest
from genoarch_dossier import build, numbers
from genoarch_dossier import constants as C
from genoarch_dossier.assemble import assemble_raw
from genoarch_dossier.errors import NumbersFailure

from ._helpers import raw, step_of


def written(text):
    return [(token.written, token.kind) for token in numbers.tokens_in(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("62 calibration cases", [("62", "number")]),
        ("80% interval 0.05 to 0.55", [("80%", "number"), ("0.05", "number"), ("0.55", "number")]),
        ("likelihood ratio 0.17, 80% interval", [("0.17", "number"), ("80%", "number")]),
        ("contained 73.88% (65.8 to 82.14).", [("73.88%", "number"), ("65.8", "number"), ("82.14", "number")]),
        ("interval -0.08 to 0.46", [("-0.08", "number"), ("0.46", "number")]),
        ("1,000 cells", [("1,000", "number")]),
        ("a 5-fold gain", [("5", "number")]),
        ("a 37-year-old", [("37", "number")]),
        ("range 2016-2020", [("2016", "number"), ("2020", "number")]),
        ("Fewer than two families and ten cells", [("two", "word"), ("ten", "word")]),
        ("on 2026-12-23, again", [("2026-12-23", "date")]),
        ("1e-05 units", [("1e-05", "number")]),
        ("one family", []),
        ("GRCh38 build", []),
        ("HP:0001250 and UBERON:0000955", []),
        ("c.100G>A and p.Arg123Cys", []),
        ("variant 1-1000100-G-A", []),
        ("release v2026-09-01 and rs12345678", []),
        ("sha256:" + "ab" * 32, []),
        ("run SYNTH-RUN-0001 case SYNTH-CASE-001", []),
        ("TGT_SYN_1 and CMPD_SYN_2 and IC50", []),
        ("S01 and S15", []),
    ],
)
def test_the_numbers_a_text_writes(text, expected):
    assert written(text) == expected


def test_values_compare_as_decimals_and_a_percent_is_a_number_as_written():
    allowed = {Decimal("0.17"), Decimal("80")}
    assert numbers.find_unbacked("ratio 0.170 and 80%", allowed, ()) == []
    assert [t.written for t in numbers.find_unbacked("a value of 0.8%", {Decimal("0.8") * 100}, ())] == ["0.8%"]
    assert [t.written for t in numbers.find_unbacked("a value of 80%", {Decimal("0.8")}, ())] == ["80%"]
    assert [t.written for t in numbers.find_unbacked("a ratio of -0.17", allowed, ())] == ["-0.17"]


def test_a_date_in_prose_must_be_a_date_the_input_holds():
    assert numbers.find_unbacked("on 2026-12-23", (), ["2026-12-23"]) == []
    assert [t.kind for t in numbers.find_unbacked("on 2026-12-24", (), ["2026-12-23"])] == ["date"]


def test_the_allowed_numbers_are_the_numeric_leaves_and_never_a_boolean():
    leaves = {"a": [1, 2.5, {"b": True, "c": False, "d": "7"}], "e": None}
    assert numbers.allowed_numbers(leaves) == frozenset({Decimal("1"), Decimal("2.5")})
    assert numbers.allowed_dates({"x": "2026-12-23", "y": ["2026-12-24T01:00:00Z", "no"]}) == frozenset({"2026-12-23"})


@pytest.mark.parametrize("name", ["full_reported", "abstained_ranking", "denied_stage"])
def test_every_number_in_the_prose_of_the_synthetic_dossiers_is_a_field_of_the_input(name):
    data = raw(name)
    assert numbers.check_dossier(assemble_raw(data), data) == []


def test_a_seeded_unbacked_number_fails_the_build_and_names_the_place_and_the_number():
    data = raw()
    step_of(data, "S01")["summary"] = "The ranking kept 9 diseases in the answer set."
    with pytest.raises(NumbersFailure) as caught:
        build(data)
    assert caught.value.pointer == "/sections/3/steps/0/summary" and "'9'" in str(caught.value) and caught.value.exit_code == 6


def test_a_derived_percentage_or_count_in_prose_is_refused():
    for text in ("The order is stable in 58% of cases.", "Both genes together carry 0.66 of the probability."):
        data = raw()
        step_of(data, "S01")["summary"] = text
        with pytest.raises(NumbersFailure):
            build(data)


def test_a_number_passes_when_any_numeric_field_of_the_input_holds_it():
    data = raw()
    step_of(data, "S01")["summary"] = "The leading posterior is 0.47 and a cutoff year of 2016 was used by another step."
    build(data)
    step_of(data, "S01")["summary"] = "A value of 8123 was used."
    with pytest.raises(NumbersFailure):
        build(data)
    step_of(data, "S06")["gaps"][0]["statistic"]["extra"] = 8123
    build(data)


def test_a_number_word_needs_a_numeric_field_too():
    data = raw()
    step_of(data, "S01")["summary"] = "Seven diseases remain."
    with pytest.raises(NumbersFailure):
        build(data)
    step_of(data, "S06")["gaps"][0]["statistic"]["remaining"] = 7
    build(data)


def test_an_unbacked_date_in_prose_is_refused():
    data = raw()
    step_of(data, "S01")["summary"] = "The ontology was read on 2026-11-11."
    with pytest.raises(NumbersFailure) as caught:
        build(data)
    assert "date" in str(caught.value)


def test_identifier_like_tokens_are_not_numbers_even_when_no_field_holds_them():
    data = raw()
    step_of(data, "S01")["summary"] = "The variant 9-8765432-A-T in HP:0009999 on GRCh37 was read."
    build(data)


def test_structural_fields_are_not_scanned_and_exact_fixed_texts_are_exempt():
    dossier = assemble_raw(raw())
    data = raw()
    changed = dataclasses.replace(dossier, run=dataclasses.replace(dossier.run, run_id="RUN-99"), synthetic_label=C.RUO_NOTICE)
    assert numbers.check_dossier(changed, data) == []
    loud = dataclasses.replace(dossier, synthetic_label="Case with 12345 records.")
    assert [v.written for v in numbers.check_dossier(loud, data)] == ["12345"]


def test_prose_fields_of_every_kind_are_scanned():
    pointers = {item.pointer for item in numbers.iter_text(assemble_raw(raw())) if item.kind == "prose"}
    for needle in ("/synthetic_label", "/ai_use", "/sharing_note", "/ruo_notice", "/sections/0/limits/0", "/sections/0/status_note"):
        assert needle in pointers
    assert any(p.endswith("/summary") for p in pointers) and any(p.endswith("/detail") for p in pointers) and any(p.endswith("/note") for p in pointers)
    assert any(p.endswith("/value") for p in pointers) and any(p.endswith("/label") for p in pointers) and any("/resolves_with/" in p for p in pointers)
