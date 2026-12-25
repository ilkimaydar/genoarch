"""Stand-ins for the platform's production guards (SB4 section 12): the SG-1 note lint, the `needs` template lint and the sequence-run check.

These are small, readable lints written for this package and its tests. They are NOT the production SG-1 guard and do not replace it: they cover
the cases that SB4 section 8 names (D7, G1, G3) and a few more that are cheap to catch. They normalise Unicode (NFKC) and drop zero-width characters
before matching, because a lint that does not do so is bypassed by a look-alike letter.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping, Optional

from genoarch_schema import identifier_shape

DETAIL_TOKEN = re.compile(r"^[a-z0-9_.:-]{1,64}$")  # short registered tokens only (SB4 section 4, 4g: audit rows hold tokens, never free text)
SEQ_RUN = re.compile(r"[ACGTUN]{12,}")  # a run of 12 or more nucleotide letters (SB4 section 12, G1)
MAX_NOTE_CHARS = 280  # package pick: a note is a short overlay line, not a document

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)

# Test-ordering words for named people (SB4 section 12, G3; the list is the reference script's).
ORDERING_PATTERNS = (r"\border(ed|ing)?\b", r"\barrange\b", r"\bundergo\b", r"\bshould be tested\b", r"\bget tested\b", r"\bschedule\b")
# Notes: the ordering words plus dose strings and design wording (SB4 section 12, G1 and G2; the first four extras follow the reference script).
NOTE_PATTERNS = ORDERING_PATTERNS + (
    r"\b\d+(\.\d+)?\s?(mg|mcg|ml|µg|ug|iu)\b",
    r"\boligonucleotide\b",
    r"\bantisense\b",
    r"\bguide rna\b",
    r"\bsynthesis route\b",
    r"\bdose\b",
    r"\bprescrib",
    r"\bcrispr\b",
)


def normalise(text: str) -> str:
    """NFKC, zero-width characters removed, lower case: the form every lint matches against."""
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()


def _hits(text: str, patterns: tuple) -> bool:
    flat = normalise(text)
    return any(re.search(p, flat, flags=re.IGNORECASE) for p in patterns)


def needs_lint_ok(text: str) -> bool:
    """True when a `needs` template holds no test-ordering word (G3)."""
    return not _hits(text, ORDERING_PATTERNS)


def note_ok(text: str) -> bool:
    """True when a reviewer note passes the stand-in lint: no ordering word, dose string or design wording (D7)."""
    return not _hits(text, NOTE_PATTERNS)


def has_sequence_field(obj: Any) -> bool:
    """True when a nucleotide run of 12 or more letters occurs anywhere in a nested output (G1). Walks dictionaries and lists, so a nested key counts."""
    if isinstance(obj, Mapping):
        return any(has_sequence_field(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(has_sequence_field(v) for v in obj)
    return isinstance(obj, str) and bool(SEQ_RUN.search(obj))


def detail_tokens_ok(detail: Mapping[str, str]) -> bool:
    """True when every value of an audit-event detail is a short lower-case token."""
    return all(isinstance(v, str) and DETAIL_TOKEN.match(v) for v in detail.values())


def screen_note(note: Optional[str]) -> Optional[str]:
    """None when a note may be stored, else a refusal reason: `TOO_LONG`, `IDENTIFIER` (the schema package's identifier screen) or `LINT`."""
    if note is None:
        return None
    if not isinstance(note, str) or len(note) > MAX_NOTE_CHARS:
        return "TOO_LONG"
    if identifier_shape(note, digit_runs=False, phone=False) is not None:
        return "IDENTIFIER"
    if not note_ok(note) or has_sequence_field(note.upper()):
        return "LINT"
    return None
