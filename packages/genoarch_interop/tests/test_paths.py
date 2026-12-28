"""Report paths: a known Phenopacket field name passes, everything else is `<key>`, and IMP01's echo of map keys is cleaned."""

import re

import pytest
from genoarch_interop import _paths, import_phenopacket
from genoarch_schema import from_phenopacket

from .helpers import phenopacket

KNOWN_PATHS = [
    "subject.dateOfBirth",
    "subject.alternateIds[]",
    "phenotypicFeatures[].type.id",
    "phenotypicFeatures[].evidence[].evidenceCode.id",
    "files[].uri",
    "interpretations[].diagnosis.disease.label",
    "metaData.resources[].version",
    "metaData.externalReferences[].id",
    "pedigree.persons[].paternalId",
    "interpretations[].diagnosis.genomicInterpretations[].variantInterpretation.variationDescriptor.vcfRecord.chrom",
    "measurements[].assay.label",
    "medicalActions[].treatment.agent.label",
    "biosamples[].id",
    "diseases[].term.id",
    "id",
]


@pytest.mark.parametrize("path", KNOWN_PATHS)
def test_a_path_made_of_known_field_names_is_unchanged(path):
    assert _paths.sanitise_path(path) == path


@pytest.mark.parametrize(
    "path, expected",
    [
        ("files[].individualToFileIdentifiers.ZQXSUBJECT7", "files[].individualToFileIdentifiers.<key>"),
        ("files[].fileAttributes.ZQXATTR7", "files[].fileAttributes.<key>"),
        ("files[].fileAttributes.id", "files[].fileAttributes.<key>"),
        ("files[].individualToFileIdentifiers.uri", "files[].individualToFileIdentifiers.<key>"),
        ("subject.notAField", "subject.<key>"),
        ("subject.ZQX7", "subject.<key>"),
        ("a.b.c", "<key>.<key>.<key>"),
        ("interpretations[].diagnosis.disease.ZQXCUSTOM7[]", "interpretations[].diagnosis.disease.<key>[]"),
        ("extensions[].value.ZQXEXT7.x", "extensions[].value.<key>.<key>"),
    ],
)
def test_a_value_used_as_a_key_is_replaced(path, expected):
    assert _paths.sanitise_path(path) == expected


@pytest.mark.parametrize(
    "path", ["<invalid_key>", "files[].<invalid_key>", "subject.<too_deep>", "<other_paths>", "files[].individualToFileIdentifiers.<key>", "<key>"]
)
def test_placeholders_are_kept_as_they_are(path):
    assert _paths.sanitise_path(path) == path


def test_the_empty_path_and_a_root_list_survive():
    assert _paths.sanitise_path("") == ""
    assert _paths.sanitise_path("[]") == "[]"
    assert _paths.sanitise_path("[][]") == "[][]"


def test_nested_lists_keep_their_marks():
    assert _paths.sanitise_path("files[][].uri") == "files[][].uri"
    assert _paths.sanitise_path("zzz[][]") == "<key>[][]"


def test_sanitise_counts_adds_paths_that_become_equal():
    counts = {"files[].individualToFileIdentifiers.ZQXA7": 1, "files[].individualToFileIdentifiers.ZQXB7": 2, "files[].uri": 3}
    assert _paths.sanitise_counts(counts) == {"files[].individualToFileIdentifiers.<key>": 3, "files[].uri": 3}


def test_sanitise_counts_keeps_the_total():
    counts = {f"files[].individualToFileIdentifiers.ZQX{i}": i + 1 for i in range(30)}
    assert sum(_paths.sanitise_counts(counts).values()) == sum(counts.values())


def test_sanitise_counts_of_nothing_is_nothing():
    assert _paths.sanitise_counts({}) == {}


def test_leaf_paths_name_a_free_form_key_as_key():
    doc = {"files": [{"individualToFileIdentifiers": {"ZQXSUBJECT7": "x"}, "fileAttributes": {"ZQXATTR7": "y", "id": "z"}}], "ZQXTOP7": 1}
    assert sorted(_paths.leaf_paths(doc)) == sorted(
        ["files[].individualToFileIdentifiers.<key>", "files[].fileAttributes.<key>", "files[].fileAttributes.<key>", "<key>"]
    )


def test_leaf_paths_name_a_key_that_is_not_a_short_identifier_invalid():
    paths = list(_paths.leaf_paths({"a b": 1, "x" * 41: 2, "": 3, "é": 4}))
    assert paths == ["<invalid_key>"] * 4


def test_leaf_paths_report_an_empty_container_as_a_leaf():
    assert list(_paths.leaf_paths({"files": [], "subject": {}})) == ["files[]", "subject"]


def test_leaf_paths_stop_at_the_depth_bound():
    doc = leaf = {}
    for _ in range(_paths.MAX_DEPTH + 5):
        leaf["subject"] = {}
        leaf = leaf["subject"]
    paths = list(_paths.leaf_paths(doc))
    assert len(paths) == 1 and paths[0].endswith("." + _paths.TOO_DEEP)


def test_count_paths_skips_the_rewritten_roots_and_adds_the_prefix():
    doc = {"metaData": {"created": "x", "resources": [{"id": "hp"}], "createdBy": "y"}, "subject": {"id": "z"}}
    assert _paths.count_paths(doc, "relatives[].") == {"relatives[].metaData.createdBy": 1, "relatives[].subject.id": 1}


def test_cap_paths_folds_the_tail_into_other_paths():
    counts = {f"p{i:04d}": 1 for i in range(250)}
    capped = _paths.cap_paths(counts)
    assert len(capped) == _paths.MAX_REPORTED_PATHS + 1 and capped[_paths.OTHER_PATHS] == 50 and sum(capped.values()) == 250


def test_cap_paths_leaves_a_short_mapping_alone_and_drops_non_positive_counts():
    assert _paths.cap_paths({"b": 2, "a": 1, "c": 0, "d": -1}) == {"a": 1, "b": 2}


def test_classify_finds_identifier_and_answer_paths_through_the_prefixes():
    paths = ["relatives[].subject.id", "family.pedigree.persons[].individualId", "interpretations[].progressStatus", "diseases[].term.id", "subject.sex"]
    identifier, answer = _paths.classify(paths)
    assert identifier == ["family.pedigree.persons[].individualId", "relatives[].subject.id"]
    assert answer == ["diseases[].term.id", "interpretations[].progressStatus"]


def test_every_segment_of_the_root_lists_is_a_known_field_name():
    for group in (_paths.IDENTIFIER_ROOTS, _paths.ANSWER_MARKERS, _paths.REWRITTEN_ROOTS):
        for root in group:
            for part in root.split("."):
                assert part.replace("[]", "") in _paths.FIELD_NAMES, root


def test_the_field_name_list_holds_only_schema_shaped_words():
    shape = re.compile(r"^[a-z][A-Za-z0-9]{1,40}$")
    for name in _paths.FIELD_NAMES:
        assert shape.match(name), name
        assert name == "iso8601duration" or not re.search(r"\d{4}", name), name
        assert name not in _paths.PLACEHOLDERS


def test_the_field_name_list_is_the_union_of_its_messages():
    union = {name for names in _paths.FIELDS_BY_MESSAGE.values() for name in names.split()}
    assert union == set(_paths.FIELD_NAMES) and len(union) > 100


def test_the_map_fields_are_field_names():
    assert _paths.MAP_FIELDS <= _paths.FIELD_NAMES


def test_the_import_report_names_a_map_key_as_key_and_counts_it():
    doc = phenopacket(present=("HP:0001250",), pid="syn-1", subject="SYN-P")
    doc["files"] = [{"uri": "file:///SYN-FILE", "individualToFileIdentifiers": {"ZQXSUBJECT7": "ZQXFILE7"}, "fileAttributes": {"ZQXATTR7": "v"}}]
    result = import_phenopacket(doc, mode="report")
    dropped = result.report["dropped"]
    assert dropped["files[].individualToFileIdentifiers.<key>"] == 1 and dropped["files[].fileAttributes.<key>"] == 1
    assert "ZQX" not in repr(result.report)
    assert "files[].individualToFileIdentifiers.<key>" in result.report["identifier_class_dropped"]


def test_the_raw_imp01_paths_are_cleaned_whatever_they_contain():
    doc = phenopacket(present=("HP:0001250",), pid="syn-1", subject="SYN-P")
    doc["files"] = [{"uri": "file:///SYN-FILE", "individualToFileIdentifiers": {"ZQXSUBJECT7": "x"}}]
    raw = from_phenopacket(doc, case_id="case_synth00001", created_year=2026)
    cleaned = _paths.sanitise_counts(raw.report.dropped)
    assert sum(cleaned.values()) == sum(raw.report.dropped.values())
    assert not [p for p in cleaned if "ZQX" in p]
    for name in raw.report.identifier_class_dropped:
        assert "ZQX" not in _paths.sanitise_path(name)
