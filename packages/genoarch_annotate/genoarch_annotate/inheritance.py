"""Inheritance filters (S03 section 4.5, task S3-09): de novo, dominant inherited, recessive homozygous, compound heterozygous, X-linked and mitochondrial.

Every rule below is the spec's wording turned into code; a reading that goes beyond the wording is marked UNVERIFIED. The quality gates are explicit
parameters (`Params`: DP, GQ and the heterozygous allele-balance range; engineering defaults, UNVERIFIED in S03 section 4.5). A genotype that fails a gate is a
no-call, never a reference call: an unknown parent is not a reference parent. Nothing is dropped silently: a call that was considered and withheld is listed
in `withheld` with a reason code.

Limits (listed, not hidden): the pseudo-autosomal regions of X are not modelled (their coordinates are not in the spec), chrY has no model, runs of homozygosity
support for recessive calls needs Step 2's ROH output (shim not defined), and a de novo call needs both parents genotyped.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .codes import MODEL_NAMES
from .inputs import Params, S02Genotype, S02Variant
from .pedigree import Pedigree, Person

_GT = re.compile(r"^([01.])(?:[/|]([01.]))?$")
CARRIER_KINDS = frozenset({"het", "hom_alt", "hemi_alt", "alt"})
REF_KINDS = frozenset({"ref", "hemi_ref"})


@dataclass(frozen=True)
class Call:
    """A genotype call after the quality gates. `kind`: ref, het, hom_alt, hemi_ref, hemi_alt, alt (chrM carrier), nocall or missing."""

    kind: str
    alt_reads: Optional[int] = None
    reason: Optional[str] = None  # why a no-call (low_dp, low_gq, ...)
    heteroplasmy: Optional[float] = None

    @property
    def state(self) -> str:
        """carrier, ref or unknown (an unknown parent is never taken as reference)."""
        if self.kind in CARRIER_KINDS:
            return "carrier"
        if self.kind in REF_KINDS:
            return "ref"
        return "unknown"


def _nocall(reason: str, g: Optional[S02Genotype] = None) -> Call:
    return Call("nocall", g.ad[1] if g is not None and g.ad else None, reason)


def call_genotype(g: Optional[S02Genotype], chrom: str, sex: int, params: Params) -> Call:
    """Apply the quality gates and read the genotype. `sex` is 1 male, 2 female, 0 unknown (matters on chrX only)."""
    if g is None:
        return Call("missing", None, "sample_not_in_variant")
    match = _GT.match(g.gt)
    if match is None:
        return _nocall("unparseable_genotype", g)
    first, second = match.group(1), match.group(2)
    alleles = [first] if second is None else [first, second]
    if "." in alleles:
        return _nocall("no_call_gt", g)
    if g.dp is None or g.gq is None:
        return _nocall("quality_fields_missing", g)
    if g.dp < params.min_dp:
        return _nocall("low_dp", g)
    if g.gq < params.min_gq:
        return _nocall("low_gq", g)
    alt_count = sum(1 for allele in alleles if allele == "1")
    haploid = len(alleles) == 1
    alt_reads = g.ad[1] if g.ad else None
    if chrom == "MT":
        if alt_count == 0:
            return Call("ref", alt_reads)
        return Call("alt", alt_reads, None, g.heteroplasmy)
    male_x = chrom == "X" and sex == 1
    if haploid and not male_x:
        return _nocall("haploid_genotype_not_expected", g)
    if male_x:
        if len(alleles) == 2 and alt_count == 1:
            return _nocall("male_heterozygous_on_x", g)
        return Call("hemi_alt" if alt_count else "hemi_ref", alt_reads)
    if alt_count == 0:
        return Call("ref", alt_reads)
    if alt_count == 2:
        return Call("hom_alt", alt_reads)
    if g.ad is None:
        return _nocall("allele_balance_unknown", g)
    total = g.ad[0] + g.ad[1]
    if total == 0 or not params.ab_min <= g.ad[1] / total <= params.ab_max:
        return _nocall("allele_balance_out_of_range", g)
    return Call("het", alt_reads)


@dataclass(frozen=True)
class ModelVariant:
    """What the engine reads of one retained variant: identity, gene, the flags its frequency state implies, and its genotypes."""

    id: str
    chrom: str
    gene: Optional[str]
    flags: Tuple[str, ...]
    genotypes: Mapping[str, S02Genotype]


@dataclass
class ModelResult:
    models: Dict[str, List[Dict[str, Any]]]
    withheld: List[Dict[str, Any]]
    proband_calls: Dict[str, Call]


def _flags(*groups: Iterable[str]) -> List[str]:
    merged = set()
    for group in groups:
        merged.update(group)
    return sorted(merged)


def proband_calls(variants: Sequence[S02Variant], proband_id: str, sex: int, params: Params) -> Dict[str, Call]:
    """The proband's call at every variant (the pipeline uses it for the quality-gate exclusion before any model runs)."""
    return {v.id: call_genotype(v.genotypes.get(proband_id), v.chrom, sex, params) for v in variants}


def _origin(father: Call, mother: Call) -> str:
    """Which parent carries the allele: pat, mat, both, none, or unknown (either parent missing or no-call)."""
    if father.state == "unknown" or mother.state == "unknown":
        return "unknown"
    carries = (father.state == "carrier", mother.state == "carrier")
    return {(True, False): "pat", (False, True): "mat", (True, True): "both", (False, False): "none"}[carries]


def _pair_phase(origin_a: str, origin_b: str) -> Tuple[str, List[str]]:
    """Phase class of two proband-heterozygous variants of one gene from their parental origins (S03 section 4.5: trans_confirmed, cis or unknown)."""
    if {origin_a, origin_b} == {"pat", "mat"}:
        return "trans_confirmed", []
    if origin_a == origin_b and origin_a in ("pat", "mat"):
        return "cis", ["cis_not_compound_het"]
    flags = ["parental_origin_unknown"] if "unknown" in (origin_a, origin_b) else ["parental_origin_ambiguous"]
    return "unknown", flags


def infer_models(variants: Sequence[ModelVariant], pedigree: Pedigree, proband_id: str, params: Params) -> ModelResult:
    """Run every inheritance filter for the proband over the retained variants. `pedigree` must contain the proband (the pipeline checks)."""
    models: Dict[str, List[Dict[str, Any]]] = {name: [] for name in MODEL_NAMES}
    withheld: List[Dict[str, Any]] = []
    proband = pedigree.person(proband_id)
    assert proband is not None
    father_p, mother_p = pedigree.parents(proband_id)
    others: List[Person] = [p for p in pedigree.persons if p.iid != proband_id]

    def call_of(person: Optional[Person], v: ModelVariant) -> Call:
        if person is None:
            return Call("missing", None, "person_not_in_pedigree")
        return call_genotype(v.genotypes.get(person.iid), v.chrom, person.sex, params)

    def hold(v: ModelVariant, model: str, reason: str) -> None:
        withheld.append({"id": v.id, "model": model, "reason": reason})

    calls: Dict[str, Call] = {}
    het_by_gene: Dict[str, List[Tuple[ModelVariant, str]]] = {}
    for v in sorted(variants, key=lambda item: item.id):
        pcall = call_genotype(v.genotypes.get(proband_id), v.chrom, proband.sex, params)
        calls[v.id] = pcall
        fcall, mcall = call_of(father_p, v), call_of(mother_p, v)
        if v.chrom == "Y":
            continue
        if v.chrom == "MT":
            if pcall.kind == "alt":
                if mcall.state == "carrier":
                    note = [] if pcall.heteroplasmy is not None else ["heteroplasmy_not_reported"]
                    models["mt"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags, note)})
                elif mcall.state == "ref":
                    hold(v, "mt", "mother_does_not_carry")
                else:
                    hold(v, "mt", "parent_genotype_unavailable")
            continue
        if v.chrom == "X" and proband.sex == 0:
            hold(v, "xl", "proband_sex_unknown_for_x_linked")
            continue
        autosome_or_x_het = pcall.kind in ("het", "hemi_alt")
        # --- de novo (S03 section 4.5): proband het or male hemizygous; both parents reference with zero alt reads
        if autosome_or_x_het:
            if fcall.state == "unknown" or mcall.state == "unknown":
                hold(v, "de_novo", "parent_genotype_unavailable")
            elif fcall.state == "ref" and mcall.state == "ref":
                reads = (fcall.alt_reads, mcall.alt_reads)
                if None in reads:
                    hold(v, "de_novo", "parent_alt_reads_unknown")
                elif any(r > 0 for r in reads if r is not None):
                    hold(v, "de_novo", "parental_alt_reads_possible_mosaicism")
                else:
                    models["de_novo"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags)})
        # --- autosomal models
        if v.chrom not in ("X",):
            if pcall.kind == "het":
                relatives = [(p, call_of(p, v)) for p in others]
                affected_carriers = [p for p, c in relatives if p.affected is True and c.state == "carrier"]
                affected_ref = [p for p, c in relatives if p.affected is True and c.state == "ref"]
                unaffected_carriers = [p for p, c in relatives if p.affected is False and c.state == "carrier"]
                if affected_ref:
                    hold(v, "ad_inherited", "affected_relative_lacks_variant")
                elif affected_carriers:
                    extra = ["unaffected_carrier"] if unaffected_carriers else []
                    models["ad_inherited"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags, extra)})
                if v.gene:
                    het_by_gene.setdefault(v.gene, []).append((v, _origin(fcall, mcall)))
            elif pcall.kind == "hom_alt":
                extra = []
                for parent_call in (fcall, mcall):
                    if parent_call.state == "ref":
                        extra.append("possible_upd_or_deletion")
                    elif parent_call.state == "unknown":
                        extra.append("parent_genotype_unavailable")
                models["ar_hom"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags, extra)})
            continue
        # --- X-linked (S03 section 4.5): male hemizygous with a carrier mother; female homozygous (compound het below)
        if proband.sex == 1 and pcall.kind == "hemi_alt":
            if mcall.state == "carrier":
                models["xl"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags)})
            elif mcall.state == "unknown":
                hold(v, "xl", "parent_genotype_unavailable")
        elif proband.sex == 2 and pcall.kind == "hom_alt":
            extra = []
            if fcall.state != "carrier" or mcall.state != "carrier":
                extra.append("possible_upd_or_deletion" if "ref" in (fcall.state, mcall.state) else "parent_genotype_unavailable")
            models["xl"].append({"variants": [v.id], "gene": v.gene, "flags": _flags(v.flags, extra)})
        elif proband.sex == 2 and pcall.kind == "het" and v.gene:
            het_by_gene.setdefault(v.gene, []).append((v, _origin(fcall, mcall)))
    # --- compound heterozygous: two or more proband-heterozygous variants in one gene, one pair per entry
    for gene in sorted(het_by_gene):
        members = sorted(het_by_gene[gene], key=lambda item: item[0].id)
        for (a, origin_a), (b, origin_b) in itertools.combinations(members, 2):
            phase, extra = _pair_phase(origin_a, origin_b)
            target = "xl" if a.chrom == "X" else "ar_comp_het"
            models[target].append({"gene": gene, "variants": [a.id, b.id], "phase": phase, "flags": _flags(a.flags, b.flags, extra)})
    for name in MODEL_NAMES:
        models[name].sort(key=lambda entry: (str(entry.get("gene")), entry["variants"]))
    withheld.sort(key=lambda row: (row["id"], row["model"], row["reason"]))
    return ModelResult(models, withheld, calls)


def unconfirmed_views(
    variants: Sequence[S02Variant], proband_id: str, proband_sex: int, params: Params, gene_of: Mapping[str, Optional[str]]
) -> List[Dict[str, Any]]:
    """Singleton patterns (S03 section 4.5): homozygous, hemizygous and same-gene heterozygous pairs, labelled as not inheritance evidence."""
    label = "not inheritance evidence"
    views: List[Dict[str, Any]] = []
    het_by_gene: Dict[str, List[str]] = {}
    for v in sorted(variants, key=lambda item: item.id):
        call = call_genotype(v.genotypes.get(proband_id), v.chrom, proband_sex, params)
        if call.kind == "hom_alt":
            views.append({"kind": "homozygous", "variants": [v.id], "gene": gene_of.get(v.id), "label": label})
        elif call.kind == "hemi_alt":
            views.append({"kind": "hemizygous", "variants": [v.id], "gene": gene_of.get(v.id), "label": label})
        elif call.kind == "het" and gene_of.get(v.id):
            het_by_gene.setdefault(str(gene_of[v.id]), []).append(v.id)
    for gene in sorted(het_by_gene):
        for first, second in itertools.combinations(het_by_gene[gene], 2):
            views.append({"kind": "same_gene_het_pair", "variants": [first, second], "gene": gene, "phase": "unknown", "label": label})
    return views


def mendelian_error_fraction(variants: Sequence[S02Variant], pedigree: Pedigree, proband_id: str, params: Params) -> Optional[float]:
    """Fraction of informative autosomal trio sites where the proband's call is impossible without a de novo event of a kind other than a new het allele.

    Hard errors only: proband hom_alt with a reference parent, proband reference with a hom_alt parent. Returns None when there is no full trio or no
    informative site.
    """
    proband = pedigree.person(proband_id)
    father, mother = pedigree.parents(proband_id)
    if proband is None or father is None or mother is None:
        return None
    informative = errors = 0
    for v in variants:
        if v.chrom in ("X", "Y", "MT"):
            continue
        p = call_genotype(v.genotypes.get(proband_id), v.chrom, proband.sex, params)
        f = call_genotype(v.genotypes.get(father.iid), v.chrom, father.sex, params)
        m = call_genotype(v.genotypes.get(mother.iid), v.chrom, mother.sex, params)
        if "nocall" in (p.kind, f.kind, m.kind) or "missing" in (p.kind, f.kind, m.kind):
            continue
        informative += 1
        if (p.kind == "hom_alt" and "ref" in (f.kind, m.kind)) or (p.kind == "ref" and "hom_alt" in (f.kind, m.kind)):
            errors += 1
    return errors / informative if informative else None
