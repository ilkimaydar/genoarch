"""S16-04: genotype input, Mendelian and ploidy checks, twin concordance, origin labels and trio phase."""
from __future__ import annotations

import pytest
from genoarch_pedigree import S16InputError
from genoarch_pedigree.genotype import clean_genotypes, genotype_checks, origin, phase_in_trans

from ._helpers import ped, person


def trio(sex_child: str = "F", father_sex: str = "M") -> object:
    return ped(person("f", sex=father_sex, status="N"), person("m", sex="F", status="N"), person("c", "f", "m", sex_child, "A"), proband="c")


def found(pedigree, geno, mode="AD") -> dict[str, tuple[str, ...]]:
    return {c.code: c.ids for c in genotype_checks(pedigree, geno, mode)}


def test_nocall_and_unknown_inputs_are_untyped_and_reported() -> None:
    pedigree = trio()
    kept, checks = clean_genotypes(pedigree, {"c": "het", "f": "nocall", "m": "weird", "ghost": "het"})
    assert kept == {"c": "het"}
    assert {c.code: c.ids for c in checks} == {"W_GENOTYPE_CODE_UNKNOWN": ("m",), "W_GENOTYPE_UNKNOWN_PERSON": ("ghost",)}
    assert clean_genotypes(pedigree, None) == ({}, [])


@pytest.mark.parametrize("bad", [["het"], "het", {"c": 1}, {1: "het"}])
def test_genotype_table_of_the_wrong_type_is_a_caller_error(bad) -> None:
    with pytest.raises(S16InputError) as error:
        clean_genotypes(trio(), bad)
    assert error.value.code == "E_GENOTYPES_TYPE" and error.value.path == "genotypes"


def test_de_novo_candidate_is_a_warning_not_an_error() -> None:
    assert found(trio(), {"f": "ref", "m": "ref", "c": "het"}) == {"W_DE_NOVO_CANDIDATE": ("c",)}
    assert found(trio(), {"f": "ref", "m": "ref", "c": "hom"}) == {"W_DE_NOVO_CANDIDATE": ("c",)}


@pytest.mark.parametrize(
    "geno",
    [
        {"f": "hom", "m": "ref", "c": "ref"}, {"f": "ref", "m": "het", "c": "hom"}, {"f": "hom", "m": "hom", "c": "het"}, {"f": "hom", "c": "ref"},
        {"m": "hom", "c": "ref"},
    ],
)
def test_impossible_inheritance_is_a_mendelian_error(geno) -> None:
    assert found(trio(), geno) == {"E_MENDELIAN_ERROR": ("c",)}


@pytest.mark.parametrize(
    "geno",
    [{"f": "het", "m": "het", "c": "ref"}, {"f": "het", "m": "het", "c": "hom"}, {"f": "ref", "m": "het", "c": "het"}, {"c": "het"}, {"f": "hom", "c": "het"}],
)
def test_possible_inheritance_passes(geno) -> None:
    assert found(trio(), geno) == {}


def test_ploidy_rules_for_x_linked_and_autosomal_candidates() -> None:
    pedigree = trio("M")
    assert found(pedigree, {"c": "het"}, "XL") == {"E_PLOIDY_MISMATCH": ("c",)}  # a son cannot be heterozygous at a non-PAR X site
    assert found(trio("F"), {"c": "hemi"}, "XL") == {"E_PLOIDY_MISMATCH": ("c",)}
    assert found(trio("F"), {"c": "hemi"}, "AD") == {"E_PLOIDY_MISMATCH": ("c",)}
    assert found(trio("M"), {"c": "hemi", "m": "het", "f": "ref"}, "XL") == {}


def test_x_linked_transmission_rules() -> None:
    # a hemizygous father passes his X to every daughter, a son takes his X from his mother alone
    assert found(trio("F"), {"f": "hemi", "m": "ref", "c": "ref"}, "XL") == {"E_MENDELIAN_ERROR": ("c",)}
    assert found(trio("F"), {"f": "hemi", "m": "ref", "c": "het"}, "XL") == {}
    assert found(trio("M"), {"f": "hemi", "m": "ref", "c": "hemi"}, "XL") == {"W_DE_NOVO_CANDIDATE": ("c",)}
    assert found(trio("M"), {"f": "ref", "m": "hom", "c": "ref"}, "XL") == {"E_MENDELIAN_ERROR": ("c",)}


def test_monozygotic_twins_must_match() -> None:
    pedigree = ped(
        person("f", sex="M"), person("m", sex="F"), person("t1", "f", "m", "F", "A", mz_twin_of="t2"), person("t2", "f", "m", "F", "A", mz_twin_of="t1"),
        proband="t1",
    )
    assert set(found(pedigree, {"t1": "het", "t2": "ref"})["E_MZ_TWIN_DISCORDANT"]) == {"t1", "t2"}
    assert "E_MZ_TWIN_DISCORDANT" not in found(pedigree, {"t1": "het", "t2": "het"})


@pytest.mark.parametrize(
    "geno, mode, sex, label",
    [
        ({"f": "ref", "m": "ref", "c": "het"}, "AD", "F", "de_novo_candidate"),
        ({"f": "het", "m": "ref", "c": "het"}, "AD", "F", "inherited_paternal"),
        ({"f": "ref", "m": "het", "c": "het"}, "AD", "F", "inherited_maternal"),
        ({"f": "het", "m": "het", "c": "het"}, "AR", "F", "inherited_both"),
        ({"f": "ref", "c": "het"}, "AD", "F", "possible_de_novo"),
        ({"c": "het"}, "AD", "F", "undetermined"),
        ({"f": "ref", "m": "ref", "c": "hemi"}, "XL", "M", "de_novo_candidate"),
        ({"f": "ref", "m": "het", "c": "hemi"}, "XL", "M", "inherited_maternal"),
        ({"f": "hemi", "c": "hemi"}, "XL", "M", "undetermined"),
    ],
)
def test_origin_labels(geno, mode, sex, label) -> None:
    result = origin(trio(sex), geno, "c", mode)
    assert result["proband_origin"] == label and result["note"]


def test_phase_in_trans_from_a_trio() -> None:
    pedigree = trio()
    a = {"c": "het", "f": "het", "m": "ref"}
    b = {"c": "het", "f": "ref", "m": "het"}
    assert phase_in_trans(pedigree, a, b, "c") == "trans"
    assert phase_in_trans(pedigree, a, {"c": "het", "f": "het", "m": "ref"}, "c") == "cis_or_unresolved"
    assert phase_in_trans(pedigree, a, {"c": "het", "f": "het"}, "c") == "unknown"
    assert phase_in_trans(pedigree, a, {"c": "ref", "f": "ref", "m": "het"}, "c") == "unknown"
    assert phase_in_trans(pedigree, a, {"c": "het", "f": "het", "m": "het"}, "c") == "unknown"
