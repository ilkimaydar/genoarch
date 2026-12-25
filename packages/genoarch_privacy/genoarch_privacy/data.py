"""The shipped word lists and dictionaries.

The name, place and organisation lists are SYNTHETIC: strings invented for tests, each file says so in its `marker` field, and none is derived
from a list of real people, patients, clinicians, places or organisations. The other lists (family words, titles, common words, abbreviations,
eponym suffix words) are hand-written ordinary vocabulary. A deployment that wants real recall on real text must supply its own lists and
validate them; this package ships none (see the README).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical_ import sha256_of
from .textutil import base_form, tokens

DATA_DIR = Path(__file__).resolve().parent / "data"
SYNTHETIC_MARKER = "SYNTHETIC_NOT_REAL_DATA"
WORDLIST_MARKER = "WORDLIST_HAND_WRITTEN"
FILES = (
    "abbreviations.json", "common_words.json", "eponym_suffixes.json", "family_words.json", "synthetic_heldout.json", "synthetic_names.json",
    "synthetic_orgs.json", "synthetic_places.json", "titles.json",
)


def _read(name: str, directory: Path = DATA_DIR) -> dict[str, Any]:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def _phrases(entries: list[str]) -> tuple[tuple[str, ...], ...]:
    """Lower-case token tuples, longest first, so the longest phrase wins at one position."""
    parsed = {tuple(base_form(token.surface) for token in tokens(entry)) for entry in entries}
    return tuple(sorted((p for p in parsed if p), key=lambda p: (-len(p), p)))


@dataclass(frozen=True)
class Dictionaries:
    """Everything the dictionary detectors read, as immutable sets and tuples, plus a content hash for the report."""

    given_names: frozenset
    surnames: frozenset
    places: tuple
    orgs: tuple
    family_words: frozenset
    titles: frozenset
    common_words: frozenset
    abbreviations: frozenset
    eponym_suffixes: frozenset
    sha256: str


def load_dictionaries(directory: Path = DATA_DIR) -> Dictionaries:
    """Read the shipped files (or the same file names from `directory`). The hash covers every file the detectors use, not the heldout list."""
    names = _read("synthetic_names.json", directory)
    places = _read("synthetic_places.json", directory)
    orgs = _read("synthetic_orgs.json", directory)
    family = _read("family_words.json", directory)
    titles = _read("titles.json", directory)
    common = _read("common_words.json", directory)
    abbreviations = _read("abbreviations.json", directory)
    suffixes = _read("eponym_suffixes.json", directory)
    digest = sha256_of([names, places, orgs, family, titles, common, abbreviations, suffixes])
    return Dictionaries(
        given_names=frozenset(n.lower() for n in names["given_names"]),
        surnames=frozenset(n.lower() for n in names["surnames"]),
        places=_phrases(places["places"]),
        orgs=_phrases(orgs["orgs"]),
        family_words=frozenset(w.lower() for w in family["words"]),
        titles=frozenset(w.lower() for w in titles["words"]),
        common_words=frozenset(w.lower() for w in common["words"]),
        abbreviations=frozenset(w.upper() for w in abbreviations["words"]),
        eponym_suffixes=frozenset(w.lower() for w in suffixes["words"]),
        sha256=digest,
    )


def load_heldout(directory: Path = DATA_DIR) -> dict[str, Any]:
    """The generator-only list of names, places and organisations that no detector dictionary contains."""
    return _read("synthetic_heldout.json", directory)


_DEFAULT: list = []


def default_dictionaries() -> Dictionaries:
    """The shipped dictionaries, read once. Static data only: nothing derived from a request is ever stored here."""
    if not _DEFAULT:
        _DEFAULT.append(load_dictionaries())
    return _DEFAULT[0]
