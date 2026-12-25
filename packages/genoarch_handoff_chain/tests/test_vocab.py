"""Vocabulary adapters: calls, PED rows, builds, inheritance words, as-of days."""
from __future__ import annotations

from typing import get_args

import pytest
from genoarch_annotate.pedigree import parse_pedigree
from genoarch_handoff_chain import (
    HandoffRefused,
    as_of_date,
    call_from_genotype,
    chain_build,
    moi_for_s05,
    moi_to_schema,
    ped_rows,
    sample_members,
)
from genoarch_schema.case import Call


@pytest.mark.parametrize(
    "gt,expected",
    [
        ((0, 0), "ref"), ((0, 1), "het"), ((1, 0), "het"), ((1, 1), "hom"), ("0/1", "het"), ("1|1", "hom"), (None, "nocall"), ("./.", "nocall"),
        ((None, 1), "nocall"),
    ],
)
def test_genotypes_become_call_words(gt, expected):
    assert call_from_genotype(gt) == expected
    assert expected in get_args(Call)


def test_male_on_the_non_par_part_of_x_is_hemizygous():
    assert call_from_genotype((1,), chrom="X", sex="M", non_par=True) == "hemi"
    assert call_from_genotype((1, 1), chrom="X", sex="M", non_par=True) == "hemi"
    assert call_from_genotype((0,), chrom="X", sex="M", non_par=True) == "ref"
    assert call_from_genotype((0, 1), chrom="X", sex="F", non_par=True) == "het"


@pytest.mark.parametrize("gt,kw,code", [
    ((0, 1), {"chrom": "X", "sex": "M", "non_par": True}, "GENOTYPE_UNUSABLE"),
    ((1,), {}, "GENOTYPE_UNUSABLE"),
    ((1, 2), {}, "GENOTYPE_UNUSABLE"),
    ("a/b", {}, "GENOTYPE_UNUSABLE"),
    ((1, 1), {"chrom": "X", "non_par": True}, "SEX_NEEDED_FOR_SEX_CHROMOSOME"),
    (5, {}, "GENOTYPE_UNUSABLE"),
])
def test_genotypes_that_cannot_be_called_are_refused_and_a_missing_allele_is_never_ref(gt, kw, code):
    with pytest.raises(HandoffRefused) as error:
        call_from_genotype(gt, **kw)
    assert error.value.code == code


def test_ped_rows_round_trip_through_the_s03_pedigree_parser():
    pedigree = [
        {"id": "file_kid", "father": "file_dad", "mother": "file_mom", "sex": "F", "affected": "affected"},
        {"id": "file_dad", "sex": "M", "affected": "unaffected"}, {"id": "file_mom", "sex": "F", "affected": "unknown"},
    ]
    members = sample_members({"S1": "file_kid", "S2": "file_dad", "S3": "file_mom"}, pedigree, "file_kid").members
    rows = ped_rows(members)
    assert rows[0] == {"FID": "FAM1", "IID": "F", "PAT": "0", "MAT": "0", "SEX": "1", "PHENO": "1"}
    parsed = parse_pedigree(rows)
    assert parsed.pedigree is not None and {p.iid for p in parsed.pedigree.persons} == {"P", "F", "M"}
    child = parsed.pedigree.person("P")
    assert (child.pat, child.mat, child.sex, child.affected) == ("F", "M", 2, True)


def test_ped_rows_refuse_a_member_with_an_unknown_word():
    with pytest.raises(HandoffRefused) as error:
        ped_rows([{"id": "P", "sex": "male"}])
    assert error.value.code == "PEDIGREE_INVALID"


def test_builds_chm13_ends_the_case_with_a_coded_abstention_and_nothing_is_assumed_grch38():
    assert chain_build("hg38").build == "GRCh38" and chain_build("GRCh37").supported
    chm = chain_build("CHM13")
    assert (chm.build, chm.supported, chm.abstention["code"]) == ("T2T_CHM13", False, "BUILD_UNSUPPORTED")
    unknown = chain_build(None)
    assert (unknown.build, unknown.supported) == ("UNKNOWN", False) and "T2T" not in unknown.abstention["message"]


def test_inheritance_words():
    assert [moi_to_schema(w) for w in ("AD", "XLR", "UNKNOWN", "unknown", "MT")] == ["AD", "XLR", "unknown", "unknown", "MT"]
    assert moi_for_s05("unknown") is None and moi_for_s05("AR") == "AR"
    for word, code in (("XL", "MOI_X_LINKED_AMBIGUOUS"), ("recessive", "MOI_UNKNOWN_WORD"), (None, "MOI_UNKNOWN_WORD")):
        with pytest.raises(HandoffRefused) as error:
            moi_to_schema(word)
        assert error.value.code == code


def test_as_of_days():
    assert as_of_date("2026-12-25") == "2026-12-25" and as_of_date("2026-12-25T08:00:00Z") == "2026-12-25"
    for bad in ("2026-13-01", "yesterday", None, 20261225, "2026-12"):
        with pytest.raises(HandoffRefused) as error:
            as_of_date(bad)
        assert error.value.code == "ASOF_INVALID"
