"""Contig names, build tags and the reference-sequence table for the two supported human builds.

The accession.version and length of every primary contig were read from NCBI's nuccore `esummary` (E-utilities) on 2026-12-23: the titles name
GRCh38.p14 and GRCh37.p13 Primary Assembly, and both builds list the mitochondrion as NC_012920.1 (16,569 bp). The chr1 lengths agree with the
figures S02 quotes (GRCh37 249,250,621; GRCh38 248,956,422; CHM13 248,387,328). S02's other mitochondrial length, 16,571, is NC_001807.4 in the same
lookup; that UCSC's hg19 chrM is that sequence is my recollection (UNVERIFIED). The CHM13 rows (RefSeq NC_060925.1 to NC_060948.1, titled
T2T-CHM13v2.0) come from the same lookup. No sequence is bundled and nothing here reads the network.

Supported builds: GRCh37 and GRCh38 only (the CaseSpec `assembly` values). CHM13 and older builds are recognised and refused with a coded reason.
"""
from __future__ import annotations

from typing import Optional

BUILDS = ("GRCh37", "GRCh38")
CANONICAL_CONTIGS = tuple(str(number) for number in range(1, 23)) + ("X", "Y", "MT")
MT_UCSC_HG19_LENGTH = 16571  # NC_001807.4; the rCRS-based NC_012920.1 has 16569

# contig -> (accession.version, length); NCBI nuccore esummary, read 2026-12-23. The two builds name the same mitochondrion.
_GRCH38 = {
    "1": ("NC_000001.11", 248956422), "2": ("NC_000002.12", 242193529), "3": ("NC_000003.12", 198295559), "4": ("NC_000004.12", 190214555),
    "5": ("NC_000005.10", 181538259), "6": ("NC_000006.12", 170805979), "7": ("NC_000007.14", 159345973), "8": ("NC_000008.11", 145138636),
    "9": ("NC_000009.12", 138394717), "10": ("NC_000010.11", 133797422), "11": ("NC_000011.10", 135086622), "12": ("NC_000012.12", 133275309),
    "13": ("NC_000013.11", 114364328), "14": ("NC_000014.9", 107043718), "15": ("NC_000015.10", 101991189), "16": ("NC_000016.10", 90338345),
    "17": ("NC_000017.11", 83257441), "18": ("NC_000018.10", 80373285), "19": ("NC_000019.10", 58617616), "20": ("NC_000020.11", 64444167),
    "21": ("NC_000021.9", 46709983), "22": ("NC_000022.11", 50818468), "X": ("NC_000023.11", 156040895), "Y": ("NC_000024.10", 57227415),
    "MT": ("NC_012920.1", 16569),
}
_GRCH37 = {
    "1": ("NC_000001.10", 249250621), "2": ("NC_000002.11", 243199373), "3": ("NC_000003.11", 198022430), "4": ("NC_000004.11", 191154276),
    "5": ("NC_000005.9", 180915260), "6": ("NC_000006.11", 171115067), "7": ("NC_000007.13", 159138663), "8": ("NC_000008.10", 146364022),
    "9": ("NC_000009.11", 141213431), "10": ("NC_000010.10", 135534747), "11": ("NC_000011.9", 135006516), "12": ("NC_000012.11", 133851895),
    "13": ("NC_000013.10", 115169878), "14": ("NC_000014.8", 107349540), "15": ("NC_000015.9", 102531392), "16": ("NC_000016.9", 90354753),
    "17": ("NC_000017.10", 81195210), "18": ("NC_000018.9", 78077248), "19": ("NC_000019.9", 59128983), "20": ("NC_000020.10", 63025520),
    "21": ("NC_000021.8", 48129895), "22": ("NC_000022.10", 51304566), "X": ("NC_000023.10", 155270560), "Y": ("NC_000024.9", 59373566),
    "MT": ("NC_012920.1", 16569),
}
# Recognised but not supported (refused by name, never used as a build): T2T-CHM13v2.0 RefSeq chromosomes, read the same day.
_CHM13 = {
    "1": ("NC_060925.1", 248387328), "2": ("NC_060926.1", 242696752), "3": ("NC_060927.1", 201105948), "4": ("NC_060928.1", 193574945),
    "5": ("NC_060929.1", 182045439), "6": ("NC_060930.1", 172126628), "7": ("NC_060931.1", 160567428), "8": ("NC_060932.1", 146259331),
    "9": ("NC_060933.1", 150617247), "10": ("NC_060934.1", 134758134), "11": ("NC_060935.1", 135127769), "12": ("NC_060936.1", 133324548),
    "13": ("NC_060937.1", 113566686), "14": ("NC_060938.1", 101161492), "15": ("NC_060939.1", 99753195), "16": ("NC_060940.1", 96330374),
    "17": ("NC_060941.1", 84276897), "18": ("NC_060942.1", 80542538), "19": ("NC_060943.1", 61707364), "20": ("NC_060944.1", 66210255),
    "21": ("NC_060945.1", 45090682), "22": ("NC_060946.1", 51324926), "X": ("NC_060947.1", 154259566), "Y": ("NC_060948.1", 62460029),
}
CONTIG_TABLE: dict[str, dict[str, tuple[str, int]]] = {"GRCh37": _GRCH37, "GRCh38": _GRCH38}
UNSUPPORTED_TABLE: dict[str, dict[str, tuple[str, int]]] = {"T2T-CHM13v2.0": _CHM13}

# Build tags, matched case-insensitively and without trimming. A GRC name may carry a patch suffix (GRCh38.p14): patches add sequence beside the
# primary chromosomes and do not move them (my reading of the GRC patch policy; UNVERIFIED), so the suffix is accepted and the key is unchanged.
_SUPPORTED_TAGS = {"grch37": "GRCh37", "hg19": "GRCh37", "grch38": "GRCh38", "hg38": "GRCh38"}
# UNVERIFIED list of names for builds the platform does not support (from memory; an unlisted name is refused as unknown instead)
_UNSUPPORTED_TAGS = frozenset({"chm13", "t2t", "t2t-chm13", "t2t-chm13v2.0", "t2t_chm13", "hs1", "hg18", "ncbi36", "grch36", "hg17", "ncbi35"})


def normalise_contig(raw: object) -> Optional[str]:
    """The canonical contig name (`1` to `22`, `X`, `Y`, `MT`) for a name written with or without `chr`, or None when it is not one of those.

    `M`, `chrM`, `MT` and `chrMT` all give `MT`, and `X` and `Y` are case-insensitive. A leading zero (`chr07`), the numeric aliases `23` and `24`,
    surrounding space and an unplaced scaffold name are refused, not guessed.
    """
    if not isinstance(raw, str):
        return None
    name = raw[3:] if raw[:3].lower() == "chr" else raw
    upper = name.upper()
    if upper in ("M", "MT"):
        return "MT"
    if upper in ("X", "Y"):
        return upper
    if name.isascii() and name.isdigit() and name == str(int(name)) and 1 <= int(name) <= 22:
        return name
    return None


def build_status(tag: object) -> tuple[Optional[str], Optional[str]]:
    """`(build, None)` for a supported tag, `(None, "unsupported")` for a recognised build the platform does not support, `(None, "unknown")` otherwise."""
    if not isinstance(tag, str):
        return None, "unknown"
    key = tag.lower()
    if key in _SUPPORTED_TAGS:
        return _SUPPORTED_TAGS[key], None
    stem, dot, patch = key.partition(".p")
    if dot and stem in ("grch37", "grch38") and patch.isascii() and patch.isdigit() and 1 <= len(patch) <= 2:
        return _SUPPORTED_TAGS[stem], None
    if key in _UNSUPPORTED_TAGS:
        return None, "unsupported"
    return None, "unknown"


def normalise_build(tag: object) -> Optional[str]:
    """`GRCh37` or `GRCh38` for a build tag (`hg19`, `hg38`, `GRCh38.p14` ...), or None for anything else."""
    return build_status(tag)[0]


def contig_length(build: str, contig: str) -> int:
    """Length in bases of a canonical contig in a supported build."""
    return CONTIG_TABLE[build][contig][1]


def contig_accession(build: str, contig: str) -> str:
    """The RefSeq accession.version of a canonical contig in a supported build (for example `NC_000007.14` for GRCh38 chromosome 7)."""
    return CONTIG_TABLE[build][contig][0]


def contigs_for_accession(accession: str) -> list[tuple[str, str]]:
    """Every `(build, contig)` pair a chromosome accession.version names; the mitochondrion names both builds. Empty for an unknown accession."""
    return [(build, contig) for build in BUILDS for contig, (acc, _) in CONTIG_TABLE[build].items() if acc == accession]


def is_unsupported_accession(accession: str) -> bool:
    """True for a chromosome accession.version of a recognised build the platform does not support (T2T-CHM13v2.0)."""
    return any(acc == accession for table in UNSUPPORTED_TABLE.values() for acc, _ in table.values())


def build_from_lengths(lengths: dict[str, int]) -> tuple[Optional[str], str]:
    """Read the build off `##contig` lengths: `(build, evidence)` where evidence is `none`, `unsupported`, `conflict` or `lengths`.

    A canonical contig other than MT whose length equals exactly one supported build's length votes for that build. A length equal to a CHM13
    chromosome length makes the build `unsupported` unless another contig votes for a supported build, which is a `conflict`. A length that
    matches nothing is ignored (a patched or trimmed contig is not evidence). The mitochondrion is not used: both builds list it at 16,569.
    """
    votes: set[str] = set()
    chm13 = False
    for raw, length in lengths.items():
        contig = normalise_contig(raw)
        if contig is None or contig == "MT" or isinstance(length, bool) or not isinstance(length, int):
            continue
        matches = {build for build in BUILDS if CONTIG_TABLE[build][contig][1] == length}
        votes |= matches if len(matches) == 1 else set()
        chm13 = chm13 or any(table[contig][1] == length for table in UNSUPPORTED_TABLE.values() if contig in table)
    if chm13 and votes or len(votes) > 1:
        return None, "conflict"
    if chm13:
        return None, "unsupported"
    if votes:
        return next(iter(votes)), "lengths"
    return None, "none"


__all__ = [
    "BUILDS", "CANONICAL_CONTIGS", "CONTIG_TABLE", "MT_UCSC_HG19_LENGTH", "UNSUPPORTED_TABLE", "build_from_lengths", "build_status", "contig_accession",
    "contig_length", "contigs_for_accession", "is_unsupported_accession", "normalise_build", "normalise_contig",
]
