"""Backlog S4-11: the CSpec client and the specification detector (S04 section 3.2 and section 4.4), read through a replay fixture only.

The ClinGen criteria-specification registry (CSpec) is listed in S04 section 3.2 with its API paths and its licence marked UNVERIFIED, and the register row for
ClinGen terms is unresolved (L02A-11). So this client is built on the adapter pattern of `genoarch_connectors` and is only ever shown a recorded or SYNTHETIC
response: the policy names licence class D (restricted or unverified), the host is not on the live transport's allow-list, and the request path below is a
placeholder that a person replaces after reading the registry's own API page. Nothing here sends a request; a transport does, and the replay transport has no
network fallback.

The detector answers one question for a gene: is a gene-specific specification listed that was published by the run's as-of date? In this release (S04 section
4.4, "banner in v0") the answer produces a banner and a `spec_id` for `params`; no threshold is substituted. A specification published after the as-of
date is not shown (the dated-knowledge rule of S04 section 6).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Optional

from genoarch_connectors.adapters.base import Adapter, as_str, require_list, require_mapping
from genoarch_connectors.egress import require_gene_symbol
from genoarch_connectors.errors import ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.wire import Request, Response, make_request

from .wording import RUO_NOTICE, render

CSPEC_BASE_URL = "https://cspec.clinicalgenome.org"
CSPEC_LIST_PATH = "/api-path-unverified/specifications"  # PLACEHOLDER: the registry's API paths are UNVERIFIED (S04 section 3.2)

CSPEC_POLICY = AdapterPolicy(
    source="ClinGen criteria specification registry (CSpec)",
    host="cspec.clinicalgenome.org",
    base_url=CSPEC_BASE_URL,
    min_interval_s=1.0,
    rate_limit_note="None stated (S04 section 3.2); one request a second is this package's own pick.",
    terms_note="Not read. The registry's terms are UNVERIFIED (S04 section 3.2; register row L02A-11 is unresolved).",
    licence_note="UNVERIFIED. Class D until a person reads the terms (A10 section 4.1: restricted or unverified).",
    licence_class="D",
    egress_level=E1,
    egress_note="A gene symbol is a public identifier (E1).",
    auth_note="None stated.",
    plan_sections=("S04 3.2", "S04 4.4", "S04 10 (S4-11)", "L02A-11"),
    unverified=(
        "The API paths of the registry (CSPEC_LIST_PATH is a placeholder)",
        "Every response field name: spec_id, gene, version, published and status are this package's own pick for the SYNTHETIC fixture",
        "The licence and terms of the registry",
    ),
)


@dataclass(frozen=True)
class CspecSpec:
    """One listed specification. The five fields are this package's pick for a SYNTHETIC response (UNVERIFIED)."""

    spec_id: str
    gene: str
    version: str
    published: str
    status: str


@dataclass(frozen=True, kw_only=True)
class CspecResult(ConnectorResult):
    """The parsed list of specifications for one gene, with the provenance envelope of every connector result."""

    specifications: tuple[CspecSpec, ...]


class CspecSpecifications(Adapter):
    """`GET <registry>/<list path>?gene=SYMBOL`: the specifications listed for one gene. Replay only: the policy names licence class D."""

    name = "cspec.specifications"
    policy = CSPEC_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, gene: str) -> Request:
        """Validate the gene symbol and build the GET request. Never sends."""
        symbol = require_gene_symbol(gene)
        return make_request("GET", CSPEC_BASE_URL + CSPEC_LIST_PATH, params={"gene": symbol}, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> CspecResult:
        """Read `{"specifications": [...]}`; a malformed entry is a ParseError, never a guess."""
        body = require_mapping(self._json(response, request), "specification list")
        specs = []
        for raw in require_list(body.get("specifications", []), "specifications"):
            item = require_mapping(raw, "specification")
            spec = CspecSpec(*(as_str(item.get(k)) for k in ("spec_id", "gene", "version", "published", "status")))
            if not (spec.spec_id and spec.gene and spec.version and spec.published):
                raise ParseError("a specification lacks an id, gene, version or date")
            try:
                date.fromisoformat(spec.published)
            except ValueError:
                raise ParseError("a specification date is not a day") from None
            specs.append(spec)
        return CspecResult(**self._envelope(request, response, retrieved_at, returned_count=len(specs), total_count=len(specs)), specifications=tuple(specs))


_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _day(text: object) -> Optional[date]:
    """The `date` of a text written YYYY-MM-DD, else None. `date.fromisoformat` of Python 3.11 and later also takes 20260101 and 2026-W01-1, which 3.10 refuses,
    so the form is fixed here (the same answer on every supported interpreter) and dates are compared as dates, never as text."""
    if isinstance(text, str) and _DAY.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    return None


def detect_specification(result: CspecResult, *, gene: str, as_of: Optional[str] = None) -> dict[str, Any]:
    """The detector (v0): the newest listed specification of `gene` published on or before `as_of` (any, without a date). Returns a banner, never a threshold.

    `found` is False with a coded reason when nothing is listed or everything listed was published later (or was listed with a publication date that is not
    written YYYY-MM-DD). `as_of` must be written YYYY-MM-DD, else ValueError."""
    as_of_day = None
    if as_of is not None:
        as_of_day = _day(as_of)
        if as_of_day is None:
            raise ValueError("as_of must be a calendar date written YYYY-MM-DD")
    mine = [s for s in result.specifications if s.gene == gene]
    base: dict[str, Any] = {
        "gene": gene,
        "as_of": as_of,
        "source": result.source,
        "licence_class": result.licence_class,
        "origin": result.origin,
        "content_hash": result.content_hash,
        "unverified_note": render("CSPEC_UNVERIFIED"),
        "substitution": "not_applied_v0",
        "notice": RUO_NOTICE,
    }
    if not mine:
        return dict(base, found=False, code="NO_SPEC_FOR_GENE", message=render("NO_SPEC_FOR_GENE", gene=gene))
    usable = [s for s in mine if as_of_day is None or ((day := _day(s.published)) is not None and day <= as_of_day)]
    if not usable:
        return dict(base, found=False, code="SPEC_NOT_YET_PUBLISHED", message=render("SPEC_NOT_YET_PUBLISHED", gene=gene, as_of=as_of or "none"))
    best = max(usable, key=lambda s: (s.published, s.version, s.spec_id))
    banner = render("SPEC_FOUND_BANNER", spec_id=best.spec_id, version=best.version, gene=gene)
    return dict(base, found=True, spec_id=best.spec_id, version=best.version, published=best.published, banner=banner)


def params_with_spec(params: Mapping[str, Any], detection: Mapping[str, Any]) -> dict[str, Any]:
    """`params` for S04's engine with `spec_id` set from a detection (nothing else changes; the engine only shows a banner for it)."""
    out = dict(params)
    if detection.get("found"):
        out["spec_id"] = detection["spec_id"]
    return out


def synthetic_response_body(specifications: list[dict[str, str]]) -> bytes:
    """The body of a SYNTHETIC replay response for the tests and the worked example (a header field carries the notice)."""
    return json.dumps({"synthetic_notice": "SYNTHETIC, not a real person", "specifications": specifications}, sort_keys=True).encode("utf-8")
