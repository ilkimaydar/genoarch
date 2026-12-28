"""Offline demonstration of genoarch_resources on SYNTHETIC data: no network, no real resources, nothing written outside a temp folder.

Run from the package folder:  python examples/offline_demo.py
It loads the 10-row SYNTHETIC register, picks releases as of a date, lists licence conflicts for a stage, lists what waits for a person,
and fetches a pinned file through the content-addressed cache with an in-memory fetcher (including a resumed download, an offline
replay and a refused download whose bytes do not match the pin).
"""

import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from genoarch_resources import (  # noqa: E402
    CacheClient,
    Cost,
    DownloadInterruptedError,
    FetchResponse,
    HashMismatchError,
    IntendedUse,
    OfflineMissError,
    Register,
    ReleaseNotAllowedError,
    TransientFetchError,
    resource,
    resources_of,
)


def payload(resource_id: str) -> bytes:
    """The SYNTHETIC bytes whose digests are pinned in the example register."""
    return f"SYNTHETIC file for {resource_id}\n".encode()


class MemoryFetcher:
    """A fetcher that serves bytes from a dict and can break a transfer once, to show resuming. It counts its calls."""

    def __init__(self, files: Dict[str, bytes], break_after: int = 0) -> None:
        self.files = files
        self.break_after = break_after
        self.calls: List[int] = []

    def __call__(self, url: str, offset: int = 0) -> FetchResponse:
        self.calls.append(offset)
        data = self.files[url]
        body = data[offset:]
        half = max(1, len(body) // 2)

        def chunks():
            yield body[:half]
            if self.break_after:
                self.break_after = 0
                raise TransientFetchError("simulated break in the transfer")
            yield body[half:]

        return FetchResponse(chunks=chunks(), start=offset, total_size=len(data))


@resource("SYN-002", "SYN-005")
def annotate_variants() -> str:
    """A stage that declares the register rows it uses."""
    return "annotated"


def main() -> None:
    register = Register.from_files([HERE / "SYNTHETIC_register_10.tsv"])
    print(f"rows loaded: {len(register)}")

    asof = date(2026, 12, 31)
    print("free, commercial-use rows, newest release as of", asof.isoformat())
    for row in register.select(asof=asof, max_cost=Cost.FREE, commercial=True):
        print(f"  {row.id} {row.name} released {row.release_date}")
    print("with unverified rows included, the newest release is chosen first and nothing older replaces it:")
    for row in register.select(asof=asof, commercial=True, include_unverified=True, series="syn-freq"):
        print(f"  {row.id} {row.status}")

    stage = list(resources_of(annotate_variants)) + ["SYN-006", "SYN-008", "SYN-099"]
    print("conflicts for a charging service that uses", ", ".join(stage))
    for item in register.licence_conflicts(stage, IntendedUse.COMMERCIAL_SERVICE):
        print(f"  {item.severity} {item.resource_id} {item.code}")

    print("rows that wait for a person (this code accepts no terms):")
    for action in register.owner_actions():
        print(f"  {action.resource_id} {action.kind}")

    release = register.require("SYN-002")
    pin = release.pins[0]
    url = pin.url
    assert url is not None  # the example register records a download URL with each pin
    with tempfile.TemporaryDirectory() as folder:
        fetcher = MemoryFetcher({url: payload("SYN-002")}, break_after=1)
        client = CacheClient(Path(folder) / "cache", fetcher)
        try:
            client.fetch_pin(pin)
        except DownloadInterruptedError as exc:
            print(f"interrupted after {exc.bytes_so_far} bytes; the partial file is kept")
        path = client.fetch_pin(pin)
        print(f"resumed from offset {fetcher.calls[-1]}; stored {path.name[:12]} verified")
        client.fetch_pin(pin)
        print(f"fetcher calls so far: {len(fetcher.calls)} (the second fetch came from the cache)")

        series = register.releases("syn-freq")
        selection, held = client.fetch_asof(series, date(2025, 6, 1), "freq.tsv")
        print(f"as of 2025-06-01 the pinned release is {selection.resource.id}, {selection.snapshot_gap_days} days older; same file: {held == path}")
        try:
            client.fetch_asof(series, date(2026, 12, 31), "freq.tsv")
        except ReleaseNotAllowedError:
            print("as of 2026-12-31 the newest release is unverified, so nothing was fetched and no older one was substituted")

        offline = CacheClient(Path(folder) / "cache", offline=True)
        print("offline replay returns the same file:", offline.fetch_pin(pin) == path)
        try:
            CacheClient(Path(folder) / "empty", offline=True).fetch_pin(pin)
        except OfflineMissError as exc:
            print("offline with nothing held:", exc.code)

        tampered = MemoryFetcher({url: payload("SYN-999")})  # same length, different bytes
        try:
            CacheClient(Path(folder) / "other", tampered).fetch_pin(pin)
        except HashMismatchError as exc:
            print("download refused, the pin and the received digest differ:", exc.expected != exc.actual)


if __name__ == "__main__":
    main()
