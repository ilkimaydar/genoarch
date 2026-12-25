"""S3-04: a gnomAD client behind an injected transport, with a 10-per-minute queue, an in-memory cache and a schema check (DEFAULT_ASSUMED OD-018).

Built from S03 sections 3, 4.2, 6 and 7. The licence is a LICENCE-flagged question (S03 section 3: the terms page says ODbL share-alike, the AWS registry
says
MIT, the policies page is unread), so this client is read from SYNTHETIC replay fixtures only and its facts stay UNVERIFIED:

* The default is the register's class C and no derived table kept (decision OD-018, option A with C for derived tables). The cache lives in memory for one
run;
  `export_cache` refuses unless the settings object says otherwise.
* No live transport is wired in. `RefusingTransport` is the default and always raises; a caller who holds a recorded terms decision injects a transport.
* A variant string is an E2 egress, so the client refuses to send until the caller says its own consent step ran (`egress_gate_passed=True`), the pattern of
  `genoarch_connectors`.
* The fields requested inside a block (`ac an ac_hom faf95{popmax popmax_population} populations{id ac an ac_hom}`) are the ones S03 section 3 quotes from
a public
  forum query. The outer wrapper (`variant(dataset:, variantId:)`, `variant_id`) is not in the spec: it is UNVERIFIED, which is why the client checks the
  live schema
  by introspection before its first query (`ensure_schema`) and refuses to query when a field or argument is missing.
* `faf95` is requested but never used for a state (S03 section 4.2: its derivation was not read).

The client is also an R12 source: `lookup(keys, build, as_of)` returns `genoarch_annotate.sources.SourceResult` records `{group: [ac, an]}`, so it plugs
into `Sources`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_annotate.sources import (
    Release,
    SourceBuildMismatch,
    SourceRateLimited,
    SourceResult,
    SourceStamp,
    SourceUnavailable,
    resolve_release,
)
from genoarch_connectors.adapters.base import Adapter, as_int, as_str, require_list, require_mapping
from genoarch_connectors.egress import require_choice
from genoarch_connectors.errors import (
    ConnectorError,
    EgressRefusedError,
    NetworkDisabledError,
    NotFoundError,
    ParseError,
    UpstreamUnavailableError,
)
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E0, E2, AdapterPolicy
from genoarch_connectors.results import ConnectorResult, format_timestamp
from genoarch_connectors.wire import Request, Response, canonical_json_bytes, make_request
from genoarch_interop import KEY_PATTERN, is_canonical_key

from .decisions import GnomadTermsPolicy
from .events import Emitter

GNOMAD_URL = "https://gnomad.broadinstitute.org/api"  # S03 section 3
DATASET = "gnomad_r4"  # S03 section 3
QUERIES_PER_MINUTE = 10  # S03 section 3: staff reply (Feb 2024), about 10 queries per minute
DATASET_RELEASES: Dict[str, Tuple[str, str]] = {DATASET: ("v4.1", "2024-04-19")}  # S03 section 6; that gnomad_r4 serves v4.1 is UNVERIFIED
# S03 section 4.2; other population ids (founder, sex-split) are UNVERIFIED and not kept by default
KNOWN_GROUPS: Tuple[str, ...] = ("afr", "amr", "eas", "mid", "nfe", "sas")
BLOCKS: Tuple[str, ...] = ("joint", "exome", "genome")
SELECTION = "ac an ac_hom faf95 { popmax popmax_population } populations { id ac an ac_hom }"  # S03 section 3, from a public forum query

INTROSPECTION_QUERY = (
    "query { __schema { queryType { name } types { name kind fields { name args { name } "
    "type { kind name ofType { kind name ofType { kind name ofType { kind name } } } } } } } }"
)  # the standard GraphQL introspection fields; whether the service allows them is UNVERIFIED
REQUIRED_ARGS: Dict[str, Tuple[str, ...]] = {"variant": ("variantId", "dataset")}  # UNVERIFIED names, checked by introspection
REQUIRED_PATHS: Tuple[Tuple[str, ...], ...] = (
    ("variant", "variant_id"),
    ("variant", "joint", "ac"),
    ("variant", "joint", "an"),
    ("variant", "joint", "populations", "id"),
    ("variant", "joint", "populations", "ac"),
    ("variant", "joint", "populations", "an"),
)  # UNVERIFIED names, checked by introspection

POLICY = AdapterPolicy(
    source="gnomAD GraphQL (replay fixtures only)",
    host="gnomad.broadinstitute.org",
    base_url=GNOMAD_URL,
    min_interval_s=60.0 / QUERIES_PER_MINUTE,
    rate_limit_note="About 10 queries per minute; the API serves the browser front end and offers no batch (staff reply, Feb 2024; S03 section 3). One "
        "query per variant.",
    terms_note="Terms conflict: the terms page says ODbL (attribution, share-alike), the AWS registry says MIT, the policies page is unread (S03 section "
        "3). No live call is made here.",
    licence_note="Class C until a person reads the policies page and counsel agrees; derived tables are not redistributed (OD-018 option A with C).",
    licence_class="C",
    egress_level=E2,
    egress_note="A variant string (chromosome, position, alleles) leaves the platform: E2, which needs the consent-ledger check above this package (SF3 "
        "section 4.6).",
    auth_note="none stated (S03 section 3)",
    plan_sections=("S03 3", "S03 4.2", "S03 6", "S03 7", "S03 10 (S3-04)", "DEC01 pack 3.7 (OD-018)"),
    unverified=(
        "The outer query wrapper: field `variant`, arguments `variantId` and `dataset`, the unquoted dataset literal and the field `variant_id` (S03 "
        "section 3 quotes only the block selection)",
        "Whether the service answers introspection queries",
        "What a variant that gnomAD does not hold returns (this client reads a null `variant` as absent and gives it no allele numbers)",
        "That gnomad_r4 serves release v4.1; the ids of founder and sex-split populations; the 25-variant cap of S03 section 3 (a user report)",
        "The rate-limit response (this client reads HTTP 429 and Retry-After like any other source)",
        "Which block to use when `joint` is null: this client takes the one block that is present, and none when exome and genome are both present",
        "The licence: ODbL against MIT against CC0",
    ),
    licence_taint="share_alike_unverified",
)
INTROSPECTION_POLICY = AdapterPolicy(
    source="gnomAD GraphQL introspection (replay fixtures only)",
    host=POLICY.host,
    base_url=GNOMAD_URL,
    min_interval_s=POLICY.min_interval_s,
    rate_limit_note=POLICY.rate_limit_note,
    terms_note=POLICY.terms_note,
    licence_note=POLICY.licence_note,
    licence_class="C",
    egress_level=E0,
    egress_note="A fixed schema query: no case data leaves.",
    auth_note="none stated (S03 section 3)",
    plan_sections=("S03 3", "S03 10 (S3-04: schema introspection)"),
    unverified=("Whether the service allows introspection",),
    licence_taint="share_alike_unverified",
)


class SchemaMismatch(Exception):
    """The live (or replayed) schema lacks a field or argument that the query needs. `missing` lists them."""

    def __init__(self, missing: Sequence[str]) -> None:
        super().__init__("the gnomAD schema lacks: " + ", ".join(missing))
        self.missing = tuple(missing)


class DerivedTableRefused(Exception):
    """The cache holds derived frequency data and the terms setting says nothing derived may be kept (OD-018)."""


class RefusingTransport:
    """The default transport: it always raises. No live gnomAD access is wired in (LICENCE flag, OD-018)."""

    def send(self, request: Request) -> Response:
        raise NetworkDisabledError("no live gnomAD transport is wired in: the source is read from replay fixtures until a person records the terms "
            "decision (OD-018)")


def build_query(variant_id: str, dataset: str = DATASET) -> str:
    """The GraphQL text for one variant. The selection inside each block is S03 section 3's; the wrapper is UNVERIFIED (see the module note)."""
    selection = "{ " + SELECTION + " }"
    return 'query { variant(dataset: %s, variantId: "%s") { variant_id joint %s exome %s genome %s } }' % (dataset, variant_id, selection, selection, selection)


@dataclass(frozen=True, kw_only=True)
class GnomadVariantResult(ConnectorResult):
    """One variant as gnomAD returned it. `populations` is `(id, ac, an, ac_hom)` for the chosen block; empty when the variant is absent or no block was
    usable."""

    variant_id: str
    dataset: str
    found: bool
    block: Optional[str]
    ac: Optional[int]
    an: Optional[int]
    populations: Tuple[Tuple[str, int, int, int], ...] = ()


@dataclass(frozen=True, kw_only=True)
class GnomadSchemaResult(ConnectorResult):
    schema: Mapping[str, Any]


def _pick_block(variant: Mapping[str, Any]) -> Tuple[Optional[str], Optional[Mapping[str, Any]]]:
    """S03 section 4.2: from the `joint` block when present. Otherwise the single block that is present (UNVERIFIED pick); exome and genome together give
    none."""
    joint = variant.get("joint")
    if isinstance(joint, dict):
        return "joint", joint
    present = [(name, variant[name]) for name in ("exome", "genome") if isinstance(variant.get(name), dict)]
    return (present[0][0], present[0][1]) if len(present) == 1 else (None, None)


def _populations(block: Mapping[str, Any]) -> Tuple[Tuple[str, int, int, int], ...]:
    rows = []
    for item in require_list(block.get("populations", []), "populations"):
        row = require_mapping(item, "population")
        group, ac, an = as_str(row.get("id")), as_int(row.get("ac")), as_int(row.get("an"))
        if not group or ac is None or an is None or ac < 0 or an < 0 or ac > an:
            raise ParseError("a population row is malformed")
        rows.append((group, ac, an, as_int(row.get("ac_hom")) or 0))
    return tuple(sorted(rows))


class GnomadVariantAdapter(Adapter):
    """`POST /api` with one GraphQL query for one variant. Fixtures are SYNTHETIC."""

    name = "gnomad.variant"
    policy = POLICY
    fixture_kind = SYNTHETIC

    def build_request(self, *, variant_id: str, dataset: str = DATASET, egress_gate_passed: bool = False) -> Request:
        if egress_gate_passed is not True:
            raise EgressRefusedError("a variant string is an E2 egress: pass egress_gate_passed=True after the consent-ledger check")
        require_choice(dataset, (DATASET,), "dataset")
        # fullmatch: `$` alone lets a trailing newline through
        if not isinstance(variant_id, str) or not is_canonical_key(variant_id) or KEY_PATTERN.fullmatch(variant_id) is None:
            raise EgressRefusedError("variant id must look like chrom-pos-ref-alt with a canonical chromosome")
        return make_request(
            "POST",
            GNOMAD_URL,
            headers={"accept": "application/json", "content-type": "application/json"},
            body=canonical_json_bytes({"query": build_query(variant_id, dataset)}),
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> GnomadVariantResult:
        body = require_mapping(self._json(response, request), "GraphQL response")
        if body.get("errors"):
            raise ParseError("the GraphQL response reports errors")
        data = require_mapping(body.get("data"), "data")
        sent = json.loads((request.body or b"{}").decode("utf-8")).get("query", "")
        match = re.search(r'variantId: "([^"]+)"', sent)
        variant_id = match.group(1) if match else ""
        dataset_match = re.search(r"dataset: (\w+)", sent)
        dataset = dataset_match.group(1) if dataset_match else DATASET
        variant = data.get("variant")
        if variant is None:
            return GnomadVariantResult(
                **self._envelope(request, response, retrieved_at, returned_count=0, total_count=0, release=DATASET_RELEASES[DATASET][0]),
                variant_id=variant_id,
                dataset=dataset,
                found=False,
                block=None,
                ac=None,
                an=None,
            )
        variant = require_mapping(variant, "variant")
        echoed = as_str(variant.get("variant_id"))
        if echoed and echoed != variant_id:
            raise ParseError("the response names another variant than the one asked for")
        name, block = _pick_block(variant)
        populations = _populations(block) if block is not None else ()
        return GnomadVariantResult(
            **self._envelope(request, response, retrieved_at, returned_count=1, total_count=1, release=DATASET_RELEASES[DATASET][0]),
            variant_id=variant_id,
            dataset=dataset,
            found=True,
            block=name,
            ac=as_int(block.get("ac")) if block else None,
            an=as_int(block.get("an")) if block else None,
            populations=populations,
        )


class GnomadIntrospectionAdapter(Adapter):
    """The fixed GraphQL introspection query (S3-04: schema introspection). No case data leaves."""

    name = "gnomad.introspection"
    policy = INTROSPECTION_POLICY
    fixture_kind = SYNTHETIC

    def build_request(self) -> Request:
        return make_request(
            "POST",
            GNOMAD_URL,
            headers={"accept": "application/json", "content-type": "application/json"},
            body=canonical_json_bytes({"query": INTROSPECTION_QUERY}),
        )

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> GnomadSchemaResult:
        body = require_mapping(self._json(response, request), "GraphQL response")
        data = require_mapping(body.get("data"), "data")
        schema = require_mapping(data.get("__schema"), "__schema")
        require_list(schema.get("types"), "types")
        return GnomadSchemaResult(**self._envelope(request, response, retrieved_at, returned_count=1, total_count=1), schema=schema)


def _named(type_node: Any) -> Optional[str]:
    """The name of a GraphQL type once list and non-null wrappers are removed."""
    while isinstance(type_node, dict):
        if type_node.get("name"):
            return str(type_node["name"])
        type_node = type_node.get("ofType")
    return None


def schema_missing(
    schema: Mapping[str, Any],
    paths: Sequence[Sequence[str]] = REQUIRED_PATHS,
    args: Mapping[str, Sequence[str]] = REQUIRED_ARGS,
) -> List[str]:
    """What a query needs and the schema does not offer: field paths from the query type, and argument names of top-level fields. Sorted, empty when
    complete."""
    types = {item["name"]: item for item in schema.get("types", []) if isinstance(item, dict) and item.get("name")}
    root = _named(schema.get("queryType"))
    missing: List[str] = []
    for path in paths:
        current = types.get(root or "")
        for depth, segment in enumerate(path):
            fields = {f["name"]: f for f in (current or {}).get("fields") or [] if isinstance(f, dict) and f.get("name")}
            if segment not in fields:
                missing.append(".".join(path[: depth + 1]))
                break
            current = types.get(_named(fields[segment].get("type")) or "")
    query_fields = {f["name"]: f for f in (types.get(root or "") or {}).get("fields") or [] if isinstance(f, dict) and f.get("name")}
    for field, names in args.items():
        have = {a.get("name") for a in (query_fields.get(field) or {}).get("args") or [] if isinstance(a, dict)}
        missing += ["%s(%s:)" % (field, name) for name in names if name not in have and field in query_fields]
    return sorted(set(missing))


class RateQueue:
    """At most `queries_per_minute` requests per minute, as an even spacing: the next request waits until the spacing has passed.

    The clock (monotonic seconds) and the sleeper are injected, so a test never sleeps. `waited` totals the seconds slept.
    """

    def __init__(self, queries_per_minute: int = QUERIES_PER_MINUTE, *, clock: Callable[[], float], sleeper: Callable[[float], None]) -> None:
        if isinstance(queries_per_minute, bool) or not isinstance(queries_per_minute, int) or queries_per_minute < 1:
            raise ValueError("queries_per_minute must be a positive integer")
        self.interval = 60.0 / queries_per_minute
        self._clock, self._sleeper = clock, sleeper
        self._next: Optional[float] = None
        self.waited = 0.0
        self.sent = 0

    def wait(self) -> float:
        """Block (through the sleeper) until a request may start; returns the seconds waited."""
        now = self._clock()
        start = now if self._next is None else max(now, self._next)
        pause = start - now
        if pause > 0:
            self._sleeper(pause)
            self.waited += pause
        self._next = start + self.interval
        self.sent += 1
        return pause


class QueryCache:
    """In-memory cache of parsed variants, keyed by dataset and variant id. It is not a derived table that is kept: it dies with the run (OD-018)."""

    def __init__(self, terms: GnomadTermsPolicy) -> None:
        self._terms = terms
        self._items: Dict[Tuple[str, str], GnomadVariantResult] = {}
        self.hits = 0
        self.misses = 0

    def get(self, dataset: str, variant_id: str) -> Optional[GnomadVariantResult]:
        item = self._items.get((dataset, variant_id))
        if item is None:
            self.misses += 1
        else:
            self.hits += 1
        return item

    def put(self, item: GnomadVariantResult) -> None:
        self._items[(item.dataset, item.variant_id)] = item

    def __len__(self) -> int:
        return len(self._items)

    def export(self) -> List[Dict[str, Any]]:
        """The cached rows as plain data. Refused under the default: derived frequency tables are not kept (OD-018)."""
        if not self._terms.persist_derived:
            raise DerivedTableRefused("derived frequency data is not written out under the recommended default of OD-018")
        return [
            {"variant_id": r.variant_id, "dataset": r.dataset, "found": r.found, "block": r.block, "populations": [list(p) for p in r.populations]}
            for _, r in sorted(self._items.items())
        ]


class GnomadClient:
    """The gnomAD source. `lookup` has the R12 source signature. Nothing here touches the network unless the injected transport does."""

    def __init__(
        self,
        transport: Any,
        *,
        clock: Callable[[], Any],
        monotonic: Callable[[], float],
        sleeper: Callable[[float], None],
        egress_gate_passed: bool = False,
        terms: Optional[GnomadTermsPolicy] = None,
        verify_schema: bool = True,
        groups: Sequence[str] = KNOWN_GROUPS,
        queries_per_minute: int = QUERIES_PER_MINUTE,
        emitter: Optional[Emitter] = None,
    ) -> None:
        self.transport = transport if transport is not None else RefusingTransport()
        self.terms = terms or GnomadTermsPolicy()
        self.cache = QueryCache(self.terms)
        self.queue = RateQueue(queries_per_minute, clock=monotonic, sleeper=sleeper)
        self._clock = clock
        self._egress_gate_passed = egress_gate_passed
        self._verify_schema = verify_schema
        self._schema_ok = False
        self._groups = tuple(groups)
        self._emit = emitter or Emitter(None, None, "run", "annotate_ext_gnomad")
        self._adapter = GnomadVariantAdapter()
        self.schema_missing: Tuple[str, ...] = ()

    def _now(self) -> str:
        return format_timestamp(self._clock())

    def ensure_schema(self) -> None:
        """Introspect once and refuse to query when the fields or arguments the query needs are missing (the outer wrapper is UNVERIFIED)."""
        if self._schema_ok or not self._verify_schema:
            return
        adapter = GnomadIntrospectionAdapter()
        self.queue.wait()
        request = adapter.build_request()
        result = adapter.parse_response(request, self.transport.send(request), retrieved_at=self._now())
        self._emit.emit("resource_called", activity="gnomad.introspection", detail={"request_digest": result.request_key, "origin": result.origin})
        missing = schema_missing(result.schema)
        self.schema_missing = tuple(missing)
        if missing:
            raise SchemaMismatch(missing)
        self._schema_ok = True

    def fetch_variant(self, variant_id: str) -> GnomadVariantResult:
        """One variant: from the cache, or one queued request."""
        cached = self.cache.get(DATASET, variant_id)
        if cached is not None:
            self._emit.emit("cache_hit", activity="gnomad.variant", detail={"request_digest": cached.request_key})
            return cached
        self.ensure_schema()
        request = self._adapter.build_request(variant_id=variant_id, egress_gate_passed=self._egress_gate_passed)
        self.queue.wait()
        response = self.transport.send(request)
        result = self._adapter.parse_response(request, response, retrieved_at=self._now())
        detail = {"request_digest": result.request_key, "origin": result.origin, "found": result.found}
        self._emit.emit("resource_called", activity="gnomad.variant", detail=detail)
        self.cache.put(result)
        return result

    def lookup(self, keys: Sequence[str], build: str, as_of: Optional[str]) -> Optional[SourceResult]:
        """The R12 source call. None when no release exists on or before `as_of` (S03 section 6). Errors become the R12 source errors so its retry policy
        applies."""
        if build != "GRCh38":
            raise SourceBuildMismatch("this gnomAD client holds GRCh38 only")  # the typed build is not echoed (VER11-010)
        version, released = DATASET_RELEASES[DATASET]
        release = resolve_release([Release(version, released, {})], as_of)
        if release is None:
            return None
        records: Dict[str, Dict[str, List[int]]] = {}
        origin = "replay:SYNTHETIC"
        try:
            for key in keys:
                result = self.fetch_variant(key)
                origin = result.origin
                if result.found and result.populations:
                    rows = {group: [ac, an] for group, ac, an, _ in result.populations if group in self._groups}
                    if rows:
                        records[key] = rows
        except UpstreamUnavailableError as error:
            if error.status == 429:
                raise SourceRateLimited(error.retry_after_s if error.retry_after_s is not None else self.queue.interval) from error
            raise SourceUnavailable("gnomAD unavailable") from error
        except (NotFoundError, ParseError, ConnectorError) as error:
            if isinstance(error, (EgressRefusedError, NetworkDisabledError)):
                raise
            raise SourceUnavailable("gnomAD answered in a shape this client does not read") from error
        stamp = SourceStamp(
            "gnomad",
            "gnomAD",
            release.version,
            release.released,
            GNOMAD_URL,
            self._now(),
            origin,
            as_of or self._now()[:10],
            "retrieval_date" if as_of is None else "exact",
        )
        return SourceResult(records, stamp)


def stamp_for(terms: GnomadTermsPolicy) -> Dict[str, Any]:
    """The DEFAULT_ASSUMED label of an output that used this client."""
    return terms.stamp()
