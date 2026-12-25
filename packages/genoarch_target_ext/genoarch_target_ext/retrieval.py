"""S10 backlog task 2: the retrieval client (SIFTS, RCSB, AlphaFold DB, UniProt), a version-keyed cache and the as-of filters. Research use only.

Everything here reads from a `Transport`; the tests and the worked example pass a replay transport over SYNTHETIC fixtures, so no request leaves the machine.
The endpoint forms come from S10 section 3. The response keys are UNVERIFIED: the section names the request forms and a few field names for
AlphaFold DB (`latest_version`, `all_versions`, `model_created_date`, `uniprot_start/end`), nothing else, so every other key is this package's reading and
is listed in each adapter policy under `unverified`.

What is built: three adapters (SIFTS best structures, RCSB core entry, AlphaFold DB prediction), the UniProt entry by import, the cache key of section 3
(accession, source version, tool revision), the refusals the licence rows need (class D never stored; AlphaFold DB coordinates not stored under decision
S10-D3 `link_out_only`), the as-of filters of section 6, the degrade rules of section 7 and the counts that S09 asks of S10.
What is not built: residue-level mapping from the mmCIF file, a coordinate download, and the RCSB Search fallback of section 7 (the flag `sifts_degraded` is
set and the experimental tiers stay empty, which stops; it never reads as "no structure").
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from genoarch_connectors import fetch
from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.adapters.uniprot import UniProtEntry
from genoarch_connectors.egress import require_uniprot_accession
from genoarch_connectors.errors import ConnectorError, InvalidArgumentError, NotFoundError, ParseError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import ConnectorResult
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_schema import sha256_hex
from genoarch_structure import asof as s10_asof
from genoarch_structure import licence as s10_licence
from genoarch_structure.evidence import AfdbCandidate, CaTable, PdbCandidate, S10Evidence, UniProtRecord
from pydantic import ValidationError

from .defaults import DEFAULT_SETTINGS, Settings
from .ligand_sites import curated_from_uniprot

TOOL_REVISION = "genoarch_target_ext-0.1.0"
SIFTS_BASE = "https://www.ebi.ac.uk/pdbe/api"
RCSB_BASE = "https://data.rcsb.org/rest/v1/core"
AFDB_BASE = "https://alphafold.ebi.ac.uk/api"
PDB_ID = re.compile(r"^[0-9][A-Za-z0-9]{3}$")
DATE_PREFIX = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
SIFTS_TTL = timedelta(days=7)  # S10 section 3: cacheable 7 days
UNIPROT_FIELDS = ["accession", "sequence", "ft_binding", "ft_act_site"]
MAX_ENTRIES = 25  # this package's cap on entries followed up in one run (not in the spec)


class RetrievalShapeError(ValueError):
    """The assembled evidence failed its model. Only field paths and error types are kept, never the values (the VER16-01 and -02 rule)."""


def _policy(source: str, host: str, base: str, note: str, licence: str, unverified: Sequence[str]) -> AdapterPolicy:
    return AdapterPolicy(
        source=source,
        host=host,
        base_url=base,
        min_interval_s=None,
        rate_limit_note="None stated (S10 section 3).",
        terms_note=note,
        licence_note=f"Class {licence} as the S10 licence row reads it; the register may say otherwise (see the README conflicts table).",
        licence_class=licence,
        egress_level=E1,
        egress_note="A UniProt accession or a four-character structure id is a public identifier (E1).",
        auth_note="None.",
        plan_sections=("S10 3", "S10 6", "S10 7"),
        unverified=tuple(unverified),
    )


SIFTS_POLICY = _policy(
    "SIFTS via PDBe",
    "www.ebi.ac.uk",
    SIFTS_BASE,
    "Not stated: UNVERIFIED (EMBL-EBI default terms, S10 section 3).",
    "A",
    ("Every response key of best_structures (pdb_id, chain_id, experimental_method, resolution, unp_start, unp_end, coverage) is this package's reading",),
)
RCSB_POLICY = _policy(
    "RCSB PDB core entry",
    "data.rcsb.org",
    RCSB_BASE,
    "CC0 1.0; attribution encouraged (S10 section 3).",
    "A",
    ("Every response key (rcsb_accession_info dates, exptl.method, rcsb_entry_info.resolution_combined) is this package's reading",),
)
AFDB_POLICY = _policy(
    "AlphaFold DB",
    "alphafold.ebi.ac.uk",
    AFDB_BASE,
    "CC BY 4.0 for the dataset; the download page was unreadable, so decision S10-D3 stays open (S10 section 3).",
    "B",
    (
        "The spelling of the keys (the section writes latest_version, all_versions, model_created_date, uniprot_start, uniprot_end; camelCase is also read)",
        "The key of the coordinate file URL (cif_url or pdb_url is this package's reading)",
    ),
)


def _pick(item: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in item:
            return item[name]
    return None


def _day(text: Any, what: str) -> str:
    """The first ten characters of an ISO timestamp, checked as a real date."""
    match = DATE_PREFIX.match(as_str(text))
    if not match:
        raise ParseError(f"{what} is not a date")
    try:
        date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        raise ParseError(f"{what} is not a date") from None
    return match.group(0)


def _pdb_id(value: str) -> str:
    if not isinstance(value, str) or not PDB_ID.match(value):
        raise InvalidArgumentError("a structure id is one digit and three letters or digits")
    return value.upper()


@dataclass(frozen=True)
class BestStructure:
    pdb_id: str
    chain_id: str
    method: str
    resolution: float | None
    unp_start: int
    unp_end: int
    coverage: float | None


@dataclass(frozen=True, kw_only=True)
class SiftsResult(ConnectorResult):
    accession: str
    entries: tuple[BestStructure, ...]


class SiftsBestStructures(Adapter):
    """`GET /mappings/best_structures/{uniprot}` on the PDBe API."""

    name = "sifts.best_structures"
    policy = SIFTS_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, accession: str) -> Request:
        return make_request("GET", f"{SIFTS_BASE}/mappings/best_structures/{require_uniprot_accession(accession)}", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> SiftsResult:
        body = require_mapping(self._json(response, request), "response")
        accession = request.url.rsplit("/", 1)[-1]
        rows = require_list(body.get(accession), "entries")
        entries = []
        for raw in rows:
            row = require_mapping(raw, "entry")
            start, end = as_int(row.get("unp_start")), as_int(row.get("unp_end"))
            if start is None or end is None or start > end:
                raise ParseError("an entry has no valid mapped range")
            resolution = row.get("resolution")
            coverage = row.get("coverage")
            entries.append(
                BestStructure(
                    _pdb_id(as_str(row.get("pdb_id"))),
                    as_str(row.get("chain_id")),
                    as_str(row.get("experimental_method")),
                    float(resolution) if isinstance(resolution, (int, float)) and not isinstance(resolution, bool) else None,
                    start,
                    end,
                    float(coverage) if isinstance(coverage, (int, float)) and not isinstance(coverage, bool) else None,
                )
            )
        return SiftsResult(
            **self._envelope(request, response, retrieved_at, returned_count=len(entries), total_count=len(entries)),
            accession=accession,
            entries=tuple(entries),
        )


@dataclass(frozen=True, kw_only=True)
class RcsbEntryResult(ConnectorResult):
    entry_id: str
    method: str
    resolution: float | None
    initial_release_date: str
    revision_date: str | None


class RcsbEntry(Adapter):
    """`GET /entry/{id}` on the RCSB data API."""

    name = "rcsb.entry"
    policy = RCSB_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, entry_id: str) -> Request:
        return make_request("GET", f"{RCSB_BASE}/entry/{_pdb_id(entry_id)}", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> RcsbEntryResult:
        body = require_mapping(self._json(response, request), "entry")
        info = require_mapping(body.get("rcsb_accession_info"), "rcsb_accession_info")
        exptl = require_list(body.get("exptl"), "exptl")
        method = as_str(require_mapping(exptl[0], "exptl item").get("method")) if exptl else ""
        entry_info = body.get("rcsb_entry_info") if isinstance(body.get("rcsb_entry_info"), dict) else {}
        combined = entry_info.get("resolution_combined")
        resolution = combined[0] if isinstance(combined, list) and combined and isinstance(combined[0], (int, float)) else None
        revised = info.get("revision_date")
        return RcsbEntryResult(
            **self._envelope(request, response, retrieved_at, returned_count=1, total_count=1),
            entry_id=request.url.rsplit("/", 1)[-1],
            method=method,
            resolution=float(resolution) if resolution is not None else None,
            initial_release_date=_day(info.get("initial_release_date"), "initial_release_date"),
            revision_date=_day(revised, "revision_date") if revised else None,
        )


@dataclass(frozen=True, kw_only=True)
class AfdbResult(ConnectorResult):
    accession: str
    latest_version: int
    all_versions: tuple[int, ...]
    model_created: str
    uniprot_start: int
    uniprot_end: int
    coordinate_url: str | None


class AlphaFoldPrediction(Adapter):
    """`GET /prediction/{accession}` on the AlphaFold DB API. Metadata and a link only: no coordinate file is requested."""

    name = "afdb.prediction"
    policy = AFDB_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, accession: str) -> Request:
        return make_request("GET", f"{AFDB_BASE}/prediction/{require_uniprot_accession(accession)}", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> AfdbResult:
        body = self._json(response, request)
        rows = require_list(body, "predictions")
        if not rows:
            raise NotFoundError(self.policy.source, 404)
        item = require_mapping(rows[0], "prediction")
        latest = as_int(_pick(item, "latest_version", "latestVersion"))
        start, end = as_int(_pick(item, "uniprot_start", "uniprotStart")), as_int(_pick(item, "uniprot_end", "uniprotEnd"))
        if latest is None or start is None or end is None:
            raise ParseError("the prediction record lacks a version or a range")
        versions = _pick(item, "all_versions", "allVersions")
        listed = tuple(sorted(v for v in (as_int(x) for x in (versions if isinstance(versions, list) else [])) if v is not None))
        link = _pick(item, "cif_url", "cifUrl", "pdb_url", "pdbUrl")
        return AfdbResult(
            **self._envelope(request, response, retrieved_at, returned_count=1, total_count=len(rows), release=f"v{latest}"),
            accession=request.url.rsplit("/", 1)[-1],
            latest_version=latest,
            all_versions=listed or (latest,),
            model_created=_day(_pick(item, "model_created_date", "modelCreatedDate"), "model_created_date"),
            uniprot_start=start,
            uniprot_end=end,
            coordinate_url=as_str(link) or None,
        )


# ---- the version-keyed cache --------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CacheOutcome:
    stored: bool
    reason: str
    cache_digest: str


def next_wednesday_midnight(moment: datetime) -> datetime:
    """The next Wednesday 00:00 UTC strictly after the moment (RCSB's weekly update, S10 section 3)."""
    base = moment.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    ahead = (2 - base.weekday()) % 7 or 7
    return base + timedelta(days=ahead)


class VersionedCache:
    """In memory only. The key is the accession, source, source version and tool revision (S10 section 3); a new version or revision is a new entry."""

    def __init__(self, tool_revision: str = TOOL_REVISION) -> None:
        self.tool_revision = tool_revision
        self._items: dict[str, tuple[datetime | None, Any]] = {}

    def digest(self, accession: str, source: str, source_version: str) -> str:
        return sha256_hex({"accession": accession, "source": source, "source_version": source_version, "tool_revision": self.tool_revision})

    def refusal(self, source: str, licence_class: str, kind: str, settings: Settings) -> str | None:
        """Why this item may not be stored, or None. Class D is never stored; AlphaFold DB coordinates are not stored while S10-D3 is link-out only."""
        if not s10_licence.may_persist(licence_class):
            return "refused_class_d"
        if source == "afdb" and kind == "coordinates" and settings.afdb_terms == "link_out_only":
            return "refused_afdb_coordinates_link_out_only"
        return None

    def put(
        self,
        accession: str,
        source: str,
        source_version: str,
        payload: Any,
        *,
        licence_class: str,
        kind: str,
        stored_at: datetime,
        settings: Settings = DEFAULT_SETTINGS,
    ) -> CacheOutcome:
        key = self.digest(accession, source, source_version)
        reason = self.refusal(source, licence_class, kind, settings)
        if reason:
            return CacheOutcome(False, reason, key)
        expires = {"sifts": stored_at + SIFTS_TTL, "rcsb": next_wednesday_midnight(stored_at)}.get(source)
        self._items[key] = (expires, payload)
        return CacheOutcome(True, "stored", key)

    def get(self, accession: str, source: str, source_version: str, *, now: datetime) -> Any | None:
        entry = self._items.get(self.digest(accession, source, source_version))
        if entry is None:
            return None
        expires, payload = entry
        return None if expires is not None and now >= expires else payload

    def __len__(self) -> int:
        return len(self._items)


# ---- as-of filters ------------------------------------------------------------------------------------------------------------------------------


def filter_pdb(candidates: Sequence[PdbCandidate], asof: date) -> tuple[list[PdbCandidate], list[str], int]:
    """Keep entries released by the as-of date. Returns the kept list, the flags, and how many were dropped as later than the date (section 6)."""
    kept = [c for c in candidates if s10_asof.pdb_released_by(c, asof)]
    flags = ["pdb_revised_after_asof"] if any(s10_asof.pdb_revised_after_asof(c, asof) for c in kept) else []
    return kept, flags, len(candidates) - len(kept)


def afdb_exact(model_created: date, asof: date) -> bool:
    """False when the current model postdates the date: older versions are not resolved (section 6)."""
    return model_created <= asof


# ---- the client ---------------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RetrievalResult:
    status: str  # COMPLETE, PARTIAL or STOP
    evidence: S10Evidence | None
    flags: tuple[str, ...]
    asof_exact: bool
    afdb_models: tuple[dict[str, Any], ...]
    log: tuple[dict[str, Any], ...]
    dropped_after_asof: int = 0
    cache_events: tuple[str, ...] = field(default_factory=tuple)
    uniprot_context: tuple[dict[str, Any], ...] = field(default_factory=tuple)  # domain and region features: context only, never sites


def _log(source: str, result: ConnectorResult | None, outcome: str) -> dict[str, Any]:
    row: dict[str, Any] = {"source": source, "outcome": outcome}
    if result is not None:
        row.update(
            {"content_hash": result.content_hash, "request_fingerprint": result.request_key, "origin": result.origin, "licence_class": result.licence_class}
        )
    return row


def _safe(model: Any, **values: Any) -> Any:
    """Build a model from response-derived values. A failure keeps field paths and error types only, never the values (the VER16-01 and -02 rule)."""
    try:
        return model(**values)
    except ValidationError as error:
        paths = sorted(
            {".".join(str(p) for p in e["loc"]) + ":" + e["type"] for e in error.errors(include_input=False, include_url=False, include_context=False)}
        )
        raise RetrievalShapeError(f"{model.__name__} failed its model at " + ", ".join(paths)) from None


class RetrievalClient:
    """Builds `S10Evidence` for one accession from a transport. It sends nothing itself and does not raise for an unavailable source: a gap becomes a flag."""

    def __init__(
        self, transport: Transport, clock: Callable[[], datetime], *, settings: Settings = DEFAULT_SETTINGS, cache: VersionedCache | None = None
    ) -> None:
        self.transport, self.clock, self.settings = transport, clock, settings
        self.cache = cache if cache is not None else VersionedCache()

    def get_evidence(self, accession: str, asof: date, *, pdb_snapshot: date | None = None, gene_symbol: str | None = None) -> RetrievalResult:
        log: list[dict[str, Any]] = []
        flags: set[str] = set()
        cache_events: list[str] = []
        now = self.clock()
        try:
            uniprot = fetch(UniProtEntry(), self.transport, clock=self.clock, accession=accession, fields=UNIPROT_FIELDS)
        except ConnectorError as error:
            log.append(_log("uniprot", None, type(error).__name__))
            return RetrievalResult("STOP", None, ("source_unavailable", "uniprot_unavailable"), False, (), tuple(log))
        log.append(_log("uniprot", uniprot, "ok"))
        if not uniprot.record.sequence:
            return RetrievalResult("STOP", None, ("uniprot_sequence_missing",), False, (), tuple(log))
        unavailable: list[str] = []
        candidates: list[PdbCandidate] = []
        try:
            sifts = fetch(SiftsBestStructures(), self.transport, clock=self.clock, accession=accession)
            log.append(_log("sifts", sifts, "ok"))
            outcome = self.cache.put(
                accession,
                "sifts",
                pdb_snapshot.isoformat() if pdb_snapshot else "unversioned",
                sifts.entries,
                licence_class=sifts.licence_class,
                kind="metadata",
                stored_at=now,
                settings=self.settings,
            )
            cache_events.append("sifts:" + outcome.reason)
        except NotFoundError:
            sifts = None
            log.append(_log("sifts", None, "NotFoundError"))
            flags.add("sifts_not_found")  # not the same as "no structure exists": one source said nothing about this accession
        except ConnectorError as error:
            sifts = None
            unavailable.append("sifts")
            flags.update({"sifts_degraded", "source_unavailable", "rcsb_search_fallback_not_built"})
            log.append(_log("sifts", None, type(error).__name__))
        for entry in sifts.entries[:MAX_ENTRIES] if sifts else ():
            try:
                info = fetch(RcsbEntry(), self.transport, clock=self.clock, entry_id=entry.pdb_id)
            except ConnectorError as error:
                if "rcsb" not in unavailable:
                    unavailable.append("rcsb")
                flags.add("source_unavailable")
                log.append(_log("rcsb", None, type(error).__name__))
                continue
            log.append(_log("rcsb", info, "ok"))
            self.cache.put(
                entry.pdb_id,
                "rcsb",
                pdb_snapshot.isoformat() if pdb_snapshot else "unversioned",
                info.entry_id,
                licence_class=info.licence_class,
                kind="metadata",
                stored_at=now,
                settings=self.settings,
            )
            method_class = (
                "xray" if "x-ray" in info.method.lower() else "em" if "electron" in info.method.lower() else "nmr" if "nmr" in info.method.lower() else "other"
            )
            candidates.append(
                _safe(
                    PdbCandidate,
                    entry_id=f"{entry.pdb_id}:{entry.chain_id}",
                    source_rank=len(candidates) + 1,
                    method_class=method_class,
                    method=info.method or entry.method,
                    resolution_A=info.resolution if info.resolution is not None else entry.resolution,
                    initial_release_date=date.fromisoformat(info.initial_release_date),
                    revision_date=date.fromisoformat(info.revision_date) if info.revision_date else None,
                    mapped_uniprot=accession,
                    uniprot_range=(entry.unp_start, entry.unp_end),
                    observed_fraction=entry.coverage if entry.coverage is not None and 0 <= entry.coverage <= 1 else None,
                    observation_confirmed=False,  # a coverage figure counts residues without coordinates: E1 waits for the file check (section 7)
                    mapping=[],
                )
            )
        if candidates:
            flags.add("residue_mapping_not_retrieved")
        kept, asof_flags, dropped = filter_pdb(candidates, asof)
        flags.update(asof_flags)
        if dropped:
            flags.add("entries_after_asof_removed")
        afdb_models: list[dict[str, Any]] = []
        exact = True
        try:
            model = fetch(AlphaFoldPrediction(), self.transport, clock=self.clock, accession=accession)
            log.append(_log("afdb", model, "ok"))
            exact = afdb_exact(date.fromisoformat(model.model_created), asof)
            if not exact:
                flags.add("asof_approximate")
            afdb_models.append(
                {
                    "accession": model.accession,
                    "latest_version": model.latest_version,
                    "all_versions": list(model.all_versions),
                    "model_created": model.model_created,
                    "uniprot_range": [model.uniprot_start, model.uniprot_end],
                    "coordinate_link": model.coordinate_url,
                    "coordinates_retrieved": False,
                    "storage": "link_out_only" if self.settings.afdb_terms == "link_out_only" else "no_coordinate_download_built",
                }
            )
            flags.add("afdb_coordinates_not_retrieved")
        except NotFoundError:
            log.append(_log("afdb", None, "NotFoundError"))
            flags.add("afdb_not_found")
        except ConnectorError as error:
            unavailable.append("afdb")
            flags.add("source_unavailable")
            log.append(_log("afdb", None, type(error).__name__))
        released = [c.initial_release_date for c in candidates]
        if s10_asof.predictor_postdates_asof("alphafold_db", asof, released):
            flags.add("predictor_postdates_asof")
        record = uniprot.record
        priors, context = curated_from_uniprot(record)
        symbol = gene_symbol if gene_symbol is not None else (record.gene_names[0] if record.gene_names else None)
        evidence = _safe(
            S10Evidence,
            uniprot=_safe(UniProtRecord, accession=accession, gene_symbol=symbol, sequence=record.sequence, retrieved=now.date()),
            pdb_snapshot=pdb_snapshot,
            sifts_snapshot=pdb_snapshot if sifts else None,
            unavailable_sources=sorted(set(unavailable)),
            pdb_candidates=kept,
            curated_features=priors,
        )
        partial = bool(unavailable) or "sifts_not_found" in flags
        return RetrievalResult(
            "PARTIAL" if partial else "COMPLETE",
            evidence,
            tuple(sorted(flags)),
            exact,
            tuple(afdb_models),
            tuple(log),
            dropped,
            tuple(cache_events),
            tuple(context),
        )


def with_model_coordinates(evidence: S10Evidence, model: Mapping[str, Any], table: CaTable) -> S10Evidence:
    """Attach a caller-supplied SYNTHETIC coordinate table to the model record the client found. The client itself never downloads coordinates."""
    start, end = model["uniprot_range"]
    candidate = _safe(
        AfdbCandidate,
        entry_id=f"AF-{model['accession']}-F1@v{model['latest_version']}",
        accession=model["accession"],
        version=model["latest_version"],
        latest_version=model["latest_version"],
        all_versions=list(model["all_versions"]),
        model_created=date.fromisoformat(model["model_created"]),
        uniprot_range=(start, end),
        coordinates=table,
    )
    return evidence.model_copy(update={"afdb_candidates": [*evidence.afdb_candidates, candidate]})


def structure_counts(evidence: S10Evidence, afdb_models: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """The `s10_structure` slot S09 reads (`StructureIn`: n_experimental, n_predicted, pin), which the S10 output has no field for (VER16-20).

    The pin is a digest over the dated knowledge the counts rest on. Its shape is this package's pick (UNVERIFIED: S09 section 4 says a CONFIRMED_ABSENT
    claim needs a pin but not what one looks like).
    """
    unavailable = set(evidence.unavailable_sources)
    experimental_known = evidence.sifts_snapshot is not None and not ({"sifts", "rcsb"} & unavailable)
    predicted_known = "afdb" not in unavailable
    basis = {
        "pdb_snapshot": evidence.pdb_snapshot.isoformat() if evidence.pdb_snapshot else None,
        "sifts_snapshot": evidence.sifts_snapshot.isoformat() if evidence.sifts_snapshot else None,
        "afdb_versions": sorted(c.version for c in evidence.afdb_candidates),
        "unavailable": sorted(unavailable),
        "accession": evidence.uniprot.accession,
    }
    counts = {
        "n_experimental": len(evidence.pdb_candidates) if experimental_known else None,  # None: a source was down, so no count and no pin
        "n_predicted": (len(afdb_models) or len(evidence.afdb_candidates)) if predicted_known else None,  # model records found, with or without coordinates
    }
    return {**counts, "pin": "sha256:" + sha256_hex(basis) if experimental_known and predicted_known else None}
