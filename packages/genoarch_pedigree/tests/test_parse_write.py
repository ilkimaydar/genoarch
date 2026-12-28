"""S16-02: the PED reader, the Phenopacket Family reader, the CaseSpec reader and the writers; AT-5 (one pedigree from either format)."""
from __future__ import annotations

import copy
from dataclasses import replace

import pytest
from genoarch_pedigree import (
    PedigreeParseError,
    S16InputError,
    apply_ext,
    members_to_pedigree,
    parse_family,
    parse_ped,
    read_family,
    to_casespec_members,
    to_family,
    to_ped,
)
from genoarch_schema import CaseSpec, Member

from ._helpers import FIXTURES, load_json, nuclear, ped, person, syn_pedigree


def test_ped_reads_the_spec_example() -> None:
    parsed = parse_ped((FIXTURES / "example.ped").read_text(encoding="utf-8"))
    assert parsed.pedigree.family_id == "SYN-F1"
    assert parsed.pedigree.ids() == ["S1", "S2", "S3", "S4", "S9", "S5", "S6", "S7", "S8"]
    s3 = parsed.pedigree.by_id()["S3"]
    assert (s3.father, s3.mother, s3.sex, s3.status) == ("S1", "S2", "F", "A")
    assert parsed.pedigree.by_id()["S1"].father is None  # "0" means absent
    assert parsed.pedigree.by_id()["S1"].status == "?"  # -9 is unknown, never unaffected
    assert parsed.folded == {}


def test_ped_folds_unknown_codes_and_counts_them() -> None:
    parsed = parse_ped("# c\nFID IID PAT MAT SEX PHENO\nF1 a 0 0 7 5 extra\nF1 b a 0 1 1\n")
    a = parsed.pedigree.by_id()["a"]
    assert (a.sex, a.status) == ("U", "?")
    assert parsed.folded["SEX_FOLDED_TO_UNKNOWN"] == 1 and parsed.folded["AFFECTED_FOLDED_TO_UNKNOWN"] == 1
    assert parsed.folded["rows_with_extra_columns_dropped"] == 1 and parsed.folded["header_rows"] == 1


@pytest.mark.parametrize(
    "text, code",
    [("", "E_PED_EMPTY"), ("# only a comment\n", "E_PED_EMPTY"), ("F1 a 0 0 1\n", "E_PED_COLUMNS"), ("F1 a 0 0 1 1\nF2 b 0 0 2 1\n", "E_PED_MULTIPLE_FAMILIES"),
     (None, "E_PED_INPUT_TYPE"), (b"F1 a 0 0 1 1", "E_PED_INPUT_TYPE")],
)
def test_ped_refusals_carry_a_stable_code(text, code) -> None:
    with pytest.raises(PedigreeParseError) as error:
        parse_ped(text)
    assert error.value.code == code


def test_ped_column_error_names_the_line_not_the_value() -> None:
    with pytest.raises(PedigreeParseError) as error:
        parse_ped("F1 a 0 0 1 1\nF1 secret_value 0\n")
    assert error.value.detail == "line 2" and "secret_value" not in str(error.value)


def test_family_block_reads_the_spec_example_and_matches_ped() -> None:
    """AT-5: PED and Family inputs give the same pedigree."""
    body = load_json("example_input.json")["family"]["body"]
    from_family = parse_family(body)
    from_ped = syn_pedigree()
    assert from_family.pedigree.persons == from_ped.persons
    assert from_family.pedigree.proband == "S6"
    assert from_family.pedigree.declared_consanguinity is False
    assert from_family.dropped_paths == ("meta_data",)  # the spec example carries a metadata block, which has no slot here


def test_family_block_accepts_camel_case_and_both_spellings_of_the_flag() -> None:
    record = {"familyId": "SYN-C", "individualId": "a", "paternalId": "0", "maternalId": "0", "sex": "FEMALE", "affectedStatus": "AFFECTED"}
    body = {"id": "SYN-C", "consanguineousParents": True, "metaData": {"created": "x"}, "pedigree": {"persons": [record]}, "proband": {"subject": {"id": "a"}}}
    parsed = parse_family(body)
    assert parsed.pedigree.declared_consanguinity is True and parsed.pedigree.proband == "a"
    assert parsed.dropped_paths == ("meta_data",)  # the name of a dropped key is listed, never its value
    assert parsed.pedigree.persons[0].sex == "F" and parsed.pedigree.persons[0].status == "A"


@pytest.mark.parametrize("field", ["name", "dateOfBirth", "birth_date", "email", "phone", "address", "mrn", "note", "free_text", "comment"])
def test_family_block_refuses_identifier_like_person_fields(field) -> None:
    body = copy.deepcopy(load_json("example_input.json")["family"]["body"])
    body["pedigree"]["persons"][0][field] = "placeholder"
    with pytest.raises(PedigreeParseError) as error:
        parse_family(body)
    assert error.value.code == "E_FAMILY_IDENTIFIER_FIELD" and "placeholder" not in str(error.value)


@pytest.mark.parametrize(
    "block, code",
    [("text", "E_FAMILY_INPUT_TYPE"), ({}, "E_FAMILY_NO_PERSONS"), ({"pedigree": {"persons": []}}, "E_FAMILY_NO_PERSONS"),
     ({"pedigree": {"persons": ["x"]}}, "E_FAMILY_PERSON"), ({"pedigree": {"persons": [{"sex": "MALE"}]}}, "E_FAMILY_PERSON")],
)
def test_family_block_refusals(block, code) -> None:
    with pytest.raises(PedigreeParseError) as error:
        parse_family(block)
    assert error.value.code == code


def test_read_family_dispatches_on_the_format() -> None:
    request = load_json("example_input.json")
    assert read_family(request["family"]).pedigree.proband == "S6"
    assert read_family({"format": "ped", "body": (FIXTURES / "example.ped").read_text(encoding="utf-8")}).pedigree.proband is None
    for bad in (None, {}, {"format": "ped"}, {"body": ""}):
        with pytest.raises(S16InputError) as error:
            read_family(bad)
        assert error.value.code == "E_NO_FAMILY"
    with pytest.raises(S16InputError) as error:
        read_family({"format": "gedcom", "body": ""})
    assert error.value.code == "E_FAMILY_FORMAT"


def test_ped_round_trip_and_header() -> None:
    pedigree = syn_pedigree()
    text = to_ped(pedigree, header="SYNTHETIC, not a real person")
    assert text.splitlines()[0] == "# SYNTHETIC, not a real person"
    assert parse_ped(text).pedigree.persons == pedigree.persons
    assert " -9" in to_ped(pedigree)  # unknown phenotype is written as -9


def test_family_round_trip() -> None:
    pedigree = syn_pedigree()
    body = to_family(pedigree)
    assert parse_family(body).pedigree.persons == pedigree.persons
    assert "consanguinous_parents" not in body  # written only when declared
    declared = ped(person("a", sex="F", status="A"), proband="a", declared=True)
    assert to_family(declared)["consanguinous_parents"] is True


def test_casespec_members_are_read_and_written() -> None:
    members = [Member(id="P", father="F", mother="M", sex="F", affected="affected"), Member(id="F", sex="M", affected="unaffected"),
               Member(id="M", sex="F", affected="unknown")]
    parsed = members_to_pedigree(members)
    assert parsed.pedigree.proband == "P" and parsed.pedigree.by_id()["M"].status == "?"
    assert members_to_pedigree([m.model_dump() for m in members]).pedigree.persons == parsed.pedigree.persons
    written = to_casespec_members(parsed.pedigree)
    assert [m["id"] for m in written.members][0] == "F" and set(written.id_map.values()) == {"P", "F", "M"}
    assert set(written.lost_fields) <= {"liability_class", "mz_twin_of", "declared_consanguinity"}
    with pytest.raises(PedigreeParseError):
        members_to_pedigree([])


def test_casespec_members_validate_inside_a_casespec() -> None:
    written = to_casespec_members(replace(syn_pedigree(), proband="S6"))
    assert len(written.members) == 9
    ids = [m["id"] for m in written.members]
    assert set(ids) >= {"P", "F", "M"} and len(set(ids)) == 9
    assert written.id_map["S6"] == "P"
    # the members must be accepted by the platform's own pedigree model
    assert all(Member(**m) for m in written.members)
    assert CaseSpec.model_fields["pedigree"] is not None


def test_casespec_writer_refuses_a_pedigree_over_the_cap() -> None:
    big = ped(*[person(f"x{i}", sex="M", status="N") for i in range(13)], proband="x0")
    with pytest.raises(PedigreeParseError):
        to_casespec_members(big)


def test_casespec_writer_refuses_a_parent_loop_that_runs_through_mothers_only() -> None:
    looped = ped(person("c", mother="a", sex="F", status="A"), person("a", mother="b", sex="F"), person("b", mother="a", sex="F"), proband="c")
    with pytest.raises(PedigreeParseError) as error:
        to_casespec_members(looped)
    assert error.value.code == "E_PEDIGREE"


def test_ext_sets_liability_class_and_twin_and_warns_on_unknown_ids() -> None:
    pedigree = nuclear()
    changed, checks = apply_ext(pedigree, {"C1": {"age_band": "child"}, "C2": {"liability_class": "teen", "mz_twin_of": "C1"}, "ZZ": {"age_band": "x"}})
    assert changed.by_id()["C1"].liability_class == "child" and changed.by_id()["C2"].liability_class == "teen"
    assert changed.by_id()["C2"].mz_twin_of == "C1"
    assert [c.code for c in checks] == ["W_EXT_UNKNOWN_ID"] and checks[0].ids == ("ZZ",)
    assert apply_ext(pedigree, None) == (pedigree, [])


@pytest.mark.parametrize("ext, code", [("x", "E_EXT_TYPE"), ({"C1": {"name": "x"}}, "E_EXT_FIELD"), ({"C1": "x"}, "E_EXT_FIELD")])
def test_ext_refusals(ext, code) -> None:
    with pytest.raises(S16InputError) as error:
        apply_ext(nuclear(), ext)
    assert error.value.code == code
