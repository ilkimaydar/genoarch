"""The pinned assets S02 reads: reference slices, the build probe panel and the QC reference cohort, each checked against a genoarch_resources pin.

S02 section 3 says every asset is republished from our own static origin and hash-pinned. Here the pins live in a register file (the layout of
genoarch_resources: a `pins` cell of `path|sha256|size`), and `load_pinned_asset` re-hashes the bytes before they are used. A mismatch never raises past the
bundle loader: S02 section 7 says "else header and declared routes only, `verified=false`, tier capped at B", so the bundle records a `Degraded` entry and
leaves the asset out. The assets shipped in `examples/` are SYNTHETIC; real panels and slices are task T-04 and T-11 of the specs (LICENCE, not built).
"""

from __future__ import annotations

import bisect
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from genoarch_resources import Register, Resource, UnknownResourceError

from .models import Degraded

SYNTHETIC_TAG = "SYNTHETIC"


class PinError(Exception):
    """A pinned asset could not be used. `code` is one of UNKNOWN_RESOURCE, NO_PIN_FOR_FILE, FILE_MISSING, HASH_MISMATCH, SIZE_MISMATCH, NOT_VERIFIED."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(f"{code}: {text}")
        self.code = code
        self.text = text


@dataclass(frozen=True)
class PinnedAsset:
    resource_id: str
    name: str
    version: str
    released: Optional[str]
    sha256: str
    genome_build: Optional[str]
    text: str


def load_pinned_asset(register: Register, resource_id: str, directory: Path, filename: str) -> PinnedAsset:
    """Read `directory/filename`, check its sha256 and size against the register pin of `resource_id`, and return the text with the version facts."""
    try:
        resource: Resource = register.require(resource_id)
    except UnknownResourceError as exc:
        raise PinError("UNKNOWN_RESOURCE", "the resource id has no register row") from exc
    if str(getattr(resource.status, "value", resource.status)) != "VERIFIED_OPEN":
        raise PinError("NOT_VERIFIED", "the register row is not VERIFIED_OPEN")
    pin = next((p for p in resource.pins if p.path == filename), None)
    if pin is None:
        raise PinError("NO_PIN_FOR_FILE", "the register row has no pin for this file name")
    path = Path(directory) / filename
    if not path.is_file():
        raise PinError("FILE_MISSING", "the pinned file is not in the folder")
    data = path.read_bytes()
    if len(data) != pin.size:
        raise PinError("SIZE_MISMATCH", "the file size differs from its pin")
    if hashlib.sha256(data).hexdigest() != pin.sha256:
        raise PinError("HASH_MISMATCH", "the file digest differs from its pin")
    build = resource.extra.get("genome_build") if isinstance(resource.extra, dict) else None
    return PinnedAsset(
        resource_id=resource.id,
        name=resource.name,
        version=resource.release_or_version or "unknown",
        released=resource.release_date.isoformat() if resource.release_date else None,
        sha256=pin.sha256,
        genome_build=build or None,
        text=data.decode("utf-8"),
    )


def _data_lines(text: str, header_cell: str) -> list[list[str]]:
    """Tab-separated rows without blank lines, `#` comments and the column-name row (recognised by its first cell)."""
    rows = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        row = line.split("\t")
        if row[0] != header_cell:
            rows.append(row)
    return rows


def _require_synthetic(text: str) -> None:
    head = "\n".join(text.splitlines()[:3])
    if SYNTHETIC_TAG not in head:
        raise ValueError("synthetic reference assets must carry the SYNTHETIC header in their first lines")


class ReferenceSlices:
    """Reference sequence for a few windows (S02 section 4.4: slices, not a FASTA). `fetch` has the signature genoarch_interop expects."""

    def __init__(self, windows: dict[str, list[tuple[int, str]]]) -> None:
        self._windows = {contig: sorted(items) for contig, items in windows.items()}
        self._starts = {contig: [start for start, _ in items] for contig, items in self._windows.items()}

    @classmethod
    def from_text(cls, text: str) -> "ReferenceSlices":
        """Lines of `contig<TAB>start<TAB>sequence` (1-based start, A/C/G/T only), after a SYNTHETIC header."""
        _require_synthetic(text)
        windows: dict[str, list[tuple[int, str]]] = {}
        for contig, start, sequence in (row[:3] for row in _data_lines(text, "contig")):
            if not set(sequence) <= set("ACGT") or not start.isdigit() or int(start) < 1:
                raise ValueError("a reference slice holds A, C, G and T and a positive start")
            windows.setdefault(contig, []).append((int(start), sequence))
        return cls(windows)

    def covers(self, contig: str, start: int, end: int) -> bool:
        try:
            self.fetch(contig, start, end)
        except KeyError:
            return False
        return True

    def fetch(self, contig: str, start: int, end: int) -> str:
        """Bases `start` to `end` inclusive (1-based). Raises KeyError when no single slice holds the whole interval."""
        starts = self._starts.get(contig)
        if not starts or end < start:
            raise KeyError("no slice")
        i = bisect.bisect_right(starts, start) - 1
        if i < 0:
            raise KeyError("no slice")
        window_start, sequence = self._windows[contig][i]
        if start < window_start or end > window_start + len(sequence) - 1:
            raise KeyError("interval is not inside one slice")
        return sequence[start - window_start : end - window_start + 1]

    def __len__(self) -> int:
        return sum(len(items) for items in self._windows.values())


class BuildPanel:
    """The build probe panel: for each build the sites (contig, pos) and the REF base there (S02 section 4.3). Synthetic in this package."""

    def __init__(self, sites: dict[str, dict[tuple[str, int], str]]) -> None:
        self.sites = sites

    @classmethod
    def from_text(cls, text: str) -> "BuildPanel":
        """Lines of `build<TAB>contig<TAB>pos<TAB>ref_base`, after a SYNTHETIC header."""
        _require_synthetic(text)
        sites: dict[str, dict[tuple[str, int], str]] = {}
        for build, contig, pos, base in (row[:4] for row in _data_lines(text, "build")):
            if base not in ("A", "C", "G", "T") or not pos.isdigit():
                raise ValueError("a panel row holds one base and a positive position")
            sites.setdefault(build, {})[(contig, int(pos))] = base
        return cls(sites)

    def size(self, build: str) -> int:
        return len(self.sites.get(build, {}))


@dataclass
class ResourceBundle:
    """What a run may read. A missing or mismatching asset is left out and named in `degraded`."""

    reference: Optional[ReferenceSlices] = None
    panel: Optional[BuildPanel] = None
    reference_build: Optional[str] = None  # the build the reference slices are pinned for (register column genome_build)
    qc_reference_text: Optional[str] = None
    pins: list[PinnedAsset] = field(default_factory=list)
    degraded: list[Degraded] = field(default_factory=list)


def load_bundle(
    register: Register,
    directory: Path,
    *,
    reference: Optional[Sequence[str]] = None,
    panel: Optional[Sequence[str]] = None,
    qc_reference: Optional[Sequence[str]] = None,
) -> ResourceBundle:
    """Each argument is `(resource_id, file_name)`. A pin that fails leaves that asset out and records a `Degraded` entry; nothing is substituted."""
    bundle = ResourceBundle()

    def fetch(spec: Optional[Sequence[str]], label: str) -> Optional[PinnedAsset]:
        if spec is None:
            return None
        try:
            asset = load_pinned_asset(register, spec[0], directory, spec[1])
        except PinError as exc:
            bundle.degraded.append(
                Degraded(code=f"{label.upper()}_{exc.code}", text=f"The pinned {label} could not be used ({exc.text}); the tier is capped at B.")
            )
            return None
        bundle.pins.append(asset)
        return asset

    ref_asset, panel_asset, qc_asset = fetch(reference, "reference"), fetch(panel, "panel"), fetch(qc_reference, "qc_reference")
    if ref_asset:
        bundle.reference = ReferenceSlices.from_text(ref_asset.text)
        bundle.reference_build = ref_asset.genome_build
    if panel_asset:
        bundle.panel = BuildPanel.from_text(panel_asset.text)
    if qc_asset:
        bundle.qc_reference_text = qc_asset.text
    return bundle
