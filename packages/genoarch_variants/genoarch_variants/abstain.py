"""Abstention records with the exact message text of S02 section 5 and SB1 section 5 (task T-11 and SB1-14).

Every message ends "Nothing was sent off your device." (S02 section 5: this release makes no outside request, so the other ending, for runs with E2
calls, is not needed).
Each code has a fixed template; fields in braces are filled by the caller. `resolves_with` carries the actions the specs name, with a computed
`quantity` where exact.

The mapping to the A10 `AbstentionReason` below is this package's pick for S02's six codes (the specs state none, V01 F15; UNVERIFIED). SB1 states
its own reasons.
"""

from __future__ import annotations

from typing import Optional

from genoarch_schema import Abstention, AbstentionReason
from genoarch_schema import ResolveWith as SchemaResolveWith

from .models import AbstentionRecord, ResolvesWith

SUFFIX = " Nothing was sent off your device."

TEMPLATES: dict[str, str] = {
    "FILE_UNREADABLE": "This file could not be read as a germline small-variant VCF: {reason}.",
    "BUILD_UNDETERMINED": "The genome build of this file could not be established: {reason}. No variants were passed to the next step.",
    "BUILD_CONFLICT": (
        "The file says {declared}, but its reference alleles match {detected} ({m} of {n} panel positions) and not {declared} ({m2} of {n2}). "
        "The header was probably rewritten without converting positions. No variants were changed or passed on."
    ),
    "LIFT_FAILURE": (
        "{k} of {n} variants ({pct}%) could not be moved from {src} to {dst} or failed a reference check, above the {limit}% limit. "
        "Nothing was lifted; your {src} set is kept on this device."
    ),
    "CONTAMINATION": "Estimated contamination is {x}%, above the {cut}% limit. Mixed samples create false heterozygous and de novo calls, so analysis stopped.",
    "IDENTITY_FAILURE": (
        "The genotypes do not support the stated relationships ({detail}). De novo and segregation analyses are withheld; single-sample analysis continues."
    ),
    # SB1 section 5
    "PIPELINE_UNDECLARED": (
        "No pipeline information was found in the file header or in what you declared, so quality checks have no matching reference group (tier B at most) "
        "and de novo calls are limited until read support is shown."
    ),
    "COVERAGE_UNKNOWN": "Coverage is unknown for {k} candidate gene(s) in {test}.",
    "COVERAGE_UNKNOWN_NO_SOURCE": "No coverage evidence was supplied for {k} candidate gene(s).",
    "COVERAGE_BUILD_UNSUPPORTED": "Coverage for {test} is on {build}, which has no pinned exon table here; evidence files are never lifted.",
    "GENE_NOT_RESOLVED": "{k} candidate gene(s) are not in the pinned exon table.",
    "EXON_TABLE_UNAVAILABLE": "No pinned exon table is available for this genome build.",
    "GVCF_NO_REFERENCE_BLOCKS": "The file for {test} has no reference blocks, so positions without a variant cannot be called seen or unseen.",
    "UPSTREAM_ABSTAINED": "The variant file stage abstained, so coverage was not computed.",
}

# action text (and whether it carries a computed quantity), by code and by variant of the cause
_RESOLVES: dict[str, list[str]] = {
    "FILE_UNREADABLE": ["supply a valid VCF 4.x file"],
    "BUILD_CONFLICT": ["confirm the file is {detected} and re-run with that build declared", "re-call from raw reads on GRCh38"],
    "LIFT_FAILURE": ["re-call on GRCh38 from raw reads", "use another chain source"],
    "CONTAMINATION": ["supply a re-extracted sample", "supply an attested lab estimate", "supply a gVCF with AD"],
    "IDENTITY_FAILURE": ["run a sample-swap check", "supply a corrected pedigree"],
    "PIPELINE_UNDECLARED": ["declare the platform and caller, or provide the pipeline's own run record"],
    "COVERAGE_UNKNOWN": ["add a coverage file or a coded coverage statement for this test"],
    "COVERAGE_UNKNOWN_NO_SOURCE": ["add a gVCF with reference blocks, a coverage file or a coded statement"],
    "COVERAGE_BUILD_UNSUPPORTED": ["pin an exon table for {build}", "supply gene-level coverage"],
    "GENE_NOT_RESOLVED": ["check the gene symbols against the pinned gene list"],
    "EXON_TABLE_UNAVAILABLE": ["pin an exon table for the build"],
    "GVCF_NO_REFERENCE_BLOCKS": ["re-export the sample as a gVCF with reference blocks"],
    "UPSTREAM_ABSTAINED": ["resolve the variant file abstention first"],
}

# A10 reasons. SB1 section 5 names its own in parentheses; the six S02 codes have none in the notes, so these are picks (UNVERIFIED).
A10_REASON: dict[str, AbstentionReason] = {
    "FILE_UNREADABLE": AbstentionReason.INPUT_OUT_OF_DOMAIN,
    "BUILD_UNDETERMINED": AbstentionReason.NO_EVIDENCE_FOUND,
    "BUILD_CONFLICT": AbstentionReason.EVIDENCE_CONFLICT,
    "LIFT_FAILURE": AbstentionReason.BELOW_THRESHOLD,
    "CONTAMINATION": AbstentionReason.BELOW_THRESHOLD,
    "IDENTITY_FAILURE": AbstentionReason.EVIDENCE_CONFLICT,
    "PIPELINE_UNDECLARED": AbstentionReason.NO_EVIDENCE_FOUND,
    "COVERAGE_UNKNOWN": AbstentionReason.NO_EVIDENCE_FOUND,
    "COVERAGE_BUILD_UNSUPPORTED": AbstentionReason.INPUT_OUT_OF_DOMAIN,
    "GENE_NOT_RESOLVED": AbstentionReason.AMBIGUOUS_MAPPING,
    "EXON_TABLE_UNAVAILABLE": AbstentionReason.NO_EVIDENCE_FOUND,
    "GVCF_NO_REFERENCE_BLOCKS": AbstentionReason.NO_EVIDENCE_FOUND,
    "UPSTREAM_ABSTAINED": AbstentionReason.UPSTREAM_ABSTAINED,
}


def make_abstention(code: str, *, quantity: Optional[float] = None, **fields: object) -> AbstentionRecord:
    """The record for `code` with its exact message. `quantity` goes on the first `resolves_with` entry when the spec computes one (BUILD_UNDETERMINED)."""
    template_key = code
    message = TEMPLATES[template_key].format(**fields) + SUFFIX
    actions = [text.format(**fields) for text in _RESOLVES.get(code, [])]
    resolves = [ResolvesWith(action=text) for text in actions]
    if code == "BUILD_UNDETERMINED":
        reason = str(fields.get("reason", ""))
        if reason.startswith("too few panel sites"):
            n_min, hits = int(fields["n_min"]), int(fields["hits"])  # type: ignore[call-overload]
            resolves = [
                ResolvesWith(action="declare the build (tier capped at B)"),
                ResolvesWith(action="supply unfiltered calls (common-variant records)", quantity=float(max(n_min - hits, 0))),
            ]
        else:
            resolves = [ResolvesWith(action="supply sequencing-based calls")]
    elif quantity is not None and resolves:
        resolves[0] = ResolvesWith(action=resolves[0].action, quantity=quantity)
    return AbstentionRecord(code=code, message=message, resolves_with=resolves)


def to_stage_abstention(record: AbstentionRecord) -> Abstention:
    """The A10 envelope (genoarch_schema.Abstention) for a record. `detail` holds the first sentence at most 300 characters; the full text stays in
    the record."""
    first = record.message.split(". ")[0].rstrip(".") + "."
    actions = []
    for item in record.resolves_with:
        token = "_".join("".join(ch if ch.isalnum() else " " for ch in item.action.lower()).split()[:5])
        token = token if token[:1].isalpha() and len(token) >= 2 else "see_message"
        actions.append(SchemaResolveWith(action=token[:48], quantity=item.quantity))
    return Abstention(reason=A10_REASON[record.code], detail=first[:300], code=record.code, resolves_with=actions[:8])
