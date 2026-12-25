"""PED intake: one family, at most 12 people, pseudonymised, proband named or unique."""
import json
import re

import pytest
from genoarch_interop import PED_CODES, read_ped
from genoarch_schema import AbstentionReason

from .helpers import fixture_text

TRIO = fixture_text("ped", "trio.synthetic.ped")


def ped(*rows):
    return "\n".join(" ".join(r) if isinstance(r, (list, tuple)) else r for r in rows) + "\n"


def test_a_trio_reads_into_pseudonymous_members_with_the_affected_child_as_proband():
    r = read_ped(TRIO)
    assert r.ok and [(m["id"], m["father"], m["mother"], m["sex"], m["affected"]) for m in r.members] == [
        ("F", None, None, "M", "unaffected"), ("M", None, None, "F", "unaffected"), ("P", "F", "M", "F", "affected"),
    ]
    assert r.client_only.id_map == {"SYN-P": "P", "SYN-F": "F", "SYN-M": "M"} and r.counts == {"people": 3}


def test_ids_stay_out_of_repr_to_dict_and_abstentions():
    r = read_ped(TRIO)
    assert "SYN-" not in repr(r) + json.dumps(r.to_dict())
    refused = read_ped(fixture_text("ped", "quartet_two_affected.synthetic.ped"))
    assert "SYN-" not in repr(refused) + refused.to_abstention().detail


def test_header_rows_comments_blank_lines_and_extra_columns_are_handled_and_counted():
    r = read_ped(fixture_text("ped", "trio_with_genotype_columns.synthetic.ped"))
    assert r.ok and r.counts == {"header_rows": 1, "people": 3, "rows_with_extra_columns_dropped": 3}
    assert read_ped("# comment\n\n" + TRIO + "\n# end\n").ok


def test_tabs_and_runs_of_spaces_separate_columns():
    assert read_ped("F1\tP\tFA\tMO\t2\t2\nF1\tFA\t0\t0\t1\t1\nF1\tMO  0   0 2   1\n").ok


def test_the_proband_may_be_named_when_more_than_one_person_is_affected():
    quartet = fixture_text("ped", "quartet_two_affected.synthetic.ped")
    assert read_ped(quartet).code == "E_PED_PROBAND_AMBIGUOUS"
    r = read_ped(quartet, proband="SYN-S")
    assert r.ok and r.client_only.id_map["SYN-S"] == "P" and r.client_only.id_map["SYN-P"] == "S1"


def test_no_affected_person_and_no_named_proband_is_refused_and_naming_one_works():
    text = ped("F P FA MO 2 1", "F FA 0 0 1 1", "F MO 0 0 2 1")
    assert read_ped(text).code == "E_PED_PROBAND_UNKNOWN"
    assert read_ped(text, proband="P").ok


def test_a_named_proband_that_is_not_in_the_file_is_a_pedigree_error():
    r = read_ped(TRIO, proband="NOBODY")
    assert r.code == "E_PEDIGREE" and r.reason == "proband_missing"


@pytest.mark.parametrize(("text", "code", "reason"), [
    ("", "E_PED_EMPTY", None), ("# only a comment\n", "E_PED_EMPTY", None), ("F P 0 0 1\n", "E_PED_COLUMNS", None),
    (ped("A P 0 0 1 2", "B Q 0 0 1 1"), "E_PED_MULTIPLE_FAMILIES", None),
    (ped("F P 0 0 1 2", "F P 0 0 1 1"), "E_PEDIGREE", "duplicate_id"), (ped("F P X 0 1 2"), "E_PEDIGREE", "parent_missing"),
    (ped("F P P 0 1 2"), "E_PEDIGREE", "own_parent"), (ped("F P A A 1 2", "F A 0 0 1 1"), "E_PEDIGREE", "same_father_and_mother"),
    (ped("F P A 0 1 2", "F A P 0 1 1"), "E_PEDIGREE", "parent_loop"),
    (ped("F P 0 A 1 2", "F A 0 B 2 1", "F B 0 A 2 1"), "E_PEDIGREE", "parent_loop"),
])
def test_refusals(text, code, reason):
    r = read_ped(text)
    assert not r.ok and r.code == code and r.reason == reason and r.members == () and code in PED_CODES


def test_no_ped_refusal_text_asks_anyone_to_send_anything():
    # VER24-IMP77-004: the pedigree page says that nothing is sent, so the package texts that it mirrors must not ask for sending.
    assert PED_CODES["E_PED_MULTIPLE_FAMILIES"][0] == "the rows name more than one family; give one family per case"
    assert [code for code, (text, _) in PED_CODES.items() if re.search(r"\bsend", text, re.I)] == []


def test_twelve_people_are_accepted_and_thirteen_refused():
    rows = ["F P FA MO 2 2", "F FA 0 0 1 1", "F MO 0 0 2 1"] + [f"F S{i} FA MO 1 1" for i in range(9)]
    assert read_ped(ped(*rows)).ok and len(read_ped(ped(*rows)).members) == 12
    assert read_ped(ped(*rows, "F S9 FA MO 1 1")).code == "E_CAP_PEDIGREE"


def test_the_cap_equals_the_casespec_limit():
    from genoarch_interop.pedigree import MAX_PEDIGREE
    from genoarch_schema import CaseSpec

    assert MAX_PEDIGREE == 12 == CaseSpec.model_fields["pedigree"].metadata[0].max_length


@pytest.mark.parametrize(("founder",), [("0",), (".",)])
def test_founder_markers(founder):
    assert read_ped(ped(f"F P {founder} {founder} 1 2")).members[0]["father"] is None


def test_values_outside_the_plink_codes_are_folded_to_unknown_and_counted():
    r = read_ped(ped("F P 0 0 9 2", "F Q 0 0 1 7", "F R 0 0 2 -9"), proband="P")
    by = {m["id"]: m for m in r.members}
    assert r.warnings == {"AFFECTED_FOLDED_TO_UNKNOWN": 1, "SEX_FOLDED_TO_UNKNOWN": 1}
    assert by["P"]["sex"] == "unknown" and by["S1"]["affected"] == "unknown" and by["S2"]["affected"] == "unknown" and by["S2"]["sex"] == "F"


@pytest.mark.parametrize("source", [None, 5, b"F P 0 0 1 2", [5]])
def test_input_must_be_text(source):
    assert read_ped(source).code == "E_PED_INPUT_TYPE"


def test_refusal_to_abstention_and_read_to_abstention():
    a = read_ped("").to_abstention()
    assert a.reason is AbstentionReason.INPUT_OUT_OF_DOMAIN and a.code == "E_PED_EMPTY"
    with pytest.raises(ValueError):
        read_ped(TRIO).to_abstention()


def test_the_members_are_valid_casespec_members_and_the_read_is_deterministic():
    from genoarch_schema.case import Member

    r = read_ped(TRIO)
    assert [Member(**m).id for m in r.members] == ["F", "M", "P"]
    assert json.dumps(r.to_dict(), sort_keys=True) == json.dumps(read_ped(TRIO).to_dict(), sort_keys=True)
