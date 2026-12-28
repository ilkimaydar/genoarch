"""The published sources S14 reads, and a replay-only reader built on `genoarch_connectors`.

Section 3 lists the sources, their licence class and where they run. Every source here is read through an injected `Transport`: in tests and in the
worked example that is `genoarch_connectors.ReplayTransport` serving SYNTHETIC fixtures that this package writes and labels. No live client is built:
the live response shapes were not read in this session (UNVERIFIED), the openFDA key is an owner step (O2), and no test or example opens a socket.

A source answer is turned into a `SourceOutcome`: either a `SourceReading` (the parsed envelope with its provenance) or a typed gap (the coverage
statuses of section 2). The reader never turns an error, an empty body or a missing field into "no flags": each is a gap with a reason.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Mapping, Optional, Protocol

from genoarch_connectors import ConnectorError, ConnectorResult, Transport, fetch
from genoarch_connectors.adapters.base import Adapter, require_mapping
from genoarch_connectors.errors import EgressRefusedError, FixtureMissingError, NotFoundError, ParseError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request
from genoarch_schema import identifier_shape

from . import rules
from .models import Subject


class ShapeError(ConnectorError):
    """A success response whose envelope or blocks do not have the expected shape (schema drift): the source is NOT_ASSESSABLE, never empty."""


# ----------------------------------------------------------------------------------------------------------------------------- source table


@dataclass(frozen=True)
class SourceSpec:
    """One published source (section 3). `blocks` are the answer parts the modules read; a missing block is a gap, never an empty list."""

    key: str
    coverage_name: str
    resource_name: str
    scope: str  # target or compound
    licence_class: str  # section 3 class: A, B, C or D
    method: str
    url: str
    blocks: tuple[str, ...]
    id_fields: tuple[str, ...]  # which subject identifiers the request carries (egress: public identifiers only, never the case id)
    history: str  # as-of behaviour (section 6): release, window, row_date, fixed or none
    register_id: Optional[str] = None  # row of the L02A licence register, for the cross-check only
    quota_group: Optional[str] = None
    plan_sections: tuple[str, ...] = ("S14 3",)
    unverified: tuple[str, ...] = ()

    @property
    def adapter_name(self) -> str:
        return f"s14.{self.key}"


_GRAPHQL = "https://api.platform.opentargets.org/api/v4/graphql"
_SYNTH_HOST_NOTE = "host not read (section 3 marks it UNVERIFIED): the URL is a reserved example address, so no live call is possible"

SOURCES: dict[str, SourceSpec] = {
    spec.key: spec
    for spec in (
        SourceSpec(
            "ot_target",
            "Open Targets target query",
            "Open Targets Platform",
            "target",
            "A",
            "POST",
            _GRAPHQL,
            ("geneticConstraint", "safetyLiabilities", "mousePhenotypes", "baselineExpression", "isEssential"),
            ("gene",),
            "release",
            "L02A-32",
            plan_sections=("S14 3", "S14 4", "S09 3"),
            unverified=("the GraphQL query text and sub-fields: no live response was read", "release path retention for as-of runs (section 6)"),
        ),
        SourceSpec(
            "clingen",
            "ClinGen dosage sensitivity",
            "ClinGen dosage sensitivity",
            "target",
            "A",
            "GET",
            "https://ftp.clinicalgenome.org/ClinGen_gene_curation_list_GRCh38.tsv",
            ("dosage",),
            ("gene",),
            "release",
            "L02A-11",
            unverified=(
                "the official table is a TSV file; its column names were not read here, so this reader takes a per-gene record",
                "licence line absent (section 3)",
            ),
        ),
        SourceSpec(
            "gwas",
            "GWAS Catalog, gene-mapped associations",
            "GWAS Catalog",
            "target",
            "B",
            "GET",
            "https://example.org/synthetic/gwas-catalog",
            ("associations",),
            ("gene",),
            "none",
            "L02A-35",
            unverified=(_SYNTH_HOST_NOTE, "catalogue history (section 6)"),
        ),
        SourceSpec(
            "finngen",
            "FinnGen R12 PheWeb, gene region",
            "FinnGen R12",
            "target",
            "D",
            "GET",
            "https://example.org/synthetic/finngen",
            ("associations",),
            ("gene",),
            "fixed",
            "L02A-36",
            unverified=(_SYNTH_HOST_NOTE, "FinnGen terms: form-gated, no health claims, redistribution unaddressed"),
        ),
        SourceSpec(
            "fda_label",
            "openFDA drug label",
            "openFDA",
            "compound",
            "A",
            "GET",
            "https://api.fda.gov/drug/label.json",
            ("labels",),
            ("unii", "application_numbers", "names"),
            "none",
            "L02A-43",
            "openfda",
            unverified=(
                "one version per set_id is seen; older versions are not (section 6)",
                "about two in three labels lack the harmonised block (section 3)",
            ),
        ),
        SourceSpec(
            "drugsfda",
            "Drugs@FDA",
            "Drugs@FDA",
            "compound",
            "A",
            "GET",
            "https://api.fda.gov/drug/drugsfda.json",
            ("submissions",),
            ("unii", "application_numbers", "names"),
            "row_date",
            "L02A-44",
            "openfda",
        ),
        SourceSpec(
            "faers",
            "openFDA drug event (FAERS)",
            "openFDA",
            "compound",
            "A",
            "GET",
            "https://api.fda.gov/drug/event.json",
            ("reactions",),
            ("unii", "names"),
            "window",
            "L02A-43",
            "openfda",
            unverified=("lag may reach 3 months or more (openFDA page, section 6)",),
        ),
        SourceSpec(
            "ot_drug",
            "Open Targets drug query",
            "Open Targets Platform",
            "compound",
            "A",
            "POST",
            _GRAPHQL,
            ("adverseEvents",),
            ("chembl_id",),
            "release",
            "L02A-32",
            unverified=("the GraphQL query text and sub-fields: no live response was read",),
        ),
        SourceSpec(
            "ctgov",
            "ClinicalTrials.gov",
            "ClinicalTrials.gov",
            "compound",
            "D",
            "GET",
            "https://clinicaltrials.gov/api/v2/studies",
            ("studies",),
            ("names",),
            "none",
            "L02A-45",
            unverified=("terms page is a stub: class D until read (section 3)", "request limit (A4: about 50 per minute)"),
        ),
        SourceSpec(
            "chembl",
            "ChEMBL safety-assay records",
            "ChEMBL",
            "compound",
            "C",
            "GET",
            "https://www.ebi.ac.uk/chembl/api/data/",
            ("safety_assays", "withdrawn"),
            ("chembl_id",),
            "none",
            "L02A-38",
            unverified=("release history of ChEMBL is not in section 6, so no as-of read is allowed",),
        ),
    )
}

# Sources that are listed so that the "could not check" list is complete, but have no reader: each is a typed gap with its reason.
DAILYMED_NAME = "DailyMed label history"
DAILYMED_REASON = "Response shape unverified, so label history before the current version is unavailable"
FIXED_GAPS_TARGET: tuple[tuple[str, str], ...] = (
    ("Mendelian-randomisation safety atlas (Ferolito26)", "No verified endpoint for this source"),
    ("SE-GPS directional score (Duffy25)", "No verified endpoint for this source"),
)
FIXED_GAPS_COMPOUND: tuple[tuple[str, str], ...] = (("Non-US regulator labels and adverse-event systems", "Only US labels and FAERS are integrated"),)
TARGET_ORDER = ("ot_target", "clingen", "gwas", "finngen")
COMPOUND_ORDER = ("fda_label", "drugsfda", "faers", "ot_drug", "ctgov", "chembl")
GTEX_AS_OF_NAME = "GTEx rows via Open Targets baselineExpression"

REGULATORY_REFS = {
    "REG1": {
        "id": "REG1",
        "label": "21 CFR 201.57(c)(1), boxed warning",
        "url": "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-C/part-201/subpart-B/section-201.57",
        "read_on": "2026-12-23 (stored copy of 2026-10-26)",
    },
}


# ----------------------------------------------------------------------------------------------------------------------------- readings


@dataclass(frozen=True, kw_only=True)
class SourceReading(ConnectorResult):
    """What one source answered, with the connector envelope (source, retrieved_at, content_hash, request_key, origin, licence) beside it."""

    source_key: str
    pin: str
    released: str  # date of the record or release: YYYY, YYYY-MM or YYYY-MM-DD
    join: Optional[str]
    marketed: bool
    total_rows: int
    blocks: Mapping[str, Any]
    missing_blocks: tuple[str, ...]
    context: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceOutcome:
    """A reading, or a typed gap. `status` uses the coverage words of section 2."""

    key: str
    status: str
    reason: str = ""
    reading: Optional[SourceReading] = None


class SourceReader(Protocol):
    """What the assembly needs: one call per source and subject. Any object with this method can be injected (tests inject fault readers)."""

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome: ...


# ----------------------------------------------------------------------------------------------------------------------------- adapter


def _ids_for(spec: SourceSpec, subject: Subject) -> dict[str, Any]:
    """The public identifiers that go into the request (SF3 egress level E1). Never the case id, never a free-text field."""
    out: dict[str, Any] = {}
    if subject.gene is not None and "gene" in spec.id_fields:
        out["gene"] = subject.gene.ensembl
    comp = subject.compound
    if comp is not None:
        if "unii" in spec.id_fields and comp.unii:
            out["unii"] = comp.unii
        if "application_numbers" in spec.id_fields and comp.application_numbers:
            out["application_number"] = sorted(comp.application_numbers)
        if "chembl_id" in spec.id_fields and comp.chembl_id:
            out["chembl_id"] = comp.chembl_id
        if "names" in spec.id_fields:
            out["name"] = comp.names[0]
    return out


def _exact(ids: Mapping[str, Any]) -> bool:
    return any(k in ids for k in ("unii", "application_number", "chembl_id", "gene"))


class SafetySourceAdapter(Adapter):
    """One adapter class for the S14 sources: it builds a request from public identifiers and parses a SYNTHETIC envelope into a `SourceReading`.

    The envelope (SYNTHETIC, section "Fixtures" of the README) holds `pin`, `released`, optional `total_rows`, `join`, `state` and `context`, and the
    answer parts under `blocks`. Field names inside blocks follow the spec where it names them; the rest are UNVERIFIED and listed in each fixture header.
    """

    fixture_kind = SYNTHETIC

    def __init__(self, spec: SourceSpec) -> None:
        self.spec = spec
        self.name = spec.adapter_name  # type: ignore[misc]
        parts = spec.url.split("/")
        host = parts[2]
        self.policy = AdapterPolicy(  # type: ignore[misc]
            source=spec.coverage_name,
            host=host,
            base_url=spec.url,
            min_interval_s=0.5,
            rate_limit_note="Replay only: no live request is built. Section 3 gives the live limits and marks several UNVERIFIED.",
            terms_note="Terms are not accepted or evaluated here; section 3 gives the class this package uses.",
            licence_note=(
                f"Class {spec.licence_class} (section 3 of the S14 specification); "
                f"the licence register row {spec.register_id or 'none'} is cross-checked separately."
            ),
            licence_class=spec.licence_class,
            egress_level=E1,
            egress_note="A gene or compound identifier is public (E1). The case id is never sent.",
            auth_note="None.",
            plan_sections=spec.plan_sections,
            unverified=spec.unverified or ("no live response was read for this source",),
            licence_taint="share-alike" if spec.licence_class == "C" else None,
        )

    def build_request(self, *, subject: Subject, as_of: Optional[str] = None) -> Request:
        """Build the request from public identifiers. Refuses an identifier-shaped value and an empty identifier set."""
        ids = _ids_for(self.spec, subject)
        if not ids:
            raise EgressRefusedError("S14 egress: no public identifier is available for this source")
        for value in _flatten(ids):
            if identifier_shape(value, digit_runs=False, phone=False) is not None or any(ord(ch) < 32 for ch in value):
                raise EgressRefusedError("S14 egress: an identifier looks like personal data")
        params: list[tuple[str, str]] = [("s14_source", self.spec.key)]
        if as_of is not None:
            params.append(("as_of", as_of))
        if self.spec.method == "POST":
            body = canonical_json_bytes({"operation": f"s14_{self.spec.key}", "variables": ids})
            return make_request("POST", self.spec.url, params=params, headers={"accept": "application/json", "content-type": "application/json"}, body=body)
        params.extend((k, v) for k, value in sorted(ids.items()) for v in (value if isinstance(value, list) else [value]))
        return make_request("GET", self.spec.url, params=params, headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> SourceReading:
        """Status check, JSON decode, then the envelope. A wrong shape is a ShapeError, never an empty reading."""
        body = require_mapping(self._json(response, request), "S14 source response")
        pin, released, blocks = body.get("pin"), body.get("released"), body.get("blocks")
        if not isinstance(pin, str) or not pin.strip() or not isinstance(released, str) or not rules.is_record_date(released) or not isinstance(blocks, dict):
            raise ShapeError("the response envelope lacks pin, released or blocks")
        state = body.get("state", "ok")
        if state not in ("ok", "not_applicable"):
            raise ShapeError("unknown state")
        join = body.get("join")
        if join is not None and join not in rules.JOINS:
            raise ShapeError("unknown join")
        total = body.get("total_rows")
        counted = sum(len(v) if isinstance(v, list) else 1 for v in blocks.values())
        if total is None:
            total = counted
        if isinstance(total, bool) or not isinstance(total, int) or total < 0:
            raise ShapeError("total_rows must be a non-negative integer")
        context = body.get("context", {})
        if not isinstance(context, dict):
            raise ShapeError("context must be an object")
        missing = tuple(b for b in self.spec.blocks if b not in blocks)
        ids_sent = json.loads(request.body.decode("utf-8")).get("variables", {}) if request.body else dict(_params_to_ids(request))
        weak = not _exact(ids_sent)
        return SourceReading(
            **self._envelope(request, response, retrieved_at, returned_count=counted, total_count=total, release=str(body.get("release", "")) or None),
            source_key=self.spec.key,
            pin=pin.strip(),
            released=released,
            join=("name_only" if (weak or join == "name_only") else "exact_id") if self.spec.scope == "compound" else None,
            marketed=state == "ok",
            total_rows=total,
            blocks=blocks,
            missing_blocks=missing,
            context=context,
        )


def _flatten(ids: Mapping[str, Any]) -> list[str]:
    out: list[str] = []
    for value in ids.values():
        out.extend(value if isinstance(value, list) else [value])
    return [str(v) for v in out]


def _params_to_ids(request: Request) -> dict[str, str]:
    return {k: v for k, v in request.params if k not in ("s14_source", "as_of")}


# ----------------------------------------------------------------------------------------------------------------------------- quota and reader


class DailyQuota:
    """A counter for a daily request cap, with the date injected (section 7: openFDA allows 1,000 requests a day per IP without a key).

    `try_consume` returns False when the cap for the current date is spent; the next date starts again at zero. The limit is a parameter because
    the keyed limit (120,000 a day) is the owner's step O2, and the counter holds no wall clock.
    """

    def __init__(self, limit: int, today: Callable[[], date]) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        self.limit = limit
        self._today = today
        self._day: Optional[date] = None
        self._used = 0

    def try_consume(self) -> bool:
        """Count one request if the cap allows it."""
        day = self._today()
        if day != self._day:
            self._day, self._used = day, 0
        if self._used >= self.limit:
            return False
        self._used += 1
        return True

    @property
    def used(self) -> int:
        return self._used


class ReplayReader:
    """Reads the S14 sources through an injected transport (a `ReplayTransport` in tests). Every failure becomes a typed gap with a reason."""

    def __init__(self, transport: Transport, clock: Callable[[], Any], *, quota: Optional[DailyQuota] = None) -> None:
        self._transport = transport
        self._clock = clock
        self._quota = quota

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome:
        adapter = SafetySourceAdapter(spec)
        if not _ids_for(spec, subject):
            return SourceOutcome(spec.key, "NOT_ASSESSABLE", "No identifier that this source can be read by was supplied")
        if spec.quota_group == "openfda" and self._quota is not None and not self._quota.try_consume():
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", "quota")
        try:
            reading = fetch(adapter, self._transport, clock=self._clock, subject=subject, as_of=as_of)
        except EgressRefusedError:
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", "Request refused by the identifier guard")
        except NotFoundError:
            return SourceOutcome(spec.key, "NOT_ASSESSABLE", "The source holds no record for this subject")
        except UpstreamUnavailableError as exc:
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", f"HTTP {exc.status}")
        except FixtureMissingError:
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", "No stored response for this request (replay)")
        except ShapeError:
            return SourceOutcome(spec.key, "NOT_ASSESSABLE", "The response lacks fields the screen reads")
        except ParseError:
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", "The response body could not be read")
        except ConnectorError as exc:
            status = getattr(exc, "status", None)
            return SourceOutcome(spec.key, "NOT_ASSESSED_ERROR", f"HTTP {status}" if status else "The request failed")
        if not reading.marketed:
            return SourceOutcome(spec.key, "NOT_APPLICABLE", "The compound has no US marketing record in this source", reading)
        return SourceOutcome(spec.key, "ASSESSED", "", reading)


# ----------------------------------------------------------------------------------------------------------------------------- licence cross-check


def licence_crosscheck(register: Any) -> list[dict[str, str]]:
    """Compare the class S14 section 3 gives each source with the class of its row in a `genoarch_resources.Register`.

    Returns one record per disagreement or missing row; it changes nothing and decides nothing (the owner decides, as in the licence register notes).
    S14's class stays in force for flags. A register class of U (unresolved) against an S14 class of A to D is reported as a disagreement.
    """
    findings: list[dict[str, str]] = []
    for key in sorted(SOURCES):
        spec = SOURCES[key]
        if spec.register_id is None:
            continue
        row = register.get(spec.register_id)
        if row is None:
            findings.append({"source": spec.coverage_name, "register_id": spec.register_id, "s14_class": spec.licence_class, "register_class": "missing"})
            continue
        letter = row.licence_class.platform_class
        if letter != spec.licence_class:
            findings.append({"source": spec.coverage_name, "register_id": spec.register_id, "s14_class": spec.licence_class, "register_class": letter})
    return findings
