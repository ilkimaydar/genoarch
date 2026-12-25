"""Sub-step 3b (SB2 sections 2, 4, 5): offline HGVS validation, normalisation and a local, case-scoped allele register.

What it does: classify a string (`chrom-pos-ref-alt` key or HGVS g., c., m., p.), parse a subset grammar (substitution, deletion, duplication, insertion,
delins,
intronic offsets, UTR positions; repeats and inversions are out of domain), resolve `accession.version` against a pinned set, map c. to the genome through the
exon
table, check REF against the pinned sequence (a mismatch is never repaired), normalise by trimming then shifting left for the key and 3-prime for the HGVS text,
and file every form of one allele under one key. Nothing is sent anywhere; the service lane (S) and the registry read lane (R) are NOT BUILT (SB2-08 and
SB2-09 carry
LICENCE and OWNER flags) and asking for them raises `LaneNotBuilt`.

The only reference asset is a SYNTHETIC one (`Reference.from_dict` reads the shape of SB2_examples/synthetic_reference.json). A real MANE and RefSeq asset
needs a licence
read (SB2-03, flag LICENCE) and is not built. A p. string never makes an allele: single-base candidates are listed and none is used. VALID means consistent
with the pinned
reference; it does not mean pathogenic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .codes import (
    CHECK_STATUSES,
    HGVS_CODES,
    HGVS_NO_COORDS_FOR_BUILD,
    HGVS_NOT_PINNED,
    HGVS_PROTEIN_ONLY,
    HGVS_STATUS_OF,
    HGVS_UNVERSIONED,
    KEYED_STATUSES,
    RUO_NOTICE,
    SB2_MESSAGES,
    SB2_RESOLVES,
    abstention,
)

VALIDATOR_NAME = "genoarch_annotate.hgvs3b"
VALIDATOR_VERSION = "0.1.0"
_COMP = str.maketrans("ACGT", "TGCA")
_BASES = "ACGT"
_AA3 = {
    "Ala": "A",
    "Arg": "R",
    "Asn": "N",
    "Asp": "D",
    "Cys": "C",
    "Gln": "Q",
    "Glu": "E",
    "Gly": "G",
    "His": "H",
    "Ile": "I",
    "Leu": "L",
    "Lys": "K",
    "Met": "M",
    "Phe": "F",
    "Pro": "P",
    "Ser": "S",
    "Thr": "T",
    "Trp": "W",
    "Tyr": "Y",
    "Val": "V",
}
# The standard genetic code in TCAG order (a textbook table, not read from a file in this session).
_CODE = "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG"
_CODON = {a + b + c: _CODE[16 * i + 4 * j + k] for i, a in enumerate("TCAG") for j, b in enumerate("TCAG") for k, c in enumerate("TCAG")}


class HgvsError(Exception):
    """A coded refusal for one string."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class LaneNotBuilt(ValueError):
    """The service lane (S) or the registry read lane (R) was requested; neither is built in this release."""


def comp(seq: str) -> str:
    return seq.translate(_COMP)


def rc(seq: str) -> str:
    return comp(seq)[::-1]


# --- the reference asset -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Contig:
    accession: str
    key_name: str
    sequence: str
    mito: bool


@dataclass(frozen=True)
class Transcript:
    accession: str  # with version
    gene: str
    contig: str
    strand: str
    exons: Tuple[Tuple[int, int], ...]  # 1-based inclusive, ascending
    cds_start_tx: int
    cds_end_tx: int
    mane: Optional[str]

    @property
    def exons_tx_order(self) -> List[Tuple[int, int]]:
        ordered = list(self.exons)
        return ordered if self.strand == "+" else ordered[::-1]

    @property
    def length(self) -> int:
        return sum(b - a + 1 for a, b in self.exons)

    def tx_to_g(self, position: int) -> int:
        remaining = position
        for a, b in self.exons_tx_order:
            size = b - a + 1
            if remaining <= size:
                return a + remaining - 1 if self.strand == "+" else b - remaining + 1
            remaining -= size
        raise HgvsError("HGVS_POSITION_OUT_OF_RANGE", "beyond the transcript end")

    def g_to_tx(self, g: int) -> Optional[int]:
        base = 0
        for a, b in self.exons_tx_order:
            if a <= g <= b:
                return base + (g - a + 1 if self.strand == "+" else b - g + 1)
            base += b - a + 1
        return None

    def region_of(self, g: int) -> Tuple[str, int]:
        for index, (a, b) in enumerate(self.exons):
            if a <= g <= b:
                return "exon", index
        for index, ((_, b1), (a2, _)) in enumerate(zip(self.exons, self.exons[1:])):
            if b1 < g < a2:
                return "intron", index
        return "outside", 0

    def _cstr(self, tx: int, offset: int = 0) -> str:
        if tx < self.cds_start_tx:
            base = "-%d" % (self.cds_start_tx - tx)
        elif tx > self.cds_end_tx:
            base = "*%d" % (tx - self.cds_end_tx)
        else:
            base = str(tx - self.cds_start_tx + 1)
        return base + ("%+d" % offset if offset else "")

    def c_to_g(self, text: str) -> int:
        """Genomic 1-based coordinate of a c. position such as `4`, `-3`, `*2`, `30+2`, `31-1`. Offsets are allowed only beside an exon edge."""
        match = _POSITION.match(text)
        if match is None:
            raise HgvsError("HGVS_SYNTAX")
        prefix, number, offset = match.group("pre"), int(match.group("n")), int(match.group("off") or 0)
        if number == 0:
            raise HgvsError("HGVS_POSITION_OUT_OF_RANGE", "there is no position 0")
        tx = self.cds_start_tx + number - 1 if prefix is None else (self.cds_start_tx - number if prefix == "-" else self.cds_end_tx + number)
        if tx < 1 or tx > self.length:
            raise HgvsError("HGVS_POSITION_OUT_OF_RANGE")
        g = self.tx_to_g(tx)
        if offset:
            step = 1 if self.strand == "+" else -1
            if offset > 0:
                at_edge = tx == self.length or self.tx_to_g(tx + 1) != g + step
            else:
                at_edge = tx == 1 or self.tx_to_g(tx - 1) != g - step
            if not at_edge:
                raise HgvsError("HGVS_OFFSET_NOT_AT_EXON_EDGE")
            g += step * offset
            if self.g_to_tx(g) is not None:
                raise HgvsError("HGVS_OFFSET_INSIDE_EXON")
        return g

    def g_to_c(self, g: int) -> str:
        """The c. position text of a genomic coordinate; an intronic base is written from its nearer exon edge (a tie goes to the upstream
        edge: UNVERIFIED pick)."""
        tx = self.g_to_tx(g)
        if tx is not None:
            return self._cstr(tx)
        for (_, b1), (a2, _) in zip(self.exons, self.exons[1:]):
            if b1 < g < a2:
                if self.strand == "+":
                    up, down, up_g, down_g = g - b1, a2 - g, b1, a2
                else:
                    up, down, up_g, down_g = a2 - g, g - b1, a2, b1
                if up <= down:
                    return self._cstr(self.g_to_tx(up_g) or 0, up)
                return self._cstr(self.g_to_tx(down_g) or 0, -down)
        raise HgvsError("HGVS_POSITION_OUT_OF_RANGE", "outside the transcript span")


class Reference:
    """A pinned reference: contigs with sequence, transcripts with an exon table, genes, a pinned transcript set and a build label."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        if data.get("synthetic") is not True:
            raise ValueError("this release reads only a SYNTHETIC reference asset (SB2-03 is not built)")
        self.build = str(data["build"])
        self.contigs: Dict[str, Contig] = {}
        for item in data["contigs"]:
            seq = str(item["sequence"])
            if set(seq) - set(_BASES) or len(seq) != int(item["length"]):
                raise ValueError("contig sequence must be A, C, G, T only with the stated length")
            self.contigs[item["accession"]] = Contig(item["accession"], str(item["key_name"]), seq, bool(item.get("mito", False)))
        self.by_key_name = {c.key_name: c for c in self.contigs.values()}
        self.transcripts: Dict[str, Transcript] = {}
        for item in data["transcripts"]:
            exons = tuple(sorted((int(a), int(b)) for a, b in item["exons"]))
            if item["contig"] not in self.contigs or item["strand"] not in "+-":
                raise ValueError("transcript contig or strand is invalid")
            if (
                any(a > b for a, b in exons)
                or any(b1 >= a2 for (_, b1), (a2, _) in zip(exons, exons[1:]))
                or exons[0][0] < 1
                or exons[-1][1] > len(self.contigs[item["contig"]].sequence)
            ):
                raise ValueError("exons must be sorted, disjoint and inside the contig")
            transcript = Transcript(
                item["accession"], item["gene"], item["contig"], item["strand"], exons, int(item["cds_start_tx"]), int(item["cds_end_tx"]), item.get("mane")
            )
            if (transcript.cds_end_tx - transcript.cds_start_tx + 1) % 3 or transcript.cds_end_tx > transcript.length:
                raise ValueError("the CDS must be a multiple of three and inside the transcript")
            self.transcripts[transcript.accession] = transcript
        self.pinned = frozenset(data["pinned_set"])
        self.mane_select = {t.gene: t.accession for t in self.transcripts.values() if t.mane == "select"}

    def tx_sequence(self, transcript: Transcript) -> str:
        sequence = self.contigs[transcript.contig].sequence
        return "".join(sequence[a - 1 : b] if transcript.strand == "+" else rc(sequence[a - 1 : b]) for a, b in transcript.exons_tx_order)


# --- the parser ----------------------------------------------------------------------------------------------------------------
_POS = r"(?:\*|-)?\d+(?:[+-]\d+)?"
_POSITION = re.compile(r"^(?P<pre>\*|-)?(?P<n>\d+)(?P<off>[+-]\d+)?$")
_HEAD = re.compile(
    r"^(?:(?P<acc>[A-Z]{2,5}_\d{6,9})(?:\.(?P<ver>\d+))?|(?P<gene>[A-Za-z][A-Za-z0-9-]{1,19}))(?:\([A-Za-z0-9-]+\))?:(?P<sys>[cgmnp])\.(?P<body>\S+)$"
)
_VCF = re.compile(r"^(?P<chrom>[0-9XY]+|MT)-(?P<pos>\d+)-(?P<ref>[ACGT]+)-(?P<alt>[ACGT]+)$")
_RANGE = r"(?P<s>%s)(?:_(?P<e>%s))?" % (_POS, _POS)
_BODIES = (
    ("delins", re.compile(r"^%sdelins(?P<seq>[ACGT]+)$" % _RANGE)),
    ("del", re.compile(r"^%sdel(?P<seq>[ACGT]+)?$" % _RANGE)),
    ("dup", re.compile(r"^%sdup(?P<seq>[ACGT]+)?$" % _RANGE)),
    ("ins", re.compile(r"^(?P<s>%s)_(?P<e>%s)ins(?P<seq>[ACGT]+)$" % (_POS, _POS))),
    ("sub", re.compile(r"^(?P<s>%s)(?P<ref>[ACGT])>(?P<alt>[ACGT])$" % _POS)),
    ("ident", re.compile(r"^%s=$" % _RANGE)),
    ("repeat", re.compile(r"^%s(?P<seq>[ACGT]+)\[\d+\]$" % _RANGE)),
    ("inv", re.compile(r"^%sinv$" % _RANGE)),
)
_PROTEIN = re.compile(r"^\(?(?P<ref>[A-Z][a-z]{2})(?P<pos>\d+)(?P<alt>[A-Z][a-z]{2})\)?$")


@dataclass(frozen=True)
class Parsed:
    acc: Optional[str]
    version: Optional[int]
    gene: Optional[str]
    system: str
    kind: str
    s: Optional[str] = None
    e: Optional[str] = None
    ref: Optional[str] = None
    alt: Optional[str] = None
    seq: Optional[str] = None
    protein: Optional[Tuple[str, int, str]] = None


def parse_hgvs(text: str) -> Parsed:
    """Parse the subset grammar. Raises HgvsError: HGVS_SYNTAX, or HGVS_OUT_OF_DOMAIN for repeats, inversions and other constructs outside the subset."""
    head = _HEAD.match(text)
    if head is None:
        raise HgvsError("HGVS_SYNTAX")
    acc, version = head.group("acc"), head.group("ver")
    system, body = head.group("sys"), head.group("body")
    base = dict(acc=acc, version=int(version) if version else None, gene=head.group("gene"), system=system)
    if system == "p":
        match = _PROTEIN.match(body)
        if match is None or match.group("ref") not in _AA3 or match.group("alt") not in _AA3:
            raise HgvsError("HGVS_SYNTAX")
        return Parsed(kind="protein", protein=(match.group("ref"), int(match.group("pos")), match.group("alt")), **base)
    for kind, pattern in _BODIES:
        match = pattern.match(body)
        if match:
            if kind in ("repeat", "inv"):
                raise HgvsError("HGVS_OUT_OF_DOMAIN", kind)
            groups = {k: v for k, v in match.groupdict().items() if v is not None}
            return Parsed(kind=kind, s=groups.get("s"), e=groups.get("e"), ref=groups.get("ref"), alt=groups.get("alt"), seq=groups.get("seq"), **base)
    if re.search(r"\[|inv|con|fus|\?|\(", body):
        raise HgvsError("HGVS_OUT_OF_DOMAIN", "unsupported syntax")
    raise HgvsError("HGVS_SYNTAX")


# --- normalisation -------------------------------------------------------------------------------------------------------------
Edit = Tuple[int, int, str]  # 0-based half-open [a, b) replaced by alt


def trim_edit(sequence: str, a: int, b: int, alt: str) -> Edit:
    """Remove the prefix, then the suffix, that the reference and the alternative share."""
    ref = sequence[a:b]
    i = 0
    while i < len(ref) and i < len(alt) and ref[i] == alt[i]:
        i += 1
    a, ref, alt = a + i, ref[i:], alt[i:]
    j = 0
    while j < len(ref) and j < len(alt) and ref[-1 - j] == alt[-1 - j]:
        j += 1
    if j:
        ref, alt = ref[: len(ref) - j], alt[: len(alt) - j]
    return a, a + len(ref), alt


def shift_edit(sequence: str, a: int, b: int, alt: str, direction: str) -> Edit:
    """Slide a pure deletion or insertion as far as it goes: `left` (VCF) or `right` (3-prime on the strand of `sequence`). Substitutions and delins stay."""
    ref = sequence[a:b]
    if (ref and alt) or (not ref and not alt):
        return a, b, alt
    if direction == "left":
        if not alt:
            while a > 0 and sequence[a - 1] == sequence[b - 1]:
                a, b = a - 1, b - 1
        else:
            while a > 0 and sequence[a - 1] == alt[-1]:
                alt, a, b = alt[-1] + alt[:-1], a - 1, b - 1
    else:
        if not alt:
            while b < len(sequence) and sequence[a] == sequence[b]:
                a, b = a + 1, b + 1
        else:
            while a < len(sequence) and sequence[a] == alt[0]:
                alt, a, b = alt[1:] + alt[0], a + 1, b + 1
    return a, b, alt


def vcf_parts(sequence: str, a: int, b: int, alt: str) -> Tuple[int, str, str]:
    """(1-based position, REF, ALT) of a left-shifted, trimmed edit; a pure indel gets one anchor base, taken on the right at the contig start."""
    ref = sequence[a:b]
    if ref and alt:
        return a + 1, ref, alt
    if a > 0:
        return a, sequence[a - 1 : b], sequence[a - 1] + alt
    return 1, sequence[a : b + 1], alt + sequence[b]


def normalise(sequence: str, a: int, b: int, alt: str) -> Tuple[Tuple[int, str, str], Edit, Edit]:
    """The VCF parts of the left-normalised edit, the trimmed edit as given, and the left-shifted edit."""
    trimmed = trim_edit(sequence, a, b, alt)
    left = shift_edit(sequence, *trimmed, "left")
    return vcf_parts(sequence, *left), trimmed, left


def _describe_edit(oriented: str, a: int, b: int, alt: str, position: Any, prefix: str) -> Tuple[str, str]:
    """HGVS text of a trimmed edit on `oriented`, placed 3-prime, and its kind (sub, delins, del, dup, ins)."""
    a, b, alt = shift_edit(oriented, a, b, alt, "right")
    ref = oriented[a:b]
    if ref and alt:
        if len(ref) == 1 and len(alt) == 1:
            return "%s%s%s>%s" % (prefix, position(a), ref, alt), "sub"
        first, last = position(a), position(b - 1)
        return ("%s%sdelins%s" % (prefix, first, alt) if b - a == 1 else "%s%s_%sdelins%s" % (prefix, first, last, alt)), "delins"
    if ref:
        first, last = position(a), position(b - 1)
        return ("%s%sdel" % (prefix, first) if b - a == 1 else "%s%s_%sdel" % (prefix, first, last)), "del"
    size = len(alt)
    if a >= size and oriented[a - size : a] == alt:
        first, last = position(a - size), position(a - 1)
        return ("%s%sdup" % (prefix, first) if size == 1 else "%s%s_%sdup" % (prefix, first, last)), "dup"
    return "%s%s_%sins%s" % (prefix, position(a - 1), position(a), alt), "ins"


def _strip_seq(body: str) -> str:
    """A stated del/dup sequence is dropped before the written and canonical bodies are compared."""
    return re.sub(r"(del|dup)[ACGT]+$", r"\1", body)


def _orient(strand: str, sequence: str, a: int, b: int, alt: str) -> Tuple[str, int, int, str]:
    if strand == "+":
        return sequence, a, b, alt
    n = len(sequence)
    return rc(sequence), n - b, n - a, rc(alt)


def describe(reference: Reference, contig: Contig, transcript: Optional[Transcript], edit: Edit) -> Tuple[str, str]:
    """Canonical HGVS text of a trimmed genomic edit: c. on the transcript when given, else g. (or m. on the mitochondrial contig), with its kind."""
    a, b, alt = edit
    sequence = contig.sequence
    if transcript is not None:
        oriented, oa, ob, oalt = _orient(transcript.strand, sequence, a, b, alt)
        n = len(sequence)

        def position(index: int) -> str:
            return transcript.g_to_c(index + 1 if transcript.strand == "+" else n - index)

        text, kind = _describe_edit(oriented, oa, ob, oalt, position, "c.")
        return "%s:%s" % (transcript.accession, text), kind
    text, kind = _describe_edit(sequence, a, b, alt, lambda index: str(index + 1), "m." if contig.mito else "g.")
    return "%s:%s" % (contig.accession, text), kind


def exon_edge_flag(transcript: Transcript, sequence: str, a: int, b: int, alt: str) -> bool:
    """True when equivalent placements of an indel reach both sides of an exon edge (SB2 section 4 step 5: HGVS_SHIFT_AT_EXON_EDGE)."""
    left_a, _, _ = shift_edit(sequence, a, b, alt, "left")
    right_a, right_b, _ = shift_edit(sequence, a, b, alt, "right")
    if right_a == left_a:
        return False
    touched = range(left_a - 1, right_a + 1) if alt else range(left_a, right_b)
    return len({transcript.region_of(i + 1) for i in touched if 0 <= i < len(sequence)}) > 1


def equivalent_placements(sequence: str, a: int, b: int, alt: str) -> List[int]:
    """Brute force: every start index whose edit yields the same sequence. An independent check of `shift_edit` (used by the tests)."""
    edited = sequence[:a] + alt + sequence[b:]
    ref = sequence[a:b]
    found: List[int] = []
    if ref and not alt:
        size = len(ref)
        found = [i for i in range(0, len(sequence) - size + 1) if sequence[:i] + sequence[i + size :] == edited]
    elif alt and not ref:
        size = len(alt)
        found = [i for i in range(0, len(sequence) + 1) if edited[:i] == sequence[:i] and edited[i + size :] == sequence[i:]]
    else:
        found = [a]
    return found


# --- one string -----------------------------------------------------------------------------------------------------------------
def _check(ref: str, text: str, origin: str, run_utc: str) -> Dict[str, Any]:
    return {
        "ref": ref,
        "input": text,
        "status": "UNRESOLVED",
        "codes": [],
        "lane": "L",
        "origin": origin,
        "validator": {"name": VALIDATOR_NAME, "version": VALIDATOR_VERSION, "run_utc": run_utc},
    }


def _finish(check: Dict[str, Any], codes: Iterable[str], status: Optional[str] = None) -> Dict[str, Any]:
    codes = sorted(set(codes))
    check["codes"] = codes
    if status is None:
        errors = [HGVS_STATUS_OF[c] for c in codes if c in HGVS_STATUS_OF]
        status = errors[0] if errors else "VALID"
    check["status"] = status
    return check


def _genomic_edit(transcript: Optional[Transcript], contig: Contig, parsed: Parsed) -> Tuple[int, int, str]:
    """The 0-based half-open genomic edit of a parsed c., g. or m. event; the REF written in the string is checked against the contig."""
    sequence = contig.sequence

    def position(text: str) -> int:
        if transcript is not None:
            return transcript.c_to_g(text)
        if re.match(r"^\d+$", text) is None:
            raise HgvsError("HGVS_SYNTAX")
        value = int(text)
        if value < 1 or value > len(sequence):
            raise HgvsError("HGVS_POSITION_OUT_OF_RANGE")
        return value

    minus = transcript is not None and transcript.strand == "-"
    first = position(parsed.s or "")
    last = position(parsed.e) if parsed.e else first
    lo, hi = (last, first) if minus else (first, last)
    if lo > hi:
        raise HgvsError("HGVS_RANGE_ORDER")

    def orient_seq(text: str) -> str:
        return rc(text) if minus else text

    if parsed.kind == "sub":
        genome_ref = orient_seq(parsed.ref or "")
        if sequence[lo - 1] != genome_ref:
            raise HgvsError("HGVS_REF_MISMATCH")
        if parsed.ref == parsed.alt:
            raise HgvsError("HGVS_REF_EQ_ALT")
        return lo - 1, lo, orient_seq(parsed.alt or "")
    if parsed.kind in ("del", "dup", "delins"):
        if parsed.seq and parsed.kind != "delins" and sequence[lo - 1 : hi] != orient_seq(parsed.seq):
            raise HgvsError("HGVS_REF_MISMATCH")
        if parsed.kind == "del":
            return lo - 1, hi, ""
        if parsed.kind == "dup":
            return hi, hi, sequence[lo - 1 : hi]
        return lo - 1, hi, orient_seq(parsed.seq or "")
    if parsed.kind == "ins":
        if hi - lo != 1:
            raise HgvsError("HGVS_INS_FLANKS")
        return lo, lo, orient_seq(parsed.seq or "")
    raise HgvsError("HGVS_SYNTAX")


def _protein_candidates(reference: Reference, transcript: Transcript, parsed: Parsed) -> List[str]:
    """Single-base changes that give the stated amino-acid change (listed, never used). A reference residue that differs is HGVS_REF_MISMATCH."""
    ref_aa, number, alt_aa = parsed.protein or ("", 0, "")
    cds_length = transcript.cds_end_tx - transcript.cds_start_tx + 1
    if number < 1 or number * 3 > cds_length:
        raise HgvsError("HGVS_POSITION_OUT_OF_RANGE")
    sequence = reference.tx_sequence(transcript)
    first_tx = transcript.cds_start_tx + 3 * (number - 1)
    codon = sequence[first_tx - 1 : first_tx + 2]
    if _CODON.get(codon) != _AA3[ref_aa]:
        raise HgvsError("HGVS_REF_MISMATCH")
    contig = reference.contigs[transcript.contig]
    keys = set()
    for offset in range(3):
        for base in _BASES:
            if base == codon[offset]:
                continue
            changed = codon[:offset] + base + codon[offset + 1 :]
            if _CODON[changed] == _AA3[alt_aa]:
                g = transcript.tx_to_g(first_tx + offset)
                ref_base = contig.sequence[g - 1]
                keys.add("%s-%d-%s-%s" % (contig.key_name, g, ref_base, base if transcript.strand == "+" else comp(base)))
    return sorted(keys, key=lambda key: (int(key.split("-")[1]), key))


def analyse(reference: Reference, text: str, ref_id: str, origin: str, case_build: str, run_utc: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Validate one string. Returns the Check and a private info dictionary (contig, edit, forms) that the register reads."""
    check = _check(ref_id, text, origin, run_utc)
    info: Dict[str, Any] = {}
    text = text.strip()
    try:
        vcf = _VCF.match(text)
        if vcf:
            return _analyse_vcf(reference, check, info, vcf, case_build)
        parsed = parse_hgvs(text)
        return _analyse_hgvs(reference, check, info, text, parsed, case_build)
    except HgvsError as error:
        codes = [error.code]
        if error.code == "HGVS_OUT_OF_DOMAIN":
            return _finish(check, codes, "OUT_OF_DOMAIN"), info
        return _finish(check, codes), info


def _analyse_vcf(
    reference: Reference, check: Dict[str, Any], info: Dict[str, Any], match: "re.Match[str]", case_build: str
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if case_build != reference.build:
        raise HgvsError(HGVS_NO_COORDS_FOR_BUILD)
    contig = reference.by_key_name.get(match.group("chrom"))
    pos, ref, alt = int(match.group("pos")), match.group("ref"), match.group("alt")
    if contig is None or pos < 1 or pos - 1 + len(ref) > len(contig.sequence):
        raise HgvsError("HGVS_POSITION_OUT_OF_RANGE")
    if contig.sequence[pos - 1 : pos - 1 + len(ref)] != ref:
        raise HgvsError("HGVS_REF_MISMATCH")
    if ref == alt:
        raise HgvsError("HGVS_REF_EQ_ALT")
    parts, trimmed, _ = normalise(contig.sequence, pos - 1, pos - 1 + len(ref), alt)
    key = "%s-%d-%s-%s" % (contig.key_name, *parts)
    codes = [] if key == match.group(0) else ["HGVS_VCF_NOT_NORMALIZED"]
    check.update(key=key, canonical=key)
    info.update(contig=contig, trimmed=trimmed, transcript=None)
    return _finish(check, codes, "VALID" if not codes else "VALID_NORMALIZED"), info


def _analyse_hgvs(
    reference: Reference, check: Dict[str, Any], info: Dict[str, Any], text: str, parsed: Parsed, case_build: str
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    codes: List[str] = []
    assumed = False
    accession = parsed.acc
    if parsed.gene is not None:  # gene symbol only: MANE Select, flagged
        accession = reference.mane_select.get(parsed.gene)
        if accession is None:
            raise HgvsError(HGVS_NOT_PINNED)
        assumed = True
        codes.append("HGVS_GENE_ONLY_MANE_SELECT")
        version_text = accession
    else:
        if parsed.version is None:
            raise HgvsError(HGVS_UNVERSIONED)
        version_text = "%s.%d" % (parsed.acc, parsed.version)
    check["accession_version"] = version_text
    if (
        parsed.system == "n"
        or (parsed.system in ("c", "p") and version_text not in reference.pinned)
        or (parsed.system in ("g", "m") and version_text not in reference.contigs)
    ):
        raise HgvsError(HGVS_NOT_PINNED)
    if case_build != reference.build:
        raise HgvsError(HGVS_NO_COORDS_FOR_BUILD)
    transcript = reference.transcripts.get(version_text) if parsed.system in ("c", "p") else None
    contig = reference.contigs[transcript.contig] if transcript is not None else reference.contigs.get(version_text)
    if (parsed.system in ("c", "p") and transcript is None) or contig is None:
        raise HgvsError(HGVS_NOT_PINNED)
    if (parsed.system == "g" and contig.mito) or (parsed.system == "m" and not contig.mito):
        raise HgvsError("HGVS_SYSTEM_MISMATCH")
    if parsed.kind == "protein":
        assert transcript is not None
        candidates = _protein_candidates(reference, transcript, parsed)
        check["candidates"] = candidates
        check["detail"] = "%d single-base candidates" % len(candidates)
        return _finish(check, [HGVS_PROTEIN_ONLY], "NOT_AN_ALLELE"), info
    if parsed.kind == "ident":
        return _finish(check, ["HGVS_IDENTITY"], "NOT_AN_ALLELE"), info
    a, b, alt = _genomic_edit(transcript, contig, parsed)
    parts, trimmed, _ = normalise(contig.sequence, a, b, alt)
    key = "%s-%d-%s-%s" % (contig.key_name, *parts)
    canonical, kind = describe(reference, contig, transcript, trimmed)
    # the written body and the canonical body are compared as text (a stated del/dup sequence is not part of the comparison);
    # a difference gets exactly one code that names its cause, in this order
    written_body = _strip_seq(text.split(":", 1)[1][2:])
    canonical_body = canonical.split(":", 1)[1][2:]
    changed = written_body != canonical_body
    if changed:
        if parsed.kind == "ins" and kind == "dup":
            codes.append("HGVS_INS_IS_DUP")
        elif parsed.kind in ("del", "dup", "ins"):
            oriented, oa, ob, oalt = _orient(transcript.strand if transcript else "+", contig.sequence, *trimmed)
            moved = shift_edit(oriented, oa, ob, oalt, "right")[0] != oa  # only the placement counts: an insertion rotates its own text
            codes.append("HGVS_NOT_3PRIME" if moved else "HGVS_FORM_CHANGED")
        elif parsed.kind == "delins":
            codes.append("HGVS_DELINS_SIMPLIFIED")
        else:
            codes.append("HGVS_FORM_CHANGED")
    if transcript is not None and exon_edge_flag(transcript, contig.sequence, *trimmed):
        codes.append("HGVS_SHIFT_AT_EXON_EDGE")
    status = "VALID_ASSUMED" if assumed else ("VALID_NORMALIZED" if changed else "VALID")
    check.update(key=key, canonical=canonical)
    info.update(contig=contig, trimmed=trimmed, transcript=transcript, system=parsed.system, written=text if (changed or assumed) else None)
    return _finish(check, codes, status), info


# --- the register and the whole run -------------------------------------------------------------------------------------------
_KIND_RANK = {"hgvs_c": 0, "hgvs_g": 1, "hgvs_m": 2, "vcf": 3}


def _form_kind(system: Optional[str]) -> str:
    return {"c": "hgvs_c", "g": "hgvs_g", "m": "hgvs_m"}.get(system or "", "vcf")


def build_register(
    reference: Reference, checks: Sequence[Dict[str, Any]], infos: Mapping[str, Dict[str, Any]], date: str
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """One Allele per key with every form that was seen (canonical, as written, genomic and VCF), refs, origin and the graph edges `same_allele`."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for check in checks:
        if check["status"] in KEYED_STATUSES and check.get("key"):
            groups.setdefault(check["key"], []).append(check)
    alleles: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    for key in sorted(groups):
        members = groups[key]
        forms: Dict[Tuple[str, str, bool], Dict[str, Any]] = {}
        transcript_info: Optional[Dict[str, Any]] = None
        for check in members:
            info = infos[check["ref"]]
            system = info.get("system")
            kind = _form_kind(system) if system else "vcf"
            forms[(check["canonical"], kind, False)] = {"text": check["canonical"], "kind": kind}
            if info.get("written"):
                forms[(info["written"], kind, True)] = {"text": info["written"], "kind": kind, "as_written": True}
            contig = info["contig"]
            genomic = describe(reference, contig, None, info["trimmed"])[0]
            gkind = "hgvs_m" if contig.mito else "hgvs_g"
            forms[(genomic, gkind, False)] = {"text": genomic, "kind": gkind}
            forms[(key, "vcf", False)] = {"text": key, "kind": "vcf"}
            if info.get("transcript") is not None and transcript_info is None:
                transcript_info = {"acc_version": info["transcript"].accession, "mane": info["transcript"].mane}
            edges.append({"from": check["ref"], "to": key, "type": "same_allele", "source": "3b", "date": date})
        ordered = sorted(forms.values(), key=lambda f: (_KIND_RANK[f["kind"]], bool(f.get("as_written")), f["text"]))
        origins = sorted({check["origin"] for check in members})
        alleles.append(
            {
                "key": key,
                "build": reference.build,
                "forms": ordered,
                "refs": sorted(check["ref"] for check in members),
                "origins": origins,
                "origin": "patient" if "patient" in origins else "public",
                "transcript": transcript_info,
                "vrs": None,
                "caid": None,
            }
        )
    edges.sort(key=lambda e: (e["from"], e["to"]))
    return alleles, edges


def run_3b(
    reference: Reference,
    items: Sequence[Mapping[str, Any]],
    *,
    case_id: str,
    build: str,
    run_utc: str,
    lanes: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Run sub-step 3b over `items` (`{ref, text, origin}`) and return Output3b. `build` is the case build; `run_utc` stamps the validator and the resources."""
    if lanes and (lanes.get("service", "off") != "off" or lanes.get("registry_read", "off") != "off"):
        raise LaneNotBuilt("the service lane (SB2-08) and the registry read lane (SB2-09) are not built in this release")
    date = run_utc[:10]
    checks: List[Dict[str, Any]] = []
    infos: Dict[str, Dict[str, Any]] = {}
    seen = set()
    for item in items:
        ref_id, text, origin = str(item["ref"]), str(item["text"]), str(item.get("origin", "patient"))
        if ref_id in seen or origin not in ("patient", "public"):
            raise ValueError("each item needs a unique ref and an origin of patient or public")
        seen.add(ref_id)
        check, info = analyse(reference, text, ref_id, origin, build, run_utc)
        checks.append(check)
        infos[ref_id] = info
    abstentions: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for check in sorted(checks, key=lambda c: c["ref"]):
        code = next((c for c in check["codes"] if c in (HGVS_UNVERSIONED, HGVS_NOT_PINNED, HGVS_NO_COORDS_FOR_BUILD, HGVS_PROTEIN_ONLY)), None)
        if code:
            parsed_acc = (check["input"].split(":")[0].split("(")[0]) if ":" in check["input"] else check["input"]
            abstentions.append(
                abstention(
                    code,
                    SB2_MESSAGES,
                    [SB2_RESOLVES[code]],
                    extra={"refs": [check["ref"]]},
                    text=check["input"],
                    acc=parsed_acc,
                    build=build,
                    n=len(check.get("candidates", [])),
                )
            )
        if check["status"] == "OUT_OF_DOMAIN":
            excluded.append({"id": check["ref"], "reason": "out_of_domain", "evidence": check["codes"][0]})
    alleles, edges = build_register(reference, checks, infos, date)
    keyed = sum(1 for c in checks if c["status"] in KEYED_STATUSES)
    verdict = "complete" if not abstentions else ("partial" if keyed else "abstained")
    counts = {
        "in": len(checks),
        "keyed": keyed,
        "alleles": len(alleles),
        "abstained_items": len(abstentions),
        "out_of_domain": len(excluded),
        "invalid": sum(1 for c in checks if c["status"] == "INVALID"),
        "by_status": {status: sum(1 for c in checks if c["status"] == status) for status in CHECK_STATUSES},
    }
    resources = [
        {"name": VALIDATOR_NAME, "version": VALIDATOR_VERSION, "released": date, "endpoint": "local", "retrieved_utc": run_utc},
        {"name": "pinned transcript set", "version": reference.build, "released": date, "endpoint": "local", "retrieved_utc": run_utc},
    ]
    return {
        "notice": RUO_NOTICE,
        "case_id": case_id,
        "verdict": verdict,
        "abstentions": abstentions,
        "resources": resources,
        "checks": sorted(checks, key=lambda c: c["ref"]),
        "alleles": alleles,
        "excluded": excluded,
        "counts": counts,
        "graph_edges": edges,
        "risk_ledger": {"stage": "3b", "guarantee": "none"},
    }


__all__ = ["HGVS_CODES", "HgvsError", "LaneNotBuilt", "Reference", "analyse", "build_register", "describe", "normalise", "parse_hgvs", "run_3b"]
