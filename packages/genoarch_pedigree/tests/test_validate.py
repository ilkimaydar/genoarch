"""S16-03: the structural validator; one planted-error test per code of the check table, AT-4 and the planted-error harness of AT-7 (synthetic
pedigrees only; CEPH1463 and 1000 Genomes trio sets are owner data and are not part of this package)."""
from __future__ import annotations

import random
from dataclasses import replace

import pytest
from genoarch_pedigree import CHECK_TABLE, Check, Pedigree, parse_ped, validate
from genoarch_pedigree.validate import errors_of, has_loop, make_check, proband_parents_consanguineous

from ._helpers import nuclear, ped, person, random_pedigree, syn_pedigree


def codes(checks) -> list[str]:
    return [c.code for c in checks]


def cousins() -> Pedigree:
    """First cousins who mate: a consanguinity loop (grandparents G1 and G2; their children A and B each have a child, and those two children mate)."""
    return ped(
        person("G1", sex="M", status="N"), person("G2", sex="F", status="N"),
        person("A", "G1", "G2", "M", "N"), person("B", "G1", "G2", "F", "N"),
        person("SA", sex="F", status="N"), person("SB", sex="M", status="N"),
        person("CA", "A", "SA", "F", "N"), person("CB", "SB", "B", "M", "N"),
        person("K", "CB", "CA", "F", "A"),
        proband="K",
    )


def test_a_clean_family_has_no_findings() -> None:
    """AT-4, the clean half: the spec's family and a nuclear family give no error or warning."""
    assert validate(syn_pedigree()) == []
    assert validate(nuclear()) == []


def scenarios():
    clean = nuclear()
    p = clean.persons

    def swap(index, **more):
        return replace(clean, persons=tuple(replace(q, **more) if i == index else q for i, q in enumerate(p)))

    two_a = ped(*p, replace(p[2], sex="M"), proband="C1")
    return {
        "E_CAP_PEDIGREE": (ped(*[person(f"x{i}", sex="M", status="N") for i in range(13)], proband="x0"), {}),
        "E_ID_SHAPE": (swap(2, id="bad id"), {}),
        "E_DUPLICATE_ID": (two_a, {}),
        "E_SELF_PARENT": (swap(2, father="C1"), {}),
        "E_MISSING_PARENT": (swap(2, father="ZZ"), {}),
        "E_SAME_FATHER_MOTHER": (swap(2, mother="F"), {}),
        "E_FATHER_CODED_FEMALE": (swap(0, sex="F"), {}),
        "E_MOTHER_CODED_MALE": (swap(1, sex="M"), {}),
        "W_PARENT_SEX_UNKNOWN": (swap(0, sex="U"), {}),
        "W_SINGLE_PARENT": (swap(2, mother=None), {}),
        "E_EXT_VALUE": (swap(2, liability_class="bad class!"), {}),
        "E_MZ_TWIN": (swap(2, mz_twin_of="NOBODY"), {}),
        "E_CYCLE": (swap(0, father="C1"), {}),
        "I_PEDIGREE_LOOP": (cousins(), {}),
        "I_CONSANGUINEOUS_MATING": (cousins(), {}),
        "W_DISCONNECTED": (ped(*p, person("X1", sex="M", status="A"), proband="C1"), {}),
        "W_NO_AFFECTED": (replace(clean, persons=tuple(replace(q, status="N") for q in p)), {}),
        "E_PROBAND_MISSING": (replace(clean, proband="NOBODY"), {}),
        "W_PROBAND_NOT_AFFECTED": (swap(2, status="N"), {}),
        "I_CONSANGUINITY_DECLARED_MISMATCH": (replace(clean, declared_consanguinity=True), {}),
        "E_SEX_REQUIRED_XL": (swap(2, sex="U"), {"mode": "XL"}),
    }


@pytest.mark.parametrize("code", sorted(scenarios()))
def test_each_planted_structural_error_is_flagged_with_its_code(code) -> None:
    pedigree, options = scenarios()[code]
    found = validate(pedigree, **options)
    assert code in codes(found)
    flagged = next(c for c in found if c.code == code)
    assert flagged.severity == CHECK_TABLE[code][0] and flagged.message == CHECK_TABLE[code][1] and flagged.hint == CHECK_TABLE[code][2]


def test_a_missing_proband_is_an_error_only_when_required() -> None:
    no_proband = replace(nuclear(), proband=None)
    assert "E_PROBAND_MISSING" not in codes(validate(no_proband))
    assert "E_PROBAND_MISSING" in codes(validate(no_proband, require_proband=True))


def test_the_size_cap_can_be_switched_off_or_changed() -> None:
    big = ped(*[person(f"x{i}", sex="M", status="N") for i in range(13)], proband="x0")
    assert "E_CAP_PEDIGREE" not in codes(validate(big, max_persons=None))
    assert "E_CAP_PEDIGREE" not in codes(validate(big, max_persons=13))
    assert "E_CAP_PEDIGREE" in codes(validate(nuclear(), max_persons=3))


@pytest.mark.parametrize("bad", ["1980-05-17", "17/05/1980", "19800517", "a" + chr(64) + "b" + ".example", "has space", "x" * 40])
def test_ids_that_look_like_dates_or_addresses_are_refused(bad) -> None:
    found = validate(ped(person(bad, sex="M", status="A"), proband=bad))
    assert "E_ID_SHAPE" in codes(found)


def test_check_table_is_self_consistent() -> None:
    for code, (severity, message, hint) in CHECK_TABLE.items():
        assert severity == {"E": "error", "W": "warn", "I": "info"}[code[0]]
        assert code[1] == "_" and message and isinstance(hint, str) and not message.endswith(" ")
        assert set(make_check(code, ["b", "a"]).ids) == {"a", "b"}
    assert isinstance(make_check("E_CYCLE", ["x"]), Check)


def test_every_code_of_the_table_has_a_test_somewhere() -> None:
    covered_here = set(scenarios())
    covered_elsewhere = {
        "E_MENDELIAN_ERROR", "E_PLOIDY_MISMATCH", "E_MZ_TWIN_DISCORDANT", "W_GENOTYPE_CODE_UNKNOWN", "W_GENOTYPE_UNKNOWN_PERSON",
        "W_DE_NOVO_CANDIDATE",  # test_genotype
        "E_RELATEDNESS_MISMATCH", "W_RELATEDNESS_UNKNOWN_SAMPLE", "I_IDENTITY_NOT_CHECKED",  # test_kinship
        "W_EXT_UNKNOWN_ID",  # test_parse_write
        "W_ENGINE_LIMIT",  # test_engine
    }
    assert set(CHECK_TABLE) == covered_here | covered_elsewhere


def test_findings_are_deduplicated_and_ordered_the_same_way_every_time() -> None:
    pedigree, _ = scenarios()["E_SELF_PARENT"]
    first, second = validate(pedigree), validate(pedigree)
    assert first == second and len({(c.code, c.ids) for c in first}) == len(first)


def test_loop_detection_does_not_flag_siblings_or_a_half_sibship() -> None:
    assert has_loop(nuclear(5)) == (False, 1)
    half = ped(
        person("F", sex="M", status="A"), person("M1", sex="F"), person("M2", sex="F"), person("A", "F", "M1", "F", "A"), person("B", "F", "M2", "M", "N"),
        proband="A",
    )
    assert has_loop(half) == (False, 1)
    assert has_loop(cousins())[0] is True
    assert proband_parents_consanguineous(cousins()) is True and proband_parents_consanguineous(nuclear()) is False


def test_errors_of_keeps_only_errors() -> None:
    found = validate(scenarios()["E_FATHER_CODED_FEMALE"][0])
    assert errors_of(found) and all(c.severity == "error" for c in errors_of(found))


def plant(pedigree: Pedigree, kind: str, rng: random.Random) -> Pedigree:
    """Plant one structural error (one of the seven structural kinds) in a copy of a clean pedigree."""
    people = list(pedigree.persons)
    children = [i for i, q in enumerate(people) if q.father and q.mother]
    index = rng.choice(children)
    child = people[index]
    if kind == "duplicate_id":
        people.append(replace(people[0]))
    elif kind == "self_parent":
        people[index] = replace(child, father=child.id)
    elif kind == "missing_parent":
        people[index] = replace(child, mother="GHOST")
    elif kind == "same_father_mother":
        people[index] = replace(child, mother=child.father)
    elif kind == "father_coded_female":
        father = next(i for i, q in enumerate(people) if q.id == child.father)
        people[father] = replace(people[father], sex="F")
    elif kind == "mother_coded_male":
        mother = next(i for i, q in enumerate(people) if q.id == child.mother)
        people[mother] = replace(people[mother], sex="M")
    elif kind == "cycle":
        father = next(i for i, q in enumerate(people) if q.id == child.father)
        people[father] = replace(people[father], father=child.id)
    return replace(pedigree, persons=tuple(people))


PLANTED = {"duplicate_id": "E_DUPLICATE_ID", "self_parent": "E_SELF_PARENT", "missing_parent": "E_MISSING_PARENT", "same_father_mother": "E_SAME_FATHER_MOTHER",
           "father_coded_female": "E_FATHER_CODED_FEMALE", "mother_coded_male": "E_MOTHER_CODED_MALE", "cycle": "E_CYCLE"}


def test_planted_error_harness_flags_at_least_99_percent_and_never_flags_clean_pedigrees() -> None:
    """AT-4 and the harness of S16-11 (the synthetic half of AT-7): 200 seeded pedigrees, each with each planted error; clean ones raise no error."""
    rng = random.Random(1607)
    planted = flagged = clean_errors = 0
    for _ in range(200):
        clean = random_pedigree(rng)
        clean_errors += bool(errors_of(validate(clean)))
        for kind, code in PLANTED.items():
            planted += 1
            flagged += code in codes(validate(plant(clean, kind, rng)))
    assert planted == 1400 and clean_errors == 0
    assert flagged / planted >= 0.99


def test_random_pedigrees_are_connected_and_inside_the_cap() -> None:
    rng = random.Random(7)
    for _ in range(50):
        pedigree = random_pedigree(rng)
        assert 6 <= len(pedigree.persons) <= 12 and has_loop(pedigree) == (False, 1)


def test_validator_reads_a_ped_text_from_the_spec_family() -> None:
    parsed = parse_ped("F1 a 0 0 1 2\nF1 b 0 0 2 1\nF1 c a b 1 2\n").pedigree
    assert validate(replace(parsed, proband="c")) == []
