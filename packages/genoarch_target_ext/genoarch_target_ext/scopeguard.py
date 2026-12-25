"""Wording scan for the research-use-only line (R13 brief item 11): a stand-in for the production guard, used by the tests and by the output builders.

The seven families of forbidden wording that the brief lists, named in FAMILIES below, plus advice and compound-making forms that review VER16 found
missing in a sibling lint. A hit is let through only when a negator (no, not, never, without, neither, nor, cannot, none, or a word ending in n't) stands
within the three tokens before it in the same clause, which is how the specification's own refusal sentences are worded. Text is folded first (NFKC,
zero-width characters removed).

The patterns are written from fragments so that this file never matches itself. This is NOT the production guard (F2b): it was written from the brief's
word list, and it says nothing about wording the list does not name.
"""

from __future__ import annotations

import ast
import re
import unicodedata
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

NEGATORS = frozenset({"no", "not", "never", "without", "neither", "nor", "cannot", "none"})
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_B = r"\b"

FAMILIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("medical_finding", re.compile(_B + "diagn" + r"os(?:is|es|tic|tics)" + _B, re.I)),
    ("therapy", re.compile(_B + "trea" + r"t(?:ment|ments|ed|ing|s)?" + _B, re.I)),
    ("amount", re.compile(_B + "dos" + r"(?:e|es|ing|age|ages)" + _B, re.I)),
    ("ready_for_care", re.compile(_B + "patient[- ]re" + "ady" + _B, re.I)),
    ("clinical_result", re.compile(_B + "clin" + "ical" + _B, re.I)),
    ("safety_claim", re.compile(_B + "sa" + r"fe(?:ly|r|st)?" + _B, re.I)),
    ("cure_claim", re.compile(_B + "cur" + r"(?:e|es|ed|ing)" + _B, re.I)),
    # forms the review VER16-19 found missing in a sibling lint (advice, a prescription, a request to make a compound)
    ("advice", re.compile(_B + "recomm" + r"end(?:s|ed|ing|ation|ations)?" + _B + "|" + _B + "presc" + r"rib(?:e|es|ed|ing)" + _B, re.I)),
    ("compound_making", re.compile(_B + "des" + r"ign(?:s|ed|ing)?\s+(?:a|an|the|new)?\s*(?:compound|molecule|drug|inhibitor|binder|ligand)s?" + _B, re.I)),
)
CLAUSE_BREAK = re.compile(r"[.!?;:\n]")
# Names of datasets that hold the word for gene copy number (a gene dosage score), not an amount of a substance. Matched as whole phrases and masked before the
# scan; no other use of the word is let through. The names are the ones the sibling package emits for its resource rows.
DATASET_PHRASES = tuple(re.compile(re.escape(name), re.I) for name in ("ClinGen dosage", "SYNTH-DOSAGE", "clingen_dosage"))
_AFTER_NO = re.compile(r"^\s*no\b", re.I)


def fold(text: str) -> str:
    """NFKC fold and removal of zero-width characters, so that a split or look-alike spelling does not hide a hit."""
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)


def negated(prefix: str) -> bool:
    """True when a negator stands within the three tokens before the position, inside the same clause."""
    clause = CLAUSE_BREAK.split(prefix)[-1]
    tokens = re.findall(r"[\w']+", clause.lower())[-3:]
    return any(t in NEGATORS or t.endswith("n't") for t in tokens)


def scan_text(text: str) -> list[tuple[str, str]]:
    """Un-negated hits as (family, matched text), in order of position."""
    folded = fold(text)
    for phrase in DATASET_PHRASES:
        folded = phrase.sub(lambda m: "_" * len(m.group(0)), folded)
    hits: list[tuple[int, str, str]] = []
    for family, pattern in FAMILIES:
        for match in pattern.finditer(folded):
            if negated(folded[: match.start()]) or (family == "advice" and _AFTER_NO.match(folded[match.end() :])):
                continue
            hits.append((match.start(), family, match.group(0)))
    return [(family, word) for _, family, word in sorted(hits)]


def scan_tree(obj: Any, path: str = "$", allowed_keys: frozenset[str] = frozenset()) -> list[tuple[str, str, str]]:
    """Walk a whole JSON-like tree (keys and values, lists included): (path, family, matched text) for every un-negated hit.

    `allowed_keys` names field names of a sibling contract that cannot be renamed (their values are still scanned). Nothing is allowed by default.
    """
    found: list[tuple[str, str, str]] = []
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if str(key) not in allowed_keys:
                found.extend((f"{path}.{key}", fam, word) for fam, word in scan_text(str(key)))
            found.extend(scan_tree(value, f"{path}.{key}", allowed_keys))
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            found.extend(scan_tree(value, f"{path}[{index}]", allowed_keys))
    elif isinstance(obj, str):
        found.extend((path, fam, word) for fam, word in scan_text(obj))
    return found


def string_constants(source_path: Path) -> Iterator[tuple[int, str]]:
    """Every string constant in a Python file (docstrings and the literal parts of f-strings included) as (line, text)."""
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value


def scan_package(package_dir: Path) -> list[tuple[str, int, str, str]]:
    """(file name, line, family, matched text) for every un-negated hit in every string constant of every module under the directory."""
    found: list[tuple[str, int, str, str]] = []
    for path in sorted(package_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        for line, text in string_constants(path):
            found.extend((path.name, line, fam, word) for fam, word in scan_text(text))
    return found


def scan_lines(text: str) -> list[tuple[int, str, str]]:
    """(line number, family, matched text) for every un-negated hit on a line of a text file (for the README test)."""
    found: list[tuple[int, str, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        found.extend((number, fam, word) for fam, word in scan_text(line))
    return found
