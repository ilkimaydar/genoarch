"""SB2-13: the PanelApp adapter, held until the terms decision is recorded (DEFAULT_ASSUMED SB2-D5).

Built from SB2 sections 3, 4 (3c steps 1 and 2) and 6. The adapter is built and tested on SYNTHETIC replay fixtures and is HELD: under the default
`PanelSourcePolicy` no
request is even built, and the refusal is the abstention `PANEL_TERMS_REFUSED` with its exact text. The PanelApp terms of use (December 2019, currency
unconfirmed) allow
non-commercial use only; any other use needs a written agreement (L02A-13, a blocker); recording a decision is a person's step.

What the spec states and what it does not:

* Fields read: panel `id, name, version, version_created`; gene `hgnc_symbol, confidence_level, mode_of_inheritance` (SB2 section 3). Where those fields
sit in the real
  response (a nested gene object, a list per page), the value sets and the endpoint path are UNVERIFIED; the fixture is flat and SYNTHETIC.
* Class mapping: the legacy documentation lists High, Moderate and LowEvidence, so those three terms map to high, moderate and low (UNVERIFIED mapping).
Any other term is
  `not_evaluated` and is listed in `unmapped_terms`; it is never `low` (SB2 section 4, 3c step 1). The R12 snapshot reader does that when the `term_map`
  lacks a term.
* History class is `none` (SF5; SB2-C12 keeps it until content for two versions is seen), so an as-of date refuses this panel (`PANEL_ASOF_REFUSED`). The
licence class of the
  snapshot is U, with `terms_recorded` from the settings object.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from genoarch_annotate.codes import PANEL_TERMS_REFUSED, SB2_MESSAGES, SB2_RESOLVES, abstention
from genoarch_annotate.panels3c import snapshot_digest
from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.errors import InvalidArgumentError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E0, AdapterPolicy
from genoarch_connectors.results import ConnectorResult, format_timestamp
from genoarch_connectors.wire import Request, Response, make_request

from .decisions import PanelSourcePolicy

BASE_URL = "https://panelapp.genomicsengland.co.uk/api/v1"  # SB2 section 3 (path UNVERIFIED)
LEGACY_TERM_MAP: Dict[str, str] = {"High": "high", "Moderate": "moderate", "LowEvidence": "low"}  # SB2 section 3 (legacy docs), UNVERIFIED mapping

POLICY = AdapterPolicy(
    source="PanelApp (replay fixtures only; the adapter is held)",
    host="panelapp.genomicsengland.co.uk",
    base_url=BASE_URL,
    min_interval_s=1.0,
    rate_limit_note="No limit is known (SB2 section 3). The pacing floor of 1 s is this package's pick (UNVERIFIED).",
    terms_note="Terms of use of December 2019 (currency unconfirmed): non-commercial use only; any other use needs a written agreement (L02A-13, BLOCKER).",
    licence_note="Class U until a person records the terms decision (SB2-D5).",
    licence_class="D",
    egress_level=E0,
    egress_note="A panel id leaves the platform and nothing about a case: no variant, gene list of the case or phenotype term is sent.",
    auth_note="none known (SB2 section 3)",
    plan_sections=("SB2 3", "SB2 4 (3c)", "SB2 6", "SB2 10 (SB2-13)", "SB2-D5"),
    unverified=(
        "The endpoint path (S08 names /panels/{id}/versions/)",
        "Where the gene fields sit in the response and whether the list is paged",
        "The value set of confidence_level (the legacy documentation lists High, Moderate, LowEvidence)",
        "That PanelApp keeps versions that can be retrieved (history class none until content for two versions is seen, SB2-C12)",
        "The terms of use and their currency",
    ),
    licence_taint="restricted_terms_unverified",
)


class PanelHeld(Exception):
    """The adapter is held: no terms decision is recorded. `abstention` is the S03-shaped row with the exact text of SB2 section 5."""

    def __init__(self, panel: str) -> None:
        super().__init__(PANEL_TERMS_REFUSED)
        self.code = PANEL_TERMS_REFUSED
        self.abstention = abstention(PANEL_TERMS_REFUSED, SB2_MESSAGES, [SB2_RESOLVES[PANEL_TERMS_REFUSED]], extra={"panel": panel}, panel=panel)


@dataclass(frozen=True, kw_only=True)
class PanelAppResult(ConnectorResult):
    panel_id: int
    name: str
    version: str
    version_created: str
    genes: Tuple[Tuple[str, str, str], ...]  # (hgnc_symbol, confidence_level, mode_of_inheritance)


class PanelAppAdapter(Adapter):
    """`GET /panels/{id}/versions/` for one panel id. SYNTHETIC fixtures. Use `fetch_panel`, which applies the hold."""

    name = "panelapp.panel"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, panel_id: int) -> Request:
        if isinstance(panel_id, bool) or not isinstance(panel_id, int) or not 1 <= panel_id <= 10**9:
            raise InvalidArgumentError("panel id must be a positive integer")
        return make_request("GET", "%s/panels/%d/versions/" % (BASE_URL, panel_id), headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> PanelAppResult:
        body = require_mapping(self._json(response, request), "panel")
        panel_id = as_int(body.get("id"))
        version = as_str(body.get("version"))
        if panel_id is None or not version:
            raise ParseError("the panel has no id or no version")
        genes = []
        for item in require_list(body.get("genes", []), "genes"):
            row = require_mapping(item, "gene")
            symbol = as_str(row.get("hgnc_symbol"))
            if not symbol:
                raise ParseError("a gene row has no hgnc_symbol")
            genes.append((symbol, as_str(row.get("confidence_level")), as_str(row.get("mode_of_inheritance"))))
        return PanelAppResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(genes), total_count=len(genes), release=version),
            panel_id=panel_id,
            name=as_str(body.get("name")),
            version=version,
            version_created=as_str(body.get("version_created")),
            genes=tuple(sorted(genes)),
        )


def to_snapshot(result: PanelAppResult, settings: PanelSourcePolicy, hgnc_ids: Mapping[str, str]) -> Dict[str, Any]:
    """The panel as an SL08-shaped snapshot for the R12 3c engine. A symbol with no HGNC id in the table is left out of the entries and is the caller's to
    list."""
    entries = [
        {"hgnc_id": hgnc_ids[symbol], "symbol": symbol, "source_term": level, "moi": (moi or None)}
        for symbol, level, moi in result.genes
        if symbol in hgnc_ids
    ]
    entries.sort(key=lambda e: e["hgnc_id"])
    return {
        "source": "panelapp",
        "panel_id": "PANELAPP-%d" % result.panel_id,
        "n": 1,
        "source_version": result.version,
        "kind": "gene_panel",
        "version_created": result.version_created,
        "retrieved_utc": result.retrieved_at,
        "history": "none",
        "licence_class": "U",
        "terms_recorded": bool(settings.terms_decision_recorded),
        "export": "hash_only",
        "term_map": dict(LEGACY_TERM_MAP),
        "entries": entries,
        "content_sha256": snapshot_digest(entries),
        "origin": result.origin,
    }


def fetch_panel(
    transport: Any,
    panel_id: int,
    *,
    settings: Optional[PanelSourcePolicy] = None,
    clock: Callable[[], Any],
    hgnc_ids: Mapping[str, str],
) -> Dict[str, Any]:
    """Build, send and parse one panel, then make the snapshot. Held: without a recorded terms decision nothing is built or sent and `PanelHeld` is
    raised."""
    settings = settings or PanelSourcePolicy()
    if not settings.terms_decision_recorded:
        raise PanelHeld("PANELAPP-%s" % panel_id)
    adapter = PanelAppAdapter()
    request = adapter.build_request(panel_id=panel_id)
    result = adapter.parse_response(request, transport.send(request), retrieved_at=format_timestamp(clock()))
    return to_snapshot(result, settings, hgnc_ids)
