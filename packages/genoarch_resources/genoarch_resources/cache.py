"""A content-addressed cache: files are stored under their sha256 and verified when written and when read.

Layout under ``root``::

    objects/<first two hex digits>/<sha256>    stored files, mode 0444, name = digest of the content
    partial/<sha256>.part                      a download in progress, resumed by the next fetch
    quarantine/<digest>.expected-<12 digits>   bytes that did not match their pin, kept for inspection
    tmp/                                       scratch space for atomic writes

Rules (SF5 section 7): bytes that hash to anything but the pin are never stored under the pin and never overwrite a verified
object; both digests are reported. Offline mode never calls the fetcher: a missing object is ``REPLAY_IMPOSSIBLE``, and nothing
is substituted. There is no cross-process locking: two processes fetching the same digest at once waste work but cannot store
wrong bytes, because the final move is atomic and the content is checked before it.
"""

import hashlib
import os
import shutil
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple, Union

from .asof import ON_OR_BEFORE, Selection, select_release
from .enums import Status
from .errors import (
    CacheCorruptionError,
    CacheMissError,
    DownloadInterruptedError,
    FetchError,
    HashMismatchError,
    OfflineMissError,
    PinNotFoundError,
    RangeNotSatisfiableError,
    ReleaseNotAllowedError,
    SizeMismatchError,
    TransientFetchError,
)
from .fetch import Fetcher, FetchResponse, HttpFetcher
from .models import EMPTY_SHA256, Pin, Resource, check_url

PathLike = Union[str, Path]
_CHUNK = 1 << 20


def sha256_file(path: PathLike) -> str:
    """Hex sha256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _check_digest(value: str) -> str:
    lowered = value.strip().lower()
    if len(lowered) != 64 or any(ch not in "0123456789abcdef" for ch in lowered):
        raise ValueError("sha256 must be 64 hexadecimal characters")
    return lowered


class CacheClient:
    """Store, verify and fetch files by sha256.

    ``fetcher`` is called as ``fetcher(url, offset)``; the default is ``HttpFetcher()``, which refuses unless
    ``GENOARCH_ALLOW_NETWORK=1``. With ``offline=True`` the fetcher is never called.
    """

    def __init__(self, root: PathLike, fetcher: Optional[Fetcher] = None, *, offline: bool = False) -> None:
        self.root = Path(root)
        self.offline = offline
        self._fetcher: Fetcher = fetcher if fetcher is not None else HttpFetcher()

    # paths

    def object_path(self, sha256: str) -> Path:
        """Where the object with this digest lives (whether or not it exists)."""
        digest = _check_digest(sha256)
        return self.root / "objects" / digest[:2] / digest

    def _partial_path(self, digest: str) -> Path:
        return self.root / "partial" / f"{digest}.part"

    def partial_size(self, sha256: str) -> int:
        """Bytes of an interrupted download held for this digest (0 when none)."""
        path = self._partial_path(_check_digest(sha256))
        return path.stat().st_size if path.exists() else 0

    # storing

    def has(self, sha256: str) -> bool:
        """True when an object with this name exists. Does not read it; ``get`` verifies."""
        return self.object_path(sha256).is_file()

    def get(self, sha256: str, *, verify: bool = True) -> Path:
        """The path of a stored object, after checking that it still hashes to its name.

        A corrupt object is moved to ``quarantine/`` and ``CacheCorruptionError`` is raised. A missing one raises ``CacheMissError``.
        """
        digest = _check_digest(sha256)
        path = self.object_path(digest)
        if not path.is_file():
            raise CacheMissError(f"no object {digest} in the cache at {self.root}")
        if verify:
            actual = sha256_file(path)
            if actual != digest:
                moved = self._quarantine(path, actual, digest)
                raise CacheCorruptionError(digest, actual, str(moved))
        return path

    def put_bytes(self, data: bytes, *, expected_sha256: Optional[str] = None) -> str:
        """Store bytes and return their digest. With ``expected_sha256`` a different digest raises ``HashMismatchError`` and stores nothing."""
        actual = hashlib.sha256(data).hexdigest()
        if expected_sha256 is not None:
            expected = _check_digest(expected_sha256)
            if actual != expected:
                raise HashMismatchError(expected, actual, "the bytes given to put_bytes")
        dest = self.object_path(actual)
        if dest.is_file() and sha256_file(dest) == actual:
            return actual
        tmp = self._tmp_path(actual)
        tmp.write_bytes(data)
        self._install(tmp, dest)
        return actual

    def put_file(self, source: PathLike, *, expected_sha256: Optional[str] = None) -> str:
        """Store a copy of a file and return its digest, with the same checks as ``put_bytes``."""
        actual = sha256_file(source)
        if expected_sha256 is not None:
            expected = _check_digest(expected_sha256)
            if actual != expected:
                raise HashMismatchError(expected, actual, str(source))
        dest = self.object_path(actual)
        if dest.is_file() and sha256_file(dest) == actual:
            return actual
        tmp = self._tmp_path(actual)
        shutil.copyfile(source, tmp)
        copied = sha256_file(tmp)
        if copied != actual:  # the source changed, or the copy failed, while the file was being stored
            tmp.unlink()
            raise HashMismatchError(actual, copied, f"{source} (the copy differs from the file that was hashed)")
        self._install(tmp, dest)
        return actual

    def verify_all(self) -> List[str]:
        """Digests of stored objects that no longer hash to their name (nothing is moved or deleted)."""
        bad: List[str] = []
        objects = self.root / "objects"
        if not objects.is_dir():
            return bad
        for path in sorted(objects.glob("*/*")):
            if path.is_file() and sha256_file(path) != path.name:
                bad.append(path.name)
        return bad

    # fetching

    def fetch(self, url: str, sha256: str, *, size: Optional[int] = None, label: Optional[str] = None) -> Path:
        """Return the verified object for ``sha256``, downloading it from ``url`` when it is not held and the cache is online.

        A held object is verified and returned without calling the fetcher. An interrupted download keeps its partial file and the
        next call resumes it. A download whose digest differs from ``sha256`` is quarantined and raises ``HashMismatchError``.
        """
        digest = _check_digest(sha256)
        name = label or f"{digest[:12]}"
        if size == 0:
            if digest != EMPTY_SHA256:
                raise ValueError("a pinned size of 0 needs the digest of the empty file")
            self.put_bytes(b"")
            return self.get(digest)
        if self.has(digest):
            try:
                return self.get(digest)
            except CacheCorruptionError:
                if self.offline:
                    raise
        if self.offline:
            raise OfflineMissError(digest, name)
        return self._download(url, digest, size, name)

    def fetch_pin(self, pin: Pin, *, url: Optional[str] = None, label: Optional[str] = None) -> Path:
        """``fetch`` for one pin; the URL comes from the argument or from the pin."""
        target = url or pin.url
        if target is None and not (self.offline or self.has(pin.sha256) or pin.size == 0):
            raise FetchError(f"no URL is recorded for pin {pin.path}; pass url=")
        return self.fetch(target or "", pin.sha256, size=pin.size, label=label or pin.path)

    def fetch_resource(self, resource: Resource) -> Dict[str, Path]:
        """Fetch every pinned file of one release. Returns ``{pin path: object path}``."""
        if not resource.pins:
            raise PinNotFoundError(f"{resource.id} has no checksum pins")
        return {pin.path: self.fetch_pin(pin, label=f"{resource.id} {pin.path}") for pin in resource.pins}

    def fetch_asof(
        self,
        releases: Iterable[Resource],
        asof: date,
        pin_path: str,
        rule: str = ON_OR_BEFORE,
        *,
        allowed_status: Iterable[Status] = (Status.VERIFIED_OPEN,),
    ) -> Tuple[Selection, Path]:
        """Pick the newest pinned release dated on or before ``asof`` and fetch its file ``pin_path``.

        The release is chosen from ``releases`` first and its status is checked afterwards, so an unverified newest release is refused
        rather than silently replaced by an older one (``ReleaseNotAllowedError``); pass ``allowed_status`` to accept more statuses.
        Raises ``NoSnapshotError`` (ASOF_NO_SNAPSHOT) when no pinned release qualifies, ``PinNotFoundError`` when the chosen release has no
        such file, and ``OfflineMissError`` (REPLAY_IMPOSSIBLE) when offline and the file is not held. Nothing is substituted.
        """
        selection = select_release(releases, asof, rule, require_pins=True)
        chosen = selection.resource
        allowed = set(allowed_status)
        if chosen.status not in allowed:
            names = ", ".join(sorted(str(item) for item in allowed)) or "none"
            raise ReleaseNotAllowedError(
                f"{chosen.id} is the newest pinned release as of {asof.isoformat()} but its status is {chosen.status}, "
                f"and only {names} may be fetched; nothing was fetched and no older release was used"
            )
        pin = chosen.pin_for(pin_path)
        if pin is None:
            raise PinNotFoundError(f"{chosen.id} has no pin for {pin_path}")
        return selection, self.fetch_pin(pin, label=f"{chosen.id} {pin_path}")

    # internals

    def _tmp_path(self, digest: str) -> Path:
        directory = self.root / "tmp"
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{digest}.{os.getpid()}.tmp"

    def _install(self, tmp: Path, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(tmp, 0o444)
        os.replace(tmp, dest)

    def _quarantine(self, path: Path, actual: str, expected: str) -> Path:
        directory = self.root / "quarantine"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{actual}.expected-{expected[:12]}"
        os.replace(path, target)
        return target

    def _open(self, url: str, offset: int, part: Path) -> Tuple[FetchResponse, int]:
        """Call the fetcher; if the server refuses the resume offset, drop the stale partial file and start from byte 0."""
        try:
            return self._fetcher(url, offset), offset
        except RangeNotSatisfiableError:
            if offset == 0:
                raise
            part.unlink()
            return self._fetcher(url, 0), 0

    def _download(self, url: str, digest: str, size: Optional[int], label: str) -> Path:
        check_url(url)
        part = self._partial_path(digest)
        part.parent.mkdir(parents=True, exist_ok=True)
        offset = part.stat().st_size if part.exists() else 0
        if size is not None and offset > size:
            part.unlink()
            offset = 0
        if size is None or offset < size:
            self._stream_into(url, part, offset, size, label)
        return self._finish(part, digest, label)

    def _stream_into(self, url: str, part: Path, offset: int, size: Optional[int], label: str) -> None:
        response, offset = self._open(url, offset, part)
        try:
            if response.start == offset:
                mode = "ab"
            elif response.start == 0 and offset > 0:  # the server ignored the range and sent the whole file
                mode, offset = "wb", 0
            else:
                raise FetchError(f"the server sent bytes starting at {response.start} but {offset} were requested for {label}")
            if size is not None and response.total_size is not None and response.total_size != size:
                if part.exists():
                    part.unlink()
                raise SizeMismatchError(size, response.total_size, f"{label} (size announced by the server)")
            expected_total = size if size is not None else response.total_size
            written = offset
            iterator = iter(response.chunks)
            with open(part, mode) as handle:
                while True:
                    try:
                        chunk = next(iterator)
                    except StopIteration:
                        break
                    except (TransientFetchError, OSError, EOFError) as exc:
                        handle.flush()
                        raise DownloadInterruptedError(f"download of {label} stopped after {written} bytes; call fetch again to resume", written) from exc
                    written += len(chunk)
                    if expected_total is not None and written > expected_total:
                        handle.close()
                        part.unlink()
                        raise SizeMismatchError(expected_total, written, f"{label} (more bytes than pinned)")
                    handle.write(chunk)
            if expected_total is not None and written < expected_total:
                raise DownloadInterruptedError(f"download of {label} ended after {written} of {expected_total} bytes; call fetch again to resume", written)
        finally:
            if response.close is not None:
                response.close()

    def _finish(self, part: Path, digest: str, label: str) -> Path:
        actual = sha256_file(part)
        if actual != digest:
            self._quarantine(part, actual, digest)
            raise HashMismatchError(digest, actual, label)
        dest = self.object_path(digest)
        self._install(part, dest)
        return dest
