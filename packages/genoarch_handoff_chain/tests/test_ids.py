"""A01 to A03 and A10: case id, sample to member ids, variant keys, structural event ids, S05 id gate, HGVS qualification."""
from __future__ import annotations

import pytest
from genoarch_handoff_chain import (
    HandoffRefused,
    case_id_for,
    case_id_table,
    classify_variant_id,
    parse_sv_event,
    qualify_hgvsc,
    s05_accepts,
    s05_id_gate,
    sample_members,
    split_variant_ids,
    sv_event_id,
    variant_key_for,
)
from genoarch_schema import CaseSpec
from handoff_chain_helpers import ADDRESS_SHAPED


def test_case_label_round_trip_gives_a_case_id_the_schema_accepts():
    case_id = case_id_for("SYN-0001")
    spec = {"case_id": case_id, "created_year": 2026, "requested_stages": ["phenotype_rank"], "schema_version": "2.0"}
    assert CaseSpec.model_validate(spec).case_id == case_id
    assert case_id_for(case_id) == case_id  # idempotent
    assert case_id_table(["SYN-0001", "SYN-0002"])["SYN-0001"] == case_id


@pytest.mark.parametrize("label", ["", " SYN-1", "x" * 65, ADDRESS_SHAPED, 7])
def test_case_label_refusals_do_not_echo_the_input(label):
    with pytest.raises(HandoffRefused) as error:
        case_id_for(label)
    assert error.value.code == "CASE_LABEL_INVALID"
    assert not label or str(label) not in str(error.value)


def test_two_labels_that_give_one_id_are_refused():
    with pytest.raises(HandoffRefused):
        case_id_table(["SYN-0001", case_id_for("SYN-0001")])


def test_sample_names_become_member_ids_and_the_s02_pseudonym_is_not_reused():
    sample_map = {"S1": "file_kid", "S2": "file_dad", "S3": "file_mom", "S4": "file_extra"}
    pedigree = [
        {"id": "file_kid", "father": "file_dad", "mother": "file_mom", "sex": "F", "affected": "affected"},
        {"id": "file_dad", "sex": "M", "affected": "unaffected"},
        {"id": "file_mom", "sex": "F", "affected": "unaffected"},
    ]
    members = sample_members(sample_map, pedigree, "file_kid")
    # S02's S1 is the first sample in file order; here that sample is the proband, whose member id is P
    assert members.sample_to_member == {"S1": "P", "S2": "F", "S3": "M"}
    assert members.unmapped == ("S4",)  # reported, never dropped silently
    assert members.member_to_sample() == {"P": "S1", "F": "S2", "M": "S3"}
    assert sorted(m["id"] for m in members.members) == ["F", "M", "P"]
    assert [m for m in members.members if m["id"] == "P"][0]["father"] == "F"


def test_sample_map_and_proband_refusals():
    people = [{"id": "kid"}]
    with pytest.raises(HandoffRefused) as empty:
        sample_members({}, people, "kid")
    assert empty.value.code == "SAMPLE_MAP_INVALID"
    with pytest.raises(HandoffRefused) as unknown:
        sample_members({"S1": "kid"}, people, "nobody")
    assert unknown.value.code == "PROBAND_SAMPLE_UNKNOWN"
    with pytest.raises(HandoffRefused) as bad:
        sample_members({"S1": "kid"}, [{"id": "kid", "father": "ghost"}], "kid")
    assert bad.value.code == "PEDIGREE_INVALID"


@pytest.mark.parametrize(
    "text,expected", [("chrM:100:A:G", "MT-100-A-G"), ("7-100-A-G", "7-100-A-G"), ("chr7:100:A:G", "7-100-A-G"), ("MT-100-A-G", "MT-100-A-G")]
)
def test_variant_keys_including_mitochondrial_ones(text, expected):
    assert variant_key_for(text) == expected
    assert classify_variant_id(expected) == "variant_key"


def test_structural_event_ids_pass_through_and_round_trip():
    event = sv_event_id("MT", 9000, 12000, "DEL")
    assert event == "sv-MT-9000-12000-DEL" and variant_key_for(event) == event and classify_variant_id(event) == "sv_event"
    parts = parse_sv_event(event)
    assert (parts.chrom, parts.start, parts.end, parts.svtype) == ("MT", 9000, 12000, "DEL")


@pytest.mark.parametrize("text", ["not a key", "7-100-A", "sv-9-5-3-del", "", "7:1:A:G:extra"])
def test_unreadable_ids_are_refused(text):
    with pytest.raises(HandoffRefused) as error:
        variant_key_for(text)
    assert error.value.code == "VARIANT_ID_INVALID"
    assert classify_variant_id(text) is None


def test_event_with_end_before_start_is_refused():
    with pytest.raises(HandoffRefused) as error:
        sv_event_id("3", 500, 100, "DEL")
    assert error.value.code == "SV_EVENT_INVALID"


def test_the_installed_s05_pattern_is_asked_not_assumed():
    assert s05_accepts("7-100-A-G") and not s05_accepts("sv-3-100-200-DEL")
    gate = s05_id_gate(["7-100-A-G", "MT-100-A-G", "sv-3-100-200-DEL", "zzz"])
    assert gate.accepted == ("7-100-A-G",)
    reasons = dict(gate.held)
    assert reasons["sv-3-100-200-DEL"] == "S05_PATTERN_REFUSES_EVENT_ID" and reasons["zzz"] == "ID_FORM_UNKNOWN"
    assert ("MT-100-A-G" in gate.accepted) == s05_accepts("MT-100-A-G")  # today S05 refuses MT keys; a widened pattern opens the gate by itself
    assert s05_accepts("MT-100-A-G") or reasons["MT-100-A-G"] == "S05_PATTERN_REFUSES_MT"


def test_split_separates_keys_from_events():
    split = split_variant_ids(["7-100-A-G", "sv-3-100-200-DEL", "oops"])
    assert split.keys == ("7-100-A-G",) and split.events == ("sv-3-100-200-DEL",) and split.invalid == (2,)


def test_hgvs_c_text_needs_an_accession():
    assert qualify_hgvsc("c.300T>C", "NM_000001.1") == "NM_000001.1:c.300T>C"
    assert qualify_hgvsc("NM_000001.1:c.300T>C", None) == "NM_000001.1:c.300T>C"
    with pytest.raises(HandoffRefused) as error:
        qualify_hgvsc("c.300T>C", None)
    assert error.value.code == "HGVS_NO_ACCESSION"


def test_an_event_that_ends_before_it_starts_is_refused_by_one_position():
    for text in ("sv-3-100-99-DEL", "sv-3-100-50-DEL"):
        with pytest.raises(HandoffRefused) as error:
            parse_sv_event(text)
        assert error.value.code == "VARIANT_ID_INVALID"
    assert parse_sv_event("sv-3-100-100-DEL").end == 100  # a one-base event is allowed
