"""Variant key library (SF4 task 3): `chrom-pos-ref-alt` from the many ways a variant is written, or a coded refusal.

The key is the SF4 and CaseSpec form: contigs `1` to `22`, `X`, `Y`, `MT` (no `chr`), a 1-based position, upper-case ACGT alleles of at most 50
bases, joined by `-`. Nothing here reads the network, a file or the clock, and a refusal never repeats the input it refused.

Order of checks (a browser implementation must follow it so that the same input gives the same code; `vectors/variant_key.vectors.json` pins it):

1. types; 2. contig; 3. build tag (only when one is given); 4. position; 5. ALT specials (`.`, `*`, `<..>`, breakends), then REF, then ALT base checks;
6. upper-casing; 7. the REF allele lies inside the contig (only when a build is given); 8. REF equal to ALT; 9. REF against the reference sequence
(only when one is given); 10. trimming; 11. left alignment; 12. the 50-base cap on the trimmed alleles; 13. the key is built and matched once more.

Trimming (no reference needed): remove the bases the alleles share at the right end, keeping one base in each, then at the left end (the position
moves right), keeping one base in each. Left alignment is decided like this, and only the third case needs more than the alleles:

* equal lengths (SNV, MNV): no alignment question;
* an insertion or deletion whose last bases differ: the usual normalisation cannot move it, so it is already left-aligned (provable offline);
* an insertion or deletion whose last bases are equal (the one-base allele equals the last base of the other, as in `A -> AA` or `GA -> G`): it can
  slide left through a repeat, so the key needs the reference sequence (`reference=`), or the caller's statement that the record is already
  left-aligned (`assume_left_aligned=True`, recorded as `asserted`). Otherwise it is refused with `E_ALIGNMENT_UNVERIFIED`.

Normalisation stays weak in low-complexity regions even then (VCF 5.7, as SF4 says); this library does not claim more than the rules above.
VCF's allele rules (case-insensitive bases, `*`, `<ID>`, breakends) are quoted from memory of the VCF specification, not from the text (UNVERIFIED).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Optional, Union

from genoarch_schema import Abstention, AbstentionReason, ResolveWith

from .contigs import build_status, contig_length, normalise_contig

KEY_PATTERN = re.compile(r"^(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,50}-[ACGT]{1,50}$")  # the CaseSpec VariantKey pattern
KEY_PATTERN_TEXT = KEY_PATTERN.pattern
MAX_ALLELE = 50
MAX_RAW_ALLELE = 1000
MAX_POSITION = 9_999_999_999
MAX_LEFT_SHIFT = 10_000
_BASES = frozenset("ACGT")
_AMBIGUITY = frozenset("ACGTNRYSWKMBDHV")
_SEPARATORS = ("-", ":", "_")

# code -> (message, resolves_with actions). The messages never contain input. The A10 reason of a refusal is INPUT_OUT_OF_DOMAIN unless listed below.
KEY_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "E_INPUT_TYPE": ("contig, position and alleles must be a string, an integer and two strings", ()),
    "E_CONTIG_UNKNOWN": ("the contig is not 1 to 22, X, Y or MT (with or without chr)", ()),
    "E_BUILD_UNKNOWN": ("the build tag is not recognised", ("name_genome_build",)),
    "E_BUILD_UNSUPPORTED": ("the build is recognised but only GRCh37 and GRCh38 are supported", ("lift_over_to_supported_build",)),
    "E_POS_INVALID": ("the position must be an integer from 1 to 9999999999 (1-based)", ()),
    "E_POS_OUT_OF_RANGE": ("the REF allele ends beyond the end of the contig in this build", ("check_genome_build",)),
    "E_ALLELE_EMPTY": ("an allele is empty; VCF alleles carry an anchor base", ()),
    "E_NO_ALT": ("the ALT is the missing value, so the record is not a variant", ()),
    "E_SPANNING_DELETION": ("the ALT is the * allele (a deletion that starts upstream), which has no key", ()),
    "E_SYMBOLIC_ALLELE": ("the allele is symbolic (<...>); structural variants have no key", ()),
    "E_BREAKEND": ("the allele is a breakend; breakends have no key", ()),
    "E_ALLELE_AMBIGUOUS_BASE": ("an allele holds N or another ambiguity code; keys take A, C, G and T only", ()),
    "E_ALLELE_INVALID": ("an allele holds a character other than A, C, G and T", ()),
    "E_ALLELE_TOO_LONG": ("an allele is longer than the cap (1000 raw, 50 after trimming); long variants are structural", ()),
    "E_NOT_A_VARIANT": ("REF and ALT are the same", ()),
    "E_ALIGNMENT_UNVERIFIED": ("this insertion or deletion may slide left in a repeat; placing it needs the reference", ("supply_reference_sequence",)),
    "E_REF_MISMATCH": ("the REF allele differs from the reference sequence at this position", ("check_genome_build",)),
    "E_REFERENCE_UNAVAILABLE": ("the reference sequence could not be read for this position", ("supply_reference_sequence",)),
    "E_LEFT_ALIGNMENT_LIMIT": ("left alignment would pass the start of the contig or the shift limit", ()),
    "E_KEY_SYNTAX": ("the text is not of the form contig, position, REF, ALT", ()),
}
_REASON_OVERRIDE = {"E_ALIGNMENT_UNVERIFIED": AbstentionReason.AMBIGUOUS_MAPPING, "E_REFERENCE_UNAVAILABLE": AbstentionReason.NO_EVIDENCE_FOUND}

ReferenceFetch = Callable[[str, int, int], str]
"""`reference(contig, start, end)` returns the bases from `start` to `end` inclusive (1-based) of the canonical contig, or raises."""


@dataclass(frozen=True)
class KeyResult:
    """The outcome for one variant: `ok` with a key and its parts, or a refusal `code`. `notes` list what was changed on the way (sorted, no values)."""

    ok: bool
    key: Optional[str] = None
    contig: Optional[str] = None
    pos: Optional[int] = None
    ref: Optional[str] = None
    alt: Optional[str] = None
    build: Optional[str] = None
    variant_class: Optional[str] = None
    alignment: Optional[str] = None
    code: Optional[str] = None
    notes: tuple[str, ...] = ()

    @property
    def message(self) -> Optional[str]:
        """The static explanation of the refusal code, or None for a key."""
        return None if self.code is None else KEY_CODES[self.code][0]

    @property
    def resolves_with(self) -> tuple[str, ...]:
        """Action tokens that would settle a refusal (names of what to supply; they are my picks, see the README)."""
        return () if self.code is None else KEY_CODES[self.code][1]

    def to_dict(self) -> dict[str, Any]:
        """A JSON-like dict with every field, in a fixed order."""
        return {
            "ok": self.ok, "key": self.key, "contig": self.contig, "pos": self.pos, "ref": self.ref, "alt": self.alt, "build": self.build,
            "variant_class": self.variant_class, "alignment": self.alignment, "code": self.code, "notes": list(self.notes),
        }

    def to_abstention(self) -> Abstention:
        """A refusal as IMP01's `Abstention` (reason `input_out_of_domain` unless noted in `_REASON_OVERRIDE`). Raises ValueError for a key."""
        if self.ok or self.code is None:
            raise ValueError("a key is not an abstention")
        return Abstention(
            reason=_REASON_OVERRIDE.get(self.code, AbstentionReason.INPUT_OUT_OF_DOMAIN),
            detail=f"{self.code}: {KEY_CODES[self.code][0]}"[:300],
            code=self.code,
            resolves_with=[ResolveWith(action=action) for action in self.resolves_with],
        )


def _refuse(code: str, notes: Sequence[str] = (), build: Optional[str] = None) -> KeyResult:
    return KeyResult(ok=False, code=code, build=build, notes=tuple(sorted(set(notes))))


def _alt_special(alt: str) -> Optional[str]:
    if alt == ".":
        return "E_NO_ALT"
    if alt == "*":
        return "E_SPANNING_DELETION"
    if len(alt) >= 2 and alt[0] == "<" and alt[-1] == ">":
        return "E_SYMBOLIC_ALLELE"
    if "[" in alt or "]" in alt or (len(alt) >= 2 and (alt[0] == "." or alt[-1] == ".")):
        return "E_BREAKEND"
    return None


def _base_problem(allele: str) -> Optional[str]:
    if allele == "":
        return "E_ALLELE_EMPTY"
    if len(allele) > MAX_RAW_ALLELE:
        return "E_ALLELE_TOO_LONG"
    upper = allele.upper()
    if set(upper) <= _BASES:
        return None
    return "E_ALLELE_AMBIGUOUS_BASE" if set(upper) <= _AMBIGUITY else "E_ALLELE_INVALID"


def _trim(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    """Right-trim shared bases, then left-trim them, keeping one base in each allele."""
    while len(ref) > 1 and len(alt) > 1 and ref[-1] == alt[-1]:
        ref, alt = ref[:-1], alt[:-1]
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt = ref[1:], alt[1:]
        pos += 1
    return pos, ref, alt


class _ReferenceError(Exception):
    pass


def _read(reference: ReferenceFetch, contig: str, start: int, end: int) -> str:
    try:
        text = reference(contig, start, end)
    except Exception as exc:  # the callable is the caller's; any failure is the same refusal
        raise _ReferenceError from exc
    if not isinstance(text, str) or len(text) != end - start + 1 or not set(text.upper()) <= _BASES:
        raise _ReferenceError
    return text.upper()


def _left_align(contig: str, pos: int, ref: str, alt: str, reference: ReferenceFetch) -> tuple[int, str, str]:
    """The usual normalisation loop: trim on the right, extend on the left by one reference base when an allele empties, repeat, then trim on the left."""
    shifts = 0
    while True:
        changed = False
        if ref and alt and ref[-1] == alt[-1]:
            ref, alt = ref[:-1], alt[:-1]
            changed = True
        if not ref or not alt:
            shifts += 1
            if pos <= 1 or shifts > MAX_LEFT_SHIFT:
                raise _LeftLimit
            base = _read(reference, contig, pos - 1, pos - 1)
            ref, alt = base + ref, base + alt
            pos -= 1
            changed = True
        if not changed:
            break
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt = ref[1:], alt[1:]
        pos += 1
    return pos, ref, alt


class _LeftLimit(Exception):
    pass


def _variant_class(ref: str, alt: str) -> str:
    if len(ref) == 1 and len(alt) == 1:
        return "snv"
    if len(ref) == len(alt):
        return "mnv"
    if len(ref) == 1 and alt[0] == ref:
        return "insertion"
    if len(alt) == 1 and ref[0] == alt:
        return "deletion"
    return "indel"


def normalise_variant(
    contig: Any,
    pos: Any,
    ref: Any,
    alt: Any,
    *,
    build: Any = None,
    assume_left_aligned: bool = False,
    reference: Optional[ReferenceFetch] = None,
    zero_based: bool = False,
) -> KeyResult:
    """The key of one variant (one ALT allele) or a coded refusal; see the module docstring for the order of checks and the alignment rules.

    `build` is a tag such as `hg38` or `GRCh37`; without one the position is not checked against the contig length. `zero_based=True` reads
    `pos` as a 0-based start (BED, MME). `reference` is the sequence source for REF checks and left alignment; `assume_left_aligned` is the
    caller's statement for records that the reference cannot settle, and is recorded as such.
    """
    if not (isinstance(contig, str) and isinstance(ref, str) and isinstance(alt, str)) or isinstance(pos, bool) or not isinstance(pos, int):
        return _refuse("E_INPUT_TYPE")
    notes: set[str] = set()
    name = normalise_contig(contig)
    if name is None:
        return _refuse("E_CONTIG_UNKNOWN")
    bare = contig[3:] if contig[:3].lower() == "chr" else contig
    if bare is not contig:
        notes.add("CHR_PREFIX_STRIPPED")
    if bare.upper() == "M":
        notes.add("MITO_ALIAS_TO_MT")
    canonical_build: Optional[str] = None
    if build is not None:
        canonical_build, problem = build_status(build)
        if canonical_build is None:
            return _refuse("E_BUILD_UNSUPPORTED" if problem == "unsupported" else "E_BUILD_UNKNOWN", notes)
        if build != canonical_build:
            notes.add("BUILD_TAG_NORMALISED")
        if name == "MT" and build.lower() == "hg19":
            notes.add("MT_UCSC_HG19_TAG")
    start = pos + 1 if zero_based else pos
    if start < 1 or start > MAX_POSITION:
        return _refuse("E_POS_INVALID", notes, canonical_build)
    special = _alt_special(alt)
    if special is not None:
        return _refuse(special, notes, canonical_build)
    problem_code = _base_problem(ref) or _base_problem(alt)
    if problem_code is not None:
        return _refuse(problem_code, notes, canonical_build)
    if ref != ref.upper() or alt != alt.upper():
        notes.add("ALLELES_UPPERCASED")
    ref, alt = ref.upper(), alt.upper()
    if canonical_build is not None and start + len(ref) - 1 > contig_length(canonical_build, name):
        return _refuse("E_POS_OUT_OF_RANGE", notes, canonical_build)
    if ref == alt:
        return _refuse("E_NOT_A_VARIANT", notes, canonical_build)
    try:
        if reference is not None and _read(reference, name, start, start + len(ref) - 1) != ref:
            return _refuse("E_REF_MISMATCH", notes, canonical_build)
        trimmed_pos, trimmed_ref, trimmed_alt = _trim(start, ref, alt)
        if (trimmed_pos, trimmed_ref, trimmed_alt) != (start, ref, alt):
            notes.add("TRIMMED_COMMON_BASES")
        alignment = "not_needed"
        if len(trimmed_ref) != len(trimmed_alt) and trimmed_ref[-1] == trimmed_alt[-1]:
            if reference is not None:
                aligned = _left_align(name, trimmed_pos, trimmed_ref, trimmed_alt, reference)
                if aligned != (trimmed_pos, trimmed_ref, trimmed_alt):
                    notes.add("LEFT_ALIGNED")
                trimmed_pos, trimmed_ref, trimmed_alt = aligned
                alignment = "reference"
            elif assume_left_aligned:
                alignment = "asserted"
            else:
                return _refuse("E_ALIGNMENT_UNVERIFIED", notes, canonical_build)
    except _ReferenceError:
        return _refuse("E_REFERENCE_UNAVAILABLE", notes, canonical_build)
    except _LeftLimit:
        return _refuse("E_LEFT_ALIGNMENT_LIMIT", notes, canonical_build)
    if len(trimmed_ref) > MAX_ALLELE or len(trimmed_alt) > MAX_ALLELE:
        return _refuse("E_ALLELE_TOO_LONG", notes, canonical_build)
    key = f"{name}-{trimmed_pos}-{trimmed_ref}-{trimmed_alt}"
    if not KEY_PATTERN.match(key):  # belt and braces: the checks above should make this unreachable
        return _refuse("E_KEY_SYNTAX", notes, canonical_build)
    return KeyResult(
        ok=True, key=key, contig=name, pos=trimmed_pos, ref=trimmed_ref, alt=trimmed_alt, build=canonical_build,
        variant_class=_variant_class(trimmed_ref, trimmed_alt), alignment=alignment, notes=tuple(sorted(notes)),
    )


def split_multiallelic(contig: Any, pos: Any, ref: Any, alts: Union[str, Sequence[str]], **options: Any) -> list[KeyResult]:
    """One result per ALT allele, in order, each normalised on its own against the shared REF (a refusal of one allele does not affect the others).

    `alts` is the VCF ALT column (`C,T,<*>`) or a sequence of alleles. An empty ALT list gives one `E_NO_ALT`. Equal keys are not merged here;
    `unique_keys` does that.
    """
    items = alts.split(",") if isinstance(alts, str) else list(alts)
    if not items:
        return [_refuse("E_NO_ALT")]
    return [normalise_variant(contig, pos, ref, alt, **options) for alt in items]


def unique_keys(results: Sequence[KeyResult]) -> list[str]:
    """Sorted distinct keys of the successful results."""
    return sorted({r.key for r in results if r.ok and r.key is not None})


def is_canonical_key(text: Any) -> bool:
    """True when `text` is exactly a canonical key (the CaseSpec VariantKey pattern)."""
    return isinstance(text, str) and KEY_PATTERN.fullmatch(text) is not None


def parse_key(text: Any) -> KeyResult:
    """The parts of a canonical key, or `E_KEY_SYNTAX`. No normalisation is applied: `parse_key(text).key == text` for every accepted text."""
    if not is_canonical_key(text):
        return _refuse("E_KEY_SYNTAX")
    contig, pos, ref, alt = text.split("-")
    return KeyResult(ok=True, key=text, contig=contig, pos=int(pos), ref=ref, alt=alt, variant_class=_variant_class(ref, alt))


def format_key(contig: str, pos: int, ref: str, alt: str) -> str:
    """The key text for canonical parts. Raises ValueError when the parts do not make a canonical key (no normalising)."""
    text = f"{contig}-{pos}-{ref}-{alt}" if isinstance(pos, int) and not isinstance(pos, bool) else ""
    if not is_canonical_key(text):
        raise ValueError("the parts do not make a canonical variant key")
    return text


def normalise_key_text(text: Any, **options: Any) -> KeyResult:
    """Normalise a variant written as one string: four fields joined by one of `-`, `:` or `_` (`chr7:100000100:C:T`, `7_100000100_C_T`).

    The separator must be the same throughout. Anything else, a string with more or fewer fields included, is `E_KEY_SYNTAX`.
    """
    if not isinstance(text, str):
        return _refuse("E_INPUT_TYPE")
    for separator in _SEPARATORS:
        parts = text.split(separator)
        if len(parts) == 4 and all(p != "" for p in parts) and not any(other in text for other in _SEPARATORS if other != separator):
            pos = int(parts[1]) if parts[1].isascii() and parts[1].isdigit() and len(parts[1]) <= 12 else -1
            return normalise_variant(parts[0], pos, parts[2], parts[3], **options)
    return _refuse("E_KEY_SYNTAX")


def to_zero_based(pos: int) -> int:
    """A 1-based position (VCF, `vcf_record`, keys) as a 0-based start (BED, MME `start`): `pos - 1`."""
    if isinstance(pos, bool) or not isinstance(pos, int) or pos < 1:
        raise ValueError("a 1-based position is an integer of at least 1")
    return pos - 1


def to_one_based(start: int) -> int:
    """A 0-based start as a 1-based position: `start + 1`."""
    if isinstance(start, bool) or not isinstance(start, int) or start < 0:
        raise ValueError("a 0-based start is an integer of at least 0")
    return start + 1


@dataclass(frozen=True)
class MmeCoordinates:
    """The coordinate part of a Matchmaker Exchange `variant` object: 0-based `start`, exclusive `end` (optional in MME; always filled here)."""

    assembly: str
    reference_name: str
    start: int
    end: int
    reference_bases: str
    alternate_bases: str

    def to_dict(self) -> dict[str, Any]:
        """The JSON names MME uses for these fields (as SF4's crosswalk row X17 lists them; the MME text itself was not read, UNVERIFIED)."""
        return {
            "assembly": self.assembly, "referenceName": self.reference_name, "start": self.start, "end": self.end,
            "referenceBases": self.reference_bases, "alternateBases": self.alternate_bases,
        }


def mme_coordinates(key: str, build: str) -> Union[MmeCoordinates, KeyResult]:
    """MME coordinates for a canonical key: `start = pos - 1`. The mitochondrion cannot be sent (`referenceName` is 1 to 22, X or Y): `E_CONTIG_UNKNOWN`."""
    parsed = parse_key(key)
    if not parsed.ok or parsed.contig is None or parsed.pos is None or parsed.ref is None or parsed.alt is None:
        return parsed
    canonical_build, problem = build_status(build)
    if canonical_build is None:
        return _refuse("E_BUILD_UNSUPPORTED" if problem == "unsupported" else "E_BUILD_UNKNOWN")
    if parsed.contig == "MT":
        return _refuse("E_CONTIG_UNKNOWN", build=canonical_build)
    start = to_zero_based(parsed.pos)
    return MmeCoordinates(canonical_build, parsed.contig, start, start + len(parsed.ref), parsed.ref, parsed.alt)


__all__ = [
    "KEY_CODES", "KEY_PATTERN", "KEY_PATTERN_TEXT", "MAX_ALLELE", "KeyResult", "MmeCoordinates", "format_key", "is_canonical_key", "mme_coordinates",
    "normalise_key_text", "normalise_variant", "parse_key", "split_multiallelic", "to_one_based", "to_zero_based", "unique_keys",
]
