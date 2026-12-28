"""Ordinary-word test used by the residual detector and the weak name contexts.

A word is ordinary when it, or a light stem of it, is in the shipped common-word list or in the vocabulary of the label table (words that appear
with a lower-case first letter in the repository's HPO-derived labels). The stemmer is deliberately crude; a word it misses is flagged, never kept.
"""
from __future__ import annotations

import re

from .data import Dictionaries
from .labels import LabelTable

_ROMAN = re.compile(r"^[IVXLCDM]+$")
_NUMBERED = re.compile(r"^[0-9]+$")


def stems(word: str) -> list[str]:
    """Candidate stems of a lower-case word: the word, then plural, past and -ing/-ly strips."""
    out = [word]
    if word.endswith("ies") and len(word) > 4:
        out.append(word[:-3] + "y")
    if word.endswith("es") and len(word) > 3:
        out.append(word[:-2])
    if word.endswith("s") and len(word) > 3:
        out.append(word[:-1])
    if word.endswith("ed") and len(word) > 4:
        out += [word[:-2], word[:-1], word[:-2] + "e"]
    if word.endswith("ing") and len(word) > 5:
        out += [word[:-3], word[:-3] + "e"]
    if word.endswith("ly") and len(word) > 4:
        out.append(word[:-2])
    if word.endswith("ally") and len(word) > 6:
        out.append(word[:-4] + "al")
    return out


class Vocabulary:
    """Read-only word tests over a dictionary set and a label table."""

    def __init__(self, dictionaries: Dictionaries, table: LabelTable):
        self._words = dictionaries.common_words | table.vocabulary
        self._abbreviations = dictionaries.abbreviations
        self._acronyms = table.acronyms
        self._genes = table.genes

    def is_ordinary(self, base: str) -> bool:
        return any(candidate in self._words for candidate in stems(base))

    def is_abbreviation(self, surface: str) -> bool:
        upper = surface.upper()
        return upper in self._abbreviations or upper in self._acronyms or bool(_ROMAN.match(upper))

    def is_gene(self, surface: str) -> bool:
        return surface in self._genes
