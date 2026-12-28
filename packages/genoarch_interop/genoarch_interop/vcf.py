"""VCF and gVCF intake (SF4 tasks 3, 13 and 15): header allow-list, renamed samples, build check, normalisation, no-genotype default.

The reader takes text (or an iterable of lines), never a path, and returns the variant keys of the file, the records it could not key, and a few counts.
What it does and does not do (the contract S02 and S03 can rely on):

* **Header allow-list.** Only `##fileformat` (VCFv4.0 to VCFv4.5), `##contig` (ID and length of a canonical contig), and the ID, Number and Type of `##INFO`,
  `##FORMAT`, `##FILTER` and `##ALT` lines pass; they are rebuilt from the parsed parts (`sanitised_header`), so a Description or any other attribute cannot
  carry text through. Every other header line is dropped and counted by class (`path_like`, `command_line`, `date`, `source`, `sample_meta`, `other`); no
  dropped text is kept or echoed.
* **Build check.** The build comes from the caller, from the `##contig` lengths, or both. A declared build that the lengths contradict, lengths that name
  two builds, an unsupported build (T2T-CHM13v2.0, hg18) and no build at all each refuse the file with a code; there is no default build.
* **No-genotype default.** The FORMAT and sample columns are dropped unread, and only their number is reported. With `include_genotypes=True` (an explicit
  flag) at most 12 samples are read, renamed `V1`, `V2` ... in column order, and the map from the file's names to these (`client_only.sample_map`) goes to the
  caller alone (it is left out of `repr`, `to_dict` and every refusal).
* **Keys.** Each ALT allele of a record is normalised on its own with the variant key library. A record or allele that gets no key is listed as unresolved with
  a code and its position among the data lines, never guessed and never with coordinates or alleles. The list is capped; the counts are not.
* **gVCF.** A record whose only ALT is `<*>` or `<NON_REF>` is a reference block and counts toward `reference_blocks`; a `.` ALT counts toward
  `reference_sites`. Neither is ever a variant, and in a record that also has a real ALT the placeholder allele is skipped. Reference calls have no slot in the
  CaseSpec, so no coverage is exported.
* **Mitochondrion.** A `##contig` length of 16,571 for the mitochondrion (the UCSC hg19 chrM, not the rCRS of 16,569 bases) makes MT records unresolved with
  `E_MT_SEQUENCE_UNSUPPORTED`; positions on the two sequences are not comparable.

VCF 4.5 details (the version list, `<*>`, `<NON_REF>`, `.` and `*` alleles, the GT field) are written from memory of the specification, not checked against its
text (UNVERIFIED). The ID, QUAL, FILTER and INFO columns are not read.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from genoarch_schema import Abstention, AbstentionReason, ResolveWith

from .contigs import build_from_lengths, build_status, normalise_contig
from .variant_key import ReferenceFetch, normalise_variant

MAX_SAMPLES = 12  # the pedigree cap
MAX_RECORDS = 200_000  # my pick: a file with more data lines is refused; filter it to the panel or region first
UNRESOLVED_LIST_CAP = 500  # the unresolved list keeps this many; `counts` always has every one
FILEFORMATS = ("VCFv4.0", "VCFv4.1", "VCFv4.2", "VCFv4.3", "VCFv4.4", "VCFv4.5")
PLACEHOLDER_ALTS = ("<*>", "<NON_REF>")
SAMPLE_PREFIX = "V"
MT_RCRS_LENGTH = 16569

VCF_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "E_VCF_INPUT_TYPE": ("the input must be text or an iterable of text lines", ()),
    "E_VCF_VERSION": ("the first header line must be ##fileformat=VCFv4.0 to VCFv4.5", ()),
    "E_VCF_COLUMNS": ("the #CHROM line is missing, comes after a data line, or its first eight columns are not the VCF columns", ()),
    "E_VCF_DUPLICATE_SAMPLE": ("two sample columns have the same name", ()),
    "E_CAP_SAMPLES": ("more than 12 sample columns were asked for", ()),
    "E_CAP_RECORDS": ("the file has more data lines than the cap", ("restrict_to_panel_or_region",)),
    "E_BUILD_UNKNOWN": ("no build was declared and the contig lengths do not name one", ("name_genome_build",)),
    "E_BUILD_UNSUPPORTED": ("the build is recognised but only GRCh37 and GRCh38 are supported", ("lift_over_to_supported_build",)),
    "E_BUILD_CONFLICT": ("the declared build and the contig lengths name different builds, or the lengths name two builds", ("check_genome_build",)),
}
RECORD_CODES = {
    "E_RECORD_MALFORMED": "the data line has fewer than eight tab-separated columns",
    "E_MT_SEQUENCE_UNSUPPORTED": "the mitochondrial sequence of the file is not the 16,569-base rCRS",
}
_HEADER_COLUMNS = ("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO")
_ATTRIBUTE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)=("(?:[^"\\]|\\.)*"|[^,]*)')
_ID = re.compile(r"^[A-Za-z0-9_.:*<>-]{1,60}$")
_NUMBER = re.compile(r"^(?:[0-9]{1,3}|A|R|G|\.)$")
_LENGTH = re.compile(r"^[1-9][0-9]{0,9}$")
_POSITION = re.compile(r"^[1-9][0-9]{0,9}$")
_TYPES = ("Integer", "Float", "Flag", "Character", "String")
_STRUCTURED = ("INFO", "FORMAT", "FILTER", "ALT", "contig")
_GT_ALLELE = re.compile(r"^(?:\.|[0-9]{1,3})$")


@dataclass(frozen=True)
class VcfVariant:
    """One keyed ALT allele: `record` and `allele` are 1-based positions among the data lines and the ALT list (not coordinates)."""

    record: int
    allele: int
    key: str
    alignment: str
    notes: tuple[str, ...]
    calls: dict[str, str]  # sample pseudonym -> ref, het, hom, hemi or nocall; empty unless genotypes were asked for

    def to_dict(self) -> dict[str, Any]:
        """A JSON-like dict in a fixed order."""
        return {
            "record": self.record, "allele": self.allele, "key": self.key, "alignment": self.alignment, "notes": list(self.notes), "calls": dict(self.calls),
        }


@dataclass(frozen=True)
class Unresolved:
    """A record or allele with no key: its position, and a code. `allele` is 0 for a record that could not be split into alleles."""

    record: int
    allele: int
    code: str

    def to_dict(self) -> dict[str, Any]:
        """A JSON-like dict in a fixed order."""
        return {"record": self.record, "allele": self.allele, "code": self.code}


@dataclass(frozen=True)
class VcfClientOnly:
    """What stays with the caller: the file's sample names against the pseudonyms. Left out of `repr` and `to_dict`."""

    sample_map: dict[str, str]


@dataclass(frozen=True)
class VcfRead:
    """The result of `read_vcf`. `ok` is False for a refused file (see `code`); `variants` and `unresolved` are then empty."""

    ok: bool
    code: Optional[str]
    build: Optional[str]
    build_evidence: str  # declared, lengths, declared_and_lengths or none
    fileformat: Optional[str]
    sanitised_header: tuple[str, ...]
    header_dropped: dict[str, int]
    samples: tuple[str, ...]  # pseudonyms; empty unless genotypes were asked for
    genotype_columns_dropped: int
    variants: tuple[VcfVariant, ...]
    unresolved: tuple[Unresolved, ...]
    counts: dict[str, Any]
    client_only: VcfClientOnly = field(repr=False, default_factory=lambda: VcfClientOnly({}))

    @property
    def message(self) -> Optional[str]:
        """The static explanation of a refusal code, or None."""
        return None if self.code is None else VCF_CODES[self.code][0]

    @property
    def keys(self) -> list[str]:
        """Sorted distinct keys of the file."""
        return sorted({v.key for v in self.variants})

    def to_dict(self) -> dict[str, Any]:
        """Everything except `client_only`, in a fixed order, so that two reads of the same text give the same bytes."""
        return {
            "ok": self.ok, "code": self.code, "build": self.build, "build_evidence": self.build_evidence, "fileformat": self.fileformat,
            "sanitised_header": list(self.sanitised_header), "header_dropped": dict(self.header_dropped), "samples": list(self.samples),
            "genotype_columns_dropped": self.genotype_columns_dropped, "variants": [v.to_dict() for v in self.variants],
            "unresolved": [u.to_dict() for u in self.unresolved], "counts": self.counts,
        }

    def to_abstention(self) -> Abstention:
        """A refused file as IMP01's `Abstention` (reason `input_out_of_domain`). Raises ValueError for a file that was read."""
        if self.code is None:
            raise ValueError("a file that was read is not an abstention")
        return Abstention(
            reason=AbstentionReason.INPUT_OUT_OF_DOMAIN, detail=f"{self.code}: {VCF_CODES[self.code][0]}"[:300], code=self.code,
            resolves_with=[ResolveWith(action=action) for action in VCF_CODES[self.code][1]],
        )


def _header_class(key: str) -> str:
    low = key.lower()
    if low in ("reference", "assembly"):
        return "path_like"
    if "command" in low:
        return "command_line"
    if "date" in low:
        return "date"
    if low == "source":
        return "source"
    if low in ("sample", "pedigree", "pedigreedb"):
        return "sample_meta"
    return "other"


def _attributes(body: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in _ATTRIBUTE.finditer(body)}


def _structured_line(key: str, value: str) -> tuple[Optional[str], Optional[tuple[str, int]]]:
    """The rebuilt allow-listed line for `##key=<...>` and, for a contig, `(name, length)`; `(None, None)` when the line is not on the allow-list."""
    if not (value.startswith("<") and value.endswith(">")):
        return None, None
    attrs = _attributes(value[1:-1])
    ident = attrs.get("ID", "")
    if not _ID.match(ident):
        return None, None
    if key == "contig":
        length = attrs.get("length", "")
        if normalise_contig(ident) is None or not _LENGTH.match(length):
            return None, None
        return f"##contig=<ID={ident},length={length}>", (ident, int(length))
    if key == "FILTER" or key == "ALT":
        return f"##{key}=<ID={ident}>", None
    number, kind = attrs.get("Number", ""), attrs.get("Type", "")
    if not _NUMBER.match(number) or kind not in _TYPES:
        return None, None
    return f"##{key}=<ID={ident},Number={number},Type={kind}>", None


def _gt_calls(field_text: str, format_keys: list[str], alleles: int, counts: Counter) -> list[str]:
    """The call of a sample for each of `alleles` ALT alleles, from the GT subfield (`nocall` for anything unreadable)."""
    nocall = ["nocall"] * alleles
    if "GT" not in format_keys:
        return nocall
    parts = field_text.split(":")
    index = format_keys.index("GT")
    if index >= len(parts):
        return nocall
    gt = parts[index].replace("|", "/").split("/")
    if not gt or not all(_GT_ALLELE.match(x) for x in gt):
        counts["GT_UNREADABLE"] += 1
        return nocall
    if "." in gt:
        return nocall
    if len(gt) > 2:
        counts["PLOIDY_UNSUPPORTED"] += 1
        return nocall
    numbers = [int(x) for x in gt]
    out = []
    for allele in range(1, alleles + 1):
        carried = sum(1 for n in numbers if n == allele)
        if carried == 0:
            out.append("ref")
        elif carried < len(numbers):
            out.append("het")
        else:
            out.append("hemi" if len(numbers) == 1 else "hom")
    return out


def read_vcf(
    source: Union[str, Iterable[str]],
    *,
    build: Optional[str] = None,
    include_genotypes: bool = False,
    assume_left_aligned: bool = False,
    reference: Optional[ReferenceFetch] = None,
    max_records: int = MAX_RECORDS,
) -> VcfRead:
    """Read VCF or gVCF text into keys and unresolved records (contract in the module docstring). Bad content never raises; a refused file has `ok=False`."""
    if isinstance(source, str):
        lines: Iterable[str] = source.split("\n")
    elif isinstance(source, Iterable) and not isinstance(source, (bytes, bytearray)):
        lines = source
    else:
        return _refused("E_VCF_INPUT_TYPE")
    dropped: Counter = Counter()
    kept: list[str] = []
    contigs: dict[str, int] = {}
    fileformat: Optional[str] = None
    columns: Optional[list[str]] = None
    data: list[tuple[int, str]] = []
    for raw in lines:
        if not isinstance(raw, str):
            return _refused("E_VCF_INPUT_TYPE")
        line = raw.rstrip("\r\n")
        if not line:
            continue
        if line.startswith("##"):
            if columns is not None:
                return _refused("E_VCF_COLUMNS")
            key, _, value = line[2:].partition("=")
            if key == "fileformat":
                if not kept and fileformat is None and value in FILEFORMATS:
                    fileformat = value
                    kept.append(f"##fileformat={value}")
                else:
                    return _refused("E_VCF_VERSION")
                continue
            if fileformat is None:
                return _refused("E_VCF_VERSION")
            if key in _STRUCTURED:
                rebuilt, contig = _structured_line(key, value)
                if rebuilt is not None:
                    kept.append(rebuilt)
                    if contig is not None:
                        contigs[contig[0]] = contig[1]
                    continue
                dropped["other" if key != "contig" else "contig_noncanonical"] += 1
                continue
            dropped[_header_class(key)] += 1
            continue
        if line.startswith("#"):
            if fileformat is None:
                return _refused("E_VCF_VERSION")
            columns = line.split("\t")
            if columns[: len(_HEADER_COLUMNS)] != list(_HEADER_COLUMNS) or (len(columns) > 8 and columns[8] != "FORMAT"):
                return _refused("E_VCF_COLUMNS")
            continue
        if columns is None:
            return _refused("E_VCF_COLUMNS" if fileformat is not None else "E_VCF_VERSION")
        if len(data) >= max_records:
            return _refused("E_CAP_RECORDS")
        data.append((len(data) + 1, line))
    if fileformat is None:
        return _refused("E_VCF_VERSION")
    if columns is None:
        return _refused("E_VCF_COLUMNS")
    sample_names = columns[9:]
    n_samples = len(sample_names)
    chosen, evidence, problem = _decide_build(build, contigs)
    if problem is not None:
        return _refused(problem, fileformat=fileformat, header=tuple(kept), dropped=dropped, evidence=evidence)
    sample_map: dict[str, str] = {}
    if include_genotypes:
        if n_samples > MAX_SAMPLES:
            return _refused("E_CAP_SAMPLES", fileformat=fileformat, header=tuple(kept), dropped=dropped, build=chosen, evidence=evidence)
        if len(set(sample_names)) != n_samples:
            return _refused("E_VCF_DUPLICATE_SAMPLE", fileformat=fileformat, header=tuple(kept), dropped=dropped, build=chosen, evidence=evidence)
        sample_map = {name: f"{SAMPLE_PREFIX}{i}" for i, name in enumerate(sample_names, 1)}
    pseudonyms = tuple(sample_map.values())
    mt_length = next((n for raw, n in contigs.items() if normalise_contig(raw) == "MT"), None)
    mt_unusable = mt_length is not None and mt_length != MT_RCRS_LENGTH
    counts: Counter = Counter()
    notes_seen: Counter = Counter()
    variants: list[VcfVariant] = []
    unresolved: list[Unresolved] = []

    def unresolve(record: int, allele: int, code: str) -> None:
        counts["unresolved_total"] += 1
        counts["unresolved:" + code] += 1
        if len(unresolved) < UNRESOLVED_LIST_CAP:
            unresolved.append(Unresolved(record, allele, code))

    for number, text in data:
        fields = text.split("\t")
        counts["records"] += 1
        if len(fields) < 8:
            unresolve(number, 0, "E_RECORD_MALFORMED")
            continue
        chrom, pos_text, ref, alt_text = fields[0], fields[1], fields[3], fields[4]
        alts = alt_text.split(",")
        if alt_text == ".":
            counts["reference_sites"] += 1
            continue
        if all(a in PLACEHOLDER_ALTS for a in alts):
            counts["reference_blocks"] += 1
            continue
        format_keys = fields[8].split(":") if include_genotypes and len(fields) > 8 else []
        sample_fields = fields[9:9 + n_samples] if include_genotypes else []
        sample_calls = [
            _gt_calls(sample_fields[i] if i < len(sample_fields) else "", format_keys, len(alts), counts) for i in range(n_samples if include_genotypes else 0)
        ]
        for index, alt in enumerate(alts, 1):
            if alt in PLACEHOLDER_ALTS:
                counts["placeholder_alleles"] += 1
                continue
            if not _POSITION.match(pos_text):
                unresolve(number, index, "E_POS_INVALID")
                continue
            if mt_unusable and normalise_contig(chrom) == "MT":
                unresolve(number, index, "E_MT_SEQUENCE_UNSUPPORTED")
                continue
            result = normalise_variant(chrom, int(pos_text), ref, alt, build=chosen, assume_left_aligned=assume_left_aligned, reference=reference)
            if not result.ok or result.key is None:
                unresolve(number, index, result.code or "E_KEY_SYNTAX")
                continue
            for note in result.notes:
                notes_seen[note] += 1
            calls = {pseudonyms[i]: sample_calls[i][index - 1] for i in range(n_samples)} if include_genotypes else {}
            variants.append(VcfVariant(number, index, result.key, result.alignment or "not_needed", result.notes, calls))
    counts["keyed_alleles"] = len(variants)
    counts["distinct_keys"] = len({v.key for v in variants})
    counts["notes"] = dict(sorted(notes_seen.items()))
    if build is not None and chosen is not None and build != chosen:
        counts["notes"]["BUILD_TAG_NORMALISED"] = 1
    if build is not None and build.lower() == "hg19" and any(v.key.startswith("MT-") for v in variants):
        counts["notes"]["MT_UCSC_HG19_TAG"] = sum(1 for v in variants if v.key.startswith("MT-"))
    if include_genotypes:
        counts["gt_unreadable"] = counts.pop("GT_UNREADABLE", 0)
        counts["ploidy_unsupported"] = counts.pop("PLOIDY_UNSUPPORTED", 0)
    return VcfRead(
        ok=True, code=None, build=chosen, build_evidence=evidence, fileformat=fileformat, sanitised_header=tuple(kept),
        header_dropped=dict(sorted(dropped.items())), samples=pseudonyms, genotype_columns_dropped=0 if include_genotypes else n_samples,
        variants=tuple(variants), unresolved=tuple(unresolved), counts=_ordered(counts), client_only=VcfClientOnly(sample_map),
    )


def _ordered(counts: Counter) -> dict[str, Any]:
    plain = {k: v for k, v in counts.items() if k != "notes"}
    out = dict(sorted(plain.items()))
    if "notes" in counts:
        out["notes"] = counts["notes"]
    return out


def _decide_build(declared: Optional[str], contigs: dict[str, int]) -> tuple[Optional[str], str, Optional[str]]:
    """`(build, evidence, problem_code)` from the declared tag and the header contig lengths."""
    declared_build: Optional[str] = None
    if declared is not None:
        declared_build, why = build_status(declared)
        if declared_build is None:
            return None, "none", "E_BUILD_UNSUPPORTED" if why == "unsupported" else "E_BUILD_UNKNOWN"
    header_build, header_evidence = build_from_lengths(contigs)
    if header_evidence == "conflict":
        return None, "none", "E_BUILD_CONFLICT"
    if header_evidence == "unsupported":
        return None, "none", "E_BUILD_UNSUPPORTED"
    if declared_build is not None and header_build is not None:
        return (declared_build, "declared_and_lengths", None) if declared_build == header_build else (None, "none", "E_BUILD_CONFLICT")
    if declared_build is not None:
        return declared_build, "declared", None
    if header_build is not None:
        return header_build, "lengths", None
    return None, "none", "E_BUILD_UNKNOWN"


def _refused(
    code: str, *, fileformat: Optional[str] = None, header: tuple[str, ...] = (), dropped: Optional[Counter] = None, build: Optional[str] = None,
    evidence: str = "none",
) -> VcfRead:
    return VcfRead(
        ok=False, code=code, build=build, build_evidence=evidence, fileformat=fileformat, sanitised_header=header,
        header_dropped=dict(sorted((dropped or {}).items())), samples=(), genotype_columns_dropped=0, variants=(), unresolved=(), counts={},
    )


__all__ = [
    "FILEFORMATS", "MAX_RECORDS", "MAX_SAMPLES", "RECORD_CODES", "UNRESOLVED_LIST_CAP", "VCF_CODES", "Unresolved", "VcfClientOnly", "VcfRead", "VcfVariant",
    "read_vcf",
]
