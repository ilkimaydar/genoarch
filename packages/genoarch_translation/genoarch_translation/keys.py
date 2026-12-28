"""Text normalisation, item keys and digests (SB12 section 4.1 items 3 and 4).

* ``norm_text`` is the normalisation of every ``Quoted`` text: NFKC, zero-width and other control characters removed, whitespace collapsed.
* ``normalise_measure`` is the grouping form of an outcome measure (SB12 4.2 step 4): NFKC, case-folded, whitespace collapsed, trailing
  punctuation removed.
* ``item_key`` follows SL08 as SB12 4.1.4 states it: SHA-256 of stage, subject, predicate, object and source, with no pin, value or label, so a
  re-run keeps the key and a changed text changes it. ``item_hash`` covers the whole content.

Digests are written ``sha256:`` plus 64 lower-case hex characters. Hashing goes through the canonical JSON of ``genoarch_schema``.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any, Sequence, Union

from genoarch_schema import sha256_hex

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad"), None)
_SPACES = re.compile(r"[ \t\r\f\v]+")


def norm_text(text: str) -> str:
    """NFKC-normalise, drop zero-width and control characters (newline and tab stay), collapse runs of spaces, strip the ends."""
    out = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    out = "".join(ch for ch in out if unicodedata.category(ch) not in ("Cc", "Cf") or ch in "\n\t")
    return _SPACES.sub(" ", out).strip()


def normalise_measure(text: str) -> str:
    """The grouping form of one outcome measure: normalised, case-folded, one space between words, no trailing . ; : , or space."""
    return re.sub(r"\s+", " ", norm_text(text).casefold()).strip().rstrip(" .;:,")


def digest(obj: Any) -> str:
    """``sha256:`` plus the SHA-256 of ``obj``: a string is hashed as UTF-8 text, anything else as its canonical JSON (``genoarch_schema``)."""
    if isinstance(obj, str):
        return "sha256:" + hashlib.sha256(obj.encode("utf-8")).hexdigest()
    return "sha256:" + sha256_hex(obj)


def _escape_part(part: str) -> str:
    """The part with the separator and the escape character each preceded by a backslash, so that, for the same number of parts, two different part lists
    never join to one string (lists with different numbers of parts can: see `item_key`)."""
    return part.replace("\\", "\\\\").replace("|", "\\|")


def item_key(stage: str, subject: str, predicate: str, obj: Union[str, Sequence[str]], source: str) -> str:
    """The SL08 item key: a digest of ``stage|subject|predicate|object|source`` (no pin, value or label). Parts without a pipe give the plain join, as they
    always did (a backslash alone changes nothing, so a copy of the recipe elsewhere still agrees). When any part holds a pipe, every part is escaped first
    (VER14-F21), so ("a|b", "c") and ("a", "b|c") no longer share a key. Two lists never share a key for the same number of parts; a list with another number of
    parts can, when one of its parts ends in a backslash and the other list holds a pipe (VER28D-005; whether the escape stays is an open owner choice). ``obj``
    may be a sequence of parts that the recipe joins itself (15b: normalised measure, then time frame). The sibling copy in genoarch_translation_ext must use
    the same recipe."""
    parts = [stage, subject, predicate, *([obj] if isinstance(obj, str) else obj), source]
    if any("|" in part for part in parts):
        parts = [_escape_part(part) for part in parts]
    return digest("|".join(parts))


def item_hash(item: Any) -> str:
    """Digest of the whole content of an item (changes when any field changes)."""
    return digest(item)


def group_key(measure_text: str) -> str:
    """The hash-based key of an outcome-measure group (text derived from a registry is registry text, so the key is not the text)."""
    return "grp:" + hashlib.sha256(normalise_measure(measure_text).encode("utf-8")).hexdigest()[:16]
