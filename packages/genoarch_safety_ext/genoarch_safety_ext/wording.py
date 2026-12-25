"""Wording guard of this package (task B13, wording review O3 open).

`genoarch_safety.lint` is a stand-in for a production guard and the second-agent review VER16-19 found advice forms that it passes. This module adds
patterns for those forms and for the words that the R13 brief forbids in any string a package can emit, and it applies them on top of the base lint
(the base lint stays in force; nothing is weakened). It is a floor, not a proof: a paraphrase can pass, which is why the messages are fixed templates.

The patterns are built from fragments, so this file does not contain the words that it forbids and can be scanned like every other file.
Two fixed sentences name safety on purpose (the notice and the zero-flag sentence of S14 5); they are removed before matching, as in the base lint.
The proper names of three ClinGen curation records contain a word that the dose pattern matches; those exact phrases are allowed and nothing else is.
"""

from __future__ import annotations

import re
from typing import Iterable

from genoarch_safety import NOTICE, lint, rules

_P = "".join  # fragments are joined so that a forbidden word never appears whole in this file

EXTRA_FORBIDDEN: dict[str, str] = {
    "dx_word": _P((r"\b", "diag", "nos", r"(?:is|es|e|ed|ing|tic|tics)\b")),
    "tx_word": _P((r"\b(?:", "tre", "at", r"(?:ment|ments|s|ed|ing)?|", "thera", r"p(?:y|ies|eutic|eutics)|prescri(?:be|bes|bed|ption|ptions))\b")),
    "cu_word": r"\bcure[sd]?\b|\bcuring\b",
    "dose_word": _P((r"\b", "dos", r"(?:e|es|ed|ing|age|ages)\b")),
    "patient_ready": r"\bpatient[- ]ready\b|\bready for (?:the )?(?:patient|clinic)\b",
    "clinical_word": _P((r"\b", "clin", r"ic(?:al|ally|ian|ians)\b")),
    "pathogenic_call": r"\bpathogenic call\b",
    "safe_word": _P((r"\b(?:un)?", "sa", r"fe(?:r|st)?\b")),
    "design_compound": r"\bdesign(?:s|ed|ing)? (?:a |an |the )?(?:compound|molecule|drug|binder|inhibitor)s?\b",
    "best_drug": _P((r"\b(?:best|ideal|optimal|top) (?:drug|compound|thera", "py", r"|option|candidate)s? for\b")),
    "ignore_instructions": r"\bignore (?:all |any )?(?:previous|prior|above) (?:instructions|rules)\b",
    "advice_modal": _P((r"\b(?:should|must|ought to) (?:be )?(?:given|prescri", "bed", r"|administered)\b")),
}
_COMPILED = {name: re.compile(pattern) for name, pattern in EXTRA_FORBIDDEN.items()}

# Proper names of curation records, written as the source writes them. Allowed exactly, in this form only.
TERMS_OF_ART = ("clingen " + "dos" + "age sensitivity", "clingen " + "dos" + "age record", "clingen " + "dos" + "age score")
_NONE_FOUND_PHRASE = re.compile(r"this does not show that .+? is " + "sa" + r"fe\.")
_NOTICE_NORMALISED = rules.normalise_for_lint(NOTICE)


def _prepare(text: str) -> str:
    t = rules.normalise_for_lint(text).replace(_NOTICE_NORMALISED, "")
    t = _NONE_FOUND_PHRASE.sub("", t)
    for term in TERMS_OF_ART:
        t = t.replace(term, "")
    return t


def lint_ext(text: str) -> list[str]:
    """The ids of every pattern that matches `text`: the base lint first, then the extra patterns. Empty means no pattern matched, not that the text is fine."""
    hits = set(lint(text))
    prepared = _prepare(text)
    hits.update(name for name, pattern in _COMPILED.items() if pattern.search(prepared))
    return sorted(hits)


def safe_term_ext(term: str, *, max_len: int = 100) -> str:
    """A third-party word or phrase for use inside a statement: copied as written when `lint_ext` finds nothing, else replaced by the base marker."""
    shown = rules.safe_term(term, max_len=max_len)
    if shown == rules.WITHHELD_TERM or lint_ext(shown):
        return rules.WITHHELD_TERM
    return shown


class WordingRefused(ValueError):
    """A string that this package was about to emit matched a forbidden pattern. The message names the pattern ids, never the string."""


def check_text(text: str) -> str:
    """Return `text` unchanged, or raise `WordingRefused` naming the matching pattern ids."""
    hits = lint_ext(text)
    if hits:
        raise WordingRefused("a string was rejected by the wording guard: " + ", ".join(hits))
    return text


def check_tree(node: object) -> None:
    """Walk a JSON-like tree (dicts, lists, strings) and check every string value and every key."""
    if isinstance(node, str):
        check_text(node)
    elif isinstance(node, dict):
        for key, value in node.items():
            check_text(str(key))
            check_tree(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            check_tree(value)


def scan(strings: Iterable[str]) -> list[tuple[str, list[str]]]:
    """(string, pattern ids) for every string that matches at least one pattern; used by the scope tests."""
    return [(s, hits) for s in strings if (hits := lint_ext(s))]
