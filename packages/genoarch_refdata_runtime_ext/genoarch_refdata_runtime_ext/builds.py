"""SF5 4.4 build rows (task T-08): accessions, contig lengths, sequence-collection digests from FASTA text, panel-source pins and the build rule.

The digest primitive is the GA4GH `sha512t24u` (base64url of the first 24 bytes of SHA-512, no padding); SF5 section 3 names it for VRS and refget. The
sequence-collection digest here follows the refget seqcol layout as this package understands it (digests of the `lengths`, `names` and `sequences`
arrays, then a digest of the object of those three) and is UNVERIFIED against the published seqcol specification, which was not read in this session
(SF5 names UDL-04863 only for the 60-human-and-36-mouse comparison). Do not compare these digests with another library's until that check is done.

Only synthetic FASTA text is read here: the spec asks for digests from verified FASTAs, and verified reference files are a download that this wave does not
make.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional

from genoarch_interop import contig_length, normalise_build

from ._common import Issue, canon
from .models import Registry

# Accessions as SF5 4.4 reports them (GRCh37 and GRCh38 as ClinVar reports them; CHM13 per the T2T README). UNVERIFIED beyond the spec text.
KNOWN_BUILD_ACCESSIONS: dict[str, tuple[str, ...]] = {
    "GRCh37": ("GCF_000001405.25",),
    "GRCh38": ("GCF_000001405.38",),
    "CHM13v2.0": ("GCA_009914755.4", "GCF_009914755.1"),
}
SEQCOL_PENDING = "seqcol_pending"


def sha512t24u(data: bytes) -> str:
    """GA4GH truncated digest: base64url (no padding) of the first 24 bytes of the SHA-512 of `data`."""
    return base64.urlsafe_b64encode(hashlib.sha512(data).digest()[:24]).decode("ascii")


def sequence_digest(sequence: str) -> str:
    """The refget-style digest of one sequence: `SQ.` and the `sha512t24u` of the upper-case sequence text."""
    return "SQ." + sha512t24u(sequence.upper().encode("ascii"))


def parse_fasta(text: str) -> list[tuple[str, str]]:
    """Read FASTA text into (name, sequence) pairs. The name is the first word after `>`; blank lines are ignored; a sequence line before any header is an
    error."""
    records: list[tuple[str, list[str]]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(">"):
            name = line[1:].split()[0] if line[1:].split() else ""
            if not name:
                raise ValueError("a FASTA header has no name")
            records.append((name, []))
        else:
            if not records:
                raise ValueError("sequence text before the first FASTA header")
            records[-1][1].append(line)
    return [(name, "".join(parts)) for name, parts in records]


def seqcol_digest(names: list[str], lengths: list[int], sequences: list[str]) -> str:
    """Digest of a sequence collection: the `sha512t24u` of the canonical JSON of {lengths, names, sequences}, each replaced by its own array digest.

    `sequences` are sequence digests (`SQ.`...). The three arrays must have the same length."""
    if not (len(names) == len(lengths) == len(sequences)):
        raise ValueError("names, lengths and sequences must have the same length")
    level1 = {
        "lengths": sha512t24u(canon(list(lengths)).encode("utf-8")),
        "names": sha512t24u(canon(list(names)).encode("utf-8")),
        "sequences": sha512t24u(canon(list(sequences)).encode("utf-8")),
    }
    return sha512t24u(canon(level1).encode("utf-8"))


@dataclass(frozen=True)
class BuildRow:
    """One genome-build row: the build, its accession(s), its contigs and the seqcol digest (None, with the flag `seqcol_pending`, until a verified FASTA is
    read)."""

    build: str
    accessions: tuple[str, ...]
    names: tuple[str, ...]
    lengths: tuple[int, ...]
    sequence_digests: tuple[str, ...]
    seqcol: Optional[str]
    note: str = ""

    @property
    def flag(self) -> Optional[str]:
        return SEQCOL_PENDING if self.seqcol is None else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "build": self.build,
            "accessions": list(self.accessions),
            "contigs": [{"name": n, "length": ln} for n, ln in zip(self.names, self.lengths)],
            "seqcol_digest": self.seqcol,
            "flag": self.flag,
            "note": self.note,
        }


def build_row_from_fasta(build: str, accessions: Iterable[str], fasta_text: str, *, note: str = "") -> BuildRow:
    """A build row with its sequence-collection digest computed from FASTA text. Duplicate contig names are refused (SF5 4.4 cites duplicates under different
    names)."""
    records = parse_fasta(fasta_text)
    names = [n for n, _ in records]
    if len(set(names)) != len(names):
        raise ValueError("duplicate contig names in the FASTA")
    lengths = [len(s) for _, s in records]
    digests = [sequence_digest(s) for _, s in records]
    return BuildRow(build, tuple(accessions), tuple(names), tuple(lengths), tuple(digests), seqcol_digest(names, lengths, digests), note)


def build_row_without_sequence(build: str, accessions: Iterable[str], contigs: Mapping[str, int], *, note: str = "") -> BuildRow:
    """A row that has only identifiers and lengths: no digest is invented, the row carries the flag `seqcol_pending`."""
    return BuildRow(build, tuple(accessions), tuple(contigs), tuple(contigs.values()), (), None, note)


def accession_issues(row: BuildRow) -> list[Issue]:
    """A human build row's accession must be one SF5 4.4 lists for that build; other builds are not checked (UNVERIFIED)."""
    expected = KNOWN_BUILD_ACCESSIONS.get(row.build)
    if expected is None:
        return []
    bad = [a for a in row.accessions if a not in expected]
    return [Issue("BUILD_ACCESSION_UNEXPECTED", f"$.{row.build}", "an accession SF5 does not list for this build")] if bad or not row.accessions else []


def length_issues(row: BuildRow) -> list[Issue]:
    """Compare contig lengths with the table in `genoarch_interop` for GRCh37 and GRCh38; contigs the table does not know are skipped."""
    canonical = normalise_build(row.build)
    if canonical is None:
        return []
    out: list[Issue] = []
    for name, length in zip(row.names, row.lengths):
        try:
            known = contig_length(canonical, name)
        except Exception:
            continue
        if known != length:
            out.append(Issue("BUILD_LENGTH_MISMATCH", f"$.{row.build}.{name}", f"length {length} differs from the interop table value {known}"))
    return out


def compare_collections(a: BuildRow, b: BuildRow) -> str:
    """How two collections relate: `identical`, `same_sequences_other_names`, `same_sequences_other_order`, `subset`, `superset` or `different`.
    A simple reading of the incompatibilities SF5 4.4 cites (UDL-04863); the category names are this package's, UNVERIFIED."""
    if a.seqcol is not None and a.seqcol == b.seqcol:
        return "identical"
    sa, sb = set(a.sequence_digests), set(b.sequence_digests)
    if not sa or not sb:
        return "different"
    if sa == sb and len(a.sequence_digests) == len(b.sequence_digests):
        if a.names != b.names and sorted(a.names) != sorted(b.names):
            return "same_sequences_other_names"
        return "same_sequences_other_order"
    if sa < sb:
        return "subset"
    if sa > sb:
        return "superset"
    return "different"


def coordinate_build_issues(registry: Registry, coordinate_bearing: Iterable[str]) -> list[Issue]:
    """Every coordinate-bearing resource records its build (SF5 4.4): a registry entry with no `genome_build` field is flagged."""
    out: list[Issue] = []
    for rid in coordinate_bearing:
        entry = registry.get(rid)
        if entry is None:
            out.append(Issue("BUILD_RESOURCE_UNREGISTERED", f"$.{rid}", "a coordinate-bearing resource is registered before it is used"))
        else:
            value = entry.extra.get("genome_build")
            if normalise_build(value) is None and value not in KNOWN_BUILD_ACCESSIONS:
                out.append(Issue("BUILD_NOT_RECORDED", f"$.{rid}.genome_build", "a coordinate-bearing resource records GRCh37, GRCh38 or CHM13v2.0"))
    return out


def prefer_native_build(files_by_build: Mapping[str, str], target: str) -> tuple[Optional[str], bool]:
    """Prefer a resource's own file in the target build (ClinVar ships both). Returns (file, lift_needed): (file, False) when native, else (any file, True),
    or (None, True)."""
    want = normalise_build(target) or target
    for build, path in files_by_build.items():
        if (normalise_build(build) or build) == want:
            return path, False
    if files_by_build:
        first = sorted(files_by_build)[0]
        return files_by_build[first], True
    return None, True
