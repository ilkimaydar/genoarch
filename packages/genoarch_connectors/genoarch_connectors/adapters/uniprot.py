"""UniProt REST adapters: one entry by accession, and a search by gene symbol (human).

Endpoint source: A4 section 2.7 (`GET https://rest.uniprot.org/uniprotkb/{acc}.json`; `GET /uniprotkb/search?query=gene:FBN1+AND+organism_id:9606&fields=...`)
and S10 section 3 (`fields=accession,sequence,ft_binding,ft_act_site,ft_domain,ft_region`). Fixtures are SYNTHETIC. The plan names the
request forms but no response keys: every response key read here comes from the author's knowledge of the service and is UNVERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from ..egress import require_gene_symbol, require_page_size, require_uniprot_accession
from ..errors import InvalidArgumentError, ParseError
from ..fixtures_io import SYNTHETIC
from ..policy import E1, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, make_request
from .base import Adapter, as_int, as_str, require_list, require_mapping

BASE_URL = "https://rest.uniprot.org/uniprotkb"
FIELDS = ("accession", "sequence", "ft_binding", "ft_act_site", "ft_domain", "ft_region", "ft_variant")
HUMAN_TAXON = "9606"

UNIPROT_POLICY = AdapterPolicy(
    source="UniProt REST",
    host="rest.uniprot.org",
    base_url=BASE_URL,
    min_interval_s=0.5,
    rate_limit_note="No limits are stated in the help text the register read (L02A-26); S10 says limits not read. Pacing floor 0.5 s is this package's pick.",
    terms_note=(
        "CC BY 4.0: commercial use and re-serving allowed with attribution (A4 section 2.7, L02A-26). The register read the licence as a snippet through "
        "the help API, not the rendered page."
    ),
    licence_note="CC BY 4.0, class B (A10 section 4.1, L02A-26): show the attribution wherever UniProt-derived fields are shown.",
    licence_class="B",
    egress_level=E1,
    egress_note="A gene symbol or a UniProt accession is a public identifier (E1).",
    auth_note="None.",
    plan_sections=("A4 2.7", "S10 3", "L02A-26", "A10 4.1"),
    unverified=(
        "Every response key (results, primaryAccession, uniProtkbId, genes.geneName.value, organism.taxonId, sequence.value, sequence.length, "
        "features.type, features.location.start.value, features.location.end.value, features.description) is from the author's knowledge, not the plan",
        "The `size` query parameter name and its upper bound (this package allows 1 to 100)",
        "How the service signals an obsolete or merged accession",
        "The release number is not read: UniProt reports it in a response header this package does not keep",
    ),
)


@dataclass(frozen=True)
class UniProtFeature:
    """A positional feature (domain, region, binding site, natural variant)."""

    type: str
    start: int | None
    end: int | None
    description: str


@dataclass(frozen=True)
class UniProtRecord:
    """One UniProtKB entry. `accession` and `sequence` satisfy the AlphaFold Server preparer's SequenceSource protocol."""

    accession: str
    entry_name: str
    gene_names: tuple[str, ...]
    organism_id: int | None
    sequence: str | None
    sequence_length: int | None
    features: tuple[UniProtFeature, ...]


@dataclass(frozen=True, kw_only=True)
class UniProtEntryResult(ConnectorResult):
    """A single entry."""

    record: UniProtRecord


@dataclass(frozen=True, kw_only=True)
class UniProtSearchResult(ConnectorResult):
    """Entries matching a gene symbol in human."""

    records: tuple[UniProtRecord, ...]


def _fields_param(fields: Sequence[str] | None) -> dict[str, str]:
    if fields is None:
        return {}
    if isinstance(fields, str) or not fields:
        raise InvalidArgumentError("fields must be a non-empty list of field names")
    for name in fields:
        if name not in FIELDS:
            raise InvalidArgumentError(f"field must be one of: {', '.join(FIELDS)}")
    return {"fields": ",".join(fields)}


def _feature(item: dict[str, Any]) -> UniProtFeature:
    location = item.get("location") if isinstance(item.get("location"), dict) else {}
    start = location.get("start") if isinstance(location.get("start"), dict) else {}
    end = location.get("end") if isinstance(location.get("end"), dict) else {}
    return UniProtFeature(as_str(item.get("type")), as_int(start.get("value")), as_int(end.get("value")), as_str(item.get("description")))


def parse_record(item: dict[str, Any]) -> UniProtRecord:
    """Read one entry object. `primaryAccession` is required; everything else is optional (UNVERIFIED keys)."""
    accession = as_str(item.get("primaryAccession"))
    if not accession:
        raise ParseError("entry has no primaryAccession")
    genes = item.get("genes")
    names = []
    for gene in genes if isinstance(genes, list) else []:
        name = gene.get("geneName") if isinstance(gene, dict) else None
        if isinstance(name, dict) and as_str(name.get("value")):
            names.append(as_str(name.get("value")))
    organism = item.get("organism") if isinstance(item.get("organism"), dict) else {}
    sequence = item.get("sequence") if isinstance(item.get("sequence"), dict) else {}
    features = item.get("features")
    return UniProtRecord(
        accession=accession,
        entry_name=as_str(item.get("uniProtkbId")),
        gene_names=tuple(names),
        organism_id=as_int(organism.get("taxonId")),
        sequence=as_str(sequence.get("value")) or None,
        sequence_length=as_int(sequence.get("length")),
        features=tuple(_feature(f) for f in features if isinstance(f, dict)) if isinstance(features, list) else (),
    )


class UniProtEntry(Adapter):
    """`GET /uniprotkb/{accession}.json`: one entry."""

    name = "uniprot.entry"
    policy = UNIPROT_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, accession: str, fields: Sequence[str] | None = None) -> Request:
        """Validate the accession (it becomes a path segment) and the optional field list, then build the GET."""
        url = f"{BASE_URL}/{require_uniprot_accession(accession)}.json"
        return make_request("GET", url, params=_fields_param(fields), headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> UniProtEntryResult:
        """Parse one entry object."""
        record = parse_record(require_mapping(self._json(response, request), "entry"))
        return UniProtEntryResult(**self._envelope(request, response, retrieved_at, returned_count=1, total_count=1), record=record)


class UniProtSearch(Adapter):
    """`GET /uniprotkb/search?query=gene:SYMBOL AND organism_id:9606`: entries for a human gene symbol."""

    name = "uniprot.search"
    policy = UNIPROT_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene_symbol: str, size: int = 10, fields: Sequence[str] | None = None) -> Request:
        """Validate the symbol and build the GET request. The query is fixed to human (organism 9606), as in A4's example."""
        params: dict[str, Any] = {"query": f"gene:{require_gene_symbol(gene_symbol)} AND organism_id:{HUMAN_TAXON}", "size": require_page_size(size)}
        params.update(_fields_param(fields))
        return make_request("GET", f"{BASE_URL}/search", params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> UniProtSearchResult:
        """Parse `results`. `truncated` is true when the page is full, because the total is not read."""
        body = require_mapping(self._json(response, request), "search response")
        records = tuple(parse_record(require_mapping(r, "entry")) for r in require_list(body.get("results"), "results"))
        size = as_int(dict(request.params).get("size")) or 0
        return UniProtSearchResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(records), truncated=bool(records) and len(records) >= size),
            records=records,
        )
