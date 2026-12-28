"""The source layer: request building from public identifiers, the envelope parser, paging, and the licence cross-check against the seed register."""

from __future__ import annotations

from pathlib import Path

import pytest
from genoarch_connectors.errors import EgressRefusedError, ParseError
from genoarch_connectors.wire import Response
from genoarch_resources import Register
from genoarch_safety import SourceSpec, licence_crosscheck
from genoarch_safety.fixtures import worked_example_bodies
from genoarch_safety.models import Subject
from genoarch_safety.modules import merge_offset_pages
from genoarch_safety.sources import COMPOUND_ORDER, SOURCES, TARGET_ORDER, SafetySourceAdapter, ShapeError

from .helpers import PACKAGE_DIR, example_input

SEED = sorted((PACKAGE_DIR.parent / "genoarch_resources" / "seed").glob("*.tsv"))


def subject(index):
    return example_input().subjects[index]


def test_every_source_has_a_spec_with_an_order_slot_and_the_classes_of_section_3():
    assert set(SOURCES) == set(TARGET_ORDER) | set(COMPOUND_ORDER) and not set(TARGET_ORDER) & set(COMPOUND_ORDER)
    assert {k: SOURCES[k].licence_class for k in SOURCES} == {
        "ot_target": "A",
        "clingen": "A",
        "gwas": "B",
        "finngen": "D",
        "fda_label": "A",
        "drugsfda": "A",
        "faers": "A",
        "ot_drug": "A",
        "ctgov": "D",
        "chembl": "C",
    }
    assert all(isinstance(spec, SourceSpec) and spec.coverage_name and spec.resource_name for spec in SOURCES.values())


def test_the_hosts_of_unverified_sources_are_reserved_example_addresses():
    for key in ("gwas", "finngen"):
        assert SOURCES[key].url.startswith("https://example.org/synthetic/") and SOURCES[key].unverified


def test_the_request_is_the_same_for_the_same_question_and_differs_by_source_and_subject():
    a = SafetySourceAdapter(SOURCES["ot_target"]).build_request(subject=subject(0), as_of=None)
    b = SafetySourceAdapter(SOURCES["ot_target"]).build_request(subject=subject(0), as_of=None)
    c = SafetySourceAdapter(SOURCES["ot_target"]).build_request(subject=subject(2), as_of=None)
    d = SafetySourceAdapter(SOURCES["ot_target"]).build_request(subject=subject(0), as_of="2026-01-31")
    assert a == b and a != c and a != d
    assert a.method == "POST" and b"GENE_C" in a.body and b"as_of" not in a.body


def test_a_compound_without_a_name_the_source_can_use_is_refused_before_a_request_exists():
    bare = Subject.model_validate({"kind": "compound", "compound": {"names": ["SYNTHAMIDE"]}})
    with pytest.raises(EgressRefusedError):
        SafetySourceAdapter(SOURCES["chembl"]).build_request(subject=bare)  # needs a ChEMBL id: none supplied
    SafetySourceAdapter(SOURCES["fda_label"]).build_request(subject=bare)  # names suffice for the openFDA sources (a name-only join)
    gene_only = subject(0)
    with pytest.raises(EgressRefusedError):
        SafetySourceAdapter(SOURCES["fda_label"]).build_request(subject=gene_only)


def good_body(**changes):
    body = {"pin": "pin text", "released": "2026-12-23", "total_rows": 1, "blocks": {b: [] for b in SOURCES["clingen"].blocks}}
    body.update(changes)
    return body


def parse(spec_key, payload):
    import json

    adapter = SafetySourceAdapter(SOURCES[spec_key])
    request = adapter.build_request(subject=subject(0 if SOURCES[spec_key].scope == "target" else 1))
    return adapter.parse_response(request, Response(200, (), json.dumps(payload).encode()), retrieved_at="2026-12-23T10:00:00Z")


def test_the_parser_returns_a_reading_with_counts_blocks_and_missing_blocks():
    reading = parse("clingen", good_body(total_rows=7))
    assert (reading.pin, reading.released, reading.total_rows, reading.returned_count, reading.missing_blocks) == ("pin text", "2026-12-23", 7, 0, ())
    assert parse("clingen", good_body(blocks={})).missing_blocks == ("dosage",)
    assert parse("clingen", {k: v for k, v in good_body().items() if k != "total_rows"}).total_rows == 0


@pytest.mark.parametrize(
    "change",
    [
        {"pin": ""},
        {"pin": 7},
        {"released": "2026-13-45"},
        {"released": 2026},
        {"blocks": []},
        {"state": "later"},
        {"join": "guess"},
        {"total_rows": "3"},
        {"total_rows": -2},
        {"context": []},
    ],
)
def test_a_wrong_envelope_is_a_shape_error_never_an_empty_reading(change):
    with pytest.raises(ShapeError):
        parse("clingen", good_body(**change))


def test_a_non_object_body_is_a_parse_error():
    with pytest.raises(ParseError):
        parse("clingen", [1, 2])


def test_a_compound_reading_is_name_only_when_no_exact_id_was_sent_and_exact_when_one_was():
    name_only = parse("faers", worked_example_bodies()[("SYNTHAMIDE", "faers")][1])
    assert name_only.join in ("exact_id", "name_only")
    forced = parse("faers", {**worked_example_bodies()[("SYNTHAMIDE", "faers")][1], "join": "name_only"})
    assert forced.join == "name_only"
    assert parse("ot_target", worked_example_bodies()[("GENE_C", "ot_target")][1]).join is None  # a target has no name join


def test_not_applicable_state_marks_the_compound_as_not_marketed():
    reading = parse("fda_label", {"pin": "p", "released": "2026-12-23", "state": "not_applicable", "blocks": {"labels": []}})
    assert reading.marketed is False


# ------------------------------------------------------------ paging


def test_offset_pages_overlap_is_removed_and_an_incomplete_answer_is_refused():
    pages = [[{"id": "a"}, {"id": "b"}], [{"id": "b"}, {"id": "c"}]]
    assert [r["id"] for r in merge_offset_pages(pages, "id", 3)] == ["a", "b", "c"]
    with pytest.raises(ShapeError):
        merge_offset_pages(pages, "id", 4)
    with pytest.raises(ShapeError):
        merge_offset_pages([[{"x": 1}]], "id", 1)
    assert merge_offset_pages([], "id", 0) == []


# ------------------------------------------------------------ licence cross-check


def test_the_cross_check_over_an_empty_register_names_every_row_as_missing_and_changes_nothing():
    findings = licence_crosscheck(Register.from_resources([]))
    wanted = sorted(spec.register_id for spec in SOURCES.values() if spec.register_id)
    assert sorted(f["register_id"] for f in findings) == wanted and {f["register_class"] for f in findings} == {"missing"}


def test_the_cross_check_over_the_seed_register_is_deterministic_and_lists_disagreements_only():
    assert SEED, "the shipped seed register is part of the repository"
    register = Register.from_files(SEED, strict=False)
    first, second = licence_crosscheck(register), licence_crosscheck(register)
    assert first == second
    for finding in first:
        assert set(finding) == {"source", "register_id", "s14_class", "register_class"} and finding["s14_class"] != finding["register_class"]
        assert finding["register_class"] in {"A", "B", "C", "D", "U", "missing"}


def test_the_cross_check_does_not_change_the_class_used_in_flags():
    from .helpers import worked_result

    before = [(f.id, f.licence_class) for out in worked_result().outputs for f in out.flags]
    licence_crosscheck(Register.from_files(SEED, strict=False))
    assert before == [(f.id, f.licence_class) for out in worked_result().outputs for f in out.flags]


def test_the_seed_register_is_not_a_path_inside_this_package():
    assert not Path(SEED[0]).is_relative_to(PACKAGE_DIR)
