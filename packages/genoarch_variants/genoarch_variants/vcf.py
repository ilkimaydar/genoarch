"""Parser for researcher-supplied variant text in VCF style (S02 section 4.2, task T-03), standard library only.

Reads a string, a text file object or any iterable of lines. No htslib, no gzip or BCF (those stay with the browser parser of the spec), no network.

Privacy rules (S02 section 4.1): only `##fileformat`, `##contig` and the synthetic marker are kept from the header; every other header line is shown once to an
optional `header_hook` (the pipeline fingerprint classifier of SB1 2a reads it) and then only counted by class. Sample names are replaced by S1..Sn at once;
the map stays in `ParsedVcf.sample_map`, in memory. This release reads synthetic files only: the first line must be the marker `SYNTHETIC, not a real person`
(owner decision D-IMP22-1), because genotype lines are the most sensitive records of the platform.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Optional, Union

from .models import SYNTHETIC_MARKER

REF_BLOCK_ALTS = frozenset({"<*>", "<NON_REF>"})
_CONTIG = re.compile(r"^##contig=<(?P<body>.*)>\s*$")
_FILEFORMAT = re.compile(r"^##fileformat=VCFv4\.[0-9]$")
_FIXED = ("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO")
_GT_SPLIT = re.compile(r"[/|]")

# closed classes of discarded header lines (counted, never copied)
_HEADER_CLASSES = ("source", "reference", "commandline", "sample", "pedigree", "definition", "other")


class VcfFormatError(Exception):
    """A structural problem that makes the file unreadable (maps to the abstention FILE_UNREADABLE). `reason` is fixed text and never holds file content."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class Call:
    """One sample column of one record, as read (allele indexes refer to the record's own ALT list)."""

    gt: Optional[tuple[Optional[int], ...]]
    dp: Optional[int] = None
    gq: Optional[int] = None
    ad: Optional[tuple[int, ...]] = None
    min_dp: Optional[int] = None
    block_len: Optional[int] = None
    min_dp_key: bool = False  # the FORMAT of this record names MIN_DP (its value may still be missing)


@dataclass(frozen=True)
class VcfRecord:
    """One data line. `malformed` holds a reason code when a value could not be read; such a record is dropped later with that code."""

    index: int  # 1-based position among the data lines (not a file line number)
    chrom: str
    pos: int
    ref: str
    alts: tuple[str, ...]
    filter: str
    end: Optional[int]
    calls: tuple[Call, ...]
    malformed: Optional[str] = None

    @property
    def is_ref_block(self) -> bool:
        """A gVCF reference block: every ALT is `<*>` or `<NON_REF>` (VCF 4.5 as read in SB1 section 3)."""
        return bool(self.alts) and all(alt in REF_BLOCK_ALTS for alt in self.alts)

    @property
    def effective_alts(self) -> tuple[str, ...]:
        """The ALT alleles without the gVCF placeholders."""
        return tuple(alt for alt in self.alts if alt not in REF_BLOCK_ALTS)


@dataclass
class ParsedVcf:
    fileformat: str
    contigs: dict[str, int]
    sample_map: dict[str, str]  # pseudonym -> original name; memory only
    format_keys: frozenset[str]
    records: list[VcfRecord] = field(default_factory=list)
    discarded: dict[str, int] = field(default_factory=dict)
    synthetic: bool = True
    has_ref_blocks: bool = False

    @property
    def samples(self) -> tuple[str, ...]:
        return tuple(self.sample_map)

    @property
    def variant_records(self) -> list[VcfRecord]:
        return [r for r in self.records if not r.is_ref_block]

    @property
    def ref_blocks(self) -> list[VcfRecord]:
        return [r for r in self.records if r.is_ref_block]


def _lines(source: Union[str, Iterable[str]]) -> Iterator[str]:
    if isinstance(source, str):
        yield from source.splitlines()
        return
    for line in source:
        yield line.rstrip("\r\n")


def _classify_header(line: str) -> str:
    key = line[2:].split("=", 1)[0].strip().lower()
    if key in ("source", "reference", "commandline"):
        return key
    if key in ("sample", "pedigree"):
        return key
    if key in ("info", "format", "filter", "alt", "contig", "gvcfblock0-20") or key.startswith("gvcfblock"):
        return "definition"
    return "other"


def _int_or_none(text: str) -> Optional[int]:
    if text in (".", ""):
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    return value if value >= 0 else None


def _parse_gt(text: str) -> Optional[tuple[Optional[int], ...]]:
    if text in ("", "."):
        return None
    parts = _GT_SPLIT.split(text)
    out: list[Optional[int]] = []
    for part in parts:
        if part == ".":
            out.append(None)
        elif part.isascii() and part.isdigit():
            out.append(int(part))
        else:
            raise ValueError("GT")
    return tuple(out)


def _parse_call(keys: tuple[str, ...], text: str) -> Call:
    values = text.split(":")
    row = {key: (values[i] if i < len(values) else ".") for i, key in enumerate(keys)}
    ad_text = row.get("AD", ".")
    ad: Optional[tuple[int, ...]] = None
    if ad_text not in (".", ""):
        items = ad_text.split(",")
        if all(item.isascii() and item.isdigit() for item in items):
            ad = tuple(int(item) for item in items)
    return Call(
        gt=_parse_gt(row.get("GT", ".")),
        dp=_int_or_none(row.get("DP", ".")),
        gq=_int_or_none(row.get("GQ", ".")),
        ad=ad,
        min_dp=_int_or_none(row.get("MIN_DP", ".")),
        block_len=_int_or_none(row.get("LEN", ".")),
        min_dp_key="MIN_DP" in keys,
    )


def _info_end(info: str) -> Optional[int]:
    for item in info.split(";"):
        if item.startswith("END="):
            return _int_or_none(item[4:])
    return None


def parse_vcf(
    source: Union[str, Iterable[str]],
    *,
    require_synthetic_marker: bool = True,
    header_hook: Optional[Callable[[str], None]] = None,
) -> ParsedVcf:
    """Read VCF-style text. Raises `VcfFormatError` for a file that cannot be read (no marker, no `##fileformat`, no `#CHROM` line, wrong column count).

    A data line whose POS or genotype cannot be read becomes a `VcfRecord` with `malformed` set, so the record-QC step can drop it by name.
    """
    iterator = _lines(source)
    first = next(iterator, None)
    if first is None:
        raise VcfFormatError("EMPTY_FILE", "the file is empty")
    synthetic = first.strip() in (f"##{SYNTHETIC_MARKER}", f"##SYNTHETIC={SYNTHETIC_MARKER}")
    if require_synthetic_marker and not synthetic:
        raise VcfFormatError("SYNTHETIC_MARKER_MISSING", "this release reads only files whose first line is the synthetic marker")
    fileformat_line = first if not synthetic else next(iterator, "")
    if not _FILEFORMAT.match(fileformat_line.strip()):
        raise VcfFormatError("FILEFORMAT_MISSING", "the first meta line must be ##fileformat=VCFv4.x")
    if header_hook is not None:
        header_hook(fileformat_line)
    contigs: dict[str, int] = {}
    discarded = {name: 0 for name in _HEADER_CLASSES}
    column_line: Optional[str] = None
    for line in iterator:
        if line.startswith("##"):
            if header_hook is not None:
                header_hook(line)
            match = _CONTIG.match(line)
            if match:
                fields = dict(item.split("=", 1) for item in match.group("body").split(",") if "=" in item)
                name, length = fields.get("ID"), _int_or_none(fields.get("length", ""))
                if name and length:
                    contigs[name] = length
                continue
            discarded[_classify_header(line)] += 1
            continue
        if line.startswith("#"):
            column_line = line
            break
        if line.strip():
            raise VcfFormatError("COLUMN_HEADER_MISSING", "a data line came before the #CHROM line")
    if column_line is None:
        raise VcfFormatError("COLUMN_HEADER_MISSING", "no #CHROM line")
    columns = column_line.split("\t")
    if tuple(columns[:8]) != _FIXED or len(columns) == 9:
        raise VcfFormatError("COLUMN_HEADER_INVALID", "the #CHROM line does not have the eight fixed columns followed by FORMAT and samples")
    original = columns[9:]
    if len(set(original)) != len(original):
        raise VcfFormatError("DUPLICATE_SAMPLE_NAME", "two sample columns have the same name")
    sample_map = {f"S{i + 1}": name for i, name in enumerate(original)}
    parsed = ParsedVcf(
        fileformat=fileformat_line.strip(), contigs=contigs, sample_map=sample_map, format_keys=frozenset(), discarded=discarded, synthetic=synthetic
    )
    keys_seen: set[str] = set()
    for offset, line in enumerate(iterator, start=1):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != len(columns) and not (len(original) == 0 and len(parts) >= 8):
            raise VcfFormatError("COLUMN_COUNT", "a data line has a different number of columns than the #CHROM line")
        chrom, pos_text, _id, ref, alt_text, _qual, filt, info = parts[:8]
        keys = tuple(parts[8].split(":")) if len(parts) > 8 else ()
        keys_seen.update(keys)
        malformed: Optional[str] = None
        pos = _int_or_none(pos_text) or 0
        if pos < 1:
            malformed = "BAD_POS"
        calls: list[Call] = []
        for cell in parts[9:]:
            try:
                calls.append(_parse_call(keys, cell))
            except ValueError:
                malformed = malformed or "BAD_GENOTYPE"
                calls.append(Call(gt=None))
        record = VcfRecord(
            index=offset,
            chrom=chrom,
            pos=pos,
            ref=ref,
            alts=tuple(alt_text.split(",")),
            filter=filt,
            end=_info_end(info),
            calls=tuple(calls),
            malformed=malformed,
        )
        parsed.records.append(record)
        if record.is_ref_block:
            parsed.has_ref_blocks = True
    parsed.format_keys = frozenset(keys_seen)
    return parsed
