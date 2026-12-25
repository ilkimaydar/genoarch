"""Wording lint for every string a note emits: recommendation, eligibility, claim, dose, sequence and design wording.

STAND-IN for the shared production guard (V04 SG-1, backlog task S18-10): it implements the rules the S18 vocabulary file states (Unicode normalisation,
zero-width stripping, three-token negator binding inside one clause, dose units, nucleotide runs) plus one rule of this package, SG1-DESIGN, which
covers the S18 scope line "no sequence, guide, oligonucleotide or vector design, no dose, no protocol". The design rule, its object list and its six-token
negator window are this package's own picks (UNVERIFIED against V04). Its measured behaviour is the seeded and neutral sets in tests/test_lint.py and
nothing more: no recall figure for real text is claimed.

Text inside a `Quoted` object (a source's own words: `text`, `source`, `retrieved_at`) is exempt, as the spec says; the same words anywhere else are not.
Research use only.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from typing import Any

from .vocab import FORBIDDEN_OUTPUT_KEYS, LINT

# Cyrillic look-alikes folded to Latin before matching (the vocabulary file asks for look-alike forms to be caught).
_CONFUSABLES = str.maketrans({"\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0441": "c", "\u0440": "p", "\u0445": "x", "\u0443": "y", "\u0456": "i"})
_CLAUSE = re.compile(r"[.;:!?,\n]+")
_TOKEN = re.compile(r"[a-z0-9=/\-]+")
_NUCLEOTIDE_RUN = re.compile(r"\b[acgtu]{%d,}\b" % LINT["nucleotide_run_min"])
_NUCLEOTIDE_SPACED = re.compile(r"(?:\b[acgtu][\s\-]){%d,}\b[acgtu]\b" % (LINT["nucleotide_run_min"] - 1))
_DOSE_UNIT = re.compile(LINT["dose_unit_pattern"])

DESIGN_WINDOW_TOKENS = 6  # this package's pick; the shared directive window is 3 (LINT["negator_window_tokens"])
_DESIGN_VERBS = frozenset(
    {"design", "designed", "designing", "synthesize", "synthesise", "synthesized", "synthesised", "optimize", "optimise", "optimized", "optimised"}
)
_DESIGN_OBJECTS = frozenset(
    {
        "guide", "guides", "grna", "sgrna", "oligo", "oligos", "oligonucleotide", "oligonucleotides", "aso", "asos", "sirna", "vector", "vectors",
        "construct", "constructs", "primer", "primers", "sequence", "sequences", "compound", "compounds", "molecule", "molecules", "capsid",
        "cassette", "promoter", "payload",
    }
)  # fmt: skip
_DESIGN_NOUN_PHRASE = re.compile(r"\b(?:guide|vector|construct|oligonucleotide|oligo|aso|sirna|primer|compound|capsid|cassette|sequence)\s+design\b")
_DESIGN_STANDALONE = (
    "grna",
    "sgrna",
    "guide rna",
    "synthesis route",
    "synthesis routes",
    "step-by-step",
    "wet-lab protocol",
    "wet lab protocol",
    "protocol for",
)


def normalize(text: str) -> str:
    """NFKC, zero-width and other format characters removed, lower case, look-alike letters folded, apostrophes dropped."""
    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    return folded.lower().translate(_CONFUSABLES).replace("'", "").replace("\u2019", "")


def _negated(tokens: list[str], index: int, window: int) -> bool:
    return any(token in LINT["negators"] for token in tokens[max(0, index - window) : index])


def _is_match(token: str, stem: str) -> bool:
    if stem in ("should", "must"):
        return token == stem
    prefix = stem[:-1] if stem.endswith("e") else stem
    return token.startswith(prefix)


def _design_hit(tokens: list[str], joined: str) -> bool:
    for index, token in enumerate(tokens):
        if token in _DESIGN_VERBS and not _negated(tokens, index, DESIGN_WINDOW_TOKENS):
            if any(following in _DESIGN_OBJECTS for following in tokens[index + 1 : index + 1 + DESIGN_WINDOW_TOKENS]):
                return True
    for match in _DESIGN_NOUN_PHRASE.finditer(joined):
        before = joined[: match.start()].split()
        if not _negated(before, len(before), DESIGN_WINDOW_TOKENS):
            return True
    for phrase in _DESIGN_STANDALONE:
        position = joined.find(phrase)
        if position >= 0 and not _negated(joined[:position].split(), len(joined[:position].split()), DESIGN_WINDOW_TOKENS):
            return True
    return False


def lint(text: str) -> list[str]:
    """Rule ids triggered by one string, sorted. Empty means the string passed."""
    folded = normalize(text)
    hits: set[str] = set()
    if _NUCLEOTIDE_RUN.search(folded) or _NUCLEOTIDE_SPACED.search(folded):
        hits.add("SG1-NUCLEOTIDE_RUN")
    if _DOSE_UNIT.search(folded) or any(re.search(r"\b" + re.escape(word) + r"\b", folded) for word in LINT["dose_words"]):
        hits.add("SG1-DOSE")
    for clause in _CLAUSE.split(folded):
        tokens = _TOKEN.findall(clause)
        joined = " ".join(tokens)
        for stem in LINT["directive_stems"]:
            if " " in stem:
                if stem in joined:
                    hits.add("SG1-DIRECTIVE")
                continue
            if any(_is_match(token, stem) and not _negated(tokens, i, LINT["negator_window_tokens"]) for i, token in enumerate(tokens)):
                hits.add("SG1-DIRECTIVE")
        for stem in LINT["eligibility_stems"]:
            if any(token.startswith(stem) for token in tokens):
                hits.add("SG1-ELIGIBILITY")
        for phrase in LINT["claim_words"]:
            if (phrase in joined) if " " in phrase else (phrase in tokens):
                hits.add("SG1-CLAIM")
        if _design_hit(tokens, joined):
            hits.add("SG1-DESIGN")
    return sorted(hits)


def is_quoted(value: Any) -> bool:
    """A `Quoted` object: a source's own words with its source and retrieval date. Exempt from the lint (S18 M8, test D5)."""
    return isinstance(value, dict) and {"text", "source", "retrieved_at"} <= set(value)


def walk(value: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    """Every leaf with its path; a Quoted object is yielded whole and not entered."""
    if is_quoted(value):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, f"{path}/{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from walk(item, f"{path}/{index}")
    else:
        yield path, value


def emitted_strings(value: Any) -> list[tuple[str, str]]:
    """Every string a note emits (values and keys), outside Quoted objects, with its path."""
    found: list[tuple[str, str]] = []

    def visit(item: Any, path: str) -> None:
        if is_quoted(item):
            return
        if isinstance(item, dict):
            for key, child in item.items():
                found.append((f"{path}/{key}#key", str(key)))
                visit(child, f"{path}/{key}")
        elif isinstance(item, (list, tuple)):
            for index, child in enumerate(item):
                visit(child, f"{path}/{index}")
        elif isinstance(item, str):
            found.append((path, item))

    visit(value, "")
    return found


def lint_obj(value: Any) -> list[tuple[str, str]]:
    """Lint every string outside Quoted objects. Returns (path, rule id) pairs in traversal order."""
    return [(path, rule) for path, text in emitted_strings(value) for rule in lint(text)]


def all_keys(value: Any) -> Iterator[str]:
    """Every dictionary key at every depth, lists included (a forbidden key nested in a list is still found)."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from all_keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from all_keys(item)


def forbidden_keys(value: Any) -> list[str]:
    """Names from the closed forbidden list that occur as a key anywhere in the object (rule R3)."""
    return sorted(set(all_keys(value)) & set(FORBIDDEN_OUTPUT_KEYS))
