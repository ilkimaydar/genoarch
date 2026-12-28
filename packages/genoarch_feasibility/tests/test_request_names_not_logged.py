"""VER16-13: a refusal of the closed request schema repeats no caller-typed text, and that includes the name of an unknown field.

S18 section 5 says an unknown field is refused and its name never logged. The refusal text lists the path and the kind of failure of each error; for an
unknown field the last part of that path IS the field name, and for a dictionary key that fails its pattern the path holds the key itself. The names below
are invented markers, not data.
"""

from __future__ import annotations

import copy

import pytest
from genoarch_feasibility import RequestRejected, parse_request

NAME = "marker_field_ver16_13"


def refusal(bundle, mutate):
    raw = copy.deepcopy(bundle["request"])
    mutate(raw)
    with pytest.raises(RequestRejected) as info:
        parse_request(raw)
    return str(info.value)


UNKNOWN_FIELD_AT = {
    "(root)": lambda r: r.update({NAME: 1}),
    "targets/0": lambda r: r["targets"][0].update({NAME: 1}),
    "targets/0/gene": lambda r: r["targets"][0]["gene"].update({NAME: 1}),
    "targets/0/gene_facts/source": lambda r: r["targets"][0]["gene_facts"]["source"].update({NAME: 1}),
    "run_record": lambda r: r["run_record"].update({NAME: 1}),
}


@pytest.mark.parametrize("parent", sorted(UNKNOWN_FIELD_AT))
def test_the_name_of_an_unknown_field_is_not_in_the_refusal_but_its_parent_and_kind_are(bundle, parent):
    text = refusal(bundle, UNKNOWN_FIELD_AT[parent])
    assert NAME not in text
    assert text == f"{parent}: extra_forbidden"


def test_several_unknown_fields_give_one_entry_each_and_no_name(bundle):
    def mutate(r):
        r.update({NAME: 1, NAME + "_b": 2})
        r["targets"][0].update({NAME + "_c": 3})

    text = refusal(bundle, mutate)
    assert NAME not in text
    assert sorted(text.split("; ")) == ["(root): extra_forbidden", "(root): extra_forbidden", "targets/0: extra_forbidden"]


def test_a_dictionary_key_that_fails_its_pattern_is_not_repeated(bundle):
    bad_key = "bad key " + NAME
    text = refusal(bundle, lambda r: r["run_record"]["s09_sha256"].update({bad_key: "0" * 64}))
    assert NAME not in text
    assert "run_record/s09_sha256/*/[key]: string_pattern_mismatch" in text


def test_a_person_label_key_that_fails_its_pattern_is_not_repeated(bundle):
    bad_key = "bad key " + NAME
    text = refusal(bundle, lambda r: r["targets"][0].update(person_labels={bad_key: {"technology": "oligonucleotide", "by": "reviewer_role"}}))
    assert NAME not in text
    assert "targets/0/person_labels/*/[key]: string_pattern_mismatch" in text


def test_the_path_of_an_ordinary_failure_is_unchanged(bundle):
    text = refusal(bundle, lambda r: r.update(egress_ceiling="E9"))
    assert text == "egress_ceiling: literal_error"
    text = refusal(bundle, lambda r: r["run_record"]["s09_sha256"].update(T1="ABC"))
    assert text == "run_record/s09_sha256/T1: string_pattern_mismatch"
