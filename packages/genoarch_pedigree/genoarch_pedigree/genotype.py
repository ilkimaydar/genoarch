"""Genotype checks for a candidate variant (task S16-04): Mendelian errors, sex and ploidy consistency, twin concordance, proband origin and phase.

Genotype codes are the S16 section 2 vocabulary (`ref`, `het`, `hom`, `hemi`, `nocall`); `nocall` and any unknown code mean untyped. The autosomal rule is
the one of the S16 reference (a child that carries the allele while every parent is typed a non-carrier is a de novo candidate, a warning; any other
incompatibility is a Mendelian error). The X-linked rules are this package's extension of that rule (a hemizygous father passes his X to daughters only,
a son takes his X from his mother alone; non-PAR sites only, the pseudo-autosomal regions are not modelled). Origin labels are the S16 section 4.5 ones.
Research use only.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from .model import GENOTYPE_CODES, Check, Pedigree, S16InputError
from .validate import make_check

STATE = {"ref": 0, "het": 1, "hom": 2, "hemi": 1}  # copies of the candidate allele; a hemizygous carrier has one
CARRIER = ("het", "hom", "hemi")


def clean_genotypes(pedigree: Pedigree, raw: Optional[Mapping[str, Any]]) -> tuple[dict[str, str], list[Check]]:
    """Keep the calls that count (ref, het, hom, hemi) for persons in the pedigree. `nocall` is untyped; an unknown code or an unknown id is skipped
    and reported as a warning. A genotype table that is not a mapping of text to text is the caller's bug (`S16InputError`)."""
    if raw is None:
        return {}, []
    if not isinstance(raw, Mapping):
        raise S16InputError("E_GENOTYPES_TYPE", "genotypes")
    known = {p.id for p in pedigree.persons}
    kept: dict[str, str] = {}
    odd_codes: list[str] = []
    odd_ids: list[str] = []
    for pid, call in raw.items():
        if not isinstance(pid, str) or not isinstance(call, str):
            raise S16InputError("E_GENOTYPES_TYPE", "genotypes")
        if pid not in known:
            odd_ids.append(pid)
        elif call in STATE:
            kept[pid] = call
        elif call not in GENOTYPE_CODES:
            odd_codes.append(pid)
    checks = []
    if odd_codes:
        checks.append(make_check("W_GENOTYPE_CODE_UNKNOWN", odd_codes))
    if odd_ids:
        checks.append(make_check("W_GENOTYPE_UNKNOWN_PERSON", odd_ids))
    return kept, checks


def _is_carrier(call: Optional[str]) -> bool:
    return call in CARRIER


def _is_autosomal_carrier(call: Optional[str]) -> bool:
    return call in ("het", "hom")


def _transmit_range(state: Optional[int]) -> tuple[int, int]:
    """The fewest and most copies of the allele a parent can pass on, given the parent's copies (None: untyped)."""
    if state is None:
        return (0, 1)
    return (1 if state == 2 else 0, 0 if state == 0 else 1)


def genotype_checks(pedigree: Pedigree, geno: Mapping[str, str], mode: str) -> list[Check]:
    """Ploidy, twin and Mendelian findings for one candidate (`mode` is AD, AR or XL)."""
    by = pedigree.by_id()
    out: list[Check] = []

    def count(pid: Optional[str]) -> Optional[int]:
        call = geno.get(pid) if pid else None
        return STATE[call] if call is not None else None

    bad_ploidy = []
    for p in pedigree.persons:
        call = geno.get(p.id)
        if call is None:
            continue
        if mode != "XL" and call == "hemi":
            bad_ploidy.append(p.id)
        elif mode == "XL" and ((p.sex == "M" and call in ("het", "hom")) or (p.sex == "F" and call == "hemi")):
            bad_ploidy.append(p.id)
    if bad_ploidy:
        out.append(make_check("E_PLOIDY_MISMATCH", bad_ploidy))
    discordant = []
    for p in pedigree.persons:
        if p.mz_twin_of in by and p.id in geno and p.mz_twin_of in geno and STATE[geno[p.id]] != STATE[geno[p.mz_twin_of]]:
            discordant += [p.id, p.mz_twin_of]
    if discordant:
        out.append(make_check("E_MZ_TWIN_DISCORDANT", discordant))
    skip = set(bad_ploidy)
    for p in pedigree.persons:
        child = count(p.id)
        if child is None or p.id in skip:
            continue
        father = count(p.father) if p.father not in skip else None
        mother = count(p.mother) if p.mother not in skip else None
        if mode == "XL" and p.sex == "M":
            if mother is None:
                continue
            low, high = _transmit_range(mother)
        else:
            if father is None and mother is None:
                continue
            f_low, f_high = _transmit_range(father)
            m_low, m_high = _transmit_range(mother)
            if mode == "XL":
                f_low, f_high = (min(1, father), min(1, father)) if father is not None else (0, 1)  # a hemizygous father passes his X to every daughter
            low, high = f_low + m_low, f_high + m_high
        if low <= child <= high:
            continue
        if high == 0 and child >= 1:
            out.append(make_check("W_DE_NOVO_CANDIDATE", [p.id]))
        else:
            out.append(make_check("E_MENDELIAN_ERROR", [p.id]))
    return out


def origin(pedigree: Pedigree, geno: Mapping[str, str], proband: str, mode: str = "AD") -> dict[str, str]:
    """The proband's origin of the candidate allele from typed parents (S16 section 4.5): inherited_maternal, inherited_paternal, inherited_both,
    de_novo_candidate (every relevant parent typed a non-carrier; parentage must be confirmed and parental mosaicism stays a caveat), possible_de_novo
    or undetermined. For an X-linked son only the mother counts: a son takes his X from her alone."""
    person = pedigree.by_id()[proband]
    father = geno.get(person.father) if person.father else None
    mother = geno.get(person.mother) if person.mother else None
    carries = _is_carrier
    if mode == "XL" and person.sex == "M":
        if mother == "ref":
            note = "mother typed non-carrier; a son takes his X from her alone; needs confirmed parentage and a mosaicism caveat"
            return {"proband_origin": "de_novo_candidate", "note": note}
        if carries(mother):
            return {"proband_origin": "inherited_maternal", "note": "X-linked, taken from the mother"}
        return {"proband_origin": "undetermined", "note": "mother untyped"}
    if father == "ref" and mother == "ref":
        return {"proband_origin": "de_novo_candidate", "note": "both parents typed non-carriers; needs confirmed parentage and a mosaicism caveat"}
    if carries(father) and not carries(mother):
        return {"proband_origin": "inherited_paternal", "note": "mother " + ("typed non-carrier" if mother == "ref" else "untyped")}
    if carries(mother) and not carries(father):
        return {"proband_origin": "inherited_maternal", "note": "father " + ("typed non-carrier" if father == "ref" else "untyped")}
    if carries(father) and carries(mother):
        return {"proband_origin": "inherited_both", "note": "both parents carry the allele"}
    if "ref" in (father, mother):
        return {"proband_origin": "possible_de_novo", "note": "one parent typed non-carrier, the other untyped"}
    return {"proband_origin": "undetermined", "note": "parents untyped"}


def phase_in_trans(pedigree: Pedigree, geno_a: Mapping[str, str], geno_b: Mapping[str, str], proband: str) -> str:
    """Phase of two variants in the proband from the parents' genotypes (trio logic only, S16 section 4.5 `phase_in_trans`): `trans` when each parent
    carries a different one of the two variants, `cis_or_unresolved` when one parent carries both and the other neither, otherwise `unknown`
    (a parent untyped at either variant, or the proband not a carrier of both)."""
    person = pedigree.by_id()[proband]
    if geno_a.get(proband) not in CARRIER or geno_b.get(proband) not in CARRIER or not person.father or not person.mother:
        return "unknown"
    father = (geno_a.get(person.father), geno_b.get(person.father))
    mother = (geno_a.get(person.mother), geno_b.get(person.mother))
    if None in father or None in mother:
        return "unknown"
    carries = _is_autosomal_carrier

    def only_a(pair: tuple) -> bool:
        return carries(pair[0]) and not carries(pair[1])

    def only_b(pair: tuple) -> bool:
        return carries(pair[1]) and not carries(pair[0])

    def both(pair: tuple) -> bool:
        return carries(pair[0]) and carries(pair[1])

    def neither(pair: tuple) -> bool:
        return not carries(pair[0]) and not carries(pair[1])

    if (only_a(father) and only_b(mother)) or (only_b(father) and only_a(mother)):
        return "trans"
    if (both(father) and neither(mother)) or (both(mother) and neither(father)):
        return "cis_or_unresolved"
    return "unknown"


__all__ = ["CARRIER", "STATE", "clean_genotypes", "genotype_checks", "origin", "phase_in_trans"]
