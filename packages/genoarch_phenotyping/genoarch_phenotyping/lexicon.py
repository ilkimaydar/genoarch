"""The dictionary of HPO labels and synonyms that the lexical proposer matches against.

Source: the HPO-derived data the repository already ships. `web/data/index.json.gz` stores, for each term of the Phenotypic abnormality
subtree, its label and its synonyms (exact and related ones merged, so the synonym type is not known here); `KnowledgeBase.names`,
`.synonyms` and `.ic` carry them. Terms outside that subtree (inheritance, onset, modifier and the other aspects) have a label only and are
not in this dictionary: the lexical path does not read onset or inheritance from text.

A phrase is cut into words, each word is spelled and stemmed (`text`), and the tuple of stems is the key. The same keys are built from the
text, so a match is a key present in both. Two kinds of key exist: ordinary keys, matched without regard to case, and abbreviation keys, a
single upper-case word of two to six letters that is matched only when the text has the same upper-case word.
"""
from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .constants import MAX_PHRASE_TOKENS
from .text import STOPWORDS, tokenize

LABEL, SYNONYM = 0, 1
MAX_ABBREVIATION_LETTERS = 6


def ic6_of(value: Any) -> int:
    """Information content in millionths, the integer unit the shipped index stores."""
    return int(round(float(value) * 1_000_000))


@dataclass(frozen=True)
class Entry:
    """One phrase of one term: `phrase` 0 is the label, 1 and up index the synonyms."""

    term: int
    kind: int
    phrase: int


class Lexicon:
    """Dictionary keyed by stem tuples, built once from term ids, labels, synonyms and information content."""

    def __init__(self, term_ids: Sequence[str], names: Sequence[str], synonyms: Sequence[Sequence[str]], ic6: Sequence[int]) -> None:
        if not (len(term_ids) == len(names) == len(synonyms) == len(ic6)):
            raise ValueError("term_ids, names, synonyms and ic6 must have the same length")
        self.term_ids = list(term_ids)
        self.names = list(names)
        self.synonyms = [list(s) for s in synonyms]
        self.ic6 = [int(x) for x in ic6]
        self.index: dict[tuple[str, ...], dict[int, Entry]] = {}
        self.abbreviations: dict[str, dict[int, Entry]] = {}
        self.first_max: dict[str, int] = {}
        self.max_len = 0
        self.n_phrases = 0
        self.n_skipped = 0
        self._build()

    @classmethod
    def from_kb(cls, kb: Any) -> "Lexicon":
        """Build from a `genoarch_core.knowledge.KnowledgeBase` (or any object with `term_ids`, `names`, `synonyms` and `ic`)."""
        return cls(kb.term_ids, kb.names, kb.synonyms, [ic6_of(x) for x in kb.ic])

    def _add(self, table: dict, key: Any, entry: Entry) -> None:
        slot = table.setdefault(key, {})
        have = slot.get(entry.term)
        if have is None or entry.kind < have.kind:
            slot[entry.term] = entry

    def _build(self) -> None:
        for term in range(len(self.term_ids)):
            phrases = [(0, self.names[term])] + [(k + 1, s) for k, s in enumerate(self.synonyms[term])]
            for number, phrase in phrases:
                toks = tokenize(phrase)
                if not toks or len(toks) > MAX_PHRASE_TOKENS or all(t.lower in STOPWORDS for t in toks):
                    self.n_skipped += 1
                    continue
                self.n_phrases += 1
                entry = Entry(term, LABEL if number == 0 else SYNONYM, number)
                if len(toks) == 1 and toks[0].upper and len(toks[0].lower) <= MAX_ABBREVIATION_LETTERS and toks[0].lower.isalpha():
                    self._add(self.abbreviations, phrase[toks[0].start:toks[0].end], entry)
                    continue
                key = tuple(t.stem for t in toks)
                self._add(self.index, key, entry)
                self.first_max[key[0]] = max(self.first_max.get(key[0], 0), len(key))
                self.max_len = max(self.max_len, len(key))

    def phrase_of(self, entry: Entry) -> str:
        """The label or synonym text that `entry` was built from."""
        return self.names[entry.term] if entry.phrase == 0 else self.synonyms[entry.term][entry.phrase - 1]

    def ranked(self, slot: dict[int, Entry]) -> list[Entry]:
        """Entries of one key ordered by preference: labels before synonyms, then lower information content (more general), then term index."""
        return sorted(slot.values(), key=lambda e: (e.kind, self.ic6[e.term], e.term))

    def fingerprint(self) -> str:
        """SHA-256 over ids, labels and synonyms in order: it changes when the source terms change, and is part of the revision label."""
        h = hashlib.sha256()
        for tid, name, syns in zip(self.term_ids, self.names, self.synonyms):
            h.update(("\t".join([tid, name, *syns]) + "\n").encode("utf-8"))
        return h.hexdigest()

    def stats(self) -> dict[str, int]:
        """Counts for the README and the report: terms, phrases used and skipped, keys, abbreviation keys, ambiguous keys, longest phrase."""
        ambiguous = sum(1 for slot in self.index.values() if len(slot) > 1)
        return {
            "terms": len(self.term_ids), "phrases": self.n_phrases, "skipped_phrases": self.n_skipped, "keys": len(self.index),
            "abbreviation_keys": len(self.abbreviations), "ambiguous_keys": ambiguous, "max_phrase_words": self.max_len,
        }
