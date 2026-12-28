"""Shared fixtures for the genoarch_resources tests.

Every test runs with a network guard: opening a socket or resolving a name fails the test, so no test can reach a network.
All sample data in this folder is SYNTHETIC (invented for the tests); none is read from a real service.
"""

import os
import socket
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence

import pytest
from genoarch_resources import FetchResponse, RangeNotSatisfiableError, Resource, TransientFetchError

PACKAGE_DIR = Path(__file__).resolve().parent.parent
PLAN_DIR_VARIABLE = "GENOARCH_PLAN_DIR"

DS_HEADER = [
    "dataset_id",
    "name",
    "provider",
    "release_or_version",
    "what_it_is",
    "stage_fed",
    "used_by",
    "size",
    "licence",
    "licence_class",
    "cost",
    "commercial_use",
    "redistribution",
    "access_route",
    "landing_url",
    "licence_evidence_url",
    "evidence_note",
    "reachable_from_shell",
    "reachable_via",
    "dated_releases",
    "known_issues",
    "status",
    "verified_on",
    "verified_by",
]


def _refuse(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("a test tried to open a network connection")


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that opens a socket or resolves a host name, and make sure the network switch is off."""
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
    monkeypatch.delenv("GENOARCH_ALLOW_NETWORK", raising=False)


@pytest.fixture
def package_dir() -> Path:
    return PACKAGE_DIR


@pytest.fixture
def example_path() -> Path:
    """The 10-row SYNTHETIC register shipped with the package."""
    return PACKAGE_DIR / "examples" / "SYNTHETIC_register_10.tsv"


@pytest.fixture
def seed_paths() -> List[Path]:
    return sorted((PACKAGE_DIR / "seed").glob("*.tsv"))


@pytest.fixture
def plan_dir() -> Path:
    """The plan folder with the real licence and dataset registers, taken from GENOARCH_PLAN_DIR; no machine path is built in.

    The test is skipped, with one sentence that names the folder it expects, when the variable is unset or does not name a folder.
    """
    value = os.environ.get(PLAN_DIR_VARIABLE)
    if not value:
        pytest.skip("GENOARCH_PLAN_DIR is not set; set it to the plan folder (the one that holds licences/ and datasets/) to check the real registers")
    path = Path(value)
    if not path.is_dir():
        pytest.skip("GENOARCH_PLAN_DIR does not name an existing folder; it must be the plan folder that holds licences/ and datasets/")
    return path


@pytest.fixture
def make_resource() -> Callable[..., Resource]:
    """Build a valid ``Resource`` with SYNTHETIC defaults; keyword arguments override fields."""

    def build(**fields: object) -> Resource:
        base: Dict[str, object] = {"id": "T-1", "name": "SYNTHETIC test resource"}
        base.update(fields)
        return Resource(**base)  # type: ignore[arg-type]

    return build


class DsTable:
    """Helper that writes SYNTHETIC dataset-register files in the layout of the datasets brief."""

    header = DS_HEADER

    def row(self, **fields: str) -> List[str]:
        defaults = {
            "dataset_id": "T-001",
            "name": "SYNTHETIC set",
            "provider": "SYNTHETIC provider",
            "release_or_version": "v1",
            "what_it_is": "Invented row for tests.",
            "licence": "CC-BY-4.0",
            "licence_class": "OPEN_CC_BY",
            "cost": "FREE",
            "commercial_use": "YES",
            "redistribution": "YES_ATTRIBUTION",
            "access_route": "download",
            "landing_url": "https://example.org/set",
            "licence_evidence_url": "https://example.org/set/licence",
            "evidence_note": "Invented.",
            "reachable_from_shell": "NO",
            "reachable_via": "HF_HUB",
            "dated_releases": "UNKNOWN",
            "status": "VERIFIED_OPEN",
            "verified_on": "2026-12-23",
            "verified_by": "SYNTHETIC",
        }
        defaults.update(fields)
        return [defaults.get(column, "") for column in self.header]

    def write(self, path: Path, rows: Sequence[Sequence[str]], header: Optional[Sequence[str]] = None, newline: str = "\n") -> Path:
        lines = ["\t".join(header or self.header)] + ["\t".join(row) for row in rows]
        path.write_bytes((newline.join(lines) + newline).encode("utf-8"))
        return path


@pytest.fixture
def ds_table() -> DsTable:
    return DsTable()


@pytest.fixture
def write_tsv(tmp_path: Path) -> Callable[..., Path]:
    """Write a TSV file from a header and rows (lists of cells) and return its path."""

    def write(name: str, header: Sequence[str], rows: Sequence[Sequence[str]]) -> Path:
        path = tmp_path / name
        path.write_text("\n".join("\t".join(r) for r in [list(header)] + [list(r) for r in rows]) + "\n", encoding="utf-8")
        return path

    return write


class ScriptedFetcher:
    """A SYNTHETIC fetcher that serves bytes from a dict and can misbehave in the ways a download can. It counts its calls.

    ``break_at`` stops the transfer once at that absolute byte position; ``ignore_range`` answers a resume request with the whole file;
    ``wrong_start`` claims a different start offset; ``reject_range`` answers any resume request with HTTP 416;
    ``total_override`` announces a different total size; ``extra`` appends bytes after the real content.
    """

    def __init__(
        self,
        files: Dict[str, bytes],
        *,
        chunk_size: int = 4,
        break_at: Optional[int] = None,
        ignore_range: bool = False,
        wrong_start: Optional[int] = None,
        reject_range: bool = False,
        total_override: Optional[int] = None,
        announce_total: bool = True,
        extra: bytes = b"",
    ) -> None:
        self.files = files
        self.chunk_size = chunk_size
        self.break_at = break_at
        self.ignore_range = ignore_range
        self.wrong_start = wrong_start
        self.reject_range = reject_range
        self.total_override = total_override
        self.announce_total = announce_total
        self.extra = extra
        self.calls: List[tuple] = []
        self.closed = 0

    def _close(self) -> None:
        self.closed += 1

    def __call__(self, url: str, offset: int = 0) -> FetchResponse:
        self.calls.append((url, offset))
        data = self.files[url]
        if self.reject_range and offset > 0:
            raise RangeNotSatisfiableError("simulated HTTP 416")
        start = 0 if self.ignore_range else offset
        if self.wrong_start is not None:
            start = self.wrong_start
        body = data[start:] + self.extra

        def chunks() -> Iterator[bytes]:
            position = start
            for i in range(0, len(body), self.chunk_size):
                piece = body[i : i + self.chunk_size]
                if self.break_at is not None and position + len(piece) > self.break_at:
                    keep = max(0, self.break_at - position)
                    self.break_at = None
                    if keep:
                        yield piece[:keep]
                    raise TransientFetchError("simulated break in the transfer")
                position += len(piece)
                yield piece

        total = len(data) if self.total_override is None else self.total_override
        return FetchResponse(chunks=chunks(), start=start, total_size=total if self.announce_total else None, close=self._close)


@pytest.fixture
def scripted() -> type:
    """The ``ScriptedFetcher`` class."""
    return ScriptedFetcher


L02A_HEADER = [
    "id",
    "resource",
    "component",
    "primary_url",
    "other_urls_read",
    "date_read",
    "page_copy_or_update_date",
    "evidence_grade",
    "licence_or_terms",
    "quote_max14words",
    "commercial_use",
    "derived_data_obligation",
    "paid_service_use",
    "api_terms_rate_limits",
    "verdict",
    "a4_statement",
    "a4_comparison",
    "stage_spec_statement",
    "stage_comparison",
    "notes",
]
L02B_HEADER = [
    "id",
    "item",
    "component",
    "url_read",
    "read_method",
    "date_read",
    "page_copy_date",
    "quote",
    "quote_from",
    "licence_name",
    "hosted_or_self_hosted",
    "weights_available",
    "commercial_use",
    "output_restrictions",
    "third_party_account_use",
    "verdict",
    "plan_comparison",
    "notes",
]


class LicenceTable:
    """Writes SYNTHETIC files in the layout of L02A or L02B, with defaults for every column."""

    def __init__(self, header: Sequence[str], defaults: Dict[str, str]) -> None:
        self.header = list(header)
        self.defaults = defaults

    def row(self, **fields: str) -> List[str]:
        values = dict(self.defaults)
        values.update(fields)
        return [values.get(column, "") for column in self.header]

    def write(self, path: Path, rows: Sequence[Sequence[str]]) -> Path:
        path.write_text("\n".join("\t".join(r) for r in [self.header] + [list(r) for r in rows]) + "\n", encoding="utf-8")
        return path


@pytest.fixture
def l02a_table() -> LicenceTable:
    return LicenceTable(
        L02A_HEADER,
        {
            "id": "L02A-01",
            "resource": "SYNTHETIC data set",
            "component": "files",
            "primary_url": "https://example.org/terms",
            "date_read": "2026-12-23",
            "evidence_grade": "A",
            "licence_or_terms": "CC BY 4.0",
            "commercial_use": "YES",
            "derived_data_obligation": "ATTRIBUTION",
            "verdict": "ATTRIBUTION",
            "notes": "Invented row for tests.",
        },
    )


@pytest.fixture
def l02b_table() -> LicenceTable:
    return LicenceTable(
        L02B_HEADER,
        {
            "id": "L02B-090",
            "item": "SYNTHETIC model",
            "component": "weights",
            "url_read": "https://example.org/model",
            "date_read": "2026-12-23",
            "licence_name": "MIT",
            "hosted_or_self_hosted": "self-hosted",
            "weights_available": "yes",
            "commercial_use": "yes (MIT)",
            "verdict": "OPEN",
            "notes": "Invented row for tests.",
        },
    )
