"""Tests for the age to HPO onset class helper. Ages and gestational ages here are invented examples; nothing is a real record."""
import json
from fractions import Fraction

import pytest
from genoarch_intake import onset
from genoarch_intake.onset import (
    DEFAULT_TABLE_PATH,
    MAX_AGE_YEARS,
    OnsetInputError,
    OnsetResolution,
    classify_age,
    classify_gestational_age,
    compile_onset_table,
    default_onset_table,
    format_scan,
    gestational_age_days,
    main,
    not_yet_expected,
    parse_iso8601_duration,
    resolve_onset,
    scan_store,
    window_opens_at_days,
)
from genoarch_intake.table import TableError
from pydantic import ValidationError

TABLE = default_onset_table()
TEXT = DEFAULT_TABLE_PATH.read_text(encoding="utf-8")
YEAR = Fraction(36525, 100)

EXPECTED_CLASSES = {
    "HP:0003577": "Congenital onset", "HP:0003623": "Neonatal onset", "HP:0410280": "Pediatric onset", "HP:0003593": "Infantile onset",
    "HP:0011463": "Childhood onset", "HP:0003621": "Juvenile onset", "HP:0003581": "Adult onset", "HP:0011462": "Young adult onset",
    "HP:0025708": "Early young adult onset", "HP:0025709": "Intermediate young adult onset", "HP:0025710": "Late young adult onset",
    "HP:0003596": "Middle age onset", "HP:0003584": "Late onset", "HP:0030674": "Antenatal onset", "HP:0011460": "Embryonal onset",
    "HP:0011461": "Fetal onset", "HP:0034199": "Late first trimester onset", "HP:0034198": "Second trimester onset", "HP:0034197": "Third trimester onset",
    "HP:4000040": "Puerpural onset", "HP:6000314": "Perimenopausal onset", "HP:6000315": "Postmenopausal onset",
}


# ---- the table ------------------------------------------------------------------------------------------------------------------
def test_table_has_the_22_hpo_onset_classes():
    assert {c.id: c.label for c in TABLE.classes} == EXPECTED_CLASSES
    assert len(TABLE.classes) == 22 and TABLE.root == "HP:0003674"


def test_every_parent_is_in_the_table_or_the_root():
    known = set(EXPECTED_CLASSES) | {"HP:0003674"}
    assert all(set(c.parents) <= known for c in TABLE.classes)


def test_domains():
    by_domain = {}
    for c in TABLE.classes:
        by_domain.setdefault(c.domain, []).append(c.id)
    assert sorted(by_domain) == ["event", "gestational", "postnatal"]
    assert sorted(by_domain["event"]) == ["HP:4000040", "HP:6000314", "HP:6000315"]
    assert len(by_domain["gestational"]) == 6 and len(by_domain["postnatal"]) == 13


def test_event_classes_have_no_window():
    for c in TABLE.classes:
        assert (c.domain == "event") == (c.lower is None and c.upper is None)
        assert not (c.domain == "event" and c.contains(Fraction(1000)))


def test_basis_split_and_every_pick_is_listed_as_unverified():
    assert sorted(c.basis for c in TABLE.classes).count("pick") == 11 and sorted(c.basis for c in TABLE.classes).count("definition") == 11
    assert any("inclusive or exclusive" in text for text in TABLE.unverified)
    assert any("2026-09-01" in text for text in TABLE.unverified)


def test_sources_are_named_and_dated():
    assert any("2026-12-09" in text for text in TABLE.sources) and any("2026-06-23" in text for text in TABLE.sources)


def test_units_are_the_documented_picks():
    assert TABLE.unit_days == {"day": 1, "week": 7, "month": YEAR / 12, "year": YEAR}


def test_digest_is_stable():
    assert TABLE.digest == compile_onset_table(TEXT).digest and TABLE.digest.startswith("sha256:") and len(TABLE.digest) == 71


def test_definition_windows():
    assert (TABLE.get("HP:0003581").lower, TABLE.get("HP:0003581").lower_inclusive) == (16 * YEAR, True)
    assert (TABLE.get("HP:0003584").lower, TABLE.get("HP:0003584").lower_inclusive) == (60 * YEAR, False)
    assert TABLE.get("HP:0034199").lower == 77 and TABLE.get("HP:0034199").upper == 97 and TABLE.get("HP:0034199").upper_inclusive
    assert TABLE.get("HP:0034198").lower == 98 and TABLE.get("HP:0034198").upper == 195
    assert TABLE.get("HP:0034197").lower == 196 and TABLE.get("HP:0034197").upper is None
    assert (TABLE.get("HP:0025708").lower, TABLE.get("HP:0025708").upper) == (16 * YEAR, 19 * YEAR)
    assert (TABLE.get("HP:0025710").lower, TABLE.get("HP:0025710").upper) == (25 * YEAR, 40 * YEAR)


def test_ancestors_and_children():
    assert TABLE.ancestors("HP:0025710") == {"HP:0011462", "HP:0003581", "HP:0003674"}
    assert {c.id for c in TABLE.children("HP:0410280")} == {"HP:0003593", "HP:0011463", "HP:0003621"}
    assert TABLE.ancestors("HP:9999999") == frozenset()


def test_table_text_has_no_address_or_link():
    assert "@" not in TEXT and "http" not in TEXT


# ---- reading durations ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, days",
    [
        ("P0D", 0), ("P1D", 1), ("P28D", 28), ("P4W", 28), ("PT24H", 1), ("PT12H", Fraction(1, 2)), ("PT1M", Fraction(1, 1440)), ("PT30S", Fraction(1, 2880)),
        ("P1Y", YEAR), ("P12M", YEAR), ("P1M", YEAR / 12), ("P1Y2M3D", YEAR + 2 * YEAR / 12 + 3), ("P2W3D", 17), ("P1DT12H", Fraction(3, 2)),
        ("P130Y", 130 * YEAR), ("P0Y", 0), ("P000003D", 3),
    ],
)
def test_parse_duration(text, days):
    assert parse_iso8601_duration(text) == Fraction(days)


@pytest.mark.parametrize(
    "text",
    ["", "P", "PT", "P1Y2", "p1y", "1Y", "-P1Y", "+P1Y", "P1.5Y", "P1,5Y", "P1Y1Y", "P1D1Y", "P1DT", "PT1H2", "P1Y ", " P1Y", "P1Y\n", "P1Y2M3D4", "PY",
     "P1S", "P1H", "T1H",
     "P9999999Y", "P" + "1" * 60 + "D", None, 5, 1.5, b"P1Y", ["P1Y"], True],
)
def test_parse_duration_not_parseable(text):
    with pytest.raises(OnsetInputError) as caught:
        parse_iso8601_duration(text)
    assert caught.value.reason == "AGE_NOT_PARSEABLE"
    assert str(caught.value) == "AGE_NOT_PARSEABLE"


@pytest.mark.parametrize("text", ["P131Y", "P130Y1D", "P1560M1D", "P47500D", "P100000D"])
def test_parse_duration_out_of_range(text):
    with pytest.raises(OnsetInputError) as caught:
        parse_iso8601_duration(text)
    assert caught.value.reason == "AGE_OUT_OF_RANGE"


def test_max_age_is_130_years():
    assert MAX_AGE_YEARS == 130
    assert parse_iso8601_duration("P130Y") == 130 * YEAR


@pytest.mark.parametrize(
    "weeks, days, total",
    [(0, 0, 0), (8, 0, 56), (10, 6, 76), (11, 0, 77), (13, 6, 97), (14, 0, 98), (27, 6, 195), (28, 0, 196), (40, 0, 280), (45, 6, 321)],
)
def test_gestational_days(weeks, days, total):
    assert gestational_age_days(weeks, days) == total


@pytest.mark.parametrize(
    "weeks, days", [(46, 0), (-1, 0), (10, 7), (10, -1), (True, 0), (10, False), (10.0, 0), ("10", 0), (None, 0), (10, None), (10, 1.0), ([10], 0)]
)
def test_gestational_days_invalid(weeks, days):
    with pytest.raises(OnsetInputError) as caught:
        gestational_age_days(weeks, days)
    assert caught.value.reason == "GESTATIONAL_AGE_INVALID"


# ---- classifying an age after birth ---------------------------------------------------------------------------------------------
AGE_CASES = [
    ("P0D", "HP:0003577", ["ON_BOUNDARY"]), ("PT6H", "HP:0003623", []), ("P1D", "HP:0003623", []), ("P27D", "HP:0003623", []),
    ("P28D", "HP:0003593", ["ON_BOUNDARY"]), ("P4W", "HP:0003593", ["ON_BOUNDARY"]), ("P1M", "HP:0003593", []), ("P11M", "HP:0003593", []),
    ("P12M", "HP:0011463", ["ON_BOUNDARY"]), ("P1Y", "HP:0011463", ["ON_BOUNDARY"]), ("P4Y11M", "HP:0011463", []), ("P5Y", "HP:0003621", ["ON_BOUNDARY"]),
    ("P10Y", "HP:0003621", []), ("P15Y", "HP:0003621", ["ON_BOUNDARY"]), ("P15Y6M", "HP:0410280", ["NO_NAMED_CHILD_COVERS"]),
    ("P15Y11M", "HP:0410280", ["NO_NAMED_CHILD_COVERS"]), ("P16Y", "HP:0025708", ["ON_BOUNDARY"]), ("P18Y", "HP:0025708", []),
    ("P19Y", "HP:0025709", ["ON_BOUNDARY"]), ("P24Y", "HP:0025709", []), ("P25Y", "HP:0025710", ["ON_BOUNDARY"]), ("P39Y", "HP:0025710", []),
    ("P40Y", "HP:0003596", ["ON_BOUNDARY"]), ("P59Y", "HP:0003596", []), ("P60Y", "HP:0003596", ["ON_BOUNDARY"]), ("P60Y1D", "HP:0003584", []),
    ("P61Y", "HP:0003584", []), ("P100Y", "HP:0003584", []),
]


@pytest.mark.parametrize("text, class_id, flags", AGE_CASES)
def test_classify_age(text, class_id, flags):
    result = classify_age(text)
    assert result.status == "CLASSIFIED" and result.kind == "AGE"
    assert result.class_id == class_id and result.flags == flags
    assert result.label == EXPECTED_CLASSES[class_id]


def test_classified_result_lists_every_covering_class():
    result = classify_age("P30Y")
    assert result.class_id == "HP:0025710"
    assert result.covering == ["HP:0003581", "HP:0011462", "HP:0025710"]
    assert result.age_days == str(Fraction(30 * 36525, 100).numerator) + "/" + str(Fraction(30 * 36525, 100).denominator)


def test_age_days_text_for_a_whole_number():
    assert classify_age("P10D").age_days == "10"


def test_basis_of_the_chosen_class_is_reported():
    assert classify_age("P70Y").basis == "definition"
    assert classify_age("P2Y").basis == "pick"


def test_age_at_birth_goes_to_congenital_not_neonatal():
    result = classify_age("P0D")
    assert result.class_id == "HP:0003577" and result.covering == ["HP:0003577", "HP:0003623"]


@pytest.mark.parametrize("text, reason", [("P1Y2", "AGE_NOT_PARSEABLE"), ("", "AGE_NOT_PARSEABLE"), (None, "AGE_NOT_PARSEABLE"), ("P200Y", "AGE_OUT_OF_RANGE")])
def test_classify_age_unreadable(text, reason):
    result = classify_age(text)
    assert result.status == "NOT_CLASSIFIABLE" and result.reason == reason and result.class_id is None and result.covering == []


def test_equal_ages_in_different_units_give_the_same_class():
    assert classify_age("P12M").class_id == classify_age("P1Y").class_id
    assert classify_age("P4W").class_id == classify_age("P28D").class_id
    assert classify_age("PT24H").class_id == classify_age("P1D").class_id


def test_a_postnatal_age_never_gives_a_gestational_or_event_class():
    for text in ("P0D", "P1D", "P1Y", "P30Y", "P90Y"):
        assert TABLE.get(classify_age(text).class_id).domain == "postnatal"


# ---- classifying a gestational age ---------------------------------------------------------------------------------------------
GESTATIONAL_CASES = [
    (0, 0, "HP:0011460", ["ON_BOUNDARY"]), (8, 0, "HP:0011460", []), (10, 0, "HP:0011460", ["ON_BOUNDARY"]), (10, 1, "HP:0011461", ["NO_NAMED_CHILD_COVERS"]),
    (10, 6, "HP:0011461", ["NO_NAMED_CHILD_COVERS"]), (11, 0, "HP:0034199", ["ON_BOUNDARY"]), (12, 3, "HP:0034199", []), (13, 6, "HP:0034199", ["ON_BOUNDARY"]),
    (14, 0, "HP:0034198", ["ON_BOUNDARY"]), (20, 2, "HP:0034198", []), (27, 6, "HP:0034198", ["ON_BOUNDARY"]), (28, 0, "HP:0034197", ["ON_BOUNDARY"]),
    (36, 5, "HP:0034197", []), (40, 0, "HP:0034197", []), (45, 6, "HP:0034197", []),
]


@pytest.mark.parametrize("weeks, days, class_id, flags", GESTATIONAL_CASES)
def test_classify_gestational_age(weeks, days, class_id, flags):
    result = classify_gestational_age(weeks, days)
    assert result.status == "CLASSIFIED" and result.kind == "GESTATIONAL_AGE"
    assert result.class_id == class_id and result.flags == flags
    assert TABLE.get(result.class_id).domain == "gestational"


def test_gestational_covering_includes_antenatal_and_fetal():
    result = classify_gestational_age(20, 0)
    assert result.covering == ["HP:0011461", "HP:0030674", "HP:0034198"]


def test_gestational_days_default_to_zero():
    assert classify_gestational_age(12).class_id == "HP:0034199"


@pytest.mark.parametrize("weeks, days", [(46, 0), (10, 7), (-1, 0), (None, 0), (True, 0), ("12", 0)])
def test_classify_gestational_age_invalid(weeks, days):
    result = classify_gestational_age(weeks, days)
    assert result.status == "NOT_CLASSIFIABLE" and result.reason == "GESTATIONAL_AGE_INVALID"


# ---- Phenopacket time elements ------------------------------------------------------------------------------------------------
def test_resolve_ontology_class_is_passed_through():
    result = resolve_onset({"ontologyClass": {"id": "HP:0003593", "label": "free text is ignored"}})
    assert result.kind == "ONTOLOGY_CLASS" and result.status == "PASSED_THROUGH" and result.class_id == "HP:0003593"
    assert result.label == "Infantile onset" and result.flags == []


def test_resolve_ontology_class_that_is_not_an_onset_class():
    result = resolve_onset({"ontologyClass": {"id": "HP:0001250"}})
    assert result.status == "PASSED_THROUGH" and result.class_id == "HP:0001250" and result.flags == ["ID_NOT_AN_ONSET_CLASS"] and result.label is None


@pytest.mark.parametrize("value", [{"id": "seizure"}, {"id": 5}, {"label": "x"}, {}, "HP:0003593", None, {"id": "HP:123"}, {"id": "HP:0003593 "}])
def test_resolve_ontology_class_without_a_usable_id(value):
    result = resolve_onset({"ontologyClass": value})
    assert result.status == "NOT_CLASSIFIABLE" and result.reason == "ID_NOT_AN_HPO_ID"


def test_resolve_age_and_gestational_age():
    assert resolve_onset({"age": {"iso8601duration": "P3M"}}).class_id == "HP:0003593"
    assert resolve_onset({"gestationalAge": {"weeks": 12, "days": 3}}).class_id == "HP:0034199"
    assert resolve_onset({"gestationalAge": {"weeks": 12}}).class_id == "HP:0034199"


@pytest.mark.parametrize("value", [None, {}])
def test_resolve_no_onset(value):
    result = resolve_onset(value)
    assert result.kind == "NONE" and result.status == "NOT_CLASSIFIABLE" and result.reason == "NO_ONSET"


@pytest.mark.parametrize(
    "value",
    [{"ageRange": {"start": {"iso8601duration": "P1Y"}, "end": {"iso8601duration": "P3Y"}}}, {"timestamp": "2020-01-01T00:00:00Z"}, {"interval": {}}, [],
     "P1Y", 5,
     {"age": {"iso8601duration": "P1Y"}, "gestationalAge": {"weeks": 12}}],
)
def test_resolve_unsupported_forms(value):
    result = resolve_onset(value)
    assert result.kind == "UNSUPPORTED" and result.reason == "UNSUPPORTED_TIME_ELEMENT"


@pytest.mark.parametrize("value", [{"age": "P1Y"}, {"age": {}}, {"age": {"iso8601duration": 5}}, {"age": None}])
def test_resolve_age_without_a_usable_duration(value):
    result = resolve_onset(value)
    assert result.kind == "AGE" and result.reason == "AGE_NOT_PARSEABLE"


@pytest.mark.parametrize("value", [{"gestationalAge": 12}, {"gestationalAge": {"weeks": "12"}}, {"gestationalAge": {"days": 3}}, {"gestationalAge": None}])
def test_resolve_gestational_age_without_usable_parts(value):
    result = resolve_onset(value)
    assert result.kind == "GESTATIONAL_AGE" and result.reason == "GESTATIONAL_AGE_INVALID"


def test_a_bad_value_is_not_echoed():
    marker = "ZQX not an age"
    for value in ({"age": {"iso8601duration": marker}}, {"ontologyClass": {"id": marker}}, {marker: 1}):
        assert marker not in resolve_onset(value).model_dump_json()


def test_resolution_is_frozen_and_strict():
    result = classify_age("P1Y")
    with pytest.raises(ValidationError):
        result.class_id = "HP:0003593"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        OnsetResolution(kind="AGE", status="CLASSIFIED", extra_field=1)  # type: ignore[call-arg]


# ---- comparing a window with an age --------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "class_id, days, expected",
    [
        ("HP:0003581", 5 * YEAR, True), ("HP:0003581", 16 * YEAR - 1, True), ("HP:0003581", 16 * YEAR, False), ("HP:0003581", 40 * YEAR, False),
        ("HP:0003584", 60 * YEAR, True), ("HP:0003584", 60 * YEAR + 1, False), ("HP:0003593", 10, True), ("HP:0003593", 28, False),
        ("HP:0003577", 0, False), ("HP:0003623", 0, False), ("HP:0034197", 100, False), ("HP:0030674", 0, False),
        ("HP:4000040", 100, None), ("HP:6000315", 40 * YEAR, None), ("HP:9999999", 5, None), ("HP:0003581", -1, None),
    ],
)
def test_not_yet_expected(class_id, days, expected):
    assert not_yet_expected(class_id, days) is expected


def test_window_opens_at_days():
    assert window_opens_at_days("HP:0003581") == 16 * YEAR
    assert window_opens_at_days("HP:0003593") == 28
    assert window_opens_at_days("HP:0034197") is None and window_opens_at_days("HP:6000314") is None and window_opens_at_days("HP:9999999") is None


# ---- the table loader refuses a bad table ------------------------------------------------------------------------------------
def broken(old, new, count=1):
    assert old in TEXT, old
    return TEXT.replace(old, new, count)


def problems_of(text):
    with pytest.raises(TableError) as caught:
        compile_onset_table(text)
    return caught.value.problems


def test_loader_refuses_duplicate_ids():
    assert any("duplicate id" in p for p in problems_of(broken("id: HP:0003623", "id: HP:0003577")))


def test_loader_refuses_duplicate_labels():
    assert any("duplicate label" in p for p in problems_of(broken("label: Neonatal onset", "label: Congenital onset")))


def test_loader_refuses_an_unknown_parent():
    assert any("is not in the table" in p for p in problems_of(broken("parents: [HP:0410280]", "parents: [HP:0999999]")))


def test_loader_refuses_a_self_parent_and_a_cycle():
    head = "id: HP:0003593\n    label: Infantile onset\n    parents: "
    assert any("own parent" in p for p in problems_of(broken(head + "[HP:0410280]", head + "[HP:0003593]")))
    head = "id: HP:0410280\n    label: Pediatric onset\n    parents: "
    cyc = broken(head + "[HP:0003674]", head + "[HP:0003593]")
    assert any("cycle" in p for p in problems_of(cyc))


def test_loader_refuses_a_window_on_an_event_class():
    text = broken("id: HP:4000040\n    label: Puerpural onset\n    parents: [HP:0003674]\n    domain: event\n    lower: null",
                  "id: HP:4000040\n    label: Puerpural onset\n    parents: [HP:0003674]\n    domain: event\n    lower: {value: 1, unit: day, inclusive: true}")
    assert any("no age window" in p for p in problems_of(text))


def test_loader_refuses_an_age_class_without_a_lower_limit():
    text = broken("    lower: {value: 16, unit: year, inclusive: true}\n    upper: null\n    basis: definition\n    note: \"Age 16 years or later.\"",
                  "    lower: null\n    upper: null\n    basis: definition\n    note: \"Age 16 years or later.\"")
    assert any("needs a lower limit" in p for p in problems_of(text))


def test_loader_refuses_a_reversed_window():
    text = broken("upper: {value: 28, unit: day, inclusive: false}", "upper: {value: 0, unit: day, inclusive: false}")
    assert any("empty or reversed" in p for p in problems_of(text))


def test_loader_refuses_months_in_a_gestational_window():
    text = broken("upper: {value: 10, unit: week, inclusive: true}", "upper: {value: 3, unit: month, inclusive: true}")
    assert any("days or weeks" in p for p in problems_of(text))


def test_loader_refuses_missing_units():
    assert any("units" in p for p in problems_of(broken("  month: \"36525/1200\"\n", "")))


def test_loader_refuses_extra_keys_and_a_wrong_format():
    assert problems_of(broken("profile: hpo-onset-classes", "profile: hpo-onset-classes\nsurprise: 1"))
    assert problems_of(broken("format: genoarch-onset-class-table/1", "format: other/1"))


def test_loader_refuses_a_duplicate_yaml_key_and_bad_yaml():
    assert problems_of(broken("root: HP:0003674", "root: HP:0003674\nroot: HP:0003674"))
    assert problems_of("classes: [unclosed")


def test_loader_refuses_a_bad_unit_number():
    assert any("not a number" in p for p in problems_of(broken('month: "36525/1200"', 'month: "abc"')))


def test_loader_shape_problems_name_fields_not_values():
    text = broken("basis: definition\n    note: \"Age 16 years or later.\"", "basis: ZQX-secret\n    note: \"Age 16 years or later.\"")
    assert all("ZQX-secret" not in p for p in problems_of(text))


def test_default_table_is_cached():
    assert default_onset_table() is default_onset_table()


# ---- the store scan (synthetic folder) ----------------------------------------------------------------------------------------
def write(folder, name, doc):
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(doc), encoding="utf-8")


def test_scan_store_counts_every_form(tmp_path):
    write(tmp_path, "g1/a.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P3M"}}}]})
    write(tmp_path, "g1/b.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P1Y"}}}]})
    write(tmp_path, "g1/c.json", {"diseases": [{"onset": {"gestationalAge": {"weeks": 20, "days": 1}}}]})
    write(tmp_path, "g2/d.json", {"diseases": [{"onset": {"ontologyClass": {"id": "HP:0003577"}}}, {"onset": {"ontologyClass": {"id": "HP:0001250"}}}]})
    write(tmp_path, "g2/e.json", {"diseases": [{}]})
    write(tmp_path, "g2/f.json", {"diseases": [{"onset": {"age": {"iso8601duration": "bad"}}}]})
    write(tmp_path, "g2/g.json", {"diseases": [{"onset": {"timestamp": "2020-01-01T00:00:00Z"}}]})
    (tmp_path / "g2" / "h.json").write_text("{not json", encoding="utf-8")
    write(tmp_path, "top.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P1D"}}}]})  # not at the */*.json depth
    scan = scan_store(tmp_path)
    assert scan.files == 8 and scan.unreadable == 1 and scan.diseases == 8
    assert scan.kinds == {"age": 3, "gestationalAge": 1, "none": 1, "ontologyClass": 2, "unsupported": 1}
    assert (scan.age_classified, scan.age_not_classifiable) == (2, 1)
    assert (scan.gestational_classified, scan.gestational_not_classifiable) == (1, 0)
    assert (scan.ontology_in_table, scan.ontology_not_in_table) == (1, 1)
    assert scan.by_class == {"HP:0003593": 1, "HP:0011463": 1, "HP:0034198": 1}
    assert scan.flags == {"ON_BOUNDARY": 1} and scan.reasons == {"AGE_NOT_PARSEABLE": 1}


def test_scan_store_limit_and_empty(tmp_path):
    assert scan_store(tmp_path).files == 0
    for n in range(5):
        write(tmp_path, f"g/{n}.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P2Y"}}}]})
    assert scan_store(tmp_path, limit=3).files == 3 and scan_store(tmp_path).files == 5


def test_scan_store_tolerates_odd_documents(tmp_path):
    write(tmp_path, "g/a.json", [1, 2])
    write(tmp_path, "g/b.json", {"diseases": "x"})
    write(tmp_path, "g/c.json", {"diseases": [5, None, {"onset": "x"}]})
    scan = scan_store(tmp_path)
    assert scan.files == 3 and scan.diseases == 3 and scan.kinds == {"none": 2, "unsupported": 1}


def test_scan_store_does_not_write_anything(tmp_path):
    write(tmp_path, "g/a.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P2Y"}}}]})
    before = sorted(p.name for p in tmp_path.rglob("*"))
    scan_store(tmp_path)
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


def test_format_scan_and_main(tmp_path, capsys):
    write(tmp_path, "g/a.json", {"diseases": [{"onset": {"age": {"iso8601duration": "P2Y"}}}]})
    text = format_scan(scan_store(tmp_path))
    assert text.startswith("files read: 1 (unreadable: 0)\ndisease records: 1\n") and "age=1" in text and text.endswith("\n")
    assert main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == text
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err


def test_module_reads_no_environment_variable():
    source = (onset.__file__ or "")
    text = open(source, encoding="utf-8").read()
    assert "os.environ" not in text and "getenv" not in text
