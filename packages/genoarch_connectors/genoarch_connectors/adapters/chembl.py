"""ChEMBL REST adapters: UniProt accession to target, and mechanism rows for a target.

Endpoint source: A4 section 2.6 (`GET /target.json?target_components__accession=P35555`, `GET /mechanism.json?target_chembl_id=CHEMBL123`,
`limit=100` as in the activity example). S11 section M2 names four mechanism fields (`action_type`, `direct_interaction`, `max_phase`,
`mechanism_refs`). Fixtures are SYNTHETIC. Every other response key is the author's knowledge of the service and is UNVERIFIED.
ChEMBL is CC BY-SA 3.0 (class C): results carry `licence_taint` and belong only in the share-alike panel (CE-067, A10 section 4.1, D1 open).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..egress import require_chembl_id, require_page_size, require_uniprot_accession
from ..errors import ParseError
from ..fixtures_io import SYNTHETIC
from ..policy import E1, AdapterPolicy
from ..results import ConnectorResult
from ..wire import Request, Response, make_request
from .base import Adapter, as_int, as_str, require_list, require_mapping

BASE_URL = "https://www.ebi.ac.uk/chembl/api/data"
TAINT = "CC-BY-SA-3.0"

CHEMBL_POLICY = AdapterPolicy(
    source="ChEMBL REST",
    host="www.ebi.ac.uk",
    base_url=BASE_URL,
    min_interval_s=1.0,
    rate_limit_note=(
        "No limits stated on the page the register read (L02A-38; S11 and A2 say undocumented). The host is shared with Europe PMC, so the 1 s gap applies."
    ),
    terms_note="CC BY-SA 3.0; the web interface is also under EMBL-EBI terms (A4 section 2.6, L02A-38). Share-alike is the operative constraint (A4 [LEGAL]).",
    licence_note=(
        "Class C, share-alike (A10 section 4.1). Show ChEMBL-derived rows only in the share-alike panel with attribution and the release pin (CE-067); "
        "a run that uses them carries licence_taint CC-BY-SA-3.0. Whether calculated or predicted values are derived outputs is UNVERIFIED. Owner decision "
        "D1 is open."
    ),
    licence_class="C",
    licence_taint=TAINT,
    egress_level=E1,
    egress_note="A UniProt accession or a ChEMBL target id is a public identifier (E1).",
    auth_note="None.",
    plan_sections=("A4 2.6", "S11 M0", "S11 M2", "S12 3", "CE-067", "L02A-38", "A10 4.1"),
    unverified=(
        "Response keys other than action_type, direct_interaction, max_phase and mechanism_refs (S11 M2) and the target_chembl_id filter name (A4): "
        "targets, mechanisms, page_meta.total_count, pref_name, target_type, organism, molecule_chembl_id, mechanism_of_action",
        "The release is not read: `status.json` (S12 section 3) is a separate call that is not built, so `release` is None",
        "Whether `limit` above 100 is accepted",
        "Whether calculated or predicted ChEMBL values count as derived outputs for share-alike (CE-067)",
    ),
)


@dataclass(frozen=True)
class ChemblTarget:
    """A ChEMBL target that lists the UniProt accession as a component."""

    target_chembl_id: str
    pref_name: str
    target_type: str
    organism: str


@dataclass(frozen=True)
class ChemblMechanismRow:
    """One mechanism-of-action row. `max_phase` is the highest clinical phase of the molecule as the service reports it."""

    molecule_chembl_id: str | None
    target_chembl_id: str | None
    action_type: str | None
    direct_interaction: bool | None
    max_phase: float | None
    mechanism_of_action: str | None
    mechanism_ref_count: int


@dataclass(frozen=True, kw_only=True)
class ChemblTargetsResult(ConnectorResult):
    """Targets for a UniProt accession."""

    targets: tuple[ChemblTarget, ...]


@dataclass(frozen=True, kw_only=True)
class ChemblMechanismsResult(ConnectorResult):
    """Mechanism rows for a target."""

    mechanisms: tuple[ChemblMechanismRow, ...]


def _total(body: dict[str, Any]) -> int | None:
    meta = body.get("page_meta")
    return as_int(meta.get("total_count")) if isinstance(meta, dict) else None


def _opt_str(value: Any) -> str | None:
    return as_str(value) or None


class ChemblTargetByUniprot(Adapter):
    """`GET /target.json?target_components__accession=ACC`: UniProt accession to ChEMBL targets."""

    name = "chembl.target_by_uniprot"
    policy = CHEMBL_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, accession: str, limit: int = 20) -> Request:
        """Validate the accession and build the GET request."""
        params = {"target_components__accession": require_uniprot_accession(accession), "limit": require_page_size(limit, low=1, high=100)}
        return make_request("GET", f"{BASE_URL}/target.json", params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> ChemblTargetsResult:
        """Parse `targets`. `target_chembl_id` is required on every row."""
        body = require_mapping(self._json(response, request), "target response")
        targets = []
        for raw in require_list(body.get("targets"), "targets"):
            row = require_mapping(raw, "target")
            target_id = as_str(row.get("target_chembl_id"))
            if not target_id:
                raise ParseError("a target has no target_chembl_id")
            targets.append(ChemblTarget(target_id, as_str(row.get("pref_name")), as_str(row.get("target_type")), as_str(row.get("organism"))))
        total = _total(body)
        return ChemblTargetsResult(
            **self._envelope(
                request, response, retrieved_at, returned_count=len(targets), total_count=total, truncated=total is not None and len(targets) < total
            ),
            targets=tuple(targets),
        )


class ChemblMechanism(Adapter):
    """`GET /mechanism.json?target_chembl_id=ID`: mechanism-of-action rows for a target."""

    name = "chembl.mechanism"
    policy = CHEMBL_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, target_chembl_id: str, limit: int = 100) -> Request:
        """Validate the target id and build the GET request."""
        params = {"target_chembl_id": require_chembl_id(target_chembl_id), "limit": require_page_size(limit, low=1, high=100)}
        return make_request("GET", f"{BASE_URL}/mechanism.json", params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> ChemblMechanismsResult:
        """Parse `mechanisms`. Every field is optional because rows differ; the four S11 fields are read when present."""
        body = require_mapping(self._json(response, request), "mechanism response")
        rows = []
        for raw in require_list(body.get("mechanisms"), "mechanisms"):
            row = require_mapping(raw, "mechanism")
            phase = row.get("max_phase")
            direct = row.get("direct_interaction")
            refs = row.get("mechanism_refs")
            rows.append(
                ChemblMechanismRow(
                    molecule_chembl_id=_opt_str(row.get("molecule_chembl_id")),
                    target_chembl_id=_opt_str(row.get("target_chembl_id")),
                    action_type=_opt_str(row.get("action_type")),
                    direct_interaction=direct if isinstance(direct, bool) else None,
                    max_phase=float(phase) if isinstance(phase, (int, float)) and not isinstance(phase, bool) else None,
                    mechanism_of_action=_opt_str(row.get("mechanism_of_action")),
                    mechanism_ref_count=len(refs) if isinstance(refs, list) else 0,
                )
            )
        total = _total(body)
        return ChemblMechanismsResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(rows), total_count=total, truncated=total is not None and len(rows) < total),
            mechanisms=tuple(rows),
        )
