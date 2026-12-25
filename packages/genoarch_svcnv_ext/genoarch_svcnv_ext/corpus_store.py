"""Case-corpus builder over a Store-like fixture, with hash and pin (SX3-03; OWNER+LICENCE decision SX3-D3, built under its default `browser_local`,
DEFAULT_ASSUMED).

Spec: SX3 §4.1 (keep per case the store case id, publication id, present terms, genes, reported disease id and label; drop age, sex, excluded features
and free text; the index
hash and the floor table form the corpus pin) and §10 SX3-D3: (a) ship a derived index, (b) the browser fetches the pinned release and builds it
locally, (c) server lookup;
default (b) "until counsel reads the case-data terms". `genoarch_casebook.build_index` builds an index from plain rows; this module adds the reader
and the placement rule.

LICENCE: the Phenopacket Store carries no case-data licence the spec could read (L02A-59), so it stays UNVERIFIED and is read from a SYNTHETIC fixture
only. The real release layout
(a zip of phenopacket files) was not read: the fixture shape here is this package's own simplified stand-in. Under the default, the build lives in
memory and `write_derived_index`
refuses: a derived index is shipped only under the non-default value, which is a hypothetical choice, not an owner record.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_casebook import BuildReport, IcTable, Pin, build_index
from genoarch_schema import canonical_json
from genoarch_svcnv import make_abstention

from .constants import SYNTHETIC_NOTICE
from .decisions import DEFAULT_SETTINGS, DecisionSettings
from .licence import LicenceDenied, require_licence

DROPPED_FIELDS = ("subject", "notes")  # the fixture's age, sex and free text: dropped and counted by name (SX3 §4.1)
PLACEMENT = {
    "browser_local": "built in the browser from the pinned release; no derived index is shipped",
    "derived_index_shipped": "a derived index is shipped with the platform (counsel has not read the case-data terms)",
    "server_lookup": "looked up on a server (not built here)",
}


class StoreError(ValueError):
    """A store fixture is not usable; the message names the rule, never the data."""


@dataclass(frozen=True)
class StoreRead:
    """Plain rows for `build_index`, with what the reader dropped, by name and count."""

    rows: tuple[dict[str, Any], ...]
    release_tag: str
    released_at: str
    date_quality: str
    pub_id_type: str
    n_records: int
    n_excluded_features: int
    dropped_fields: dict[str, int]
    source_digest: str


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _check_case(case: Any) -> None:
    """The keys and types the reader relies on in one case (VER23-026); a refusal names the rule, never the data."""
    if not isinstance(case, Mapping):
        raise StoreError("every case is an object")
    publication, features, genes = case.get("publication"), case.get("phenotypic_features", []), case.get("genes", [])
    if not _text(case.get("store_case_id")):
        raise StoreError("every case has a store_case_id text")
    if not (isinstance(publication, Mapping) and _text(publication.get("id_type")) and _text(publication.get("id"))):
        raise StoreError("every case names its publication with an id_type text and an id text")
    if not isinstance(case.get("disease"), Mapping):
        raise StoreError("every case has a disease object")
    if not isinstance(features, list) or not all(isinstance(f, Mapping) and (f.get("excluded") is True or _text(f.get("term"))) for f in features):
        raise StoreError("phenotypic_features is a list of objects, each with a term unless it is excluded")
    if not isinstance(genes, list) or not all(_text(g) for g in genes):
        raise StoreError("genes is a list of texts")


def read_store_cases(data: Mapping[str, Any]) -> StoreRead:
    """Read a SYNTHETIC store fixture (`synthetic_notice`, `release_tag`, `released_at`, `date_quality`, `cases`). Excluded features are dropped and
    counted; so are `subject` and `notes`. A missing key or a wrong type is a `StoreError` that names the rule."""
    if not isinstance(data, Mapping):
        raise StoreError("a store fixture is an object")
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise StoreError("a store fixture carries the synthetic_notice field")
    for key in ("release_tag", "released_at", "date_quality"):
        if not _text(data.get(key)):
            raise StoreError(f"a store fixture carries {key} as a text")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise StoreError("a store fixture holds a non-empty list of cases")
    for case in cases:
        _check_case(case)
    rows: list[dict[str, Any]] = []
    excluded = 0
    dropped: dict[str, int] = {}
    pub_types = set()
    for case in cases:
        for name in DROPPED_FIELDS:
            if name in case:
                dropped[name] = dropped.get(name, 0) + 1
        present = []
        for feature in case.get("phenotypic_features", []):
            if feature.get("excluded") is True:
                excluded += 1
            else:
                present.append(feature["term"])
        publication = case["publication"]
        pub_types.add(publication["id_type"])
        rows.append(
            {
                "case_id": case["store_case_id"],
                "pub": publication["id"],
                "terms": present,
                "genes": list(case.get("genes", [])),
                "disease": dict(case["disease"]),
            }
        )
    if len(pub_types) != 1:
        raise StoreError("every case names its publication with one id type")
    digest = canonical_json({key: data[key] for key in sorted(data)})
    return StoreRead(
        tuple(rows),
        str(data["release_tag"]),
        str(data["released_at"]),
        str(data["date_quality"]),
        pub_types.pop(),
        len(cases),
        excluded,
        dict(sorted(dropped.items())),
        hashlib.sha256(digest.encode("utf-8")).hexdigest(),
    )


@dataclass(frozen=True)
class CorpusBuild:
    """The built index report, its pin, the store read and the placement the decision gives."""

    report: BuildReport
    pin: Pin
    store: StoreRead
    placement: str
    default_assumed: tuple[dict[str, Any], ...]


def build_corpus(
    data: Mapping[str, Any],
    *,
    ontology: IcTable,
    floor: Mapping[str, float],
    resource_id: str = "synthetic_phenopacket_store",
    decisions: Optional[Mapping[str, str]] = None,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> CorpusBuild:
    """Read the fixture, build the index and pin it (the pin hashes cases and floor, so a changed floor changes it). The resource must pass the licence
    gate (a fixture id starts with `synthetic`)."""
    require_licence(resource_id, decisions, settings)
    store = read_store_cases(data)
    report = build_index(
        store.rows,
        ontology=ontology,
        resource_id=resource_id,
        release_id=store.release_tag,
        released_at=store.released_at,
        date_quality=store.date_quality,
        floor=floor,
        pub_id_type=store.pub_id_type,
    )
    if report.n_cases == 0:  # an index with no case has no use; the pin of an empty corpus would look like a result (VER23-026)
        raise StoreError("no case of the store has a usable term, so no corpus was built")
    return CorpusBuild(report, report.index.pin(), store, PLACEMENT[settings.corpus_handling], tuple(settings.stamp("SX3-D3")))


def write_derived_index(build: CorpusBuild, settings: DecisionSettings = DEFAULT_SETTINGS) -> str:
    """The canonical JSON of the derived index, only when SX3-D3 is `derived_index_shipped`; otherwise raises `LicenceDenied` (the case-data terms are
    unread)."""
    if settings.corpus_handling != "derived_index_shipped":
        raise LicenceDenied(
            make_abstention(
                "LICENCE_DENIED",
                resource="case_corpus_index",
                reason="no derived index is shipped while the case-data terms are unread (SX3-D3, LICENCE UNVERIFIED)",
            )
        )
    return canonical_json(build.report.index.model_dump(mode="json"))
