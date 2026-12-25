"""S16-04: relatedness sanity checks from supplied pairwise kinship values (the S02 output stands in; nothing is estimated here)."""
from __future__ import annotations

import pytest
from genoarch_pedigree import S16InputError
from genoarch_pedigree.kinship import CLASS_NAMES, DEFAULT_BOUNDARIES, check_relatedness, expected_kinship, kinship_class

from ._helpers import ped, person, syn_pedigree
from .test_validate import cousins


def test_expected_kinship_of_textbook_pairs() -> None:
    pedigree = syn_pedigree()
    kin = expected_kinship(pedigree)
    assert kin[("S2", "S3")] == 0.25 and kin[("S3", "S4")] == 0.25 and kin[("S6", "S7")] == 0.25
    assert kin[("S2", "S6")] == 0.125 and kin[("S1", "S5")] == 0.0
    assert all(a < b for a, b in kin)  # one entry per unordered pair, ids sorted


def test_expected_kinship_with_a_consanguineous_loop_and_a_twin_pair() -> None:
    kin = expected_kinship(cousins())
    assert kin[("CA", "CB")] == pytest.approx(0.0625) and kin[("A", "B")] == 0.25
    twins = ped(
        person("f", sex="M"), person("m", sex="F"), person("t1", "f", "m", "F", "A", mz_twin_of="t2"), person("t2", "f", "m", "F", "A", mz_twin_of="t1"),
        proband="t1",
    )
    assert expected_kinship(twins)[("t1", "t2")] == 0.5


@pytest.mark.parametrize(
    "value, name",
    [(0.5, CLASS_NAMES[0]), (0.25, CLASS_NAMES[1]), (0.125, CLASS_NAMES[2]), (0.0625, CLASS_NAMES[3]), (0.0, CLASS_NAMES[4]), (-0.2, CLASS_NAMES[4])],
)
def test_kinship_classes(value, name) -> None:
    assert kinship_class(value) == name


def test_default_boundaries_are_powers_of_two_halves_and_flagged_unverified_in_the_readme() -> None:
    assert DEFAULT_BOUNDARIES == tuple(2 ** -(d + 1.5) for d in range(4))


def test_no_rows_means_identity_was_not_checked() -> None:
    for rows in (None, []):
        report = check_relatedness(syn_pedigree(), rows)
        assert report.identity_checked is False and [c.code for c in report.checks] == ["I_IDENTITY_NOT_CHECKED"] and report.rows == ()


def test_noisy_values_inside_a_class_are_consistent() -> None:
    rows = [
        {"a": "S2", "b": "S3", "kinship": 0.24}, {"a": "S4", "b": "S3", "kinship": 0.27},
        {"a": "S2", "b": "S6", "kinship": 0.13, "mendel_error_rate": 0.001, "state": "ok"}, {"a": "S1", "b": "S5", "kinship": 0.01},
    ]
    report = check_relatedness(syn_pedigree(), rows)
    assert report.identity_checked is True and report.checks == ()
    assert [r["status"] for r in report.rows] == ["consistent"] * 4
    assert report.rows[1]["a"] == "S3" and report.rows[1]["b"] == "S4"  # pairs are stored with sorted ids
    assert report.rows[2]["mendel_error_rate"] == 0.001 and report.rows[2]["state"] == "ok"


def test_a_pair_in_the_wrong_class_is_a_mismatch_error() -> None:
    report = check_relatedness(syn_pedigree(), [{"a": "S2", "b": "S3", "kinship": 0.0}, {"a": "S3", "b": "S4", "kinship": 0.25}])
    assert [c.code for c in report.checks] == ["E_RELATEDNESS_MISMATCH"] and set(report.checks[0].ids) == {"S2", "S3"}
    assert [r["status"] for r in report.rows] == ["mismatch", "consistent"]


def test_rows_naming_unknown_samples_are_skipped_with_a_warning() -> None:
    report = check_relatedness(syn_pedigree(), [{"a": "S2", "b": "ZZ", "kinship": 0.25}, {"a": "S2", "b": "S3", "kinship": 0.25}])
    assert [c.code for c in report.checks] == ["W_RELATEDNESS_UNKNOWN_SAMPLE"] and len(report.rows) == 1
    only_unknown = check_relatedness(syn_pedigree(), [{"a": "Q", "b": "ZZ", "kinship": 0.25}])
    assert {c.code for c in only_unknown.checks} == {"W_RELATEDNESS_UNKNOWN_SAMPLE", "I_IDENTITY_NOT_CHECKED"} and only_unknown.identity_checked is False


@pytest.mark.parametrize(
    "rows, code",
    [("rows", "E_RELATEDNESS_TYPE"), ([{"a": "S2", "b": "S3"}], "E_RELATEDNESS_ROW"), (["x"], "E_RELATEDNESS_ROW"),
     ([{"a": "S2", "b": "S3", "kinship": "0.25"}], "E_RELATEDNESS_ROW"),
     ([{"a": "S2", "b": "S3", "kinship": 2.0}], "E_RELATEDNESS_ROW"), ([{"a": "S2", "b": "S3", "kinship": float("nan")}], "E_RELATEDNESS_ROW"),
     ([{"a": "S2", "b": "S3", "kinship": True}], "E_RELATEDNESS_ROW")],
)
def test_malformed_relatedness_input_is_a_caller_error(rows, code) -> None:
    with pytest.raises(S16InputError) as error:
        check_relatedness(syn_pedigree(), rows)
    assert error.value.code == code
