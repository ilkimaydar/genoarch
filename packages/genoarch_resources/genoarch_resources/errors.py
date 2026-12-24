"""Exceptions and the validation-issue record used across genoarch_resources.

Every error carries enough to act on: loader problems name the file, the row and the column,
cache problems carry both digests, and as-of refusals use the stable codes of SF5 section 5.
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence


class ResourcesError(Exception):
    """Base class for every error raised by this package."""


@dataclass(frozen=True)
class ValidationIssue:
    """One problem found in a register file.

    ``row`` is the line number as a spreadsheet shows it: the header is row 1 and the first data
    row is row 2. ``column`` is the column name as written in the file, or ``*`` for a whole row
    or file. The message never repeats a cell that looks like a personal identifier.
    """

    file: str
    row: int
    column: str
    message: str
    severity: str = "error"  # "error" or "warning"

    def __str__(self) -> str:
        return f"{self.file}:{self.row}:{self.column}: {self.severity}: {self.message}"


class RegisterValidationError(ResourcesError):
    """A register file failed validation. ``issues`` holds every problem found, not only the first."""

    def __init__(self, issues: Sequence[ValidationIssue]) -> None:
        self.issues = tuple(issues)
        shown = [str(i) for i in self.issues[:20]]
        more = len(self.issues) - len(shown)
        if more > 0:
            shown.append(f"... and {more} more")
        super().__init__("register validation failed:\n" + "\n".join(shown))


class UnknownResourceError(ResourcesError, LookupError):
    """A resource id is not in the register. Fail closed: no resource without a register row."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else "unknown resource"


class DuplicateResourceError(ResourcesError, ValueError):
    """Two rows carry the same resource id."""


class NetworkRefusedError(ResourcesError):
    """A network call was refused because GENOARCH_ALLOW_NETWORK is not set to 1."""


class FetchError(ResourcesError):
    """A fetch failed or the server broke the protocol (bad status, wrong byte offset)."""


class TransientFetchError(FetchError):
    """A transport failure in the middle of a transfer. The partial file may be resumed."""


class RangeNotSatisfiableError(FetchError):
    """The server refused a resume offset (HTTP 416). The partial file is stale and the download restarts from byte 0."""


class DownloadInterruptedError(FetchError):
    """A download stopped early. The partial file is kept so that the next fetch resumes it."""

    def __init__(self, message: str, bytes_so_far: int) -> None:
        super().__init__(message)
        self.bytes_so_far = bytes_so_far


class HashMismatchError(ResourcesError):
    """Bytes did not hash to the pinned sha256. Both digests are kept; nothing was stored."""

    def __init__(self, expected: str, actual: str, where: str) -> None:
        self.expected = expected
        self.actual = actual
        self.where = where
        super().__init__(f"sha256 mismatch for {where}: pinned {expected}, got {actual}; nothing was stored")


class SizeMismatchError(ResourcesError):
    """The byte count differs from the pinned size. Nothing was stored."""

    def __init__(self, expected: int, actual: int, where: str) -> None:
        self.expected = expected
        self.actual = actual
        self.where = where
        super().__init__(f"size mismatch for {where}: pinned {expected} bytes, got {actual}; nothing was stored")


class CacheMissError(ResourcesError, LookupError):
    """The object is not in the cache."""


class CacheCorruptionError(ResourcesError):
    """A stored object no longer hashes to its name."""

    def __init__(self, expected: str, actual: str, path: str) -> None:
        self.expected = expected
        self.actual = actual
        self.path = path
        super().__init__(f"cached object {path} hashes to {actual}, expected {expected}")


class OfflineMissError(ResourcesError):
    """Offline mode and no verified copy is held (SF5 code REPLAY_IMPOSSIBLE)."""

    code = "REPLAY_IMPOSSIBLE"

    def __init__(self, sha256: str, label: str) -> None:
        self.sha256 = sha256
        super().__init__(
            f"{self.code}: no verified copy of {label} (SHA-256 starts {sha256[:12]}) is held and the cache is offline, "
            "so nothing was fetched or substituted. Supply a file whose SHA-256 starts the same, or go online."
        )


class PinNotFoundError(ResourcesError, LookupError):
    """A release has no pin for the requested file path."""


class ReleaseNotAllowedError(ResourcesError):
    """The release chosen by an as-of fetch has a status that the caller did not allow. Nothing was fetched; no older release was used."""


class AmbiguousReleaseError(ResourcesError):
    """Two different releases carry the newest date, so the selector will not guess."""


class NoSnapshotError(ResourcesError):
    """No release is dated on or before the as-of date (SF5 code ASOF_NO_SNAPSHOT). Nothing is substituted."""

    code = "ASOF_NO_SNAPSHOT"

    def __init__(self, resource: str, asof: date, rule: str, earliest: Optional[date]) -> None:
        self.resource = resource
        self.asof = asof
        self.rule = rule
        self.earliest = earliest
        word = "on or before" if rule == "on_or_before" else "before"
        text = (
            f"{self.code}: This run cannot be reproduced as of {asof.isoformat()}: no release of {resource} dated {word} that day "
            "is held, so nothing was substituted."
        )
        if earliest is not None:
            text += (
                f" The earliest held release is dated {earliest.isoformat()}; choose that date or later, "
                f"or supply an archived copy of {resource} released before it."
            )
        else:
            text += f" {resource} keeps no dated history; use a resource that does, or run without an as-of date."
        super().__init__(text)
