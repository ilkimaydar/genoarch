"""Open Targets Platform GraphQL adapter: target to associated diseases (a subset of A4's query).

Endpoint source: A4 section 2.5 (`POST https://api.platform.opentargets.org/api/v4/graphql`, query
`target(ensemblId:$g){ approvedSymbol associatedDiseases(page:{index:0,size:25}){ rows{ score disease{ id name } } } }`). The response shape is the
query's own shape (GraphQL returns what was asked), so the fixture is SYNTHETIC with fake identifiers but sourced field names.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from ..egress import require_ensembl_gene_id, require_page_size
from ..errors import NotFoundError, ParseError, UpstreamError
from ..fixtures_io import SYNTHETIC
from ..policy import E1, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, canonical_json_bytes, make_request
from .base import Adapter, as_str, require_list, require_mapping

DEFAULT_ENDPOINT = "https://api.platform.opentargets.org/api/v4/graphql"
QUERY_TEMPLATE = "query($g:String!){ target(ensemblId:$g){ approvedSymbol associatedDiseases(page:{index:0,size:%d}){ rows{ score disease{ id name } } } } }"

OPEN_TARGETS_POLICY = AdapterPolicy(
    source="Open Targets Platform GraphQL",
    host="api.platform.opentargets.org",
    base_url="https://api.platform.opentargets.org/api/v4",
    min_interval_s=0.5,
    rate_limit_note=(
        "No numeric limit is documented; repeated one-entity-at-a-time GraphQL queries are discouraged and bulk files or BigQuery are preferred (L02A-32, "
        "A4 section 2.5). "
        "CE-055 allows no more than S09's two queries per gene, spaced 0.5 s."
    ),
    terms_note="CC0 1.0 for the Platform layer; integrated rows carry their own terms, which the Platform's source table lists (A4 section 2.5, L02A-32).",
    licence_note=(
        "CC0 1.0, class A (A10 section 4.1). Upstream rows keep their own terms: ChEMBL- and HPA-derived rows are CC BY-SA 3.0 (class C) and gnomAD values "
        "inside it conflict (CE-055)."
    ),
    licence_class="A",
    egress_level=E1,
    egress_note="An Ensembl gene id is a public identifier (E1).",
    auth_note="None.",
    plan_sections=("A4 2.5", "S09 3", "CE-055", "L02A-32", "A10 4.1"),
    unverified=(
        "The endpoint path: S09 section 3 found docs saying /graphql while A4 and its live checks use /api/v4/graphql; the endpoint is a constructor argument",
        "The schema was not introspected; only the A4 query's fields are read",
        "The data release is not queried (no `meta` selection in A4's query), so `release` is None",
        "Whether the service answers an unknown gene with HTTP 200 and `target: null` (this package treats null as not found)",
    ),
)


@dataclass(frozen=True)
class DiseaseAssociation:
    """One associated disease with the overall association score."""

    disease_id: str
    disease_name: str
    score: float


@dataclass(frozen=True, kw_only=True)
class OpenTargetsAssociationsResult(ConnectorResult):
    """Associations for one target, highest first as the service returns them."""

    ensembl_gene_id: str
    approved_symbol: str
    associations: tuple[DiseaseAssociation, ...]


class OpenTargetsAssociations(Adapter):
    """`POST /graphql`: associated diseases for one Ensembl gene id."""

    name = "opentargets.associations"
    policy = OPEN_TARGETS_POLICY
    fixture_kind = SYNTHETIC

    def __init__(self, endpoint: str = DEFAULT_ENDPOINT) -> None:
        self._endpoint = endpoint
        make_request("POST", endpoint, body=b"{}")  # fail early on a non-https or query-carrying endpoint

    def build_request(self, *, ensembl_gene_id: str, size: int = 25) -> Request:
        """Validate the gene id and page size and build the POST. The query text is fixed; only the integer size is interpolated."""
        gene = require_ensembl_gene_id(ensembl_gene_id)
        query = QUERY_TEMPLATE % require_page_size(size)
        body = canonical_json_bytes({"query": query, "variables": {"g": gene}})
        return make_request("POST", self._endpoint, headers={"accept": "application/json", "content-type": "application/json"}, body=body)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> OpenTargetsAssociationsResult:
        """Read `data.target`. GraphQL `errors` without data is an UpstreamError; a null target is NotFoundError."""
        body = require_mapping(self._json(response, request), "GraphQL response")
        data = body.get("data")
        if not isinstance(data, dict):
            if body.get("errors"):
                raise UpstreamError(self.policy.source, response.status, "GraphQL returned errors and no data")
            raise ParseError("GraphQL response has no data")
        target = data.get("target")
        if target is None:
            raise NotFoundError(self.policy.source, response.status, "target not found")
        target = require_mapping(target, "target")
        rows = require_list(require_mapping(target.get("associatedDiseases"), "associatedDiseases").get("rows"), "rows")
        associations = tuple(_association(require_mapping(row, "row")) for row in rows)
        sent = require_mapping(json.loads(request.body or b"{}"), "request body")
        gene = as_str(require_mapping(sent.get("variables"), "variables").get("g"))
        match = re.search(r"size:([0-9]+)", as_str(sent.get("query")))
        page = int(match.group(1)) if match else 0
        return OpenTargetsAssociationsResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(associations), truncated=page > 0 and len(associations) >= page),
            ensembl_gene_id=gene,
            approved_symbol=as_str(target.get("approvedSymbol")),
            associations=associations,
        )


def _association(row: dict[str, Any]) -> DiseaseAssociation:
    disease = require_mapping(row.get("disease"), "disease")
    score = row.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise ParseError("an association has no numeric score")
    disease_id = as_str(disease.get("id"))
    if not disease_id:
        raise ParseError("an association has no disease id")
    return DiseaseAssociation(disease_id, as_str(disease.get("name")), float(score))
