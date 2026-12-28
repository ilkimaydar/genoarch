"""Sex, trio and relatedness checks, and the `permits` block (S02 sections 4.6 and 4.7, task T-10).

Biological signals (a sex mismatch, an unexpected relationship) are reported and never gate the file; only the analyses that need the relationship are withheld
(`permits.denovo` and `permits.segregation`), and the scoped abstention IDENTITY_FAILURE says so (S02 section 5). All names in the output are the
pseudonyms S1..Sn.

Formulas written from memory and marked UNVERIFIED because neither paper was read in this session: the KING-robust kinship estimator
(10.1093/bioinformatics/btq559, cited by S02 section 4.6 without a formula) and the PLINK-style F coefficient (S02 section 4.6 gives only the 0.2 and
0.8 cut-offs).
The pseudo-autosomal region boundaries below are also from memory (UNVERIFIED); S02 section 4.6 says only "PAR boundaries per build".
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Optional

from .models import Declared, Finding, PedMember, Permits, QcThresholds, Relatedness, S02Variant, SexReport

PAR_X: dict[str, tuple[tuple[int, int], ...]] = {  # UNVERIFIED, from memory of the GRC assembly definitions
    "GRCh37": ((60001, 2699520), (154931044, 155260560)),
    "GRCh38": ((10001, 2781479), (155701383, 156030895)),
}
AUTOSOMES = frozenset(str(n) for n in range(1, 23))


def _in_par(build: Optional[str], pos: int) -> bool:
    return any(lo <= pos <= hi for lo, hi in PAR_X.get(build or "", ()))


def sex_report(
    variants: Sequence[S02Variant],
    sample: str,
    *,
    declared: Optional[str],
    build: Optional[str],
    th: QcThresholds,
    allele_freq: Optional[Callable[[str], Optional[float]]] = None,
) -> tuple[SexReport, list[Finding]]:
    """X non-PAR F coefficient (needs `allele_freq(variant_id)`, injected) and chrY calls. Without a frequency source the F part is `unassessable`."""
    y_calls = any(v.contig == "Y" and (c := v.calls.get(sample)) is not None and c.gt is not None and any(a == 1 for a in c.gt) for v in variants)
    n = obs_hom = 0
    exp_hom = 0.0
    if allele_freq is not None and build in PAR_X:
        for v in variants:
            call = v.calls.get(sample)
            if v.contig != "X" or _in_par(build, v.pos) or call is None or call.gt is None or None in call.gt or len(call.gt) != 2:
                continue
            q = allele_freq(v.id)
            if q is None or not 0.0 < q < 1.0:
                continue
            n += 1
            obs_hom += call.gt[0] == call.gt[1]
            exp_hom += 1.0 - 2.0 * q * (1.0 - q)
    if n < 2 or n - exp_hom <= 0:
        return SexReport(declared=declared, inferred=None, f_x_nonpar=None, y_calls=y_calls, state="unassessable"), []
    f_value = (obs_hom - exp_hom) / (n - exp_hom)
    inferred = "M" if f_value > th.sex_f_male_min else "F" if f_value < th.sex_f_female_max else "unknown"
    state = "ok" if (declared is None or inferred == "unknown" or inferred == declared) else "mismatch"
    findings = []
    if state == "mismatch":
        findings.append(
            Finding(
                code="SEX_DECLARED_MISMATCH",
                text="The sex inferred from the X chromosome differs from the declared sex. This is reported, not used to stop the analysis.",
            )
        )
    return SexReport(declared=declared, inferred=inferred, f_x_nonpar=round(f_value, 3), y_calls=y_calls, state=state), findings


def _gt_pair(variant: S02Variant, sample: str) -> Optional[tuple[int, int]]:
    call = variant.calls.get(sample)
    if call is None or call.gt is None or len(call.gt) != 2 or None in call.gt:
        return None
    return (int(call.gt[0] or 0), int(call.gt[1] or 0))


def mendel_error_rate(variants: Sequence[S02Variant], child: str, father: str, mother: str) -> tuple[int, int]:
    """`(errors, informative sites)` over autosomal sites where all three have called diploid genotypes. A child genotype is an error when no
    assignment of one allele from each parent explains it."""
    errors = sites = 0
    for v in variants:
        if v.contig not in AUTOSOMES:
            continue
        c, f, m = _gt_pair(v, child), _gt_pair(v, father), _gt_pair(v, mother)
        if c is None or f is None or m is None:
            continue
        sites += 1
        if not ((c[0] in f and c[1] in m) or (c[1] in f and c[0] in m)):
            errors += 1
    return errors, sites


def kinship_king(variants: Sequence[S02Variant], a: str, b: str) -> Optional[float]:
    """KING-robust kinship (UNVERIFIED formula, from memory): (N_het_het - 2 * N_opposite_homozygotes) / (N_het_a + N_het_b) over sites called in both."""
    het_het = opposite = het_a = het_b = 0
    used = 0
    for v in variants:
        if v.contig not in AUTOSOMES:
            continue
        ga, gb = _gt_pair(v, a), _gt_pair(v, b)
        if ga is None or gb is None:
            continue
        used += 1
        a_het, b_het = ga[0] != ga[1], gb[0] != gb[1]
        het_a += a_het
        het_b += b_het
        het_het += a_het and b_het
        opposite += (not a_het and not b_het) and ga[0] != gb[0]
    if used == 0 or het_a + het_b == 0:
        return None
    return round((het_het - 2 * opposite) / (het_a + het_b), 4)


def resolve_pedigree(declared: Declared, sample_map: dict[str, str]) -> list[tuple[str, str, str]]:
    """`(child, father, mother)` pseudonym triples for pedigree rows whose three sample names are all in the file. Rows with a parent missing are left out."""
    by_name = {name: pseudo for pseudo, name in sample_map.items()}
    triples = []
    for member in declared.pedigree:
        if member.father and member.mother and member.id in by_name and member.father in by_name and member.mother in by_name:
            triples.append((by_name[member.id], by_name[member.father], by_name[member.mother]))
    return triples


def check_relationships(variants: Sequence[S02Variant], triples: Sequence[tuple[str, str, str]], th: QcThresholds) -> tuple[list[Relatedness], Optional[str]]:
    """One row per declared parent-child pair. Returns the rows and, when a declared relationship is not supported, the detail text for IDENTITY_FAILURE."""
    rows: list[Relatedness] = []
    problems: list[str] = []
    for child, father, mother in triples:
        errors, sites = mendel_error_rate(variants, child, father, mother)
        rate = round(errors / sites, 4) if sites else None
        for parent in (father, mother):
            kin = kinship_king(variants, child, parent)
            if sites < th.min_trio_sites or kin is None:
                state = "unassessable"
            elif rate is not None and rate <= th.mendel_error_max and kin >= th.kinship_first_degree_min:
                state = "consistent"
            else:
                state = "inconsistent"
                problems.append(f"{child} with {parent}: kinship {kin}, Mendelian error rate {rate} over {sites} sites")
            rows.append(Relatedness(a=parent, b=child, kinship=kin, mendel_error_rate=rate, state=state))
    return rows, ("; ".join(problems) if problems else None)


def permits_for(*, verdict_pass: bool, trio_states: Sequence[str], denovo_limited: bool, has_trio: bool) -> Permits:
    """S02 section 4.7: a pedigree mismatch disables de novo and segregation only. `mito` is "n/a" in this release (no rule in the notes: UNVERIFIED)."""
    if not verdict_pass:
        return Permits(singleton=False, recessive=False, denovo=False, segregation=False, mito="n/a")
    if not has_trio:
        return Permits(singleton=True, recessive=True, denovo="n/a", segregation="n/a", mito="n/a")
    if any(s == "inconsistent" for s in trio_states):
        return Permits(singleton=True, recessive=True, denovo=False, segregation=False, mito="n/a")
    if any(s == "unassessable" for s in trio_states):
        return Permits(singleton=True, recessive=True, denovo="limited", segregation="limited", mito="n/a")
    return Permits(singleton=True, recessive=True, denovo="limited" if denovo_limited else True, segregation=True, mito="n/a")


__all__ = ["PedMember", "check_relationships", "kinship_king", "mendel_error_rate", "permits_for", "resolve_pedigree", "sex_report"]
