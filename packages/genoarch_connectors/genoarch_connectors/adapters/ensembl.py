"""Ensembl REST adapters: gene lookup by symbol and VEP consequences for region lines (GRCh38 only).

Endpoint source: A4 section 2.2 (`GET /lookup/symbol/homo_sapiens/{symbol}?expand=1`, `POST /vep/human/region` with
`{"variants": ["1 230710048 . A G . . ."]}`, 200 variants per POST). S03 section 3 writes the same POST as
`/vep/homo_sapiens/region`; Ensembl accepts both species spellings (UNVERIFIED here) and this package follows A4.
Fixtures are SYNTHETIC. The VEP response fields come from S03 section 4.1. The lookup response keys are NOT in the plan:
they come from the author's knowledge of the service and are listed as UNVERIFIED in the policy and in the fixture header.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Sequence

from ..egress import MAX_VEP_VARIANTS, require_choice, require_gene_symbol, vep_region_line
from ..errors import EgressRefusedError, InvalidArgumentError, ParseError
from ..fixtures_io import SYNTHETIC
from ..policy import E1, E2, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, canonical_json_bytes, make_request
from .base import Adapter, as_int, as_str, require_list, require_mapping

BASE_URL = "https://rest.ensembl.org"
LOOKUP_PREFIX = BASE_URL + "/lookup/symbol/homo_sapiens/"
VEP_REGION_URL = BASE_URL + "/vep/human/region"

_COMMON: dict[str, Any] = {
    "host": "rest.ensembl.org",
    "base_url": BASE_URL,
    "min_interval_s": 0.2,
    "rate_limit_note": (
        "The server advertises its budget in X-RateLimit-Limit, -Remaining and -Reset, historically about 15 requests per second (A4 section 2.2). "
        "The Rate-Limits wiki example is 55,000 per hour with HTTP 429 and Retry-After on overrun; that page dates from 2014, so the live limit is "
        "unconfirmed (L02A-53). The transport obeys Retry-After and waits out remaining=0 when a reset in seconds is given (unit UNVERIFIED). "
        "Pacing floor 0.2 s."
    ),
    "terms_note": (
        "No restrictions on access or use of the data; code Apache 2.0; third-party limits can apply (A4 section 2.2, L02A-53, L02A-54). "
        "The REST service terms page was not read (L02B-046). REST VEP is for interactive lookups: run local VEP at exome or genome scale (A4 section 2.2, "
        "S03 section 4.1)."
    ),
    "licence_note": "Open, no restrictions (A4 section 2.2); the register's class is B, attribution (A10 section 4.1).",
    "licence_class": "B",
    "auth_note": "None. No key, no account and no contact address are sent.",
}

LOOKUP_POLICY = AdapterPolicy(
    source="Ensembl REST: lookup",
    egress_level=E1,
    egress_note="A gene symbol is a public identifier (E1).",
    plan_sections=("A4 2.2", "S18 3", "L02A-53", "A10 4.1"),
    unverified=(
        "Every response key (id, display_name, species, assembly_name, biotype, seq_region_name, start, end, strand, Transcript) is from the author's "
        "knowledge of the service, not from the plan or a recording",
        "The status code for an unknown symbol (this package treats any non-2xx as an error and 404 as not found)",
        "The REST terms page (L02B-046) was not read; the live rate limit is unconfirmed",
    ),
    **_COMMON,
)

VEP_POLICY = AdapterPolicy(
    source="Ensembl REST: VEP region",
    egress_level=E2,
    egress_note=(
        "Variant strings (chromosome, position, alleles) leave the platform: E2, which needs the consent-ledger check performed above this "
        "package (SF3 section 4.6). The caller passes egress_gate_passed=True to say that check ran; it is not consent."
    ),
    plan_sections=("A4 2.2", "S03 3", "S03 4.1", "SF4 D-SF4-2", "L02A-54", "A10 4.1"),
    unverified=(
        "Whether results echo each input line under `input` (the parser checks it only when present) and whether results keep the input order",
        "Placement of the VEP options mane, hgvs, numbers and protein (S03 section 3 names them but not where they go); none is sent, so mane_select, hgvsc "
        "and hgvsp may be absent",
        "The path spelling /vep/human/region (A4) versus /vep/homo_sapiens/region (S03)",
        "GRCh37 needs a different host and is not built",
        "Per-variant error entries; this package reads an `error` key if one appears",
    ),
    **_COMMON,
)


@dataclass(frozen=True)
class EnsemblTranscript:
    """A transcript listed under a gene when the lookup is expanded."""

    id: str
    biotype: str
    is_canonical: bool


@dataclass(frozen=True, kw_only=True)
class EnsemblGeneResult(ConnectorResult):
    """A gene found by symbol."""

    gene_id: str
    symbol: str
    species: str
    assembly_name: str
    biotype: str
    chromosome: str
    start: int | None
    end: int | None
    strand: int | None
    transcripts: tuple[EnsemblTranscript, ...]


@dataclass(frozen=True)
class VepTranscriptConsequence:
    """One transcript consequence from VEP. Fields beyond the first four may be absent."""

    gene_symbol: str
    consequence_terms: tuple[str, ...]
    impact: str
    mane_select: str | None
    hgvsc: str | None
    hgvsp: str | None


@dataclass(frozen=True)
class VepAnnotation:
    """VEP output for one input line, aligned to the request by position."""

    input_line: str
    variant_index: int
    most_severe_consequence: str
    transcript_consequences: tuple[VepTranscriptConsequence, ...]
    mane_select_consequence: VepTranscriptConsequence | None
    colocated_clin_sig: tuple[str, ...]
    failed: bool


@dataclass(frozen=True, kw_only=True)
class EnsemblVepResult(ConnectorResult):
    """Annotations in the order the variants were sent. `clin_sig` of colocated variants is a dated snapshot (S03 section 4.1)."""

    assembly: str
    annotations: tuple[VepAnnotation, ...]


class EnsemblLookupSymbol(Adapter):
    """`GET /lookup/symbol/homo_sapiens/{symbol}`: symbol to stable id, with transcripts when expanded."""

    name = "ensembl.lookup_symbol"
    policy = LOOKUP_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, symbol: str, expand: bool = True) -> Request:
        """Validate the symbol (it becomes a path segment) and build the GET request. `expand=True` matches A4's example."""
        params = {"expand": "1"} if expand else {}
        return make_request("GET", LOOKUP_PREFIX + require_gene_symbol(symbol), params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> EnsemblGeneResult:
        """Read the gene object. `id` is required; the other keys are optional (all UNVERIFIED)."""
        body = require_mapping(self._json(response, request), "gene object")
        gene_id = as_str(body.get("id"))
        if not gene_id:
            raise ParseError("gene object has no id")
        transcripts = tuple(
            EnsemblTranscript(as_str(t.get("id")), as_str(t.get("biotype")), bool(t.get("is_canonical")))
            for t in body.get("Transcript", [])
            if isinstance(t, dict) and as_str(t.get("id"))
        )
        return EnsemblGeneResult(
            **self._envelope(request, response, retrieved_at, returned_count=1, total_count=1),
            gene_id=gene_id,
            symbol=as_str(body.get("display_name")),
            species=as_str(body.get("species")),
            assembly_name=as_str(body.get("assembly_name")),
            biotype=as_str(body.get("biotype")),
            chromosome=as_str(body.get("seq_region_name")),
            start=as_int(body.get("start")),
            end=as_int(body.get("end")),
            strand=as_int(body.get("strand")),
            transcripts=transcripts,
        )


def _opt(value: Any) -> str | None:
    return as_str(value) or None


def _consequence(item: dict[str, Any]) -> VepTranscriptConsequence:
    terms = item.get("consequence_terms")
    return VepTranscriptConsequence(
        gene_symbol=as_str(item.get("gene_symbol")),
        consequence_terms=tuple(as_str(t) for t in terms if as_str(t)) if isinstance(terms, list) else (),
        impact=as_str(item.get("impact")),
        mane_select=_opt(item.get("mane_select")),
        hgvsc=_opt(item.get("hgvsc")),
        hgvsp=_opt(item.get("hgvsp")),
    )


def _clin_sig(colocated: Any) -> tuple[str, ...]:
    found: list[str] = []
    for entry in colocated if isinstance(colocated, list) else []:
        raw = entry.get("clin_sig") if isinstance(entry, dict) else None
        for value in raw if isinstance(raw, list) else [raw]:
            text = as_str(value)
            if text and text not in found:
                found.append(text)
    return tuple(found)


class EnsemblVepRegion(Adapter):
    """`POST /vep/human/region`: consequences for up to 200 variants given as region lines (GRCh38)."""

    name = "ensembl.vep_region"
    policy = VEP_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, variant_keys: Sequence[str], assembly: str, egress_gate_passed: bool = False) -> Request:
        """Turn SF4 variant keys ('chrom-pos-ref-alt') into region lines and build the POST. The body is canonical JSON."""
        if egress_gate_passed is not True:
            raise EgressRefusedError("variant strings are an E2 egress: pass egress_gate_passed=True after the consent-ledger check")
        require_choice(assembly, ("GRCh38",), "assembly")
        if isinstance(variant_keys, str) or not isinstance(variant_keys, Sequence) or not 1 <= len(variant_keys) <= MAX_VEP_VARIANTS:
            raise InvalidArgumentError(f"between 1 and {MAX_VEP_VARIANTS} variants are required per request")
        lines = [vep_region_line(key) for key in variant_keys]
        return make_request(
            "POST",
            VEP_REGION_URL,
            headers={"accept": "application/json", "content-type": "application/json"},
            body=canonical_json_bytes({"variants": lines}),
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> EnsemblVepResult:
        """Align results to the lines sent, by position; an echoed `input` that disagrees is a ParseError."""
        items = require_list(self._json(response, request), "VEP response")
        lines = require_list(json.loads(request.body or b"{}").get("variants"), "request variants")
        if len(items) != len(lines):
            raise ParseError("VEP returned a different number of results than variants sent")
        annotations = []
        for index, (line, raw) in enumerate(zip(lines, items)):
            item = require_mapping(raw, "VEP result")
            echoed = item.get("input")
            if isinstance(echoed, str) and echoed.split() != str(line).split():
                raise ParseError("a VEP result does not match the variant sent at its position")
            consequences = tuple(_consequence(c) for c in item.get("transcript_consequences", []) if isinstance(c, dict))
            annotations.append(
                VepAnnotation(
                    input_line=str(line),
                    variant_index=index,
                    most_severe_consequence=as_str(item.get("most_severe_consequence")),
                    transcript_consequences=consequences,
                    mane_select_consequence=next((c for c in consequences if c.mane_select), None),
                    colocated_clin_sig=_clin_sig(item.get("colocated_variants")),
                    failed="error" in item,
                )
            )
        return EnsemblVepResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(annotations), total_count=len(lines)),
            assembly="GRCh38",
            annotations=tuple(annotations),
        )
