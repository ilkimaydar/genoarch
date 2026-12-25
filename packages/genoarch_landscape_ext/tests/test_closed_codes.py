"""VER23-019: a bad S05 rank is a closed code that repeats no value, and the frame classifier refuses a count that is not a non-negative integer.

`candidates_from_s05` read the rank with `int(...)`, so a text rank raised a ValueError that quotes the text, a missing rank raised a KeyError, a float was cut
to its integer part and `True` counted as 1. `classify` compared whatever count it was given, so `True` and a negative number gave the label `individualized`.
The marker below is an invented value, not data.
"""

import pytest
from genoarch_landscape_ext.clinvar import classify
from genoarch_landscape_ext.upstream import UpstreamShapeError, candidates_from_s05

MARKER = "MARKER-VER23-019-QX"
LOOKUP = {"GENE_A": "SYNTH:GENE_A", "GENE_B": "SYNTH:GENE_B"}


def hypothesis(rank, disease_id="SYNTH:DIS_A", symbol="GENE_A"):
    return {"rank": rank, "disease_id": disease_id, "gene_symbol": symbol}


@pytest.mark.parametrize("bad", [MARKER, "2", 2.0, 2.5, True, False, 0, -1, None, [1], {"x": 1}], ids=repr)
def test_a_rank_that_is_not_a_positive_integer_is_a_closed_code_that_repeats_no_value(bad):
    with pytest.raises(UpstreamShapeError) as err:
        candidates_from_s05([hypothesis(bad)], LOOKUP)
    assert err.value.code == "invalid_s05_rank"
    assert str(err.value) == "invalid_s05_rank"  # the whole message is the code: no value, no type name


def test_a_hypothesis_without_a_rank_is_the_same_closed_code():
    with pytest.raises(UpstreamShapeError) as err:
        candidates_from_s05([{"disease_id": "SYNTH:DIS_A"}], LOOKUP)
    assert err.value.code == "invalid_s05_rank"


def test_one_bad_rank_among_good_ones_stops_the_whole_list_before_any_candidate_is_made():
    with pytest.raises(UpstreamShapeError):
        candidates_from_s05([hypothesis(1), hypothesis(MARKER, "SYNTH:DIS_B", "GENE_B")], LOOKUP)


def test_integer_ranks_sort_ascending_and_a_tie_keeps_the_input_order():
    candidates, skipped = candidates_from_s05([hypothesis(3, "SYNTH:DIS_C", "GENE_B"), hypothesis(1), hypothesis(1, "SYNTH:DIS_B", "GENE_B")], LOOKUP)
    assert [(c["rank"], c["disease"]["id"]) for c in candidates] == [(1, "SYNTH:DIS_A"), (1, "SYNTH:DIS_B"), (3, "SYNTH:DIS_C")]
    assert skipped == []


@pytest.mark.parametrize("bad", [True, False, -1, -5, 2.0, "3", [3]], ids=repr)
@pytest.mark.parametrize("position", ["variant_count", "group_count", "both"])
def test_the_classifier_refuses_a_count_that_is_not_a_non_negative_integer(bad, position):
    args = {"variant_count": (bad, None), "group_count": (None, bad), "both": (bad, bad)}[position]
    with pytest.raises(ValueError) as err:
        classify("variant", *args)
    assert str(err.value) == "a count must be None or a non-negative integer"


def test_the_classifier_still_takes_none_zero_and_every_count_up_to_a_large_one():
    assert classify("variant", None, None)[0] == "not_assessable"
    assert classify("variant", 0, None)[:3:2] == ("individualized", "absence_in_scope")
    assert [classify("mechanism_group", None, n)[0] for n in (2, 3, 9, 10, 10_000)] == ["individualized", "cluster", "cluster", "broader", "broader"]
