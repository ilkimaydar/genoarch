"""Tests for the content-addressed cache client: storing, verifying, quarantine, resume, offline replay and as-of fetching.

All payloads are SYNTHETIC byte strings; downloads come from in-memory fetchers or from ``httpx.MockTransport``.
"""

import hashlib
import os
import tempfile
from datetime import date
from pathlib import Path
from typing import Iterator, List, Optional

import genoarch_resources.cache as cache_module
import httpx
import pytest
from genoarch_resources import (
    CacheClient,
    CacheCorruptionError,
    CacheMissError,
    DownloadInterruptedError,
    FetchResponse,
    HashMismatchError,
    HttpFetcher,
    NetworkRefusedError,
    NoSnapshotError,
    OfflineMissError,
    Pin,
    PinNotFoundError,
    RangeNotSatisfiableError,
    ReleaseNotAllowedError,
    Resource,
    SizeMismatchError,
    Status,
    TransientFetchError,
    sha256_file,
)
from genoarch_resources.errors import AmbiguousReleaseError, FetchError
from genoarch_resources.models import EMPTY_SHA256
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

URL = "https://example.org/files/payload.bin"
PAYLOAD = b"SYNTHETIC payload: 0123456789 abcdefghij"
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()
SIZE = len(PAYLOAD)
SAME_LENGTH_OTHER = b"X" * SIZE


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stored_files(root: Path) -> List[Path]:
    objects = root / "objects"
    return sorted(p for p in objects.glob("*/*") if p.is_file()) if objects.is_dir() else []


def tmp_leftovers(root: Path) -> List[Path]:
    scratch = root / "tmp"
    return sorted(scratch.iterdir()) if scratch.is_dir() else []


def tamper(path: Path) -> None:
    os.chmod(path, 0o644)
    path.write_bytes(b"tampered")


# layout and digests


def test_object_path_uses_a_two_digit_fan_out(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    assert client.object_path(DIGEST) == tmp_path / "objects" / DIGEST[:2] / DIGEST


def test_object_path_is_case_insensitive(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    assert client.object_path(DIGEST.upper()) == client.object_path(DIGEST)


@pytest.mark.parametrize("bad", ["", "abc", "g" * 64, "a" * 63, "a" * 65, "../" + "a" * 61, DIGEST + "0", "0x" + DIGEST[2:]])
def test_a_malformed_digest_is_refused_everywhere(tmp_path: Path, bad: str) -> None:
    client = CacheClient(tmp_path)
    for call in (client.object_path, client.has, client.get, client.partial_size):
        with pytest.raises(ValueError, match="64 hexadecimal"):
            call(bad)


def test_a_digest_pasted_with_surrounding_whitespace_is_accepted(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    assert client.object_path(f"  {DIGEST}\n") == client.object_path(DIGEST)


def test_a_new_root_is_created_on_first_write(tmp_path: Path) -> None:
    root = tmp_path / "does" / "not" / "exist"
    CacheClient(root).put_bytes(PAYLOAD)
    assert stored_files(root)


def test_sha256_file_matches_hashlib_across_chunk_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cache_module, "_CHUNK", 7)
    path = tmp_path / "f.bin"
    for data in (b"", b"a", b"x" * 7, b"y" * 8, PAYLOAD * 5):
        path.write_bytes(data)
        assert sha256_file(path) == sha(data)


# storing and reading


def test_put_bytes_stores_under_the_digest_as_a_read_only_file(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    assert client.put_bytes(PAYLOAD) == DIGEST
    path = client.object_path(DIGEST)
    assert path.read_bytes() == PAYLOAD
    assert path.stat().st_mode & 0o777 == 0o444
    assert tmp_leftovers(tmp_path) == []


def test_put_bytes_twice_stores_one_object(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    assert client.put_bytes(PAYLOAD) == DIGEST
    assert len(stored_files(tmp_path)) == 1


def test_put_bytes_accepts_a_matching_expected_digest(tmp_path: Path) -> None:
    assert CacheClient(tmp_path).put_bytes(PAYLOAD, expected_sha256=DIGEST.upper()) == DIGEST


def test_put_bytes_refuses_a_wrong_expected_digest_and_stores_nothing(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    with pytest.raises(HashMismatchError) as info:
        client.put_bytes(PAYLOAD, expected_sha256=sha(b"other"))
    assert info.value.expected == sha(b"other")
    assert info.value.actual == DIGEST
    assert DIGEST in str(info.value) and sha(b"other") in str(info.value)
    assert stored_files(tmp_path) == []
    assert tmp_leftovers(tmp_path) == []


def test_put_bytes_replaces_a_corrupt_object_with_the_verified_bytes(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    client.put_bytes(PAYLOAD)
    assert client.get(DIGEST).read_bytes() == PAYLOAD


def test_put_file_stores_a_copy_and_leaves_the_source_alone(tmp_path: Path) -> None:
    source = tmp_path / "in.bin"
    source.write_bytes(PAYLOAD)
    client = CacheClient(tmp_path / "cache")
    assert client.put_file(source, expected_sha256=DIGEST) == DIGEST
    assert source.read_bytes() == PAYLOAD
    assert client.get(DIGEST).read_bytes() == PAYLOAD
    assert tmp_leftovers(tmp_path / "cache") == []


def test_put_file_twice_stores_one_object(tmp_path: Path) -> None:
    source = tmp_path / "in.bin"
    source.write_bytes(PAYLOAD)
    client = CacheClient(tmp_path / "cache")
    client.put_file(source)
    client.put_file(source)
    assert len(stored_files(tmp_path / "cache")) == 1


def test_put_file_refuses_a_wrong_expected_digest_and_names_the_source(tmp_path: Path) -> None:
    source = tmp_path / "in.bin"
    source.write_bytes(PAYLOAD)
    client = CacheClient(tmp_path / "cache")
    with pytest.raises(HashMismatchError) as info:
        client.put_file(source, expected_sha256=sha(b"other"))
    assert str(source) in info.value.where
    assert stored_files(tmp_path / "cache") == []


def test_put_file_refuses_a_source_that_changes_while_it_is_copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source.bin"
    source.write_bytes(PAYLOAD)
    real_copy = cache_module.shutil.copyfile

    def copy_then_corrupt(src: object, dst: object) -> object:
        real_copy(src, dst)  # type: ignore[arg-type]
        Path(str(dst)).write_bytes(b"changed during the copy")
        return dst

    monkeypatch.setattr(cache_module.shutil, "copyfile", copy_then_corrupt)
    client = CacheClient(tmp_path / "cache")
    with pytest.raises(HashMismatchError, match="the copy differs") as info:
        client.put_file(source)
    assert (info.value.expected, info.value.actual) == (DIGEST, sha(b"changed during the copy"))
    assert stored_files(tmp_path / "cache") == [] and tmp_leftovers(tmp_path / "cache") == []


def test_put_file_with_a_missing_source_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        CacheClient(tmp_path / "cache").put_file(tmp_path / "missing.bin")


def test_get_returns_the_verified_path(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    assert client.get(DIGEST) == client.object_path(DIGEST)


def test_get_of_a_missing_object_raises_a_lookup_error(tmp_path: Path) -> None:
    with pytest.raises(CacheMissError) as info:
        CacheClient(tmp_path).get(DIGEST)
    assert isinstance(info.value, LookupError)


def test_get_quarantines_a_corrupt_object_and_reports_both_digests(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    with pytest.raises(CacheCorruptionError) as info:
        client.get(DIGEST)
    assert info.value.expected == DIGEST
    assert info.value.actual == sha(b"tampered")
    moved = Path(info.value.path)
    assert moved.parent == tmp_path / "quarantine"
    assert moved.name == f"{sha(b'tampered')}.expected-{DIGEST[:12]}"
    assert moved.read_bytes() == b"tampered"
    assert not client.has(DIGEST)


def test_get_without_verification_returns_the_path_even_when_corrupt(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    assert client.get(DIGEST, verify=False).read_bytes() == b"tampered"


def test_has_only_looks_for_the_file(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    assert client.has(DIGEST) is False
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    assert client.has(DIGEST) is True


def test_verify_all_on_an_empty_cache(tmp_path: Path) -> None:
    assert CacheClient(tmp_path).verify_all() == []


def test_verify_all_lists_corrupt_objects_and_moves_nothing(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    other = client.put_bytes(b"another object")
    tamper(client.object_path(other))
    assert client.verify_all() == [other]
    assert client.object_path(other).is_file()
    assert not (tmp_path / "quarantine").exists()


# downloading


def test_fetch_downloads_verifies_and_stores(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    path = client.fetch(URL, DIGEST, size=SIZE)
    assert path == client.object_path(DIGEST)
    assert path.read_bytes() == PAYLOAD
    assert path.stat().st_mode & 0o777 == 0o444
    assert fetcher.calls == [(URL, 0)]
    assert fetcher.closed == 1
    assert client.partial_size(DIGEST) == 0
    assert tmp_leftovers(tmp_path) == []
    assert client.verify_all() == []


def test_fetch_without_a_pinned_size_still_verifies_the_digest(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD}, announce_total=False))
    assert client.fetch(URL, DIGEST).read_bytes() == PAYLOAD


def test_fetch_of_a_held_object_never_calls_the_fetcher(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    client.put_bytes(PAYLOAD)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == []


def test_a_second_fetch_comes_from_the_cache(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    first = client.fetch(URL, DIGEST)
    second = client.fetch(URL, DIGEST)
    assert first == second
    assert len(fetcher.calls) == 1


def test_fetch_checks_the_url_before_it_calls_the_fetcher(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({})
    with pytest.raises(ValueError):
        CacheClient(tmp_path, fetcher).fetch("ftp://example.org/x", DIGEST)
    assert fetcher.calls == []


def test_fetch_refuses_a_malformed_digest_before_anything_else(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    with pytest.raises(ValueError):
        CacheClient(tmp_path, fetcher).fetch(URL, "not-a-digest")
    assert fetcher.calls == []


def test_fetch_of_bytes_with_another_digest_is_refused_with_both_digests(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: SAME_LENGTH_OTHER})
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(HashMismatchError) as info:
        client.fetch(URL, DIGEST, size=SIZE, label="SYN-001 payload.bin")
    assert info.value.expected == DIGEST
    assert info.value.actual == sha(SAME_LENGTH_OTHER)
    assert "SYN-001 payload.bin" in str(info.value)
    assert DIGEST in str(info.value) and sha(SAME_LENGTH_OTHER) in str(info.value)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0


def test_a_refused_download_is_kept_in_quarantine_for_inspection(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: SAME_LENGTH_OTHER}))
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST, size=SIZE)
    (kept,) = (tmp_path / "quarantine").iterdir()
    assert kept.name == f"{sha(SAME_LENGTH_OTHER)}.expected-{DIGEST[:12]}"
    assert kept.read_bytes() == SAME_LENGTH_OTHER


def test_after_a_refused_download_the_right_bytes_can_still_be_fetched(tmp_path: Path, scripted: type) -> None:
    files = {URL: SAME_LENGTH_OTHER}
    client = CacheClient(tmp_path, scripted(files))
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST, size=SIZE)
    files[URL] = PAYLOAD
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert len(list((tmp_path / "quarantine").iterdir())) == 1


def test_a_verified_object_is_never_replaced_by_a_fetch_of_other_bytes(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: SAME_LENGTH_OTHER})
    client = CacheClient(tmp_path, fetcher)
    client.put_bytes(PAYLOAD)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == []


def test_a_corrupt_held_object_is_quarantined_and_fetched_again_when_online(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0)]
    (kept,) = (tmp_path / "quarantine").iterdir()
    assert kept.read_bytes() == b"tampered"


def test_a_file_name_in_a_pin_cannot_reach_outside_the_cache(tmp_path: Path, scripted: type) -> None:
    """The cache keys on the digest alone, so a hostile file name in a register never becomes a path."""
    client = CacheClient(tmp_path / "cache", scripted({URL: PAYLOAD}))
    path = client.fetch(URL, DIGEST, size=SIZE, label="../../outside.bin")
    assert (tmp_path / "cache") in path.parents
    assert not (tmp_path / "outside.bin").exists()


# size checks


def test_a_server_that_announces_another_size_is_refused_before_any_byte_is_stored(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD}, total_override=SIZE + 5))
    with pytest.raises(SizeMismatchError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert (info.value.expected, info.value.actual) == (SIZE, SIZE + 5)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0


def test_a_resume_whose_server_announces_another_size_deletes_the_partial_file(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert client.partial_size(DIGEST) == 10
    fetcher.break_at, fetcher.total_override = None, SIZE + 5
    with pytest.raises(SizeMismatchError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert (info.value.expected, info.value.actual) == (SIZE, SIZE + 5)
    assert client.partial_size(DIGEST) == 0 and stored_files(tmp_path) == []


def test_more_bytes_than_pinned_are_refused_and_the_partial_file_is_deleted(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD}, announce_total=False, extra=b"unexpected tail"))
    with pytest.raises(SizeMismatchError, match="more bytes than pinned"):
        client.fetch(URL, DIGEST, size=SIZE)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0


def test_extra_bytes_without_a_pinned_size_are_caught_by_the_digest(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD}, announce_total=False, extra=b"tail"))
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST)
    assert stored_files(tmp_path) == []


def test_a_short_stream_is_an_interrupted_download_and_keeps_its_partial_file(tmp_path: Path, scripted: type) -> None:
    files = {URL: PAYLOAD[:-6]}
    client = CacheClient(tmp_path, scripted(files, announce_total=False))
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == SIZE - 6
    assert client.partial_size(DIGEST) == SIZE - 6
    assert stored_files(tmp_path) == []
    files[URL] = PAYLOAD
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD


# interruption and resume


def test_an_interrupted_download_keeps_its_bytes_and_the_next_fetch_resumes(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == 10
    assert client.partial_size(DIGEST) == 10
    assert not client.has(DIGEST)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0), (URL, 10)]
    assert fetcher.closed == 2
    assert client.partial_size(DIGEST) == 0
    assert tmp_leftovers(tmp_path) == []


def test_the_interruption_error_chains_the_transport_error(tmp_path: Path, scripted: type) -> None:
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD}, break_at=5))
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST)
    assert isinstance(info.value.__cause__, TransientFetchError)
    assert "call fetch again to resume" in str(info.value)


def test_interrupted_at_the_very_start_leaves_an_empty_partial_and_resumes_from_zero(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=0)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == 0
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0), (URL, 0)]


def test_several_interruptions_in_a_row_still_end_in_the_verified_file(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    for point in (3, 11, 12, 30):
        fetcher.break_at = point
        with pytest.raises(DownloadInterruptedError):
            client.fetch(URL, DIGEST, size=SIZE)
        assert client.partial_size(DIGEST) == point
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert [offset for _, offset in fetcher.calls] == [0, 3, 11, 12, 30]


def test_a_server_that_ignores_the_range_restarts_the_file_from_zero(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10, ignore_range=True)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0), (URL, 10)]
    assert sha256_file(client.object_path(DIGEST)) == DIGEST


def test_a_server_that_starts_at_another_byte_is_refused_and_the_partial_file_stays(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError):
        client.fetch(URL, DIGEST, size=SIZE)
    fetcher.wrong_start = 3
    with pytest.raises(FetchError, match="starting at 3"):
        client.fetch(URL, DIGEST, size=SIZE)
    assert client.partial_size(DIGEST) == 10
    assert stored_files(tmp_path) == []


def test_a_416_on_resume_drops_the_stale_partial_file_and_starts_again(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10, reject_range=True)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0), (URL, 10), (URL, 0)]


def test_a_416_at_offset_zero_is_not_retried(tmp_path: Path) -> None:
    calls: List[int] = []

    def refusing(url: str, offset: int = 0) -> FetchResponse:
        calls.append(offset)
        raise RangeNotSatisfiableError("simulated 416")

    with pytest.raises(RangeNotSatisfiableError):
        CacheClient(tmp_path, refusing).fetch(URL, DIGEST)
    assert calls == [0]


def test_a_partial_file_longer_than_the_pinned_size_is_discarded(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    part = tmp_path / "partial" / f"{DIGEST}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"x" * (SIZE + 5))
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0)]


def test_a_complete_partial_file_is_finished_without_calling_the_fetcher(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    part = tmp_path / "partial" / f"{DIGEST}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(PAYLOAD)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == []


def test_a_complete_but_wrong_partial_file_is_quarantined_not_stored(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    part = tmp_path / "partial" / f"{DIGEST}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(SAME_LENGTH_OTHER)
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0
    assert fetcher.calls == []


def test_a_stale_partial_file_with_wrong_bytes_cannot_slip_through(tmp_path: Path, scripted: type) -> None:
    """Resuming onto bytes that belong to something else gives a wrong whole; the digest catches it and the next fetch starts clean."""
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher)
    part = tmp_path / "partial" / f"{DIGEST}.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"WRONG BYTES")
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0
    assert client.fetch(URL, DIGEST).read_bytes() == PAYLOAD
    assert [offset for _, offset in fetcher.calls] == [len(b"WRONG BYTES"), 0]


def test_a_fetcher_that_fails_before_any_byte_leaves_an_earlier_partial_file_alone(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD}, break_at=10)
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(DownloadInterruptedError):
        client.fetch(URL, DIGEST, size=SIZE)

    def unavailable(url: str, offset: int = 0) -> FetchResponse:
        raise TransientFetchError("HTTP 503 (simulated)")

    with pytest.raises(TransientFetchError):
        CacheClient(tmp_path, unavailable).fetch(URL, DIGEST, size=SIZE)
    assert client.partial_size(DIGEST) == 10


def test_a_refusal_such_as_not_found_is_a_plain_fetch_error_and_stores_nothing(tmp_path: Path) -> None:
    def missing(url: str, offset: int = 0) -> FetchResponse:
        raise FetchError("HTTP 404 (simulated)")

    with pytest.raises(FetchError, match="404") as info:
        CacheClient(tmp_path, missing).fetch(URL, DIGEST)
    assert not isinstance(info.value, TransientFetchError)
    assert stored_files(tmp_path) == []


def test_an_os_error_in_the_middle_of_a_transfer_is_an_interruption(tmp_path: Path) -> None:
    def flaky(url: str, offset: int = 0) -> FetchResponse:
        def chunks() -> Iterator[bytes]:
            yield PAYLOAD[:7]
            raise OSError("simulated disk or socket trouble")

        return FetchResponse(chunks=chunks(), start=offset, total_size=SIZE)

    client = CacheClient(tmp_path, flaky)
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == 7
    assert client.partial_size(DIGEST) == 7


def test_an_early_end_of_data_is_an_interruption(tmp_path: Path) -> None:
    def truncated(url: str, offset: int = 0) -> FetchResponse:
        def chunks() -> Iterator[bytes]:
            yield PAYLOAD[:9]
            raise EOFError("simulated")

        return FetchResponse(chunks=chunks(), start=offset, total_size=SIZE)

    with pytest.raises(DownloadInterruptedError) as info:
        CacheClient(tmp_path, truncated).fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == 9


def test_the_response_is_closed_even_when_the_download_fails(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: SAME_LENGTH_OTHER})
    with pytest.raises(HashMismatchError):
        CacheClient(tmp_path, fetcher).fetch(URL, DIGEST, size=SIZE)
    assert fetcher.closed == len(fetcher.calls) == 1


# offline mode


def test_offline_with_nothing_held_raises_replay_impossible_and_calls_nothing(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher, offline=True)
    with pytest.raises(OfflineMissError) as info:
        client.fetch(URL, DIGEST, size=SIZE, label="SYN-002 payload.bin")
    assert info.value.code == "REPLAY_IMPOSSIBLE"
    assert str(info.value).startswith("REPLAY_IMPOSSIBLE")
    assert "SYN-002 payload.bin" in str(info.value)
    assert DIGEST[:12] in str(info.value)
    assert fetcher.calls == []
    assert stored_files(tmp_path) == []


def test_offline_returns_a_held_object_and_still_does_not_call_the_fetcher(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    CacheClient(tmp_path).put_bytes(PAYLOAD)
    client = CacheClient(tmp_path, fetcher, offline=True)
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert fetcher.calls == []


def test_offline_does_not_resume_a_partial_file(tmp_path: Path, scripted: type) -> None:
    online = scripted({URL: PAYLOAD}, break_at=10)
    with pytest.raises(DownloadInterruptedError):
        CacheClient(tmp_path, online).fetch(URL, DIGEST, size=SIZE)
    fetcher = scripted({URL: PAYLOAD})
    offline = CacheClient(tmp_path, fetcher, offline=True)
    with pytest.raises(OfflineMissError):
        offline.fetch(URL, DIGEST, size=SIZE)
    assert fetcher.calls == []
    assert offline.partial_size(DIGEST) == 10


def test_offline_with_a_corrupt_object_reports_the_corruption_and_does_not_refetch(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    client = CacheClient(tmp_path, fetcher, offline=True)
    client.put_bytes(PAYLOAD)
    tamper(client.object_path(DIGEST))
    with pytest.raises(CacheCorruptionError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert fetcher.calls == []


def test_offline_replay_returns_the_same_file_after_an_online_fetch(tmp_path: Path, scripted: type) -> None:
    online = CacheClient(tmp_path, scripted({URL: PAYLOAD}))
    path = online.fetch(URL, DIGEST, size=SIZE)
    assert CacheClient(tmp_path, offline=True).fetch(URL, DIGEST, size=SIZE) == path


def test_offline_needs_no_url(tmp_path: Path) -> None:
    CacheClient(tmp_path).put_bytes(PAYLOAD)
    assert CacheClient(tmp_path, offline=True).fetch("", DIGEST).read_bytes() == PAYLOAD


# the default fetcher refuses


def test_the_default_client_refuses_to_download_and_creates_no_object(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    with pytest.raises(NetworkRefusedError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert stored_files(tmp_path) == []
    assert client.partial_size(DIGEST) == 0


def test_the_default_client_still_serves_held_objects_without_the_switch(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    assert client.fetch(URL, DIGEST).read_bytes() == PAYLOAD


# zero-size files


def test_an_empty_pinned_file_is_stored_without_a_download(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({})
    path = CacheClient(tmp_path, fetcher).fetch(URL, EMPTY_SHA256, size=0)
    assert path.read_bytes() == b""
    assert fetcher.calls == []


def test_an_empty_pinned_file_works_offline_too(tmp_path: Path) -> None:
    assert CacheClient(tmp_path, offline=True).fetch(URL, EMPTY_SHA256, size=0).read_bytes() == b""


def test_a_zero_size_pin_with_another_digest_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty file"):
        CacheClient(tmp_path).fetch(URL, DIGEST, size=0)


# pins, resources and as-of fetching


def pin_for(data: bytes, path: str = "payload.bin", url: Optional[str] = URL) -> Pin:
    return Pin(path=path, sha256=sha(data), size=len(data), url=url)


def test_fetch_pin_takes_the_url_from_the_pin(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({URL: PAYLOAD})
    path = CacheClient(tmp_path, fetcher).fetch_pin(pin_for(PAYLOAD))
    assert path.read_bytes() == PAYLOAD
    assert fetcher.calls == [(URL, 0)]


def test_fetch_pin_prefers_an_explicit_url(tmp_path: Path, scripted: type) -> None:
    mirror = "https://example.net/mirror/payload.bin"
    fetcher = scripted({mirror: PAYLOAD})
    CacheClient(tmp_path, fetcher).fetch_pin(pin_for(PAYLOAD), url=mirror)
    assert fetcher.calls == [(mirror, 0)]


def test_fetch_pin_without_any_url_says_so_and_calls_nothing(tmp_path: Path, scripted: type) -> None:
    fetcher = scripted({})
    with pytest.raises(FetchError, match="no URL is recorded for pin payload.bin"):
        CacheClient(tmp_path, fetcher).fetch_pin(pin_for(PAYLOAD, url=None))
    assert fetcher.calls == []


def test_fetch_pin_without_a_url_is_fine_when_the_object_is_held(tmp_path: Path) -> None:
    client = CacheClient(tmp_path)
    client.put_bytes(PAYLOAD)
    assert client.fetch_pin(pin_for(PAYLOAD, url=None)).read_bytes() == PAYLOAD


def test_fetch_pin_offline_without_a_url_reports_replay_impossible_and_names_the_file(tmp_path: Path) -> None:
    with pytest.raises(OfflineMissError, match="payload.bin"):
        CacheClient(tmp_path, offline=True).fetch_pin(pin_for(PAYLOAD, url=None))


def test_fetch_pin_checks_the_pinned_size(tmp_path: Path, scripted: type) -> None:
    wrong = Pin(path="payload.bin", sha256=DIGEST, size=SIZE + 1, url=URL)
    with pytest.raises(SizeMismatchError):
        CacheClient(tmp_path, scripted({URL: PAYLOAD})).fetch_pin(wrong)


def test_fetch_pin_handles_a_zero_size_pin_without_a_url(tmp_path: Path) -> None:
    pin = Pin(path="empty.txt", sha256=EMPTY_SHA256, size=0)
    assert CacheClient(tmp_path).fetch_pin(pin).read_bytes() == b""


def release(
    rid: str,
    data: bytes,
    released: Optional[date],
    status: Status = Status.VERIFIED_OPEN,
    series: str = "s",
    pin_path: str = "f.bin",
    pinned: bool = True,
) -> Resource:
    pins = (Pin(path=pin_path, sha256=sha(data), size=len(data), url=f"https://example.org/{rid}/{pin_path}"),) if pinned else ()
    return Resource(id=rid, name=f"SYNTHETIC release {rid}", series=series, release_date=released, status=status, pins=pins)


@pytest.fixture
def releases() -> List[Resource]:
    return [
        release("R-0", b"zero", None),
        release("R-1", b"one", date(2024, 1, 1)),
        release("R-2", b"two", date(2025, 3, 1)),
        release("R-3", b"three", date(2026, 6, 30), status=Status.CANDIDATE),
        release("R-4", b"four", date(2026, 12, 1), pinned=False),
    ]


def files_of(rows: List[Resource]) -> dict:
    data = {"R-0": b"zero", "R-1": b"one", "R-2": b"two", "R-3": b"three", "R-4": b"four"}
    return {row.pins[0].url: data[row.id] for row in rows if row.pins}


def test_fetch_asof_picks_the_newest_pinned_release_not_after_the_date(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    client = CacheClient(tmp_path, scripted(files_of(releases)))
    selection, path = client.fetch_asof(releases, date(2025, 6, 1), "f.bin")
    assert selection.resource.id == "R-2"
    assert selection.snapshot_gap_days == (date(2025, 6, 1) - date(2025, 3, 1)).days
    assert path.read_bytes() == b"two"


def test_fetch_asof_keeps_a_release_dated_on_the_day_under_on_or_before(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    client = CacheClient(tmp_path, scripted(files_of(releases)))
    selection, _ = client.fetch_asof(releases, date(2024, 1, 1), "f.bin")
    assert selection.resource.id == "R-1"


def test_fetch_asof_strictly_before_leaves_out_a_release_dated_on_the_day(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    client = CacheClient(tmp_path, scripted(files_of(releases)))
    with pytest.raises(NoSnapshotError) as info:
        client.fetch_asof(releases, date(2024, 1, 1), "f.bin", "strictly_before")
    assert info.value.code == "ASOF_NO_SNAPSHOT"
    assert "2024-01-01" in str(info.value)


def test_fetch_asof_before_every_release_substitutes_nothing(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    fetcher = scripted(files_of(releases))
    with pytest.raises(NoSnapshotError, match="ASOF_NO_SNAPSHOT"):
        CacheClient(tmp_path, fetcher).fetch_asof(releases, date(2020, 1, 1), "f.bin")
    assert fetcher.calls == []


def test_fetch_asof_ignores_undated_and_unpinned_releases(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    client = CacheClient(tmp_path, scripted(files_of(releases)))
    selection, _ = client.fetch_asof([releases[0], releases[4]] + releases[1:2], date(2030, 1, 1), "f.bin")
    assert selection.resource.id == "R-1"


def test_fetch_asof_refuses_an_unverified_newest_release_instead_of_using_an_older_one(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    fetcher = scripted(files_of(releases))
    client = CacheClient(tmp_path, fetcher)
    with pytest.raises(ReleaseNotAllowedError, match="R-3"):
        client.fetch_asof(releases, date(2026, 12, 31), "f.bin")
    assert fetcher.calls == []
    assert stored_files(tmp_path) == []


def test_fetch_asof_can_be_told_to_accept_more_statuses(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    client = CacheClient(tmp_path, scripted(files_of(releases)))
    selection, path = client.fetch_asof(releases, date(2026, 12, 31), "f.bin", allowed_status=[Status.VERIFIED_OPEN, Status.CANDIDATE])
    assert selection.resource.id == "R-3"
    assert path.read_bytes() == b"three"


@pytest.mark.parametrize("status", [Status.REJECTED, Status.RESTRICTED_OWNER_ACTION, Status.CANDIDATE])
def test_fetch_asof_default_allows_only_verified_open_rows(tmp_path: Path, scripted: type, status: Status) -> None:
    rows = [release("R-9", b"nine", date(2025, 1, 1), status=status)]
    with pytest.raises(ReleaseNotAllowedError):
        CacheClient(tmp_path, scripted({})).fetch_asof(rows, date(2025, 6, 1), "f.bin")


def test_fetch_asof_with_no_allowed_status_refuses_everything(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    with pytest.raises(ReleaseNotAllowedError, match="none"):
        CacheClient(tmp_path, scripted(files_of(releases))).fetch_asof(releases, date(2025, 6, 1), "f.bin", allowed_status=[])


def test_fetch_asof_with_an_unknown_file_path_raises_pin_not_found(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    with pytest.raises(PinNotFoundError, match="R-2"):
        CacheClient(tmp_path, scripted(files_of(releases))).fetch_asof(releases, date(2025, 6, 1), "other.bin")


def test_fetch_asof_with_two_releases_on_the_newest_date_refuses_to_guess(tmp_path: Path, scripted: type) -> None:
    rows = [release("R-5", b"five", date(2025, 1, 1)), release("R-6", b"six", date(2025, 1, 1))]
    with pytest.raises(AmbiguousReleaseError):
        CacheClient(tmp_path, scripted({})).fetch_asof(rows, date(2025, 6, 1), "f.bin")


def test_fetch_asof_rejects_an_unknown_rule(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    with pytest.raises(ValueError, match="on_or_before"):
        CacheClient(tmp_path, scripted({})).fetch_asof(releases, date(2025, 6, 1), "f.bin", "whenever")


def test_fetch_asof_offline_replays_a_held_file_and_refuses_a_missing_one(tmp_path: Path, scripted: type, releases: List[Resource]) -> None:
    online = CacheClient(tmp_path, scripted(files_of(releases)))
    _, path = online.fetch_asof(releases, date(2025, 6, 1), "f.bin")
    offline = CacheClient(tmp_path, offline=True)
    assert offline.fetch_asof(releases, date(2025, 6, 1), "f.bin")[1] == path
    with pytest.raises(OfflineMissError, match="REPLAY_IMPOSSIBLE"):
        offline.fetch_asof(releases, date(2024, 6, 1), "f.bin")


def test_fetch_resource_fetches_every_pinned_file(tmp_path: Path, scripted: type) -> None:
    other = b"second file"
    row = Resource(
        id="R-7",
        name="SYNTHETIC two files",
        pins=(pin_for(PAYLOAD), pin_for(other, path="sub/other.bin", url="https://example.org/files/other.bin")),
    )
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD, "https://example.org/files/other.bin": other}))
    paths = client.fetch_resource(row)
    assert sorted(paths) == ["payload.bin", "sub/other.bin"]
    assert paths["sub/other.bin"].read_bytes() == other


def test_fetch_resource_without_pins_raises(tmp_path: Path) -> None:
    with pytest.raises(PinNotFoundError, match="R-8"):
        CacheClient(tmp_path).fetch_resource(Resource(id="R-8", name="SYNTHETIC unpinned"))


def test_fetch_resource_stops_at_the_first_bad_file_and_keeps_the_good_ones(tmp_path: Path, scripted: type) -> None:
    bad_url = "https://example.org/files/bad.bin"
    wanted = b"never served"
    row = Resource(id="R-9", name="SYNTHETIC mixed", pins=(pin_for(PAYLOAD), Pin(path="bad.bin", sha256=sha(wanted), size=len(wanted), url=bad_url)))
    client = CacheClient(tmp_path, scripted({URL: PAYLOAD, bad_url: b"XXXX XXXXXXX"}))
    with pytest.raises(HashMismatchError):
        client.fetch_resource(row)
    assert client.has(DIGEST)
    assert len(stored_files(tmp_path)) == 1


# HTTP end to end (mock transport only)


class DropsAfter(httpx.SyncByteStream):
    """A SYNTHETIC response body that sends ``first`` and then fails like a dropped connection."""

    def __init__(self, first: bytes) -> None:
        self.first = first

    def __iter__(self) -> Iterator[bytes]:
        yield self.first
        raise httpx.ReadError("simulated drop")


def test_resuming_over_http_sends_a_range_request_and_ends_in_the_verified_file(tmp_path: Path) -> None:
    ranges: List[Optional[str]] = []

    def server(request: httpx.Request) -> httpx.Response:
        wanted = request.headers.get("range")
        ranges.append(wanted)
        if wanted is None:
            return httpx.Response(200, headers={"Content-Length": str(SIZE)}, stream=DropsAfter(PAYLOAD[:10]))
        start = int(wanted.split("=")[1].rstrip("-"))
        headers = {"Content-Range": f"bytes {start}-{SIZE - 1}/{SIZE}"}
        return httpx.Response(206, headers=headers, stream=httpx.ByteStream(PAYLOAD[start:]))

    client = CacheClient(tmp_path, HttpFetcher(transport=httpx.MockTransport(server)))
    with pytest.raises(DownloadInterruptedError) as info:
        client.fetch(URL, DIGEST, size=SIZE)
    assert info.value.bytes_so_far == 10
    assert client.fetch(URL, DIGEST, size=SIZE).read_bytes() == PAYLOAD
    assert ranges == [None, "bytes=10-"]


def test_a_gzip_encoded_answer_is_never_stored(tmp_path: Path) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Encoding": "gzip"}, stream=httpx.ByteStream(PAYLOAD))

    with pytest.raises(FetchError, match="Content-Encoding"):
        CacheClient(tmp_path, HttpFetcher(transport=httpx.MockTransport(server))).fetch(URL, DIGEST, size=SIZE)
    assert stored_files(tmp_path) == []


def test_a_server_that_returns_other_bytes_over_http_is_refused(tmp_path: Path) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=httpx.ByteStream(SAME_LENGTH_OTHER))

    client = CacheClient(tmp_path, HttpFetcher(transport=httpx.MockTransport(server)))
    with pytest.raises(HashMismatchError):
        client.fetch(URL, DIGEST, size=SIZE)
    assert stored_files(tmp_path) == []


# properties


@given(st.binary(max_size=300))
@settings(max_examples=60, deadline=None)
def test_property_stored_bytes_come_back_under_their_digest(data: bytes) -> None:
    with tempfile.TemporaryDirectory() as folder:
        client = CacheClient(folder)
        digest = client.put_bytes(data)
        assert digest == sha(data)
        assert client.get(digest).read_bytes() == data
        assert client.verify_all() == []


@given(st.binary(min_size=1, max_size=200), st.data())
@settings(max_examples=60, deadline=None)
def test_property_any_single_byte_change_to_a_stored_object_is_detected(data: bytes, draw: st.DataObject) -> None:
    index = draw.draw(st.integers(min_value=0, max_value=len(data) - 1))
    flip = draw.draw(st.integers(min_value=1, max_value=255))
    with tempfile.TemporaryDirectory() as folder:
        client = CacheClient(folder)
        digest = client.put_bytes(data)
        changed = bytearray(data)
        changed[index] ^= flip
        path = client.object_path(digest)
        os.chmod(path, 0o644)
        path.write_bytes(bytes(changed))
        assert client.verify_all() == [digest]
        with pytest.raises(CacheCorruptionError):
            client.get(digest)


@given(st.binary(min_size=1, max_size=200), st.integers(min_value=1, max_value=23), st.lists(st.integers(min_value=0, max_value=220), max_size=5))
@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_any_pattern_of_interruptions_ends_in_the_verified_file(scripted: type, data: bytes, chunk: int, breaks: List[int]) -> None:
    digest = sha(data)
    fetcher = scripted({URL: data}, chunk_size=chunk)
    with tempfile.TemporaryDirectory() as folder:
        client = CacheClient(folder, fetcher)
        for point in breaks:
            fetcher.break_at = point
            try:
                client.fetch(URL, digest, size=len(data))
            except DownloadInterruptedError as error:
                assert error.bytes_so_far == client.partial_size(digest)
        fetcher.break_at = None
        assert client.fetch(URL, digest, size=len(data)).read_bytes() == data
        offsets = [offset for _, offset in fetcher.calls]
        assert offsets == sorted(offsets)
        assert client.verify_all() == []
        assert client.partial_size(digest) == 0
        assert tmp_leftovers(Path(folder)) == []
        assert fetcher.closed == len(fetcher.calls)


@given(st.binary(min_size=1, max_size=120), st.integers(min_value=0, max_value=119), st.integers(min_value=1, max_value=255))
@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_bytes_that_differ_from_the_pin_are_never_stored(scripted: type, data: bytes, index: int, flip: int) -> None:
    index %= len(data)
    served = bytearray(data)
    served[index] ^= flip
    with tempfile.TemporaryDirectory() as folder:
        client = CacheClient(folder, scripted({URL: bytes(served)}))
        with pytest.raises(HashMismatchError) as info:
            client.fetch(URL, sha(data), size=len(data))
        assert info.value.expected == sha(data) and info.value.actual == sha(bytes(served))
        assert stored_files(Path(folder)) == []
