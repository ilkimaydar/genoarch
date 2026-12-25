"""Sub-step 7e: the long-read evidence slot (SB6 sections 2, 4 and 5; research use only).

7e tells a researcher who holds long-read calls which short-read candidates the long reads support, what they add, and whether two heterozygous
variants lie on different haplotypes. It calls nothing itself and produces no score: `p_calibrated` is None and `guarantee` is "none" (SB6 section 5).
A long-read result never changes a rank here. Long-read-only calls in candidate genes are handed to S20 or S02 as new events.

Gates, in order (SB6 section 4, point 1): the pipeline stamp must be in the registry of pipelines with public benchmark evidence (`PIPE`); the
long-read build must equal the short-read build and be a supported one (`BUILD`); the identity concordance must reach the registry's minimum (`ID`,
0.95 in the example, "my pick"). A failed gate abstains the whole set with the exact S07E message, and short-read results are untouched.

Per candidate: `concordant`, `short_read_only` (callable site, no long-read support: not a false positive) or `not_comparable` (site not callable).
SNV candidates are matched on the normalised `chrom-pos-ref-alt` key from `genoarch_interop` (SB6 conflict row 14); structural calls are matched with
the registry's SV parameters, which are fixture values here (the real ones come from S20). Phase (point 4): both phased, same chromosome, same phase
set, opposite haplotypes is `trans_confirmed`; the same haplotype is `cis`; anything else is `unknown`. This is stricter than the VCF text, because a
false `trans_confirmed` would mislead S03 and S16: only the genotypes 0|1 and 1|0 are read, so a multi-allelic or missing-allele genotype is `unknown`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal, Optional

from genoarch_interop import normalise_contig, normalise_variant
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .messages import RESOLVES_7E, render_7e
from .models import Label, Prob, Symbol, Token, parse_model

CONCORDANCE_LABELS = ("concordant", "short_read_only", "long_read_only", "not_comparable")  # SB6 section 2; C18 keeps the set closed
PHASE_VALUES = ("trans_confirmed", "cis", "unknown")  # the S03 values (SB6 section 2)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True, hide_input_in_errors=True)


class PipelineEntry(_Strict):
    platform: Label
    caller: Label
    versions: Annotated[list[Label], Field(min_length=1)]
    source: Label


class SvMatch(_Strict):
    """Structural-variant matching parameters. UNVERIFIED: the values come from S20 (SB6 conflict row 6); the example file holds fixture values."""

    max_start_diff_bp: Annotated[int, Field(ge=0)]
    min_size_ratio: Annotated[float, Field(gt=0.0, le=1.0)]
    note: Optional[Annotated[str, Field(max_length=200)]] = Field(default=None, alias="_note")


class PipelineRegistry(_Strict):
    registry_version: Label
    supported_builds: Annotated[list[Label], Field(min_length=1)]
    pipelines: list[PipelineEntry]
    min_identity: Prob
    sv_match: SvMatch


class ShortRead(_Strict):
    build: Label


class _Variant(_Strict):
    chrom: Label
    pos: Annotated[int, Field(ge=1)]
    ref: Optional[Annotated[str, Field(pattern=r"^[ACGT]{1,200}$")]] = None
    alt: Optional[Annotated[str, Field(pattern=r"^[ACGT]{1,200}$")]] = None
    end: Optional[Annotated[int, Field(ge=1)]] = None
    svtype: Optional[Label] = None
    gene: Symbol
    kind: Literal["snv", "sv"] = Field(alias="class")

    @model_validator(mode="after")
    def _shape(self) -> "_Variant":
        if self.kind == "snv" and (self.ref is None or self.alt is None):
            raise ValueError("an snv needs ref and alt")
        if self.kind == "sv" and (self.end is None or self.svtype is None or self.end <= self.pos):
            raise ValueError("an sv needs svtype and an end after pos")
        return self


class LRCandidate(_Variant):
    id: Token


class LRCall(_Variant):
    id: Token
    gt: Annotated[str, Field(pattern=r"^[0-9.][|/][0-9.]$")]
    ps: Optional[Annotated[int, Field(ge=0)]] = None


class PipelineStamp(_Strict):
    platform: Label
    caller: Label
    version: Label


class Pair(_Strict):
    id: Token
    a: Token
    b: Token


class LongReadSet(_Strict):
    set_id: Token
    build: Label
    pipeline: PipelineStamp
    identity_concordance: Prob
    callable_regions: list[tuple[Label, Annotated[int, Field(ge=1)], Annotated[int, Field(ge=1)]]] = Field(alias="callable")
    calls: list[LRCall]


class LongReadCase(_Strict):
    case_id: Token
    registry: PipelineRegistry
    short_read: ShortRead
    genes_of_interest: list[Symbol] = Field(default_factory=list)
    candidates: list[LRCandidate]
    pairs: list[Pair] = Field(default_factory=list)
    long_read_sets: list[LongReadSet]

    @model_validator(mode="after")
    def _pairs_resolve(self) -> "LongReadCase":
        ids = [candidate.id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate ids")
        if any(pair.a not in ids or pair.b not in ids for pair in self.pairs):
            raise ValueError("a pair names an unknown candidate")
        return self


def load_case(raw: Mapping[str, Any], *, allow_synthetic_header: bool = False) -> LongReadCase:
    """Validate a 7e case; any extra field (read names, alignment records) refuses the whole bundle (`S07-BUNDLE-INVALID`)."""
    return parse_model(LongReadCase, raw, allow_synthetic_header=allow_synthetic_header)


def phase_call(first: Optional[LRCall], second: Optional[LRCall]) -> tuple[str, str]:
    """The phase of a heterozygous pair from two long-read calls, with the reason (SB6 section 4, point 4). Only 0|1 and 1|0 are read."""
    if first is None or second is None:
        return "unknown", "NOT_IN_LONG_READ_SET"
    if normalise_contig(first.chrom) != normalise_contig(second.chrom):
        return "unknown", "DIFFERENT_CHROMOSOME"
    for call in (first, second):
        if "|" not in call.gt:
            return "unknown", "UNPHASED"
        left, right = call.gt.split("|")
        if left == right:
            return "unknown", "NOT_HETEROZYGOUS"
        if call.gt not in ("0|1", "1|0"):
            return "unknown", "GENOTYPE_NOT_SUPPORTED"  # UNVERIFIED reason word: multi-allelic or missing-allele genotypes are not read
    if first.ps is None or second.ps is None:
        return "unknown", "PS_MISSING"
    if first.ps != second.ps:
        return "unknown", "DIFFERENT_PHASE_SET"
    return ("trans_confirmed" if first.gt != second.gt else "cis"), "SAME_PHASE_SET"


def _callable_at(chrom: str, pos: int, regions: list[tuple[str, int, int]]) -> bool:
    name = normalise_contig(chrom)
    return any(normalise_contig(region[0]) == name and region[1] <= pos <= region[2] for region in regions)


def _snv_key(variant: _Variant, build: str) -> tuple[Optional[str], Optional[str]]:
    result = normalise_variant(variant.chrom, variant.pos, variant.ref, variant.alt, build=build)
    return (result.key, None) if result.ok else (None, str(result.code))


def _sv_matches(candidate: LRCandidate, call: LRCall, params: SvMatch) -> bool:
    if call.kind != "sv" or candidate.svtype != call.svtype or normalise_contig(candidate.chrom) != normalise_contig(call.chrom):
        return False
    size_candidate, size_call = (candidate.end or 0) - candidate.pos, (call.end or 0) - call.pos
    return (
        abs(candidate.pos - call.pos) <= params.max_start_diff_bp and min(size_candidate, size_call) / max(size_candidate, size_call) >= params.min_size_ratio
    )


def _abstained(long_read_set: LongReadSet, code: str, n: int, **fields: Any) -> dict[str, Any]:
    return {
        "set_id": long_read_set.set_id,
        "state": "abstained",
        "code": code,
        "resolves_with": RESOLVES_7E[code],
        "message": render_7e(code, n, **fields),
        "p_calibrated": None,
        "guarantee": "none",
    }


def run_7e(case: LongReadCase) -> list[dict[str, Any]]:
    """Compare every long-read set with the short-read candidates; one `LongReadEvidence` record per set (SB6 section 2)."""
    registry, short_build = case.registry, case.short_read.build
    count = len(case.candidates)
    genes = {candidate.gene for candidate in case.candidates} | set(case.genes_of_interest)
    records: list[dict[str, Any]] = []
    for long_read_set in case.long_read_sets:
        stamp = long_read_set.pipeline
        listed = any(stamp.platform == entry.platform and stamp.caller == entry.caller and stamp.version in entry.versions for entry in registry.pipelines)
        if not listed:
            records.append(_abstained(long_read_set, "PIPE", count, caller=stamp.caller, version=stamp.version, registry=registry.registry_version))
            continue
        if long_read_set.build not in registry.supported_builds or long_read_set.build != short_build:
            records.append(
                _abstained(long_read_set, "BUILD", count, build=long_read_set.build, sr_build=short_build, supported=", ".join(registry.supported_builds))
            )
            continue
        if long_read_set.identity_concordance < registry.min_identity:
            records.append(_abstained(long_read_set, "ID", count, actual=long_read_set.identity_concordance, valid=registry.min_identity))
            continue
        snv_calls: dict[str, LRCall] = {}
        for call in long_read_set.calls:
            if call.kind == "snv":
                key, _ = _snv_key(call, short_build)
                if key is not None:
                    snv_calls.setdefault(key, call)
        matched: dict[str, LRCall] = {}
        used: set[str] = set()
        candidate_records: list[dict[str, Any]] = []
        for candidate in case.candidates:
            record: dict[str, Any] = {"candidate_id": candidate.id}
            call: Optional[LRCall] = None
            if candidate.kind == "snv":
                key, refusal = _snv_key(candidate, short_build)
                if key is None:
                    record.update(concordance="not_comparable", reason=f"KEY_REFUSED:{refusal}")
                    candidate_records.append(record)
                    continue
                call = snv_calls.get(key)
            else:
                call = next((item for item in long_read_set.calls if _sv_matches(candidate, item, registry.sv_match)), None)
            if call is not None:
                record["concordance"] = "concordant"
                matched[candidate.id] = call
                used.add(call.id)
            elif _callable_at(candidate.chrom, candidate.pos, long_read_set.callable_regions):
                record["concordance"] = "short_read_only"
            else:
                record["concordance"] = "not_comparable"
            candidate_records.append(record)
        pairs = []
        for pair in case.pairs:
            phase, reason = phase_call(matched.get(pair.a), matched.get(pair.b))
            entry: dict[str, Any] = {"pair_id": pair.id, "phase": phase, "reason": reason}
            if phase == "unknown":
                entry["resolves_with"] = "parental_genotypes"
            pairs.append(entry)
        long_read_only = []
        for call in long_read_set.calls:
            if call.id in used or call.gene not in genes:
                continue
            hand_off = "S02" if call.kind == "snv" else ("4a" if normalise_contig(call.chrom) == "MT" and call.svtype == "DEL" else "S20")
            long_read_only.append({"call_id": call.id, "gene": call.gene, "class": call.kind, "hand_off": hand_off})
        records.append(
            {
                "set_id": long_read_set.set_id,
                "state": "compared",
                "candidates": candidate_records,
                "pairs": pairs,
                "long_read_only": long_read_only,
                "p_calibrated": None,
                "guarantee": "none",
            }
        )
    return records
