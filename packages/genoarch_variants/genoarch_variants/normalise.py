"""Splitting, normalisation and record-level QC with a reason code for every record kept, flagged or dropped (S02 sections 4.4 and 4.7, task T-06).

Key building, trimming and left alignment come from `genoarch_interop.normalise_variant`, which takes the reference as a function. Reference slices that do
not hold a record's window give interop's `E_REFERENCE_UNAVAILABLE`; S02 section 4.4 then says "left-trimmed only and flagged `unnormalisable`", and that is
what happens when the record could still slide left (an SNV or a provably left-aligned indel needs no reference and is not flagged).

The reason codes are this package's own names (S02 section 4.7 asks QC to name what it removes but lists no codes; UNVERIFIED as a vocabulary). Their
thresholds come from `QcThresholds`, named and versioned. A dropped record is counted by reason and not kept; a flagged record stays in the set with its codes.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from genoarch_interop import normalise_variant
from genoarch_interop.contigs import normalise_contig

from .models import Counts, QcThresholds, S02Variant, SampleCall
from .reference import ReferenceSlices
from .vcf import Call, ParsedVcf

KEPT, FLAGGED, DROPPED = "kept", "flagged", "dropped"

# code -> (disposition, plain text, source of the rule)
RECORD_REASONS: dict[str, tuple[str, str, str]] = {
    "KEPT_ALL_GATES": (KEPT, "passes every named threshold", "this package"),
    "FLAG_FILTER_NOT_PASS": (FLAGGED, "the FILTER column names a failed filter", "VCF FILTER column (from memory of the specification: UNVERIFIED)"),
    "FLAG_LOW_DEPTH": (FLAGGED, "a carrier call has depth below the minimum", "S03 section 4.5 default DP >= 10 (UNVERIFIED there)"),
    "FLAG_LOW_GQ": (FLAGGED, "a carrier call has genotype quality below the minimum", "S03 section 4.5 default GQ >= 20 (UNVERIFIED there)"),
    "FLAG_HET_BALANCE": (FLAGGED, "a heterozygous call has an allele balance outside the band", "S03 section 4.5 default 0.25 to 0.75 (UNVERIFIED there)"),
    "FLAG_UNNORMALISABLE": (FLAGGED, "left-trimmed only: the reference slices do not cover it and it could slide left", "S02 section 4.4"),
    "DROP_NO_ALT": (DROPPED, "the ALT column has no allele, so the record is not a variant", "interop E_NO_ALT"),
    "DROP_SYMBOLIC_ALLELE": (DROPPED, "a symbolic or breakend allele: structural variants are out of scope", "S02 section 4.2 (SV-only files out of scope)"),
    "DROP_SPANNING_ALLELE": (DROPPED, "the * allele is a deletion that starts upstream and has no key of its own", "interop E_SPANNING_DELETION"),
    "DROP_UNKNOWN_CONTIG": (DROPPED, "the contig is not 1 to 22, X, Y or MT", "interop E_CONTIG_UNKNOWN"),
    "DROP_INVALID_ALLELE": (
        DROPPED,
        "an allele holds a base other than A, C, G and T, or is empty",
        "interop E_ALLELE_INVALID, E_ALLELE_AMBIGUOUS_BASE, E_ALLELE_EMPTY",
    ),
    "DROP_ALLELE_TOO_LONG": (DROPPED, "an allele is longer than the key cap after trimming", "interop E_ALLELE_TOO_LONG"),
    "DROP_NOT_A_VARIANT": (DROPPED, "REF and ALT are the same", "interop E_NOT_A_VARIANT"),
    "DROP_REF_MISMATCH": (DROPPED, "REF differs from the pinned reference slice", "interop E_REF_MISMATCH; S02 section 4.3 (REF concordance)"),
    "DROP_POSITION_INVALID": (DROPPED, "the position is not usable on this contig", "interop E_POS_INVALID, E_POS_OUT_OF_RANGE"),
    "DROP_DUPLICATE_KEY": (DROPPED, "a second allele record with the same normalised key", "this package (idempotence)"),
    "DROP_MALFORMED_FIELD": (DROPPED, "a position or genotype could not be read", "this package"),
}

_INTEROP_TO_REASON = {
    "E_CONTIG_UNKNOWN": "DROP_UNKNOWN_CONTIG",
    "E_NO_ALT": "DROP_NO_ALT",
    "E_SPANNING_DELETION": "DROP_SPANNING_ALLELE",
    "E_SYMBOLIC_ALLELE": "DROP_SYMBOLIC_ALLELE",
    "E_BREAKEND": "DROP_SYMBOLIC_ALLELE",
    "E_ALLELE_AMBIGUOUS_BASE": "DROP_INVALID_ALLELE",
    "E_ALLELE_INVALID": "DROP_INVALID_ALLELE",
    "E_ALLELE_EMPTY": "DROP_INVALID_ALLELE",
    "E_ALLELE_TOO_LONG": "DROP_ALLELE_TOO_LONG",
    "E_NOT_A_VARIANT": "DROP_NOT_A_VARIANT",
    "E_REF_MISMATCH": "DROP_REF_MISMATCH",
    "E_POS_INVALID": "DROP_POSITION_INVALID",
    "E_POS_OUT_OF_RANGE": "DROP_POSITION_INVALID",
    "E_INPUT_TYPE": "DROP_MALFORMED_FIELD",
    "E_KEY_SYNTAX": "DROP_MALFORMED_FIELD",
    "E_BUILD_UNKNOWN": "DROP_MALFORMED_FIELD",
    "E_BUILD_UNSUPPORTED": "DROP_MALFORMED_FIELD",
}


@dataclass
class NormalisationResult:
    variants: list[S02Variant] = field(default_factory=list)
    reasons: Counter = field(default_factory=Counter)  # reason code -> number of allele records
    dropped: Counter = field(default_factory=Counter)
    counts: Counts = field(default_factory=Counts)

    def disposition_counts(self) -> dict[str, int]:
        out = {KEPT: 0, FLAGGED: 0, DROPPED: 0}
        for v in self.variants:
            out[v.disposition] += 1
        out[DROPPED] = sum(self.dropped.values())
        return out


def _left_trim(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt = ref[1:], alt[1:]
        pos += 1
    return pos, ref, alt


def _key_for(chrom: str, pos: int, ref: str, alt: str, build: Optional[str], reference: Optional[ReferenceSlices]):
    """interop result and whether the record had to be left-trimmed only."""
    options = {"build": build} if build else {}
    if reference is not None:
        result = normalise_variant(chrom, pos, ref, alt, reference=reference.fetch, **options)
        if result.ok or result.code != "E_REFERENCE_UNAVAILABLE":
            return result, False
    result = normalise_variant(chrom, pos, ref, alt, **options)
    if result.ok or result.code != "E_ALIGNMENT_UNVERIFIED":
        return result, False
    new_pos, new_ref, new_alt = _left_trim(pos, ref.upper(), alt.upper())
    return normalise_variant(chrom, new_pos, new_ref, new_alt, assume_left_aligned=True, **options), True


def _recode(call: Call, allele_index: int) -> SampleCall:
    """Genotype of one split record: 0 stays 0, this ALT becomes 1, every other allele becomes missing (the bcftools rule is UNVERIFIED here)."""
    gt: Optional[tuple[Optional[int], ...]] = None
    if call.gt is not None:
        gt = tuple(0 if a == 0 else 1 if a == allele_index else None for a in call.gt)
    ad = None
    if call.ad is not None and len(call.ad) > allele_index:
        ad = (call.ad[0], call.ad[allele_index])
    return SampleCall(gt=gt, dp=call.dp, gq=call.gq, ad=ad)


def _carries(call: SampleCall) -> bool:
    return call.gt is not None and any(a == 1 for a in call.gt)


def _call_flags(calls: dict[str, SampleCall], th: QcThresholds) -> list[str]:
    flags: list[str] = []
    carriers = [c for c in calls.values() if _carries(c)]
    if any(c.dp is not None and c.dp < th.min_dp for c in carriers):
        flags.append("FLAG_LOW_DEPTH")
    if any(c.gq is not None and c.gq < th.min_gq for c in carriers):
        flags.append("FLAG_LOW_GQ")
    for c in carriers:
        if c.gt is not None and len(c.gt) == 2 and c.gt[0] != c.gt[1] and None not in c.gt and c.ad is not None and sum(c.ad) > 0:
            fraction = c.ad[1] / sum(c.ad)
            if not th.het_ab_low <= fraction <= th.het_ab_high:
                flags.append("FLAG_HET_BALANCE")
                break
    return flags


def normalise_records(parsed: ParsedVcf, *, build: Optional[str], reference: Optional[ReferenceSlices], th: QcThresholds) -> NormalisationResult:
    """Split multiallelic records, normalise each allele and give it one disposition with reason codes. Reference blocks are not variants and are skipped."""
    result = NormalisationResult()
    seen: set[str] = set()
    interop_build = build if build in ("GRCh37", "GRCh38") else None
    pseudonyms = tuple(parsed.sample_map)
    for record in parsed.variant_records:
        alleles = [(i, alt) for i, alt in enumerate(record.alts, start=1) if alt not in ("<*>", "<NON_REF>")]
        if record.malformed:
            result.dropped["DROP_MALFORMED_FIELD"] += 1
            result.reasons["DROP_MALFORMED_FIELD"] += 1
            continue
        if len(alleles) > 1:
            result.counts = result.counts.model_copy(update={"split_multiallelic": result.counts.split_multiallelic + 1})
        if not alleles:
            alleles = [(1, ".")]
        for index, alt in alleles:
            key, trimmed_only = _key_for(record.chrom, record.pos, record.ref, alt, interop_build, reference)
            if not key.ok:
                reason = _INTEROP_TO_REASON.get(key.code or "", "DROP_MALFORMED_FIELD")
                result.dropped[reason] += 1
                result.reasons[reason] += 1
                continue
            if key.key in seen:
                result.dropped["DROP_DUPLICATE_KEY"] += 1
                result.reasons["DROP_DUPLICATE_KEY"] += 1
                continue
            seen.add(key.key)
            calls = {name: _recode(call, index) for name, call in zip(pseudonyms, record.calls)}
            flags: list[str] = []
            if record.filter not in ("PASS", "."):
                flags.append("FLAG_FILTER_NOT_PASS")
            flags.extend(_call_flags(calls, th))
            if trimmed_only:
                flags.append("FLAG_UNNORMALISABLE")
            codes = tuple(flags) if flags else ("KEPT_ALL_GATES",)
            for code in codes:
                result.reasons[code] += 1
            changed = (normalise_contig(record.chrom), key.pos, key.ref, key.alt) != (
                normalise_contig(record.chrom),
                record.pos,
                record.ref.upper(),
                alt.upper(),
            )
            result.variants.append(
                S02Variant(
                    id=key.key or "",
                    contig=key.contig or "",
                    pos=key.pos or 0,
                    ref=key.ref or "",
                    alt=key.alt or "",
                    variant_class=key.variant_class or "",
                    disposition=FLAGGED if flags else KEPT,
                    reasons=codes,
                    calls=calls,
                    orig=(record.chrom, record.pos, record.ref, alt) if changed else None,
                )
            )
    c = result.counts
    klass = Counter(v.variant_class for v in result.variants)
    result.counts = c.model_copy(
        update={
            "snv": klass["snv"],
            "mnv": klass["mnv"],
            "indel": klass["insertion"] + klass["deletion"] + klass["indel"],
            "records": len(result.variants),
            "unnormalisable": result.reasons["FLAG_UNNORMALISABLE"],
        }
    )
    return result
