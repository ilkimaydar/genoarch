"""Matching of free designation text and of source rows to a candidate disease (task B4, spec 4.4; offline logic over injected tables).

Match levels: M1 the exact disease, M2 a parent group of the disease, M3 a manifestation or complication of the disease (reported, never a rung).
Designations that
name a complication are not mapped to the underlying disease (spec 4.4: that would inflate the count). A text is mapped by exact synonym only; a text
that maps to
no identifier, or to more than one, is NOT_ASSESSABLE and goes to a human queue. The reviewed fuzzy step of spec 4.4 is a human step and is not built.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Optional

_SPACE = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\s-]", re.UNICODE)


def normalise_text(text: str) -> str:
    """NFKC, case folded, punctuation removed (hyphens kept), white space collapsed: the key of the exact-synonym table."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return _SPACE.sub(" ", _PUNCT.sub(" ", folded)).strip()


@dataclass(frozen=True)
class Ontology:
    """Injected disease relations: `parents[x]` are the groups x belongs to; `manifestation_of[x]` are the diseases of which x is a manifestation or
    complication."""

    parents: dict[str, frozenset[str]] = field(default_factory=dict)
    manifestation_of: dict[str, frozenset[str]] = field(default_factory=dict)

    def ancestors(self, disease_id: str) -> frozenset[str]:
        """All groups above a disease (transitive), without the disease itself. A cycle in the table cannot loop."""
        seen: set[str] = set()
        stack = list(self.parents.get(disease_id, ()))
        while stack:
            current = stack.pop()
            if current not in seen:
                seen.add(current)
                stack.extend(self.parents.get(current, ()))
        return frozenset(seen)


def match_level(row_id: str, candidate_ids: Iterable[str], ontology: Ontology) -> Optional[str]:
    """M1 when the row names a candidate id, M2 when it names a group above one, M3 when it names a manifestation of one, otherwise None."""
    candidates = set(candidate_ids)
    if row_id in candidates:
        return "M1"
    if any(row_id in ontology.ancestors(c) for c in candidates):
        return "M2"
    if any(c in ontology.manifestation_of.get(row_id, ()) for c in candidates):
        return "M3"
    return None


@dataclass(frozen=True)
class QueueItem:
    """A designation text that cannot be mapped. It waits for a person; nothing is guessed."""

    row_id: str
    normalised_text: str
    reason: str  # unmapped_text or ambiguous_synonym


def map_text(text: str, synonyms: dict[str, tuple[str, ...]]) -> tuple[Optional[str], Optional[str]]:
    """(identifier, None) for a text with exactly one exact-synonym identifier; (None, reason) otherwise."""
    ids = tuple(dict.fromkeys(synonyms.get(normalise_text(text), ())))
    if len(ids) == 1:
        return ids[0], None
    return None, ("ambiguous_synonym" if ids else "unmapped_text")
