"""S09 backlog B7: licence wiring: class tags read against the resource register, the class C panel gate, the Pharos adapter (off) and a taint scan.

`genoarch_target` (IMP39) already carries the licence letters, the share-alike panel outside the verdict and the AT6 taint check. This module adds what was
open: (1) class tags per source that put the specification's letter beside the register's letter and name the disagreement (theme TH09; the register wins
by default, DEFAULT_ASSUMED IFC04-TH09, as in review VER16-D4), (2) a gate that forces the class C claims to `NOT_ASSESSED_LICENCE` while the panel is off
(DEFAULT_ASSUMED A10-D1), (3) the Pharos adapter, class D, off by default, keeping label, URL and hash only, and (4) a taint scan that walks the whole tree.

LICENCE-flagged readings (Pharos terms, GTEx class, Probes and Drugs licence, G2P, ClinGen, DepMap) stay UNVERIFIED: the adapter is read from a SYNTHETIC
fixture only, and nothing here fetches, accepts terms or contacts a service.
"""

from __future__ import annotations

import copy
import importlib.util
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from genoarch_connectors import fetch
from genoarch_connectors.adapters.base import Adapter, require_mapping
from genoarch_connectors.egress import require_gene_symbol
from genoarch_connectors.errors import ConnectorError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request
from genoarch_resources import Register
from genoarch_target import resources as target_resources
from genoarch_target import vocab

from .defaults import DEFAULT_SETTINGS, UNVERIFIED_READINGS, Settings

_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
CLASS_C_CLAIMS = tuple(sorted(vocab.CLASS_C_CLAIMS))
VERDICT_KEYS = ("decision", "direction", "mechanism", "modalities", "risk_ledger", "handoff")
PHAROS_URL = "https://pharos-api.ncats.io/graphql"  # S09 section 3 (A4, not re-verified)
TDL_VALUES = ("Tclin", "Tchem", "Tbio", "Tdark")  # S09 section 3: the four development levels, a label of research maturity, never direction
PHAROS_QUERY_TEXT = "UNVERIFIED: the Pharos GraphQL query is not written; the schema was not read (owner step after the terms are read)"


@dataclass(frozen=True)
class SourceSpec:
    """A source as the specification names it: register row, the spec's class letter (None when the spec leaves it open) and where it says so."""

    key: str
    name: str
    register_id: str | None
    spec_class: str | None
    spec_section: str
    note: str
    reading: str | None = None


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec("open_targets", "Open Targets Platform", "L02A-32", "A", "S09 section 3", "platform data CC0 1.0; upstream terms survive inside"),
    SourceSpec(
        "gnomad_constraint",
        "gnomAD constraint (through Open Targets)",
        "L02A-01",
        "A",
        "S09 section 3",
        "CC0 per the Open Targets licence page; raw LOEUF only",
    ),
    SourceSpec("depmap", "DepMap", "L02A-34", "D", "S09 section 3", "terms page bot-gated; class D until read", "LIC-DEPMAP"),
    SourceSpec("clingen_dosage", "ClinGen dosage", "L02A-11", "A", "S09 section 3", "CC0 per A4; README unreadable; re-read pending", "LIC-CLINGEN"),
    SourceSpec("gene2phenotype", "Gene2Phenotype", None, "D", "S09 section 3", "rows through Open Targets; EMBL-EBI terms unread", "LIC-G2P"),
    SourceSpec("pharos", "Pharos / TCRD", "L02A-33", "D", "S09 section 3", "no licence on its about page; default off", "LIC-PHAROS"),
    SourceSpec("gtex", "GTEx (expression fallback)", "L02A-14", None, "S09 section 3", "class unresolved: A10 says D, A4 says cacheable", "LIC-GTEX"),
    SourceSpec(
        "probes_and_drugs", "Probes and Drugs (inside Open Targets)", None, "C", "S09 section 3", "handled as share-alike; class C panel only", "LIC-PROBES"
    ),
    SourceSpec("chembl_derived", "ChEMBL-derived fields (inside Open Targets)", None, "C", "S09 section 3", "class C panel only"),
    SourceSpec("hpa_derived", "HPA-derived fields (inside Open Targets)", "L02A-15", "C", "S09 section 3", "class C panel only"),
    SourceSpec("rcsb_pdb", "RCSB PDB", "L02A-28", "A", "S10 section 3", "CC0 1.0; attribution encouraged"),
    SourceSpec("pdbe_sifts", "SIFTS via PDBe", "L02A-29", None, "S10 section 3", "not stated: UNVERIFIED (EMBL-EBI default terms, A2)"),
    SourceSpec(
        "alphafold_db", "AlphaFold DB", "L02A-30", "B", "S10 section 3", "CC BY 4.0 for the dataset; the site's download page was unreadable; decision D3"
    ),
    SourceSpec("uniprot", "UniProt REST", "L02A-26", "B", "S10 section 3", "CC BY 4.0 (A2)"),
)
SOURCE_BY_KEY = {s.key: s for s in SOURCES}


def default_register_path() -> Path | None:
    """The data-resource register of the sibling package `genoarch_resources`, found through the import system (None when the seed is not shipped)."""
    spec = importlib.util.find_spec("genoarch_resources")
    if spec is None or spec.origin is None:
        return None
    path = Path(spec.origin).resolve().parent.parent / "seed" / "L02A_data_resources.tsv"
    return path if path.exists() else None


def load_register(path: Path | None = None) -> Register | None:
    """The register from a file, or from the sibling package's seed; None when neither exists (tags then rest on the specification alone)."""
    path = path or default_register_path()
    return Register.from_files([path]) if path else None


def _register_class(register: Register | None, register_id: str | None) -> tuple[str | None, str | None, str | None]:
    """(class letter the build may use, raw letter, status name) for a register row; (None, None, None) when there is no row.

    A row whose terms were not read (status other than VERIFIED_OPEN) fails closed to D, as the register's own rule does for `select()`; its raw letter is
    kept beside it for the owner."""
    row = register.get(register_id) if register is not None and register_id else None
    if row is None:
        return None, None, None
    raw = row.licence_class.platform_class
    raw = "D" if raw == "U" else raw
    return (raw if row.status.name == "VERIFIED_OPEN" else "D"), raw, row.status.name


def _most_restrictive(letters: Sequence[str | None]) -> str:
    present = [c for c in letters if c]
    return max(present, key=_ORDER.__getitem__) if present else "D"


def effective_class(spec_class: str | None, register_class: str | None, authority: str) -> str:
    """The class a build uses for a source: the register's (default), the specification's, or the most restrictive of the two. Unresolved means D."""
    if authority == "spec_wins":
        return spec_class or register_class or "D"
    if authority == "fail_closed":
        return _most_restrictive([spec_class, register_class])
    return register_class or spec_class or "D"


def tag_sources(register: Register | None, settings: Settings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """One tag per source: the spec letter, the register letter and status, the effective class, how the two relate, and the open reading if any."""
    tags: list[dict[str, Any]] = []
    for src in SOURCES:
        reg_class, reg_raw, reg_status = _register_class(register, src.register_id)
        if reg_class is None:
            relation = "no_register_row"
        elif src.spec_class is None:
            relation = "spec_unresolved"
        else:
            relation = "agree" if reg_class == src.spec_class else "differ"
        tags.append(
            {
                "source_id": src.key,
                "name": src.name,
                "register_id": src.register_id,
                "spec_class": src.spec_class,
                "register_class": reg_class,
                "register_class_raw": reg_raw,
                "register_status": reg_status,
                "relation": relation,
                "effective_class": effective_class(src.spec_class, reg_class, settings.licence_authority),
                "authority": settings.licence_authority,
                "reading": src.reading,
                "reading_text": UNVERIFIED_READINGS.get(src.reading) if src.reading else None,
                "spec_section": src.spec_section,
                "note": src.note,
            }
        )
    return tags


def conflicts(tags: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The tags where the specification and the register disagree or the specification is silent: rows for the owner (TH09, VER16-D4)."""
    return [
        {
            "source_id": t["source_id"],
            "relation": t["relation"],
            "spec_class": t["spec_class"],
            "register_class": t["register_class"],
            "effective_class": t["effective_class"],
        }
        for t in tags
        if t["relation"] in ("differ", "spec_unresolved")
    ]


# ---- the class C panel gate -------------------------------------------------------------------------------------------------------------------------


def panel_on(settings: Settings = DEFAULT_SETTINGS) -> bool:
    """True only when the caller chose to accept share-alike evidence; the proposed default is off (A10-D1)."""
    return settings.share_alike_panel == "on_accept_share_alike"


def gate_negative_evidence(items: Sequence[Mapping[str, Any]], settings: Settings = DEFAULT_SETTINGS) -> list[dict[str, Any]]:
    """Claims that rest on class C resources read NOT_ASSESSED_LICENCE while the panel is off (S09 section 4); other claims pass unchanged."""
    gated: list[dict[str, Any]] = []
    for item in items:
        copy_item = copy.deepcopy(dict(item))
        if copy_item.get("claim") in CLASS_C_CLAIMS and not panel_on(settings):
            copy_item.update({"status": "NOT_ASSESSED_LICENCE", "scope": {"resources": []}, "consequence": "info", "affects": []})
            copy_item["note"] = "Class C resource; the share-alike panel is off (decision A10-D1, DEFAULT_ASSUMED)."
        gated.append(copy_item)
    return gated


def apply_panel_gate(output: Mapping[str, Any], settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """A copy of one S09 output with the class C claims gated and the share-alike panel removed while it is off. The verdict fields are never touched."""
    out = copy.deepcopy(dict(output))
    out["negative_evidence"] = gate_negative_evidence(out.get("negative_evidence", []), settings)
    removed = False
    if not panel_on(settings) and "share_alike_panel" in out:
        del out["share_alike_panel"]
        removed = True
    out["licence_wiring"] = {
        "share_alike_panel": "on" if panel_on(settings) else "off",
        "panel_removed": removed,
        "assumptions": settings.assumptions(["share_alike_panel"]),
    }
    return out


# ---- the taint scan ---------------------------------------------------------------------------------------------------------------------------------


def _walk(obj: Any, path: str = "$", key: str | None = None) -> Iterator[tuple[str, str | None, Any]]:
    """Every node of a JSON-like tree as (path, key of the parent mapping or None, value); lists and mappings are descended into."""
    yield path, key, obj
    if isinstance(obj, Mapping):
        for name, value in obj.items():
            yield from _walk(value, f"{path}.{name}", str(name))
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            yield from _walk(value, f"{path}[{index}]", None)


def taint_scan(output: Mapping[str, Any]) -> list[str]:
    """Findings where a class C or class D value reached the verdict path (AT6, extended to class D and the Pharos label). Empty list: clean.

    Reads `genoarch_target.resources.taint_findings` (class C evidence, class C names in the verdict, class C claims assessed while the panel is off) and
    adds a walk over the whole verdict tree: a development-level label or a `pharos` or `tdl` key, a `licence_class` value C or D, anywhere inside it.
    """
    found: list[str] = []
    needed = ("mechanism", "resources", "negative_evidence", "decision", "direction", "modalities", "risk_ledger")
    if all(k in output for k in needed):
        found.extend(target_resources.taint_findings(output))
    else:
        found.append("the output lacks fields the class C check reads: " + ", ".join(k for k in needed if k not in output))
    for top in VERDICT_KEYS:
        if top not in output:
            continue
        for path, key, value in _walk(output[top], f"$.{top}"):
            if key is not None and (key.lower() in ("tdl", "pharos") or key.lower().startswith("pharos_")):
                found.append(f"a Pharos field sits in the verdict path at {path}")
            if isinstance(value, str) and (value in TDL_VALUES or "pharos" in value.lower()):
                found.append(f"a Pharos label or name sits in the verdict path at {path}")
            if key == "licence_class" and value in ("C", "D"):
                found.append(f"licence class {value} sits in the verdict path at {path}")
    return sorted(set(found))


# ---- the Pharos adapter (class D, off by default) ---------------------------------------------------------------------------------------------------

PHAROS_POLICY = AdapterPolicy(
    source="Pharos GraphQL (class D, default off)",
    host="pharos-api.ncats.io",
    base_url=PHAROS_URL,
    min_interval_s=None,
    rate_limit_note="Limits UNVERIFIED (S09 section 3).",
    terms_note="No licence stated on the about page (S09 section 3); the terms are unread.",
    licence_note="Class D until the terms are read: keep the label, the URL and a hash of the response; never persist more; never use it for direction.",
    licence_class="D",
    egress_level=E1,
    egress_note="A gene symbol is a public identifier (E1); one gene per request.",
    auth_note="None known.",
    plan_sections=("S09 3", "S09 10 (B7)"),
    unverified=(
        "The GraphQL query text: the schema was not read, so the query is a placeholder and no live call can succeed",
        "The response path data.target.tdl is this package's guess for a SYNTHETIC fixture",
        "Limits, pacing and terms of the service",
    ),
)


@dataclass(frozen=True, kw_only=True)
class PharosLabelResult(ConnectorResult):
    """The development level of one gene as the fixture states it."""

    symbol: str
    tdl: str


class PharosAdapter(Adapter):
    """`POST /graphql` for one gene's development level. Never called unless the caller turned Pharos on; replayed from a SYNTHETIC fixture only."""

    name = "pharos.target_level"
    policy = PHAROS_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene_symbol: str) -> Request:
        """Validate the symbol and build the POST. The body holds the placeholder query and the symbol only."""
        symbol = require_gene_symbol(gene_symbol)
        body = canonical_json_bytes({"query": PHAROS_QUERY_TEXT, "variables": {"symbol": symbol}})
        return make_request("POST", PHAROS_URL, headers={"accept": "application/json", "content-type": "application/json"}, body=body)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> PharosLabelResult:
        """Read `data.target.symbol` and `data.target.tdl`; the level must be one of the four named in the specification."""
        body = require_mapping(self._json(response, request), "response")
        target = require_mapping(require_mapping(body.get("data"), "data").get("target"), "target")
        tdl = target.get("tdl")
        if tdl not in TDL_VALUES:
            raise ParseError("the development level is not one of the four levels")
        return PharosLabelResult(
            **self._envelope(request, response, retrieved_at, returned_count=1, total_count=1), symbol=str(target.get("symbol", "")), tdl=str(tdl)
        )


def pharos_context_label(gene_symbol: str, settings: Settings, transport: Transport | None, clock: Callable[[], datetime]) -> dict[str, Any]:
    """The Pharos context label of one gene, or the reason there is none. With Pharos off (the default) no request is built and the transport is not touched."""
    base = {
        "licence_class": "D",
        "reading": "LIC-PHAROS",
        "use": "context label of research maturity only; never direction",
        "assumptions": settings.assumptions(["pharos"]),
    }
    if settings.pharos != "on_context_label_only":
        return {**base, "status": "NOT_ASSESSED_LICENCE", "tdl": None, "requests_sent": 0}
    if transport is None:
        return {**base, "status": "NOT_ASSESSED_ERROR", "tdl": None, "requests_sent": 0, "error": "no transport was supplied"}
    try:
        result = fetch(PharosAdapter(), transport, clock=clock, gene_symbol=gene_symbol)
    except ConnectorError as error:
        return {**base, "status": "NOT_ASSESSED_ERROR", "tdl": None, "requests_sent": 1, "error": type(error).__name__}
    return {
        **base,
        "status": "ASSESSED",
        "tdl": result.tdl,
        "requests_sent": 1,
        "kept": {"label": result.tdl, "url": PHAROS_URL, "query": result.query, "response_hash": result.content_hash},
        "persist": "label, url and hash only",
        "origin": result.origin,
    }
