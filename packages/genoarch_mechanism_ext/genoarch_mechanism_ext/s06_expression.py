"""S06 backlog task 4: the expression clients that IMP28 did not build (research use only).

IMP28 holds the GTEx and HPA adapters. This module adds, by import and without touching them:

* `CellGuideMarkers`: a `genoarch_connectors` adapter for the CellGuide computational marker genes of one cell type (S06 section 3). Its response shape was not
  read from the service: the parser reads the SYNTHETIC fixtures of this package and the policy lists that as UNVERIFIED.
* `VersionedIdMap`: the versioned GENCODE id GTEx needs (section 3: v8 uses GENCODE v26, v10 uses v39). A missing or doubtful mapping is `ambiguous_mapping`,
  never "not expressed" (section 7).
* `GtexRequestScope`: GTEx is class D (section 3): values live in memory for one request; afterwards only the id, the content digest and the pin remain. A
  value derived from them is kept only when OD-002 allows it (default: never), under the label DEFAULT_ASSUMED.
* `tissue_specificity_tau` and marker membership: the section 4.2 features, computed from the definitions as I know them (not checked against the papers in
  this work: UNVERIFIED).

No live call is made. The default transport of `genoarch_connectors` refuses without GENOARCH_ALLOW_NETWORK=1 and this module never builds one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Optional

from genoarch_connectors.adapters.base import Adapter, as_str, require_list, require_mapping
from genoarch_connectors.client import fetch
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_mechanism.sources import GtexMedianExpression

from .defaults import ASSUMED, AssumedDefaults

GENCODE_OF_DATASET = {"gtex_v8": "v26", "gtex_v10": "v39"}
"""S06 section 3: "versioned GENCODE ids only (v8: v26, v10: v39)"."""
_SNAPSHOT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")
_CL = re.compile(r"^(CL[:_][0-9]{7}|SYNTH[:_][A-Z0-9_]{1,40})$")
_VERSIONED = re.compile(r"^[A-Za-z0-9_]+\.[0-9]{1,3}$")

CELLGUIDE_POLICY = AdapterPolicy(
    source="CZ CELLxGENE CellGuide: computational marker genes",
    host="cellguide.cellxgene.cziscience.com",
    base_url="https://cellguide.cellxgene.cziscience.com",
    min_interval_s=1.0,
    rate_limit_note="None read (S06 section 3 gives none); the 1 s pacing is this package's pick.",
    terms_note="AWS registry: CC BY 4.0; the terms of service name no dataset licence, so each dataset's own is read (S06 section 3).",
    licence_note="Class B (S06 section 3).",
    licence_class="B",
    egress_level=E1,
    egress_note="A cell-type id is sent; no gene, no phenotype term, no case id.",
    auth_note="None read.",
    plan_sections=("S06 3", "S06 4.2", "S06 6"),
    unverified=(
        "The whole response shape (marker list and score names): written for the SYNTHETIC fixtures",
        "How the cell-type id is written in the path (CL:0000000 or CL_0000000)",
        "Older snapshots (S06 section 6)",
        "The host is not on the genoarch_connectors live allow-list: a live run needs a reviewed change there",
    ),
)


@dataclass(frozen=True, kw_only=True)
class CellGuideResult(ConnectorResult):
    """Marker genes of one cell type with their scores (UNVERIFIED shape)."""

    markers: tuple[tuple[str, float], ...]


class CellGuideMarkers(Adapter):
    """`GET {base}/{snapshot}/computational_marker_genes/{CL id}.json` (S06 section 3): marker genes per cell type only."""

    name = "cellguide.computational_marker_genes"
    policy = CELLGUIDE_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, snapshot: str, cl_id: str) -> Request:
        """Validate the snapshot label and the cell-type id, then build the GET request."""
        if not isinstance(snapshot, str) or not _SNAPSHOT.match(snapshot):
            raise InvalidArgumentError("snapshot is a plain label")
        if not isinstance(cl_id, str) or not _CL.match(cl_id):
            raise InvalidArgumentError("cl_id is a cell-type id")
        return make_request("GET", f"{CELLGUIDE_POLICY.base_url}/{snapshot}/computational_marker_genes/{cl_id}.json", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> CellGuideResult:
        """Read `marker_genes[]` rows (`symbol`, `marker_score`); zero rows is a result, not an error."""
        body = require_mapping(self._json(response, request), "response")
        pairs = []
        for raw in require_list(body.get("marker_genes", []), "marker_genes"):
            row = require_mapping(raw, "marker")
            score = row.get("marker_score")
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                raise ParseError("a marker has no numeric score")
            pairs.append((as_str(row.get("symbol")), float(score)))
        snapshot = request.url.split("/")[-3]
        return CellGuideResult(**self._envelope(request, response, retrieved_at, returned_count=len(pairs), release=snapshot), markers=tuple(sorted(pairs)))


def cellguide_pin(as_of: Optional[date], pins: Iterable[Mapping[str, str]]) -> tuple[Optional[str], Optional[str]]:
    """(snapshot, block reason). Without an as-of date the newest row is used; with one, the newest row dated on or before it. Older snapshots are UNVERIFIED
    (section 6), so with no dated row an as-of run is denied rather than guessed."""
    rows = sorted(pins, key=lambda row: row["published_at"])
    if as_of is not None:
        rows = [row for row in rows if row["published_at"] <= as_of.isoformat()]
    if not rows:
        return None, "stage_denied: no dated CellGuide snapshot" + (f" on or before {as_of.isoformat()}" if as_of else "")
    return rows[-1]["snapshot"], None


@dataclass(frozen=True)
class MarkerEvidence:
    """How many of the affected cell types list the gene as a marker (section 4.2)."""

    gene: str
    cell_types: int
    marker_in: int
    fraction: float
    best_score: Optional[float]


def marker_membership(gene: str, results: Mapping[str, CellGuideResult]) -> MarkerEvidence:
    """Marker membership of `gene` over the cell types in `results` (cell-type id to result). No cell type gives fraction 0.0 and no score."""
    scores = [dict(result.markers).get(gene) for _, result in sorted(results.items())]
    hits = [s for s in scores if s is not None]
    return MarkerEvidence(gene, len(scores), len(hits), (len(hits) / len(scores)) if scores else 0.0, max(hits) if hits else None)


def tissue_specificity_tau(values: Iterable[float]) -> Optional[float]:
    """Tau of one gene over tissues: the sum of (1 - x / max) divided by (n - 1). None for fewer than two tissues or an all-zero profile (not defined)."""
    xs = [float(v) for v in values]
    if len(xs) < 2 or max(xs) <= 0.0 or min(xs) < 0.0:
        return None
    peak = max(xs)
    return sum(1.0 - x / peak for x in xs) / (len(xs) - 1)


def strip_version(ensg: str) -> str:
    """`ENSG_SYNTH_A.1` becomes `ENSG_SYNTH_A`."""
    return ensg.rsplit(".", 1)[0] if _VERSIONED.match(ensg) else ensg


@dataclass(frozen=True)
class IdMapping:
    """The result of mapping one gene id to the versioned id a GTEx dataset needs."""

    outcome: str
    versioned: Optional[str]
    reason: str


class VersionedIdMap:
    """The reference table `{dataset id: {unversioned id: versioned id}}` (the real GENCODE v26 and v39 lists were not read: UNVERIFIED)."""

    def __init__(self, table: Mapping[str, Mapping[str, str]]):
        self._table = {dataset: dict(rows) for dataset, rows in table.items()}

    def map(self, ensg: str, dataset: str) -> IdMapping:
        """The versioned id, or an `ambiguous_mapping` outcome with the reason. Never `not expressed`."""
        if dataset not in GENCODE_OF_DATASET:
            return IdMapping("ambiguous_mapping", None, "the dataset has no GENCODE release in S06 section 3")
        versioned = self._table.get(dataset, {}).get(strip_version(ensg))
        if versioned is None:
            return IdMapping("ambiguous_mapping", None, f"no versioned id for this gene in GENCODE {GENCODE_OF_DATASET[dataset]}")
        if not _VERSIONED.match(versioned) or strip_version(versioned) != strip_version(ensg):
            return IdMapping("ambiguous_mapping", None, "the table row does not match the gene id")
        return IdMapping("ok", versioned, f"GENCODE {GENCODE_OF_DATASET[dataset]}")


class GtexRequestScope:
    """One request's view of GTEx: rows exist in memory inside the `with` block and nowhere afterwards. Only the descriptor survives (id, digest, pin).

    A value derived from the rows is kept in `storable` only when OD-002 allows it; the label says which rule applied.
    """

    def __init__(self, transport: Transport, clock: Callable[[], datetime], settings: AssumedDefaults = ASSUMED):
        self._transport, self._clock, self.settings = transport, clock, settings
        self._rows: Optional[dict[str, float]] = {}
        self.descriptor: dict[str, str] = {}
        self.closed = False

    def __enter__(self) -> GtexRequestScope:
        return self

    def __exit__(self, *exc: Any) -> None:
        self._rows = None
        self.closed = True

    def median(self, versioned_id: str, dataset: str) -> dict[str, float]:
        """UBERON id to median TPM for one versioned gene id. Zero rows raise `LookupError` (an `ambiguous_mapping`, never "not expressed")."""
        if self._rows is None:
            raise RuntimeError("the request scope is closed")
        if not _VERSIONED.match(versioned_id or ""):
            raise InvalidArgumentError("GTEx needs a versioned GENCODE id (S06 section 3)")
        result = fetch(GtexMedianExpression(), self._transport, clock=self._clock, gencode_id=versioned_id, dataset_id=dataset)
        rows = {record.uberon: record.median_tpm for record in result.records}
        if not rows:
            raise LookupError("ambiguous_mapping: zero rows for a versioned id")
        self._rows.update(rows)
        self.descriptor = {"id": versioned_id, "sha256": result.content_hash.split(":", 1)[1], "pin": dataset}
        return dict(rows)

    @property
    def rows(self) -> dict[str, float]:
        """The rows held now; raises once the scope is closed."""
        if self._rows is None:
            raise RuntimeError("the request scope is closed")
        return dict(self._rows)

    def storable(self, derived_llr: Optional[float] = None) -> dict[str, Any]:
        """What may be written down: the descriptor always; a derived LLR only when OD-002 option B or C is in force."""
        out: dict[str, Any] = {"descriptor": dict(self.descriptor), "values_stored": False, "default_assumed": self.settings.labels("OD-002", "OD-031")}
        if derived_llr is not None and self.settings.persist_class_d_derived:
            out["derived_llr"] = derived_llr
            out["derived_expiry"] = "request" if self.settings.option("OD-002") == "C" else None
        return out
