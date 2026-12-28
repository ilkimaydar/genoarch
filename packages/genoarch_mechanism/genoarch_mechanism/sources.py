"""Read-only adapters for the public resources of S06 section 3, written on `genoarch_connectors` (an `Adapter` builds a request and parses a response;
a transport sends). Endpoints and parameter names come from the section 3 table. NO response shape was read from a service in this work: every parser
reads the SYNTHETIC fixtures written for the tests (marked in their files), and each policy lists what is UNVERIFIED. The default transport of the
connectors package refuses without GENOARCH_ALLOW_NETWORK=1; this package never builds a live transport.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.wire import Request, Response, make_request

CALLER_IDENTITY = "udp-research"
"""The generic client name for STRING's `caller_identity` parameter: no person, no address (identifier hygiene, D-115 and D-125)."""

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")
_HOST = re.compile(r"^(www|v[0-9]{1,3})\.proteinatlas\.org$")


def _need_id(value: str, what: str) -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise InvalidArgumentError(f"{what} is not a plain identifier")
    return value


def _policy(
    source: str,
    host: str,
    base: str,
    interval: float,
    rate: str,
    terms: str,
    licence: str,
    klass: str,
    sections: tuple[str, ...],
    unverified: tuple[str, ...],
    auth: str = "None read.",
    taint: str | None = None,
) -> AdapterPolicy:
    return AdapterPolicy(
        source=source,
        host=host,
        base_url=base,
        min_interval_s=interval,
        rate_limit_note=rate,
        terms_note=terms,
        licence_note=licence,
        licence_class=klass,
        egress_level=E1,
        egress_note="A gene identifier or a coordinate is sent; no phenotype terms and no case id (S06 section 12, task 13 not reviewed).",
        auth_note=auth,
        plan_sections=sections,
        unverified=unverified,
        licence_taint=taint,
    )


GTEX_POLICY = _policy(
    "GTEx Portal API v2: medianGeneExpression",
    "gtexportal.org",
    "https://gtexportal.org/api/v2",
    1.0,
    "Limits UNVERIFIED (S06 section 3).",
    "Terms UNVERIFIED: the official pages are robots-disallowed and were not worked around (S06 section 3).",
    "Class D: memory only; keep id, digest and pin (S06 section 3).",
    "D",
    ("S06 3", "S06 7", "S06 12", "L02A-14"),
    (
        "The whole response shape: written for the SYNTHETIC fixtures",
        "Whether the browser may call the host (CORS)",
        "The pacing interval (this package's pick)",
        "Versioned GENCODE ids only (v8: v26, v10: v39): the mapping from an unversioned id is a reference table, not read here",
    ),
)
HPA_POLICY = _policy(
    "Human Protein Atlas: gene JSON",
    "www.proteinatlas.org",
    "https://www.proteinatlas.org",
    1.0,
    "None stated (S06 section 3).",
    "Page read on 2026-12-23: CC BY 4.0; A4 and A10 say CC BY-SA 3.0, kept class C pending decision D1 (S06 section 3).",
    "Class C (share-alike taint) pending D1; GTEx-derived columns follow GTEx terms.",
    "C",
    ("S06 3", "S06 6", "L02A-15"),
    (
        "The whole response shape: written for the SYNTHETIC fixtures",
        "Whether hosts older than v25 resolve (S06 section 6)",
        "Whether the release host names are v24 or v24.1 for 24.1",
    ),
    taint="CC-BY-SA-3.0",
)
STRING_POLICY = _policy(
    "STRING API",
    "string-db.org",
    "https://string-db.org/api/json",
    1.0,
    "One second between calls (S06 section 3).",
    "CC BY 4.0, AI use allowed; cite STRING and the version (S06 section 3).",
    "Class B.",
    "B",
    ("S06 3", "S06 4.3", "S06 7", "L02A-18"),
    (
        "The whole response shape (field names, the score scale of 0 to 1): written for the SYNTHETIC fixtures",
        "The identifiers separator and the `caller_identity` rules",
    ),
    auth="`caller_identity` names the client; it is a generic name here, never a person.",
)
ALLIANCE_POLICY = _policy(
    "Alliance of Genome Resources API: gene phenotypes",
    "www.alliancegenome.org",
    "https://www.alliancegenome.org/api",
    1.0,
    "GET only; 1 s spacing (S06 section 3).",
    "AWS registry: mostly CC0, some CC BY 4.0; the terms page needs JavaScript, UNVERIFIED (S06 section 3).",
    "Class B.",
    "B",
    ("S06 3", "S06 4.4", "L02A-21"),
    (
        "The whole response shape, including the annotation fields used for the four filters: written for the SYNTHETIC fixtures",
        "How an ortholog id is found (a reference table here)",
    ),
)
UCSC_POLICY = _policy(
    "UCSC Genome Browser API: getData/track",
    "api.genome.ucsc.edu",
    "https://api.genome.ucsc.edu",
    1.0,
    "One request per second (S06 section 3).",
    "Free for public and commercial use, with exceptions (S06 section 3).",
    "Class B.",
    "B",
    ("S06 3", "S06 4.5", "L02A-55"),
    (
        "The whole response shape: written for the SYNTHETIC fixtures",
        "Whether `;` or `&` separates the parameters (the specification writes `;`)",
        "Track names for hg19",
    ),
)


@dataclass(frozen=True)
class GtexRecord:
    """One tissue row of a GTEx median-expression response (UNVERIFIED shape)."""

    tissue_id: str
    uberon: str
    median_tpm: float


@dataclass(frozen=True, kw_only=True)
class GtexResult(ConnectorResult):
    """Median TPM per tissue for one gene."""

    records: tuple[GtexRecord, ...]


@dataclass(frozen=True, kw_only=True)
class HpaResult(ConnectorResult):
    """nTPM per tissue name for one gene."""

    ntpm: tuple[tuple[str, float], ...]


@dataclass(frozen=True, kw_only=True)
class StringIdsResult(ConnectorResult):
    """Exact-match table of `get_string_ids`: (query item, preferred name) pairs."""

    matches: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class StringEdge:
    """One network edge with its experiments and databases channel scores (0 to 1)."""

    a: str
    b: str
    experiments: float
    databases: float


@dataclass(frozen=True, kw_only=True)
class StringNetworkResult(ConnectorResult):
    """Edges among the requested identifiers."""

    edges: tuple[StringEdge, ...]


@dataclass(frozen=True, kw_only=True)
class StringVersionResult(ConnectorResult):
    """The STRING version label."""

    version: str


@dataclass(frozen=True)
class AllianceAnnotation:
    """One phenotype annotation of an ortholog, with the four fields the section 4.4 filters read (UNVERIFIED names)."""

    hpo_ids: tuple[str, ...]
    negated: bool
    evidence_type: str
    genotype_gene_count: int


@dataclass(frozen=True, kw_only=True)
class AllianceResult(ConnectorResult):
    """Phenotype annotations of one model-organism gene."""

    annotations: tuple[AllianceAnnotation, ...]


@dataclass(frozen=True, kw_only=True)
class UcscResult(ConnectorResult):
    """Values of one track over one interval."""

    track: str
    values: tuple[float, ...]


def _rows(adapter: Adapter, request: Request, response: Response, key: str) -> list[Any]:
    body = require_mapping(adapter._json(response, request), "response")
    return require_list(body.get(key, []), key)


class GtexMedianExpression(Adapter):
    """`GET /expression/medianGeneExpression?gencodeId=..&datasetId=..` (S06 section 3): median TPM per tissue. A versioned GENCODE id is required."""

    name = "gtex.median_gene_expression"
    policy = GTEX_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gencode_id: str, dataset_id: str = "gtex_v8") -> Request:
        """Validate the versioned id (a dot and a version number) and the dataset id, then build the GET request."""
        if not re.match(r"^[A-Za-z0-9_]+\.[0-9]{1,3}$", gencode_id or ""):
            raise InvalidArgumentError("GTEx needs a versioned GENCODE id (S06 section 3)")
        return make_request(
            "GET",
            f"{GTEX_POLICY.base_url}/expression/medianGeneExpression",
            params={"gencodeId": gencode_id, "datasetId": _need_id(dataset_id, "dataset")},
            headers={"accept": "application/json"},
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> GtexResult:
        """Read `data[]` rows (`tissueSiteDetailId`, `ontologyId`, `median`); zero rows is a result, not an error."""
        records = []
        for raw in _rows(self, request, response, "data"):
            item = require_mapping(raw, "row")
            median = item.get("median")
            if isinstance(median, bool) or not isinstance(median, (int, float)):
                raise ParseError("a row has no numeric median")
            records.append(GtexRecord(as_str(item.get("tissueSiteDetailId")), as_str(item.get("ontologyId")), float(median)))
        dataset = dict(request.params).get("datasetId")
        return GtexResult(**self._envelope(request, response, retrieved_at, returned_count=len(records), release=dataset), records=tuple(records))


class HpaGene(Adapter):
    """`GET https://{host}/{ENSG}.json` (S06 section 3); `host` is `www.proteinatlas.org` or a release host `v##.proteinatlas.org`."""

    name = "hpa.gene_json"
    policy = HPA_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, ensg: str, host: str = "www.proteinatlas.org") -> Request:
        """Validate the gene id and the host, then build the GET request."""
        if not _HOST.match(host or ""):
            raise InvalidArgumentError("host is www or a release host v##.proteinatlas.org")
        return make_request("GET", f"https://{host}/{_need_id(ensg, 'gene id')}.json", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> HpaResult:
        """Read `RNA tissue specific nTPM` (tissue name to nTPM, UNVERIFIED key)."""
        body = require_mapping(self._json(response, request), "response")
        table = require_mapping(body.get("RNA tissue specific nTPM", {}), "RNA tissue specific nTPM")
        pairs = []
        for name in sorted(table):
            value = table[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ParseError("an nTPM value is not a number")
            pairs.append((str(name), float(value)))
        return HpaResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(pairs), release=as_str(body.get("release")) or None), ntpm=tuple(pairs)
        )


class StringGetIds(Adapter):
    """`GET /api/json/get_string_ids?identifiers=..&species=9606` (S06 section 3 and 7): exact-match check before any network call."""

    name = "string.get_string_ids"
    policy = STRING_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, identifiers: Sequence[str]) -> Request:
        """Validate the identifiers (one to 300), then build the request. `species` is 9606 (human)."""
        if isinstance(identifiers, str) or not 1 <= len(identifiers) <= 300:
            raise InvalidArgumentError("between 1 and 300 identifiers are required")
        names = "\r".join(_need_id(i, "identifier") for i in identifiers)
        return make_request(
            "GET",
            f"{STRING_POLICY.base_url}/get_string_ids",
            params={"identifiers": names, "species": 9606, "caller_identity": CALLER_IDENTITY},
            headers={"accept": "application/json"},
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> StringIdsResult:
        """Read `queryItem` and `preferredName` of each row (UNVERIFIED names)."""
        rows = require_list(self._json(response, request), "rows")
        matches = tuple((as_str(require_mapping(r, "row").get("queryItem")), as_str(r.get("preferredName"))) for r in rows)
        return StringIdsResult(**self._envelope(request, response, retrieved_at, returned_count=len(matches)), matches=matches)


class StringNetwork(Adapter):
    """`GET /api/json/network?identifiers=..&species=9606&required_score=700` (S06 sections 3 and 4.3)."""

    name = "string.network"
    policy = STRING_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, identifiers: Sequence[str], required_score: int = 700) -> Request:
        """Validate the identifiers (two to 400) and the score (0 to 1000), then build the request."""
        if isinstance(identifiers, str) or not 2 <= len(identifiers) <= 400:
            raise InvalidArgumentError("between 2 and 400 identifiers are required")
        if isinstance(required_score, bool) or not isinstance(required_score, int) or not 0 <= required_score <= 1000:
            raise InvalidArgumentError("required_score is an integer from 0 to 1000")
        names = "\r".join(_need_id(i, "identifier") for i in identifiers)
        return make_request(
            "GET",
            f"{STRING_POLICY.base_url}/network",
            params={"identifiers": names, "species": 9606, "required_score": required_score, "caller_identity": CALLER_IDENTITY},
            headers={"accept": "application/json"},
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> StringNetworkResult:
        """Read `preferredName_A`, `preferredName_B`, `escore` and `dscore` of each edge; the text-mining channel is not read (section 4.3)."""
        edges = []
        for raw in require_list(self._json(response, request), "edges"):
            item = require_mapping(raw, "edge")
            scores = []
            for field in ("escore", "dscore"):
                value = item.get(field, 0.0)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
                    raise ParseError("a channel score lies between 0 and 1")
                scores.append(float(value))
            edges.append(StringEdge(as_str(item.get("preferredName_A")), as_str(item.get("preferredName_B")), scores[0], scores[1]))
        return StringNetworkResult(**self._envelope(request, response, retrieved_at, returned_count=len(edges)), edges=tuple(edges))


class StringVersion(Adapter):
    """`GET /api/json/version` (S06 section 3)."""

    name = "string.version"
    policy = STRING_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self) -> Request:
        """Build the request; it takes no parameters."""
        return make_request("GET", f"{STRING_POLICY.base_url}/version", params={"caller_identity": CALLER_IDENTITY}, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> StringVersionResult:
        """Read `string_version` of the first row (UNVERIFIED name)."""
        rows = require_list(self._json(response, request), "rows")
        version = as_str(require_mapping(rows[0], "row").get("string_version")) if rows else ""
        if not version:
            raise ParseError("no version in the response")
        return StringVersionResult(**self._envelope(request, response, retrieved_at, returned_count=1, release=version), version=version)


class AlliancePhenotypes(Adapter):
    """`GET /api/gene/{id}/phenotypes` (S06 section 3); the id is a model-organism id such as `MGI:...` taken from a reference table."""

    name = "alliance.gene_phenotypes"
    policy = ALLIANCE_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene_id: str) -> Request:
        """Validate the id and build the GET request."""
        return make_request("GET", f"{ALLIANCE_POLICY.base_url}/gene/{_need_id(gene_id, 'gene id')}/phenotypes", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> AllianceResult:
        """Read `results[]`: `termIds`, `negated`, `evidenceType`, `genotypeGeneCount` (UNVERIFIED names). Filtering is done by the caller."""
        body = require_mapping(self._json(response, request), "response")
        items = []
        for raw in require_list(body.get("results", []), "results"):
            item = require_mapping(raw, "annotation")
            terms = tuple(sorted(as_str(t) for t in require_list(item.get("termIds", []), "termIds")))
            count = as_int(item.get("genotypeGeneCount"))
            if count is None or count < 0:
                raise ParseError("genotypeGeneCount is a count")
            items.append(AllianceAnnotation(terms, bool(item.get("negated", False)), as_str(item.get("evidenceType")), count))
        return AllianceResult(
            **self._envelope(
                request, response, retrieved_at, returned_count=len(items), total_count=as_int(body.get("total")), release=as_str(body.get("release")) or None
            ),
            annotations=tuple(items),
        )


class UcscTrackData(Adapter):
    """`GET /getData/track?genome=hg38&track=phyloP100way&chrom=..&start=..&end=..` (S06 section 3)."""

    name = "ucsc.get_data_track"
    policy = UCSC_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, genome: str, track: str, chrom: str, start: int, end: int) -> Request:
        """Validate and build the request; `start` and `end` are 0-based half-open."""
        if genome != "hg38":
            raise InvalidArgumentError("only hg38 is verified for the track names (S06 section 3 lists them for the current genome)")
        for value in (start, end):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise InvalidArgumentError("start and end are non-negative integers")
        if not start < end <= start + 100000:
            raise InvalidArgumentError("start is below end and the interval is at most 100000 bases")
        return make_request(
            "GET",
            f"{UCSC_POLICY.base_url}/getData/track",
            params={"genome": genome, "track": _need_id(track, "track"), "chrom": _need_id(chrom, "chrom"), "start": start, "end": end},
            headers={"accept": "application/json"},
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> UcscResult:
        """Read the list under the track's own name: `[{start, end, value}]` (UNVERIFIED)."""
        track = dict(request.params)["track"]
        values = []
        for raw in _rows(self, request, response, track):
            value = require_mapping(raw, "row").get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ParseError("a track value is not a number")
            values.append(float(value))
        return UcscResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(values), release=dict(request.params)["genome"]),
            track=track,
            values=tuple(values),
        )


ADAPTER_CLASSES = (GtexMedianExpression, HpaGene, StringGetIds, StringNetwork, StringVersion, AlliancePhenotypes, UcscTrackData)
