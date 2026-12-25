"""chrM reference check, ids, `m.` HGVS and circular intervals (SB3 sections 4a Routing, 7; backlog SB3-02).

Only rCRS (NC_012920.1, 16,569 bp) is accepted. The 16,571 bp UCSC hg19 chrM is refused, never lifted (SB3 section 4a, S02 sections 4.3 and 4.5).
Ids are `MT-<pos>-<ref>-<alt>`; HGVS is `NC_012920.1:m.<pos><ref>><alt>`; intervals are circular and a start above the end wraps the origin.
Single-base substitutions only: SB3 gives no id or HGVS rule for other types (UNVERIFIED), so they are refused at intake.
"""

from __future__ import annotations

import re
from typing import FrozenSet, Optional, Tuple

from genoarch_interop.contigs import normalise_contig

RCRS_LENGTH = 16569
UCSC_HG19_LENGTH = 16571  # S02 section 4.3 (via the SB3 examples); NC_001807.4 is the interop package's recollection, UNVERIFIED there
RCRS_ACCESSION = "NC_012920.1"
BASES = ("A", "C", "G", "T")
_HGVS_M = re.compile(r"^NC_012920\.1:m\.([0-9]+)([ACGT])>([ACGT])$")


def reference_state(length: int) -> str:
    """`OK` for 16,569; `MT_REFERENCE_UNSUPPORTED` for 16,571 (SB3 section 5); `MT_REFERENCE_UNKNOWN` for any other length (name from the example checks)."""
    if length == RCRS_LENGTH:
        return "OK"
    return "MT_REFERENCE_UNSUPPORTED" if length == UCSC_HG19_LENGTH else "MT_REFERENCE_UNKNOWN"


def normalise_chrom(name: str) -> str:
    """`MT` for M, MT, chrM and chrMT (through `genoarch_interop`); any other name is returned unchanged."""
    return "MT" if normalise_contig(name) == "MT" else name


def _check_snv(pos: int, ref: str, alt: str) -> None:
    if isinstance(pos, bool) or not isinstance(pos, int) or not 1 <= pos <= RCRS_LENGTH:
        raise ValueError("position must be an integer from 1 to 16569")
    if ref not in BASES or alt not in BASES or ref == alt:
        raise ValueError("ref and alt must be two different single bases from A, C, G, T")


def mt_id(pos: int, ref: str, alt: str) -> str:
    """The variant id `MT-<pos>-<ref>-<alt>`; ValueError when the position or a base is not valid."""
    _check_snv(pos, ref, alt)
    return f"MT-{pos}-{ref}-{alt}"


def hgvs_m(pos: int, ref: str, alt: str) -> str:
    """`NC_012920.1:m.<pos><ref>><alt>` for a substitution."""
    _check_snv(pos, ref, alt)
    return f"{RCRS_ACCESSION}:m.{pos}{ref}>{alt}"


def parse_hgvs_m(text: str) -> Optional[Tuple[int, str, str]]:
    """(pos, ref, alt) of a substitution written in `NC_012920.1:m.` form, or None for anything else (nuclear strings included)."""
    match = _HGVS_M.match(text) if isinstance(text, str) else None
    if match is None:
        return None
    pos = int(match.group(1))
    return (pos, match.group(2), match.group(3)) if 1 <= pos <= RCRS_LENGTH and match.group(2) != match.group(3) else None


def hgvs_m_deletion(start: int, end: int) -> Optional[str]:
    """`NC_012920.1:m.<start>_<end>del` for a deletion that does not wrap the origin; None for a wrap-around one (circular HGVS wording UNVERIFIED)."""
    _check_position(start)
    _check_position(end)
    return f"{RCRS_ACCESSION}:m.{start}_{end}del" if start < end else None


def _check_position(pos: int) -> None:
    if isinstance(pos, bool) or not isinstance(pos, int) or not 1 <= pos <= RCRS_LENGTH:
        raise ValueError("position must be an integer from 1 to 16569")


def interval_length(start: int, end: int, length: int = RCRS_LENGTH) -> int:
    """Positions covered by the 1-based circular interval start..end; a start above the end wraps the origin; start = end + 1 covers the whole circle."""
    return (end - start) % length + 1


def span(start: int, end: int, length: int = RCRS_LENGTH) -> FrozenSet[int]:
    """The covered positions as a set (the form of the SB3 reference script); use `contains` for large intervals."""
    if start <= end:
        return frozenset(range(start, end + 1))
    return frozenset(range(start, length + 1)) | frozenset(range(1, end + 1))


def contains(outer: Tuple[int, int], inner: Tuple[int, int], length: int = RCRS_LENGTH) -> bool:
    """True when every position of `inner` lies in `outer`, both circular. Arithmetic, no sets: offsets from the outer start."""
    outer_len = interval_length(outer[0], outer[1], length)
    inner_len = interval_length(inner[0], inner[1], length)
    offset = (inner[0] - outer[0]) % length
    return offset + inner_len <= outer_len


def shrink(start: int, end: int, left: int, right: int, length: int = RCRS_LENGTH) -> Optional[Tuple[int, int]]:
    """The inner interval after trimming `left` positions at the start and `right` at the end; None when nothing is left.

    Used for imprecise breakpoints: PVS1 needs the gene inside the inner interval (SB3 section 7, my pick)."""
    if left < 0 or right < 0:
        raise ValueError("trim amounts must not be negative")
    remaining = interval_length(start, end, length) - left - right
    if remaining <= 0:
        return None
    new_start = (start - 1 + left) % length + 1
    new_end = (new_start - 1 + remaining - 1) % length + 1
    return (new_start, new_end)
