"""S09 backlog B11: as-of mode: release selection, `knowledge_asof`, pinned loaders and a table reader (offline, SYNTHETIC fixtures only).

S09 section 6: as-of mode D takes the newest release of each source at or before D; a source without history marks the run `knowledge_asof:
not_reproducible`; evidence rows carry no release version, so date filtering gives a lower bound, not what a curator knew; every negative claim stores
its as-of date. This module builds that record from a release inventory that the caller supplies (a listing read elsewhere), selects with
`genoarch_resources.asof.select_release` (imported, not copied), loads pinned files through an injected transport and checks every byte against its pin.

LICENCE and OWNER flags stay open and are labelled: whether Open Targets keeps old release folders is UNVERIFIED (LIC-OT-RETENTION), the DepMap terms are
unread (LIC-DEPMAP). Parquet is the Open Targets bulk format, but no Parquet library is installed in the shared environments (checked: pyarrow missing),
so `read_parquet` reaches for one lazily and otherwise raises a typed error; the run then reports the claim as not assessed because of an error, never as
absent. The decoder itself is NOT BUILT here. Research use only.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from typing import Any

from genoarch_connectors.errors import FixtureMissingError
from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
from genoarch_connectors.transports import ReplayTransport, Transport
from genoarch_connectors.wire import Response, make_request, sha256_hex
from genoarch_resources import Pin, Resource
from genoarch_resources.asof import select_release
from genoarch_resources.errors import AmbiguousReleaseError, NoSnapshotError

from .defaults import DEFAULT_SETTINGS, UNVERIFIED_READINGS, Settings

EXACT = "exact"
LOWER_BOUND = "lower_bound"
NOT_REPRODUCIBLE = "not_reproducible"
HISTORY = ("listed", "none", "unverified")  # a release listing was supplied; the source has no history; whether it has any is not known
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
OT_BULK_BASE = "https://ftp.ebi.ac.uk/pub/databases/opentargets/platform"  # S09 section 3 gives the host and path; the https scheme is UNVERIFIED
CLINGEN_BASE = (
    "https://ftp.clinicalgenome.org"  # S09 section 3 gives the host; archive/YYYYMMDD/ directories exist (section 6); the full file path there is UNVERIFIED
)
CLINGEN_FILE = "ClinGen_gene_curation_list_GRCh38.tsv"


class PinnedLoadError(Exception):
    """A pinned file could not be loaded or did not match its pin. The message names the rule, never the content."""


class ParquetUnavailable(PinnedLoadError):
    """No Parquet library is installed, so a Parquet file cannot be read (the claim becomes NOT_ASSESSED_ERROR, never absent)."""


def check_label(label: str) -> str:
    """A release label that is usable as one path segment (letters, digits, dot, dash, underscore; at most 32 characters)."""
    if not _LABEL.match(label or ""):
        raise ValueError("a release label must be 1 to 32 characters: letters, digits, dot, dash or underscore")
    return label


def ot_bulk_url(release: str, dataset: str) -> str:
    """Path of one Open Targets bulk dataset: `<base>/<release>/output/<dataset>` (S09 section 3). Builds a string; sends nothing."""
    return f"{OT_BULK_BASE}/{check_label(release)}/output/{check_label(dataset)}"


def clingen_archive_url(archive_date: str) -> str:
    """Path of the ClinGen dosage file in the archive of one day (`archive/YYYYMMDD/`, S09 section 6; the file path inside is UNVERIFIED)."""
    stamp = archive_date.replace("-", "")
    if not (len(stamp) == 8 and stamp.isdigit()):
        raise ValueError("an archive date is YYYYMMDD or YYYY-MM-DD")
    return f"{CLINGEN_BASE}/archive/{stamp}/{CLINGEN_FILE}"


# ---- release selection and the knowledge_asof record -----------------------------------------------------------------------------------------------


def _resource(source: str, release: Mapping[str, Any]) -> Resource:
    pin = release.get("pin")
    return Resource(
        id=f"{source}:{check_label(str(release['label']))}",
        name=source,
        series=source,
        release_or_version=str(release["label"]),
        release_date=date.fromisoformat(str(release["released"])) if release.get("released") else None,
        pins=(Pin(**pin),) if pin else (),
    )


def select_for_source(source: str, spec: Mapping[str, Any], as_of: date) -> dict[str, Any]:
    """One row of `knowledge_asof`: the newest release of the source at or before the date, or why there is none."""
    history = spec.get("history", "unverified")
    if history not in HISTORY:
        raise ValueError(f"history must be one of {HISTORY}")
    row: dict[str, Any] = {"source": source, "history": history, "selected": None, "status": EXACT, "reason": None}
    if history == "none":
        return {**row, "status": "no_history", "reason": "the source keeps no earlier release"}
    if history == "unverified":
        return {**row, "status": "history_unverified", "reason": "whether the source keeps earlier releases is not known"}
    releases = [_resource(source, r) for r in spec.get("releases", [])]
    try:
        chosen = select_release(releases, as_of, require_pins=bool(spec.get("require_pin", False)), label=source)
    except NoSnapshotError:
        return {**row, "status": "no_snapshot", "reason": "no release is dated on or before the as-of date"}
    except AmbiguousReleaseError:
        return {**row, "status": "ambiguous_release", "reason": "two releases share the newest date; the selector does not guess"}
    res = chosen.resource
    row["selected"] = {
        "label": res.release_or_version,
        "released": res.release_date.isoformat() if res.release_date else None,
        "gap_days": chosen.snapshot_gap_days,
        "pin_sha256": res.pins[0].sha256 if res.pins else None,
    }
    if source == "open_targets":
        row["retention"] = "UNVERIFIED (LIC-OT-RETENTION): only the releases in the supplied listing are assumed to exist"
    return row


def knowledge_asof(
    as_of: str, sources: Mapping[str, Mapping[str, Any]], *, evidence_date_filter_only: bool = False, settings: Settings = DEFAULT_SETTINGS
) -> dict[str, Any]:
    """The run-level record (S09 section 6). `exact` when every named source has a release at or before the date; `not_reproducible` when any has none or
    has no known history; `lower_bound` when every source is exact but the evidence rows were filtered by their own date (they carry no release version).
    """
    day = date.fromisoformat(as_of)
    rows = [select_for_source(name, sources[name], day) for name in sorted(sources)]
    if any(r["status"] != EXACT for r in rows):
        status = NOT_REPRODUCIBLE
    else:
        status = LOWER_BOUND if evidence_date_filter_only else EXACT
    readings = ["LIC-OT-RETENTION"] + (["LIC-DEPMAP"] if "depmap" in sources else [])
    return {
        "as_of": as_of,
        "status": status,
        "sources": rows,
        "licence_readings": [{"reading": r, "status": "UNVERIFIED", "text": UNVERIFIED_READINGS[r]} for r in readings],
        "note": "evidence rows carry no release version, so a date filter on them is a lower bound" if evidence_date_filter_only else None,
        "assumptions": settings.assumptions([]),
    }


def claim_changes(earlier: Sequence[Mapping[str, Any]], later: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Negative-evidence claims whose status differs between two as-of dates ("absent at D1, present at D2" must be visible). Sorted by claim."""
    first = {c["claim"]: c for c in earlier}
    second = {c["claim"]: c for c in later}
    out = []
    for claim in sorted(set(first) | set(second)):
        a, b = first.get(claim), second.get(claim)
        if a is None or b is None or a["status"] != b["status"]:
            out.append(
                {
                    "claim": claim,
                    "status_earlier": a["status"] if a else None,
                    "as_of_earlier": a.get("as_of") if a else None,
                    "status_later": b["status"] if b else None,
                    "as_of_later": b.get("as_of") if b else None,
                }
            )
    return out


# ---- pinned loaders and table readers ----------------------------------------------------------------------------------------------------------------


def load_pinned(transport: Transport, pin: Pin) -> bytes:
    """Fetch one pinned file through the injected transport and check its size and sha256 against the pin; nothing is stored. Class D and unread-terms
    files are request-scoped: the caller must not persist the bytes."""
    if not pin.url:
        raise PinnedLoadError("the pin has no url")
    try:
        response = transport.send(make_request("GET", pin.url, headers={"accept": "*/*"}))
    except FixtureMissingError:
        raise PinnedLoadError("no fixture for the pinned url") from None
    if response.status != 200:
        raise PinnedLoadError(f"the pinned url answered status {response.status}")
    if len(response.body) != pin.size:
        raise PinnedLoadError("size differs from the pin")
    if sha256_hex(response.body) != pin.sha256:
        raise PinnedLoadError("sha256 differs from the pin")
    return response.body


def replay_for_pins(items: Sequence[tuple[Pin, bytes]]) -> ReplayTransport:
    """A replay transport serving SYNTHETIC bodies at the url of each pin (for tests and the worked example only)."""
    fixtures = []
    for index, (pin, body) in enumerate(items):
        request = make_request("GET", pin.url or "", headers={"accept": "*/*"})
        fixtures.append(
            Fixture(SYNTHETIC, f"SYNTHETIC_pinned_{index:02d}", "pinned_file", request, Response(200, (), body, "replay:SYNTHETIC"), {"synthetic": True})
        )
    return ReplayTransport(fixtures)


def is_parquet(data: bytes) -> bool:
    """True when the bytes start and end with the four-byte Parquet magic (format fact from memory: UNVERIFIED in this session)."""
    return len(data) >= 12 and data[:4] == b"PAR1" and data[-4:] == b"PAR1"


def read_parquet(data: bytes) -> list[dict[str, Any]]:
    """Rows of a Parquet file through a library imported on demand. Raises ParquetUnavailable when none is installed (the decoder is NOT BUILT here)."""
    if not is_parquet(data):
        raise PinnedLoadError("the bytes are not a Parquet file")
    try:
        import pyarrow.parquet as pq  # type: ignore[import-not-found]  # noqa: PLC0415
    except ImportError:
        raise ParquetUnavailable("no Parquet library is installed in this environment") from None
    return list(pq.read_table(io.BytesIO(data)).to_pylist())  # pragma: no cover - needs pyarrow


def read_jsonl(data: bytes) -> Iterator[dict[str, Any]]:
    """Rows of a JSON-lines file (the SYNTHETIC stand-in for an Open Targets bulk dataset)."""
    for number, line in enumerate(data.decode("utf-8").splitlines(), start=1):
        if line.strip():
            try:
                row = json.loads(line)
            except ValueError:
                raise PinnedLoadError(f"line {number} is not valid JSON") from None
            if not isinstance(row, dict):
                raise PinnedLoadError(f"line {number} is not an object")
            yield row


def read_table(data: bytes, fmt: str) -> list[dict[str, Any]]:
    """Rows of a pinned file by declared format: `jsonl`, `csv` (header line, strings) or `parquet`. Anything else is refused."""
    if fmt == "jsonl":
        return list(read_jsonl(data))
    if fmt == "csv":
        return [dict(r) for r in csv.DictReader(io.StringIO(data.decode("utf-8")))]
    if fmt == "parquet":
        return read_parquet(data)
    raise PinnedLoadError("format must be jsonl, csv or parquet")
