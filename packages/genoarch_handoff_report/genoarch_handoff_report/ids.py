"""Variant keys and identifier guards (IFC02 adapters AD02 and AD24; themes TH01 and TH02; rows IF02-002, IF02-009, IF02-010, IF02-092, IF02-129).

The platform wire form of a variant is the canonical key `chrom-pos-ref-alt` of `genoarch_interop` (contigs 1 to 22, X, Y and MT, no `chr` prefix). The A10
text `chr3:g.50000200G>A` that S07, S08 and SB7 still name is refused by the interop HGVS gate (no accession), so it is display text only and never an id or a
join key. `hgvsg_to_key` covers the text that fixtures use; `key_to_display_hgvsg` is the bridge for a consumer that is still on the old form. No converter
exists for indels, because the A10 form has none; they stay keys and are held back.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional

from genoarch_interop import KEY_PATTERN, is_canonical_key, normalise_key_text, normalise_variant, parse_key
from genoarch_schema.case import CaseId
from genoarch_schema.runs import RunId
from pydantic import TypeAdapter, ValidationError

from .codes import HandoffRefusal
from .picks import default_assumed

_A10_SUBSTITUTION = re.compile(
    r"^(?:chr)?([0-9]{1,2}|X|Y|MT|M):g\.([0-9]+)([ACGT]+)>([ACGT]+)$"
)  # the A10 pattern (genoarch_interop A10_HGVS_G_PATTERN) with groups
QUESTION_ID = re.compile(r"^q_[0-9a-z]{8,26}$")  # SX1 section 2 `question_id`; compared with genoarch_entry in the tests
_CASE_ID = TypeAdapter(CaseId)
_RUN_ID = TypeAdapter(RunId)


@default_assumed("TH01")
def hgvsg_to_key(text: Any, case_build: Any) -> str:
    """The canonical key of an A10 genomic substitution text such as `chr3:g.50000200G>A`, for a stated case build (GRCh37 or GRCh38). DEFAULT_ASSUMED TH01.

    The build is never guessed. Multi-base text of unequal length, a position past the contig end, an unknown contig or a missing build is refused with the
    interop code in `detail_code`. The result is the same key that `genoarch_interop.parse_key` accepts.
    """
    match = _A10_SUBSTITUTION.match(text) if isinstance(text, str) else None
    if match is None:
        raise HandoffRefusal("HR-KEY-TEXT")
    contig, pos, ref, alt = match.groups()
    result = normalise_variant(contig, int(pos), ref, alt, build=case_build)
    if not result.ok or result.key is None:
        raise HandoffRefusal("HR-KEY-REFUSED", result.code)
    return result.key


def variant_text_to_key(text: Any, case_build: Any) -> str:
    """A variant written as a canonical key (returned unchanged) or as A10 substitution text (converted for the stated build); anything else is refused."""
    return str(text) if is_canonical_key(text) else hgvsg_to_key(text, case_build)


def variant_id_to_key(text: Any) -> str:
    """A variant id as S05 writes it (`[0-9XYM]+-pos-ref-alt`, so a bare M or a leading chr is possible) as the canonical key.

    A text that already is a canonical key is returned unchanged, so an indel that was left-aligned upstream is not refused here; any other text goes through
    the interop normaliser, which maps a bare M to MT and refuses what it cannot place.
    """
    if is_canonical_key(text):
        return str(text)
    result = normalise_key_text(text)
    if not result.ok or result.key is None:
        raise HandoffRefusal("HR-KEY-REFUSED", result.code)
    return result.key


@default_assumed("TH01")
def key_to_display_hgvsg(key: Any) -> str:
    """The A10 display text of a single-base substitution key (`7-100-C-T` becomes `7:g.100C>T`). DISPLAY ONLY, never a join key. DEFAULT_ASSUMED TH01.

    Used to feed a consumer whose model still checks the A10 pattern (the `genoarch_routing` candidate). An indel, a multi-base change and the mitochondrial
    contig have no such text and raise `HR-NO-HGVSG-FORM`; the caller holds them back and keeps the key.
    """
    parsed = parse_key(key)
    if not parsed.ok or parsed.contig is None or parsed.ref is None or parsed.alt is None or parsed.pos is None:
        raise HandoffRefusal("HR-KEY-REFUSED", parsed.code)
    if parsed.contig == "MT" or len(parsed.ref) != 1 or len(parsed.alt) != 1:
        raise HandoffRefusal("HR-NO-HGVSG-FORM")
    return f"{parsed.contig}:g.{parsed.pos}{parsed.ref}>{parsed.alt}"


def keys_for_display(keys: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """Split keys into display texts and a held-back list (`{"key", "code"}`); the key stays the identity of every entry, held back or not."""
    shown: list[str] = []
    held: list[dict[str, str]] = []
    for key in keys:
        try:
            shown.append(key_to_display_hgvsg(key))
        except HandoffRefusal as refusal:
            held.append({"key": key, "code": refusal.code})
    return shown, held


def id_problems(**ids: Optional[str]) -> list[tuple[str, str]]:
    """The identifiers that do not have the shape of their class, as `(class, "refused")` pairs; a class not in `ID_CLASSES` is itself a problem.

    The values are never echoed. Classes: case_id, run_id, question_id, variant_key (the interop `KEY_PATTERN`).
    """
    problems: list[tuple[str, str]] = []
    for name, value in ids.items():
        if value is None:
            continue
        if not _id_ok(name, value):
            problems.append((name, "refused"))
    return problems


def _id_ok(name: str, value: Any) -> bool:
    if not isinstance(value, str):
        return False
    if name == "variant_key":
        return KEY_PATTERN.fullmatch(value) is not None  # the whole text: `$` of a pattern also accepts a final line feed
    if name == "question_id":
        return QUESTION_ID.fullmatch(value) is not None
    adapter = {"case_id": _CASE_ID, "run_id": _RUN_ID}.get(name)
    if adapter is None:
        return False
    try:
        adapter.validate_python(value)
    except ValidationError:
        return False
    return True


def require_ids(**ids: Optional[str]) -> None:
    """Raise `HR-ID-FORM` when any identifier has the wrong shape (see `id_problems`)."""
    if id_problems(**ids):
        raise HandoffRefusal("HR-ID-FORM")


ID_CLASSES = ("case_id", "run_id", "question_id", "variant_key")


def label_not_id(label: str, minted_id: str, *, kind: str = "case_id") -> Mapping[str, str]:
    """Keep a human label (`SYNTH-0001`, `q_synth00001`) beside the minted id; the label is never the id and never a join key (theme TH02)."""
    require_ids(**{kind: minted_id})
    return {kind: minted_id, "label": label}


__all__ = [
    "ID_CLASSES",
    "QUESTION_ID",
    "hgvsg_to_key",
    "id_problems",
    "key_to_display_hgvsg",
    "keys_for_display",
    "label_not_id",
    "require_ids",
    "variant_id_to_key",
    "variant_text_to_key",
]
