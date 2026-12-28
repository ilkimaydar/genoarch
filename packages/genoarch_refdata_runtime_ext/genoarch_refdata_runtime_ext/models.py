"""SF5 section 2 contract types and their validators (task T-01).

`Registry` holds `Resource` entries (one per resource, with its releases); the contract's `ResourceRelease` row is the flattened view of one release
(`Resource.release_rows`). `AsOfRequest` and `AsOfResolution` follow the section 2 blocks; the validators return coded `Issue` lists instead of raising,
and `Registry.from_dict` raises `RegistryInvalid` when any issue is found. Digests are named `sha256`. Dates are YYYY-MM-DD strings.

Vocabularies are copied from SF5 section 2 and 4. Fields the spec leaves open are marked UNVERIFIED where they are used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

from ._common import Issue, is_iso_date, is_sha256

KINDS = ("database", "ontology", "model", "genome_build", "chain", "service", "regulatory_page")
VERSION_KINDS = ("declared", "etag", "digest", "observed_date")
HISTORIES = ("archived_release", "row_dated", "snapshot_from_now", "none")
DATE_QUALITIES = ("release", "observed", "none")
LICENCE_CLASSES = ("A", "B", "C", "D", "U")
RETIREMENT_STATES = ("live", "announced", "retired", "replaced_in_place", "unreachable")
ASOF_RULES = ("on_or_before", "strictly_before")
MODES = ("exact", "approximate", "refused")
DIRECTIONS = ("stale", "leak", "both")
REPLAY_STATES = ("possible", "replay_impossible")
LIFT_ROUTES = ("ucsc_chain", "t2t_chain", "ensembl_map", "none")
LIFT_OUTCOMES = ("mapped", "mapped_ref_swapped", "unmapped", "multi_hit", "partial", "ref_mismatch_unrecovered", "contig_not_in_target")
LIFT_FAILURES = LIFT_OUTCOMES[2:]
LIFT_FAILURE_MAX = 0.02  # S02's 2 percent lift-failure limit, reused by SF5 section 5
PER_RELEASE = "per_release"  # the class of a resource whose licence is recorded on each release (AlphaMissense in the SF5 seed)

RELEASE_KEYS = frozenset(
    {"release_id", "released_at", "date_quality", "sha256", "source_url", "basis", "licence_class", "size_bytes", "version_kind", "retrieved_at"}
)
RESOURCE_KEYS = frozenset(
    {"resource_id", "kind", "history", "releases", "licence", "constraints", "date_fields", "row_date_asof", "archive_hold", "operator_gate", "retirement"}
)
LICENCE_KEYS = frozenset({"reported", "class", "decision"})

ISSUE_CODES = (
    "REG_NOT_OBJECT",
    "REG_NOTICE_MISSING",
    "RES_ID_INVALID",
    "RES_ID_DUPLICATE",
    "RES_KIND_INVALID",
    "RES_HISTORY_INVALID",
    "RES_UNKNOWN_KEY",
    "RES_HISTORY_NONE_HAS_DATES",
    "REL_FIELD_MISSING",
    "REL_ID_DUPLICATE",
    "REL_DATE_INVALID",
    "REL_DATE_QUALITY_INVALID",
    "REL_DATE_QUALITY_MISMATCH",
    "REL_SHA_INVALID",
    "REL_URL_INVALID",
    "REL_CLASS_INVALID",
    "REL_UNKNOWN_KEY",
    "LIC_CLASS_INVALID",
    "LIC_CLASS_NOT_DERIVED",
    "LIC_READING_INVALID",
    "LIC_UNKNOWN_KEY",
    "RET_STATE_INVALID",
    "RET_BYTES_NOT_BOOL",
)


class RegistryInvalid(ValueError):
    """The registry document broke one or more contract rules; `issues` lists them."""

    def __init__(self, issues: Iterable[Issue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(f"{i.code} at {i.path}" for i in self.issues[:6]) + (" ..." if len(self.issues) > 6 else ""))


def _url_ok(url: Any) -> bool:
    """An absolute http(s) URL with no query string, fragment or embedded credentials (a signed link keeps its secret there)."""
    if not isinstance(url, str) or not (url.startswith("https://") or url.startswith("http://")):
        return False
    rest = url.split("://", 1)[1]
    host = rest.split("/", 1)[0]
    return bool(host) and "@" not in host and "?" not in url and "#" not in url and " " not in url


def validate_registry(data: Any, *, require_notice: bool = False) -> list[Issue]:
    """Check a registry document (the dictionary form) against the SF5 section 2 and 4.1 rules; return coded issues, empty when clean.

    `licence.class` must equal the class derived from `reported` (SF5 4.2: the class is derived, not typed) unless a recorded `decision` sets it.
    """
    from .licence import reconcile  # local import: licence.py imports this module

    issues: list[Issue] = []
    if not isinstance(data, Mapping) or not isinstance(data.get("resources"), (list, tuple)):
        return [Issue("REG_NOT_OBJECT", "$", "a registry is an object with a resources list")]
    if require_notice and data.get("synthetic_notice") != "SYNTHETIC, not a real person":
        issues.append(Issue("REG_NOTICE_MISSING", "$.synthetic_notice", "an example registry carries the synthetic notice"))
    seen: set[str] = set()
    for index, entry in enumerate(data["resources"]):
        path = f"$.resources[{index}]"
        if not isinstance(entry, Mapping):
            issues.append(Issue("REG_NOT_OBJECT", path, "a resource entry is an object"))
            continue
        rid = entry.get("resource_id")
        if not isinstance(rid, str) or not rid.strip() or any(ch.isspace() for ch in rid):
            issues.append(Issue("RES_ID_INVALID", f"{path}.resource_id", "a resource id is a non-empty string without spaces"))
        elif rid in seen:
            issues.append(Issue("RES_ID_DUPLICATE", f"{path}.resource_id", "resource ids are unique"))
        else:
            seen.add(rid)
        if entry.get("kind") not in KINDS:
            issues.append(Issue("RES_KIND_INVALID", f"{path}.kind", f"kind is one of {', '.join(KINDS)}"))
        if entry.get("history") not in HISTORIES:
            issues.append(Issue("RES_HISTORY_INVALID", f"{path}.history", f"history is one of {', '.join(HISTORIES)}"))
        for key in entry:
            if key not in RESOURCE_KEYS and not _is_extra_allowed(key):
                issues.append(Issue("RES_UNKNOWN_KEY", f"{path}.{key}", "not a registry field; extra descriptive fields use the names the seed documents"))
        releases = entry.get("releases", [])
        rel_ids: set[str] = set()
        if not isinstance(releases, (list, tuple)):
            releases = []
        for rindex, rel in enumerate(releases):
            rpath = f"{path}.releases[{rindex}]"
            issues.extend(_validate_release(rel, rpath, rel_ids))
        if entry.get("history") == "none" and any(isinstance(r, Mapping) and r.get("released_at") for r in releases):
            issues.append(Issue("RES_HISTORY_NONE_HAS_DATES", f"{path}.history", "a resource with no dated history holds no dated release"))
        lic = entry.get("licence")
        issues.extend(_validate_licence(lic, f"{path}.licence", reconcile))
        ret = entry.get("retirement")
        if ret is not None:
            if not isinstance(ret, Mapping) or ret.get("state") not in RETIREMENT_STATES:
                issues.append(Issue("RET_STATE_INVALID", f"{path}.retirement.state", f"state is one of {', '.join(RETIREMENT_STATES)}"))
            if isinstance(ret, Mapping) and "bytes_available" in ret and not isinstance(ret["bytes_available"], bool):
                issues.append(Issue("RET_BYTES_NOT_BOOL", f"{path}.retirement.bytes_available", "bytes_available is true or false"))
    return issues


_EXTRA_FIELDS = frozenset({"access_terms_read", "accession", "chr1_length", "seqcol_digest", "genome_build", "panel_sources"})


def _is_extra_allowed(key: str) -> bool:
    return key in _EXTRA_FIELDS


def _validate_release(rel: Any, path: str, seen_ids: set[str]) -> list[Issue]:
    out: list[Issue] = []
    if not isinstance(rel, Mapping):
        return [Issue("REL_FIELD_MISSING", path, "a release is an object")]
    for name in ("release_id", "released_at", "date_quality", "sha256", "source_url"):
        if name not in rel:
            out.append(Issue("REL_FIELD_MISSING", f"{path}.{name}", f"{name} is required"))
    rid = rel.get("release_id")
    if isinstance(rid, str):
        if rid in seen_ids:
            out.append(Issue("REL_ID_DUPLICATE", f"{path}.release_id", "release ids are unique within a resource"))
        seen_ids.add(rid)
    at = rel.get("released_at")
    if "released_at" in rel and at is not None and not is_iso_date(at):
        out.append(Issue("REL_DATE_INVALID", f"{path}.released_at", "released_at is a calendar date YYYY-MM-DD or null"))
    quality = rel.get("date_quality")
    if "date_quality" in rel and quality not in DATE_QUALITIES:
        out.append(Issue("REL_DATE_QUALITY_INVALID", f"{path}.date_quality", f"date_quality is one of {', '.join(DATE_QUALITIES)}"))
    elif "released_at" in rel and ((at is None) != (quality == "none")):
        out.append(Issue("REL_DATE_QUALITY_MISMATCH", f"{path}.date_quality", "an undated release has date_quality none, and only an undated release does"))
    if "sha256" in rel and not is_sha256(rel.get("sha256")):
        out.append(Issue("REL_SHA_INVALID", f"{path}.sha256", "sha256 is 64 lower-case hex characters"))
    if "source_url" in rel and not _url_ok(rel.get("source_url")):
        out.append(Issue("REL_URL_INVALID", f"{path}.source_url", "an absolute http(s) URL without query string, fragment or credentials"))
    if rel.get("licence_class") is not None and rel.get("licence_class") not in LICENCE_CLASSES:
        out.append(Issue("REL_CLASS_INVALID", f"{path}.licence_class", f"a per-release class is one of {', '.join(LICENCE_CLASSES)}"))
    for key in rel:
        if key not in RELEASE_KEYS:
            out.append(Issue("REL_UNKNOWN_KEY", f"{path}.{key}", "not a release field"))
    return out


def _validate_licence(lic: Any, path: str, reconcile: Any) -> list[Issue]:
    out: list[Issue] = []
    if not isinstance(lic, Mapping):
        return [Issue("LIC_CLASS_INVALID", path, "a licence block is an object with reported readings and a class")]
    for key in lic:
        if key not in LICENCE_KEYS:
            out.append(Issue("LIC_UNKNOWN_KEY", f"{path}.{key}", "not a licence field"))
    reported = lic.get("reported", [])
    clean: list[Mapping[str, Any]] = []
    if not isinstance(reported, (list, tuple)):
        out.append(Issue("LIC_READING_INVALID", f"{path}.reported", "reported is a list of readings"))
        reported = []
    for index, reading in enumerate(reported):
        if not isinstance(reading, Mapping) or not reading.get("source") or reading.get("class") not in ("A", "B", "C", "D", "?"):
            out.append(Issue("LIC_READING_INVALID", f"{path}.reported[{index}]", "a reading has a source and a class A, B, C, D or ? (terms not read)"))
        else:
            clean.append(reading)
    cls = lic.get("class")
    if cls not in LICENCE_CLASSES and cls != PER_RELEASE:
        out.append(Issue("LIC_CLASS_INVALID", f"{path}.class", f"class is one of {', '.join(LICENCE_CLASSES)} or {PER_RELEASE}"))
    elif cls != PER_RELEASE and lic.get("decision") is None and clean == list(reported):
        derived = reconcile([{"class": r["class"]} for r in clean]) if clean else "U"
        if derived != cls:
            out.append(
                Issue("LIC_CLASS_NOT_DERIVED", f"{path}.class", f"the class is derived from the readings (here {derived}); only a recorded decision may differ")
            )
    return out


@dataclass(frozen=True)
class Release:
    """One release of one resource (SF5 section 2 `ResourceRelease`, release-level fields)."""

    release_id: str
    released_at: Optional[str]
    date_quality: str
    sha256: str
    source_url: str
    basis: Optional[str] = None
    licence_class: Optional[str] = None
    size_bytes: Optional[int] = None
    version_kind: Optional[str] = None
    retrieved_at: Optional[str] = None

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "Release":
        return Release(
            release_id=data["release_id"],
            released_at=data["released_at"],
            date_quality=data["date_quality"],
            sha256=data["sha256"],
            source_url=data["source_url"],
            basis=data.get("basis"),
            licence_class=data.get("licence_class"),
            size_bytes=data.get("size_bytes"),
            version_kind=data.get("version_kind"),
            retrieved_at=data.get("retrieved_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "release_id": self.release_id,
            "released_at": self.released_at,
            "date_quality": self.date_quality,
            "sha256": self.sha256,
            "source_url": self.source_url,
        }
        for name in ("basis", "licence_class", "size_bytes", "version_kind", "retrieved_at"):
            value = getattr(self, name)
            if value is not None:
                out[name] = value
        return out


@dataclass(frozen=True)
class Resource:
    """One registry entry: a resource with its dated releases, licence readings and retirement notes."""

    resource_id: str
    kind: str
    history: str
    releases: tuple[Release, ...]
    licence: Mapping[str, Any]
    constraints: Optional[tuple[str, ...]] = None
    date_fields: Optional[tuple[Mapping[str, Any], ...]] = None
    row_date_asof: Optional[Mapping[str, Any]] = None
    archive_hold: Optional[bool] = None
    operator_gate: Optional[Mapping[str, Any]] = None
    retirement: Optional[Mapping[str, Any]] = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def licence_class(self) -> str:
        """The resource-level class (A to D, U, or `per_release`)."""
        return str(self.licence.get("class", "U"))

    @property
    def bytes_available(self) -> bool:
        """False when the retirement notes say the pinned bytes can no longer be had (SF5 section 6)."""
        return bool((self.retirement or {}).get("bytes_available", True))

    @property
    def row_date_admitted(self) -> bool:
        """True only after a recorded reconstruction test admitted the row-date filter (SF5 4.3)."""
        return bool((self.row_date_asof or {}).get("admitted"))

    def release_rows(self) -> list[dict[str, Any]]:
        """The flattened `ResourceRelease` rows of section 2 (one per release)."""
        return [{"resource_id": self.resource_id, "kind": self.kind, "history": self.history, **rel.to_dict()} for rel in self.releases]

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "Resource":
        extra = {k: data[k] for k in data if k not in RESOURCE_KEYS}
        return Resource(
            resource_id=data["resource_id"],
            kind=data["kind"],
            history=data["history"],
            releases=tuple(Release.from_dict(r) for r in data.get("releases", [])),
            licence=dict(data["licence"]),
            constraints=tuple(data["constraints"]) if "constraints" in data else None,
            date_fields=tuple(dict(x) for x in data["date_fields"]) if "date_fields" in data else None,
            row_date_asof=dict(data["row_date_asof"]) if "row_date_asof" in data else None,
            archive_hold=data.get("archive_hold"),
            operator_gate=dict(data["operator_gate"]) if "operator_gate" in data else None,
            retirement=dict(data["retirement"]) if "retirement" in data else None,
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "resource_id": self.resource_id,
            "kind": self.kind,
            "history": self.history,
            "releases": [r.to_dict() for r in self.releases],
            "licence": dict(self.licence),
        }
        if self.constraints is not None:
            out["constraints"] = list(self.constraints)
        if self.date_fields is not None:
            out["date_fields"] = [dict(x) for x in self.date_fields]
        if self.row_date_asof is not None:
            out["row_date_asof"] = dict(self.row_date_asof)
        if self.archive_hold is not None:
            out["archive_hold"] = self.archive_hold
        if self.operator_gate is not None:
            out["operator_gate"] = dict(self.operator_gate)
        if self.retirement is not None:
            out["retirement"] = dict(self.retirement)
        out.update(self.extra)
        return out


@dataclass(frozen=True)
class Registry:
    """The registry: resources by id. Immutable; a recorded decision returns a new registry (`with_resource`)."""

    resources: tuple[Resource, ...]
    notice: Optional[str] = None
    header: Optional[str] = None

    def __post_init__(self) -> None:
        ids = [r.resource_id for r in self.resources]
        if len(ids) != len(set(ids)):
            raise RegistryInvalid([Issue("RES_ID_DUPLICATE", "$.resources", "resource ids are unique")])

    def by_id(self) -> dict[str, Resource]:
        return {r.resource_id: r for r in self.resources}

    def get(self, resource_id: str) -> Optional[Resource]:
        return self.by_id().get(resource_id)

    def with_resource(self, resource: Resource) -> "Registry":
        """A new registry with one resource replaced (same position)."""
        replaced = tuple(resource if r.resource_id == resource.resource_id else r for r in self.resources)
        return Registry(replaced, self.notice, self.header)

    @staticmethod
    def from_dict(data: Mapping[str, Any], *, require_notice: bool = False) -> "Registry":
        issues = validate_registry(data, require_notice=require_notice)
        if issues:
            raise RegistryInvalid(issues)
        return Registry(tuple(Resource.from_dict(e) for e in data["resources"]), data.get("synthetic_notice"), data.get("_synthetic"))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.header is not None:
            out["_synthetic"] = self.header
        if self.notice is not None:
            out["synthetic_notice"] = self.notice
        out["resources"] = [r.to_dict() for r in self.resources]
        return out


# ------------------------------------------------------------------ as-of request and resolution


@dataclass(frozen=True)
class ResourceRequest:
    """One line of an `AsOfRequest`: a resource, whether the run needs it, and whether an approximate pin is acceptable."""

    resource_id: str
    required: bool = True
    allow_approximate: bool = False


@dataclass(frozen=True)
class AsOfRequest:
    """SF5 section 2 `AsOfRequest`. `knowledge_asof` None means today's date, which the resolver stores."""

    run_id: str
    knowledge_asof: Optional[str]
    resources: tuple[ResourceRequest, ...]
    rule: str = "on_or_before"

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "AsOfRequest":
        issues = validate_request(data)
        if issues:
            raise ValueError("; ".join(f"{i.code} at {i.path}" for i in issues))
        return AsOfRequest(
            run_id=data["run_id"],
            knowledge_asof=data.get("knowledge_asof"),
            rule=data.get("rule", "on_or_before"),
            resources=tuple(ResourceRequest(r["resource_id"], r.get("required", True), r.get("allow_approximate", False)) for r in data["resources"]),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "knowledge_asof": self.knowledge_asof,
            "rule": self.rule,
            "resources": [{"resource_id": r.resource_id, "required": r.required, "allow_approximate": r.allow_approximate} for r in self.resources],
        }


REQUEST_CODES = (
    "REQ_NOT_OBJECT",
    "REQ_RUN_ID",
    "REQ_DATE_INVALID",
    "REQ_RULE_INVALID",
    "REQ_NO_RESOURCES",
    "REQ_RESOURCE_INVALID",
    "REQ_DUPLICATE_RESOURCE",
    "REQ_UNKNOWN_KEY",
    "REQ_FLAG_NOT_BOOL",
)


def validate_request(data: Any) -> list[Issue]:
    """Check an `AsOfRequest` dictionary; coded issues, empty when clean."""
    if not isinstance(data, Mapping):
        return [Issue("REQ_NOT_OBJECT", "$", "a request is an object")]
    out: list[Issue] = []
    for key in data:
        if key not in ("run_id", "knowledge_asof", "rule", "resources", "synthetic_notice"):
            out.append(Issue("REQ_UNKNOWN_KEY", f"$.{key}", "not a request field"))
    if not isinstance(data.get("run_id"), str) or not data["run_id"].strip():
        out.append(Issue("REQ_RUN_ID", "$.run_id", "a run id is a non-empty string"))
    if data.get("knowledge_asof") is not None and not is_iso_date(data.get("knowledge_asof")):
        out.append(Issue("REQ_DATE_INVALID", "$.knowledge_asof", "a calendar date YYYY-MM-DD, or null for today"))
    if data.get("rule", "on_or_before") not in ASOF_RULES:
        out.append(Issue("REQ_RULE_INVALID", "$.rule", f"rule is one of {', '.join(ASOF_RULES)}"))
    resources = data.get("resources")
    if not isinstance(resources, (list, tuple)) or not resources:
        out.append(Issue("REQ_NO_RESOURCES", "$.resources", "a request names at least one resource"))
        return out
    seen: set[str] = set()
    for index, item in enumerate(resources):
        path = f"$.resources[{index}]"
        if not isinstance(item, Mapping) or not isinstance(item.get("resource_id"), str) or not item["resource_id"]:
            out.append(Issue("REQ_RESOURCE_INVALID", path, "each line names a resource_id"))
            continue
        if item["resource_id"] in seen:
            out.append(Issue("REQ_DUPLICATE_RESOURCE", path, "a resource is named once"))
        seen.add(item["resource_id"])
        for flag in ("required", "allow_approximate"):
            if flag in item and not isinstance(item[flag], bool):
                out.append(Issue("REQ_FLAG_NOT_BOOL", f"{path}.{flag}", f"{flag} is true or false"))
        for key in item:
            if key not in ("resource_id", "required", "allow_approximate"):
                out.append(Issue("REQ_UNKNOWN_KEY", f"{path}.{key}", "not a request line field"))
    return out


@dataclass(frozen=True)
class Pin:
    """One pin of an `AsOfResolution` (SF5 section 2)."""

    resource_id: str
    release_id: str
    sha256: str
    released_at: Optional[str]
    date_quality: str
    source_url: str
    licence_class: str
    mirror_allowed: bool
    status: str
    direction: Optional[str]
    why: Optional[str]
    snapshot_gap_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "resource_id": self.resource_id,
            "release_id": self.release_id,
            "sha256": self.sha256,
            "released_at": self.released_at,
            "date_quality": self.date_quality,
            "source_url": self.source_url,
            "licence_class": self.licence_class,
            "mirror_allowed": self.mirror_allowed,
            "status": self.status,
            "direction": self.direction,
            "why": self.why,
            "snapshot_gap_days": self.snapshot_gap_days,
        }

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "Pin":
        return Pin(
            resource_id=data["resource_id"],
            release_id=data["release_id"],
            sha256=data["sha256"],
            released_at=data.get("released_at"),
            date_quality=data["date_quality"],
            source_url=data["source_url"],
            licence_class=data["licence_class"],
            mirror_allowed=bool(data["mirror_allowed"]),
            status=data["status"],
            direction=data.get("direction"),
            why=data.get("why"),
            snapshot_gap_days=int(data["snapshot_gap_days"]),
        )


@dataclass(frozen=True)
class Withheld:
    """A refused optional resource, listed instead of silently dropped (SF5 4.3)."""

    resource_id: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"resource_id": self.resource_id, "reason": self.reason}


@dataclass(frozen=True)
class AsOfResolution:
    """SF5 section 2 `AsOfResolution`, with the as-of date and rule that the reference output also prints."""

    knowledge_asof: str
    rule: str
    mode: str
    replay: str
    pins: tuple[Pin, ...]
    withheld: tuple[Withheld, ...]
    newest_pin_gap_days: Optional[int]
    oldest_pin_gap_days: Optional[int]
    abstention: Optional[Mapping[str, Any]] = None
    replay_notices: tuple[Mapping[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "knowledge_asof": self.knowledge_asof,
            "rule": self.rule,
            "mode": self.mode,
            "replay": self.replay,
            "pins": [p.to_dict() for p in self.pins],
            "withheld": [w.to_dict() for w in self.withheld],
            "newest_pin_gap_days": self.newest_pin_gap_days,
            "oldest_pin_gap_days": self.oldest_pin_gap_days,
            "abstention": dict(self.abstention) if self.abstention is not None else None,
            "replay_notices": [dict(n) for n in self.replay_notices],
        }

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "AsOfResolution":
        return AsOfResolution(
            knowledge_asof=data["knowledge_asof"],
            rule=data["rule"],
            mode=data["mode"],
            replay=data["replay"],
            pins=tuple(Pin.from_dict(p) for p in data["pins"]),
            withheld=tuple(Withheld(w["resource_id"], w["reason"]) for w in data.get("withheld", [])),
            newest_pin_gap_days=data.get("newest_pin_gap_days"),
            oldest_pin_gap_days=data.get("oldest_pin_gap_days"),
            abstention=data.get("abstention"),
            replay_notices=tuple(data.get("replay_notices", [])),
        )


RESOLUTION_CODES = (
    "RESOLUTION_NOT_OBJECT",
    "RESOLUTION_MODE_INVALID",
    "RESOLUTION_REPLAY_INVALID",
    "RESOLUTION_PIN_INVALID",
    "RESOLUTION_EXACT_POSTDATES",
    "RESOLUTION_MODE_MISMATCH",
    "RESOLUTION_GAP_MISMATCH",
    "RESOLUTION_MIRROR_CLASS",
    "RESOLUTION_REFUSED_WITHOUT_ABSTENTION",
)


def validate_resolution(data: Any, *, required: Optional[Iterable[str]] = None) -> list[Issue]:
    """Check an `AsOfResolution` dictionary for the invariants of SF5 4.3 and AT2/AT6: no exact pin postdates the date, the mode is the worst pin,
    gaps agree with the dates, and no mirror is allowed for class C, D or U.

    SF5 4.3 says the run mode is the worst *required* pin, but a resolution dictionary does not say which pins were required. Without `required` the check is
    the
    conservative one (any approximate pin forbids mode exact, as the SF5 reference script computes it); with `required` (the ids the request marked required)
    only those
    pins count, which is how `resolve` computes the mode (spec conflict, listed in the README)."""
    required_ids = None if required is None else set(required)
    if not isinstance(data, Mapping):
        return [Issue("RESOLUTION_NOT_OBJECT", "$", "a resolution is an object")]
    out: list[Issue] = []
    if data.get("mode") not in MODES:
        out.append(Issue("RESOLUTION_MODE_INVALID", "$.mode", f"mode is one of {', '.join(MODES)}"))
    if data.get("replay") not in REPLAY_STATES:
        out.append(Issue("RESOLUTION_REPLAY_INVALID", "$.replay", f"replay is one of {', '.join(REPLAY_STATES)}"))
    asof = data.get("knowledge_asof")
    pins = data.get("pins", [])
    gaps: list[int] = []
    approximate = False
    for index, pin in enumerate(pins if isinstance(pins, (list, tuple)) else []):
        path = f"$.pins[{index}]"
        if not isinstance(pin, Mapping) or pin.get("status") not in ("exact", "approximate") or not is_sha256(pin.get("sha256")):
            out.append(Issue("RESOLUTION_PIN_INVALID", path, "a pin has a status exact or approximate and a sha256"))
            continue
        gap = pin.get("snapshot_gap_days")
        if pin["status"] == "exact" and isinstance(gap, int) and gap < 0:
            out.append(Issue("RESOLUTION_EXACT_POSTDATES", path, "an exact pin never postdates the as-of date"))
        if pin["status"] == "approximate" and (required_ids is None or pin.get("resource_id") in required_ids):
            approximate = True
        if isinstance(gap, int):
            gaps.append(gap)
        if is_iso_date(asof) and is_iso_date(pin.get("released_at")) and isinstance(gap, int):
            from ._common import parse_date

            if (parse_date(asof) - parse_date(pin["released_at"])).days != gap:
                out.append(Issue("RESOLUTION_GAP_MISMATCH", path, "snapshot_gap_days is the as-of date minus the release date"))
        if pin.get("licence_class") in ("C", "D", "U") and pin.get("mirror_allowed"):
            out.append(Issue("RESOLUTION_MIRROR_CLASS", path, "mirrors hold only classes A and B"))
    if data.get("mode") == "exact" and approximate:
        out.append(Issue("RESOLUTION_MODE_MISMATCH", "$.mode", "the mode is not exact while a pin is approximate"))
    if data.get("mode") == "refused" and not data.get("abstention"):
        out.append(Issue("RESOLUTION_REFUSED_WITHOUT_ABSTENTION", "$.abstention", "a refused run carries its abstention"))
    if gaps and (data.get("newest_pin_gap_days") != min(gaps) or data.get("oldest_pin_gap_days") != max(gaps)):
        out.append(Issue("RESOLUTION_GAP_MISMATCH", "$.newest_pin_gap_days", "newest and oldest gaps are the minimum and maximum over the pins"))
    return out


LIFT_CODES = (
    "LIFT_NOT_OBJECT",
    "LIFT_ROUTE_INVALID",
    "LIFT_OUTCOME_INVALID",
    "LIFT_CONSERVATION",
    "LIFT_FAILURE_RATE",
    "LIFT_ABSTAIN_FLAG",
    "LIFT_ORACLE_INVALID",
    "LIFT_STRAND_INVALID",
    "LIFT_SAME_BUILD",
)


def validate_lift_report(data: Any, *, failure_max: float = LIFT_FAILURE_MAX) -> list[Issue]:
    """Check a `LiftReport` dictionary: the seven outcomes sum to n_in, the failure rate and the abstain flag follow from them (SF5 4.4, section 5)."""
    if not isinstance(data, Mapping):
        return [Issue("LIFT_NOT_OBJECT", "$", "a lift report is an object")]
    out: list[Issue] = []
    if data.get("route") not in LIFT_ROUTES:
        out.append(Issue("LIFT_ROUTE_INVALID", "$.route", f"route is one of {', '.join(LIFT_ROUTES)}"))
    if data.get("route") != "none" and data.get("src_build") == data.get("dst_build"):
        out.append(Issue("LIFT_SAME_BUILD", "$.dst_build", "a lift goes between two different builds"))
    outcome = data.get("outcome")
    n_in = data.get("n_in")
    if (
        not isinstance(outcome, Mapping)
        or set(outcome) != set(LIFT_OUTCOMES)
        or not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in outcome.values())
    ):
        out.append(Issue("LIFT_OUTCOME_INVALID", "$.outcome", "the seven outcomes are non-negative integers"))
        return out
    if not isinstance(n_in, int) or sum(outcome.values()) != n_in:
        out.append(Issue("LIFT_CONSERVATION", "$.outcome", "the seven outcomes sum to n_in"))
        return out
    failures = sum(outcome[k] for k in LIFT_FAILURES)
    rate = round(failures / n_in, 4) if n_in else 0.0
    exact_abstain = bool(n_in) and failures / n_in > failure_max  # VER20-58-1: the unrounded ratio decides, as in build_report
    if data.get("failure_rate") != rate:
        out.append(Issue("LIFT_FAILURE_RATE", "$.failure_rate", f"failure_rate is the failures over n_in (here {rate})"))
    if data.get("abstain") != exact_abstain:
        out.append(Issue("LIFT_ABSTAIN_FLAG", "$.abstain", f"abstain is true when the failure rate passes {failure_max}"))
    oracle = data.get("oracle")
    if oracle is not None and (
        not isinstance(oracle, Mapping) or not isinstance(oracle.get("n"), int) or not isinstance(oracle.get("agree"), int) or oracle["agree"] > oracle["n"]
    ):
        out.append(Issue("LIFT_ORACLE_INVALID", "$.oracle", "the oracle agreement count is at most the oracle sample size"))
    flipped = data.get("strand_flipped")
    if not isinstance(flipped, int) or flipped < 0 or flipped > n_in:
        out.append(Issue("LIFT_STRAND_INVALID", "$.strand_flipped", "strand_flipped is a count between 0 and n_in"))
    return out
