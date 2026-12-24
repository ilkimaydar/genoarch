"""Monarch API adapters: associations for a subject, and semantic-similarity compare (pass-through).

Endpoint source: A4 section 2.1 (`GET /v3/api/association?subject=MONDO:0007947&category=biolink:DiseaseToPhenotypicFeatureAssociation` and
`GET /v3/api/semsim/compare?subjects=HP:...&objects=MONDO:...`). A4 lists the disease-to-phenotype direction only; the phenotype-to-gene
direction is not listed, so no gene-side category or `object` filter is built. S06 section 3 writes semsim as a path
(`/semsim/compare/{subjects}/{objects}`) with the host UNVERIFIED; this package follows A4's query form and flags the conflict. Fixtures are SYNTHETIC.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Sequence

from ..egress import require_biolink_category, require_curie, require_hpo_ids, require_page_size
from ..errors import EgressRefusedError, ParseError
from ..fixtures_io import SYNTHETIC
from ..policy import E1, E3, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, make_request
from .base import Adapter, as_int, as_str, require_list, require_mapping

BASE_URL = "https://api.monarchinitiative.org/v3/api"

_COMMON: dict[str, Any] = {
    "host": "api.monarchinitiative.org",
    "base_url": BASE_URL,
    "min_interval_s": 0.2,
    "rate_limit_note": "Not published; be polite, at most 5 requests per second (A4 section 2.1). Pacing floor 0.2 s.",
    "terms_note": "Code BSD-3; the knowledge graph aggregates sources that keep their own terms; attribution per source is required (A4 section 2.1, L02A-09).",
    "licence_note": (
        "Class B in S06; the register says that understates per-source licence stacking (L02A-09): check each integrated source before re-serving a "
        "Monarch-derived field."
    ),
    "licence_class": "B",
    "auth_note": "None.",
}

ASSOCIATION_POLICY = AdapterPolicy(
    source="Monarch API: association",
    egress_level=E1,
    egress_note="A disease or gene CURIE is a public identifier (E1).",
    plan_sections=("A4 2.1", "S06 3", "L02A-09"),
    unverified=(
        "Every response key (items, total, subject, subject_label, predicate, object, object_label) is from the author's knowledge, not the plan",
        "The phenotype-to-gene direction (not listed in A4): no gene-side category or `object` filter is built",
        "Whether the host and path /v3/api are current (S06 marks the Monarch host UNVERIFIED)",
    ),
    **_COMMON,
)

SEMSIM_POLICY = AdapterPolicy(
    source="Monarch API: semsim compare",
    egress_level=E3,
    egress_note=(
        "HPO terms from a case are phenotype data: E3, the scored view (SF3 section 4.6, S02). The caller passes egress_gate_passed=True to say the "
        "consent-ledger check ran; that flag is not consent."
    ),
    plan_sections=("A4 2.1", "S06 3", "SF3 4.6", "L02A-09"),
    unverified=(
        "The whole response shape: A4 says only that scores such as phenodigm, Jaccard and information content come back, so the result is a pass-through "
        "of the body",
        "Query form (A4) versus path form (S06 section 3: /semsim/compare/{subjects}/{objects}); the host is UNVERIFIED in S06",
        "How many HPO terms one request accepts (this package allows 100)",
    ),
    **_COMMON,
)


@dataclass(frozen=True)
class MonarchAssociation:
    """One association edge."""

    subject: str
    subject_label: str
    predicate: str
    object: str
    object_label: str


@dataclass(frozen=True, kw_only=True)
class MonarchAssociationsResult(ConnectorResult):
    """Association edges for a subject."""

    associations: tuple[MonarchAssociation, ...]


@dataclass(frozen=True, kw_only=True)
class MonarchSemsimResult(ConnectorResult):
    """The semsim body, unmodelled: `payload_json` is the response re-serialised with sorted keys."""

    payload_json: str


class MonarchAssociations(Adapter):
    """`GET /association?subject=CURIE&category=biolink:...`: association edges for a subject (A4: disease to phenotype)."""

    name = "monarch.association"
    policy = ASSOCIATION_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, subject: str, category: str, limit: int = 100) -> Request:
        """Validate the CURIE, the Biolink category and the limit, then build the GET request."""
        params = {"subject": require_curie(subject), "category": require_biolink_category(category), "limit": require_page_size(limit, low=1, high=500)}
        return make_request("GET", f"{BASE_URL}/association", params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> MonarchAssociationsResult:
        """Parse `items` and `total` (UNVERIFIED keys). `subject` and `object` are required on every edge."""
        body = require_mapping(self._json(response, request), "association response")
        edges = []
        for raw in require_list(body.get("items"), "items"):
            item = require_mapping(raw, "association")
            subject, obj = as_str(item.get("subject")), as_str(item.get("object"))
            if not subject or not obj:
                raise ParseError("an association has no subject or object")
            edges.append(MonarchAssociation(subject, as_str(item.get("subject_label")), as_str(item.get("predicate")), obj, as_str(item.get("object_label"))))
        total = as_int(body.get("total"))
        return MonarchAssociationsResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(edges), total_count=total, truncated=total is not None and len(edges) < total),
            associations=tuple(edges),
        )


class MonarchSemsimCompare(Adapter):
    """`GET /semsim/compare?subjects=HP:...&objects=CURIE`: similarity of an HPO set to disease or gene profiles. E3 egress."""

    name = "monarch.semsim_compare"
    policy = SEMSIM_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, subjects: Sequence[str], objects: Sequence[str], egress_gate_passed: bool = False) -> Request:
        """Validate HPO ids and object CURIEs. Refuses unless `egress_gate_passed` is True, because phenotype terms are E3."""
        if egress_gate_passed is not True:
            raise EgressRefusedError("phenotype terms are an E3 egress: pass egress_gate_passed=True after the consent-ledger check")
        if isinstance(objects, str) or not isinstance(objects, Sequence) or not 1 <= len(objects) <= 20:
            raise EgressRefusedError("objects: between 1 and 20 CURIEs are required")
        params = {"subjects": ",".join(require_hpo_ids(subjects)), "objects": ",".join(require_curie(o) for o in objects)}
        return make_request("GET", f"{BASE_URL}/semsim/compare", params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> MonarchSemsimResult:
        """Return the body unmodelled. `returned_count` is the number of top-level entries."""
        body = self._json(response, request)
        count = len(body) if isinstance(body, (dict, list)) else 1
        return MonarchSemsimResult(
            **self._envelope(request, response, retrieved_at, returned_count=count),
            payload_json=json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
        )
