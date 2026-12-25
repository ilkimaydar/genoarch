"""SB9-09: the MaveDB count panel through a replay client, the reviewed-dataset registry and the `used` rule (LICENCE L02A-60; OWNER SB9-D4).

MaveDB is off by default in the spec and its endpoint and limits are UNVERIFIED (SB9 section 3). This module therefore has NO live path: it is an adapter
for `genoarch_connectors` (same base class, policy record and result envelope as the other adapters) that is run only against a `ReplayTransport` holding
SYNTHETIC fixtures written here. The host in the adapter is a reserved test name, not the real service, and the response shape is this package's own
guess (UNVERIFIED); a live check by a person would have to replace both.

Rules (SB9-D4 default, DEFAULT_ASSUMED): the panel gives the count of datasets for a gene and the number of scored variants per dataset, and nothing else.
No score value is read or stored. A dataset is `used` only when a person reviewed it, recorded what its scores mean, and its licence reading is CC0; every
other dataset is class D and request-scoped, because per-dataset licences are unread (L02A-60 reads the data as CC0 and the software as AGPL-3.0, for the
register as a whole). With `sb9_d4_mave_depth="count_only"` the per-dataset counts are dropped too.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from genoarch_connectors import SYNTHETIC, Fixture, ReplayTransport, fetch
from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.errors import ParseError
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_target.models import ENSEMBL_PATTERN, MaveDataset
from genoarch_target.s9a_sensitivity import mave_panel

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions

BASE_URL = "https://mavedb.example.test/api"  # a reserved test name: the real endpoint is UNVERIFIED and is never contacted
GENE = re.compile(ENSEMBL_PATTERN)

POLICY = AdapterPolicy(
    source="MaveDB (placeholder host, SYNTHETIC replay only)",
    host="mavedb.example.test",
    base_url=BASE_URL,
    min_interval_s=None,
    rate_limit_note="UNVERIFIED: no endpoint or limit is documented in the plan (SB9 section 3).",
    terms_note="UNVERIFIED: per-dataset licences are unread; L02A-60 reads the data as CC0 and the software as AGPL-3.0 for the register as a whole.",
    licence_note="Class D until a person records a dataset's licence (SB9 section 3).",
    licence_class="D",
    egress_level=E1,
    egress_note="A gene id only.",
    auth_note="None known (UNVERIFIED).",
    plan_sections=("SB9 section 3", "SB9 section 4 (9a, MAVE)", "SB9-09"),
    unverified=("endpoint and path", "response shape (this package's own guess)", "rate limit", "per-dataset licences", "what a score means for any dataset"),
)


@dataclass(frozen=True)
class MaveRecord:
    dataset_id: str
    n_scored: int | None


@dataclass(frozen=True, kw_only=True)
class MaveCountResult(ConnectorResult):
    """The datasets listed for one gene. No score value is part of the result."""

    gene_id: str
    datasets: tuple[MaveRecord, ...]


class MaveDbCount(Adapter):
    """`GET /datasets?gene=<id>`: the datasets MaveDB lists for a gene (UNVERIFIED path and shape; SYNTHETIC fixtures only)."""

    name = "mavedb.count_by_gene"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene_id: str) -> Request:
        """Only a gene id may be sent (SF3 E1); anything else is refused before a transport sees it."""
        if not isinstance(gene_id, str) or not GENE.match(gene_id):
            raise ValueError("only a gene id may be sent")
        return make_request("GET", f"{BASE_URL}/datasets", params={"gene": gene_id}, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> MaveCountResult:
        """Parse `datasets` (a list of objects with `id` and an optional `n_scored`). Anything else is a parse error."""
        body = require_mapping(self._json(response, request), "datasets response")
        records = []
        for raw in require_list(body.get("datasets"), "datasets"):
            item = require_mapping(raw, "dataset")
            dataset_id = as_str(item.get("id"))
            if not dataset_id:
                raise ParseError("a dataset has no id")
            records.append(MaveRecord(dataset_id, as_int(item.get("n_scored"))))
        gene = dict(request.params)["gene"]
        return MaveCountResult(**self._envelope(request, response, retrieved_at, returned_count=len(records)), gene_id=gene, datasets=tuple(records))


def synthetic_transport(table: Mapping[str, Sequence[Mapping[str, Any]]]) -> ReplayTransport:
    """A replay transport with one SYNTHETIC fixture per gene id of `table` (gene id to a list of `{id, n_scored}` objects)."""
    adapter = MaveDbCount()
    fixtures = []
    for gene_id in sorted(table):
        body = json.dumps({"datasets": [dict(d) for d in table[gene_id]]}, sort_keys=True).encode("utf-8")
        fixtures.append(
            Fixture(
                kind=SYNTHETIC,
                fixture_id=f"SYNTHETIC_mavedb_{len(fixtures) + 1:02d}",
                adapter=adapter.name,
                request=adapter.build_request(gene_id=gene_id),
                response=Response(200, (("content-type", "application/json"),), body),
                header={"synthetic": True},
            )
        )
    return ReplayTransport(fixtures)


def fetch_count(gene_id: str, transport: ReplayTransport, clock: Any) -> MaveCountResult:
    """The adapter run against a replay transport. A gene with no fixture raises the connectors' own `FixtureMissingError`; there is no network fallback."""
    result: MaveCountResult = fetch(MaveDbCount(), transport, clock=clock, gene_id=gene_id)
    return result


def dataset_class(dataset: MaveDataset | None) -> str:
    """A for a reviewed dataset whose licence reading is CC0, otherwise D (unread or unreviewed)."""
    return "A" if dataset is not None and dataset.reviewed and dataset.licence == "CC0" else "D"


def mave_panel_ext(
    gene_id: str,
    fetched: MaveCountResult | None,
    registry: Mapping[str, Sequence[MaveDataset]] | None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """The MAVE panel for one gene: counts, the per-dataset class and `used`, labelled with SB9-D4. `used` is the IMP39 rule (`mave_panel`)."""
    reviewed = {d.id: d for d in (registry or {}).get(gene_id, ())}
    if fetched is not None:
        ids = [(r.dataset_id, r.n_scored) for r in fetched.datasets]
        source = "replay_fetch"
    elif registry is not None and gene_id in registry:
        ids = [(d.id, None) for d in registry[gene_id]]
        source = "registry"
    else:
        ids, source = [], None
    count_only = settings.sb9_d4_mave_depth == "count_only"
    rows = []
    for dataset_id, n_scored in ids:
        entry = reviewed.get(dataset_id)
        rows.append(
            {
                "id": dataset_id,
                "licence_class": dataset_class(entry),
                "reviewed": bool(entry and entry.reviewed),
                "semantics_recorded": bool(entry and entry.semantics_recorded),
                "used": bool(entry and entry.reviewed and entry.semantics_recorded and entry.licence == "CC0") and not count_only,
                "n_scored": None if count_only else n_scored,
            }
        )
    used_by_rule = mave_panel([reviewed[i] for i, _ in ids if i in reviewed] if source else None)["used"]
    return {
        "block": "mave_panel",
        "gene": gene_id,
        "source": source,
        "available": len(rows) if source else None,
        "used": bool(used_by_rule) and not count_only,
        "datasets": rows,
        "score_values_read": False,
        "retrieval": None
        if fetched is None
        else {"origin": fetched.origin, "content_hash": fetched.content_hash, "licence_class": fetched.licence_class, "request_digest": fetched.request_key},
        "assumptions": assumptions(settings, "SB9-D4"),
    }


__all__ = ["BASE_URL", "POLICY", "MaveCountResult", "MaveDbCount", "MaveRecord", "dataset_class", "fetch_count", "mave_panel_ext", "synthetic_transport"]
