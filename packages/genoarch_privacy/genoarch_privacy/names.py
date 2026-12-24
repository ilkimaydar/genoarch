"""Dictionary and context detectors for names, places, organisations and relatives.

Names are found three ways: a token in the (synthetic) given-name or surname list; a name context (a title such as Dr, a label such as `Mother:`,
a role word such as `mother` or `patient` before an unknown capitalised word); and, in residual.py, any other capitalised word that is not ordinary
vocabulary. Relatives are reported as FAMILY and kept: the specification replaces relatives by role words, so the role word stays.
"""
from __future__ import annotations

import re
from typing import Optional

from .data import Dictionaries
from .hits import Hit
from .textutil import Token, base_form, is_all_caps, is_capitalised
from .vocab import Vocabulary

CONNECTORS = frozenset({"de", "del", "della", "di", "da", "van", "von", "der", "den", "la", "le", "du", "des", "el", "al", "bin", "ibn", "dos", "ter", "ten"})
WEAK_CONTEXT_WORDS = frozenset({"patient", "pt", "client", "child", "infant", "baby", "boy", "girl", "man", "woman", "proband", "individual"})
NAME_LABEL = re.compile(
    r"(?<![A-Za-z0-9_])(?:Patient(?:[ ]name)?|Name|Mother|Father|Parent|Guardian|Physician|Doctor|Consultant|Referred[ ]by|Referring[ ]physician|Seen[ ]by"
    r"|Signed(?:[ ]by)?|Dictated[ ]by|Author|Contact|Next[ ]of[ ]kin|Spouse|Partner|Sibling|Brother|Sister|Son|Daughter|Witness|Clinician)[ ]?:[ ]*",
    re.IGNORECASE,
)
_TITLE_GAP = re.compile(r"^(?:\.[ ]?|[ ]{1,2})$")
NAME_GAPS = (" ", "-")
MAX_CONTEXT_TOKENS = 3


def core_end(token: Token) -> int:
    """End offset of a token without a possessive `'s`."""
    surface = token.surface
    if len(surface) > 3 and surface[-2:] in ("'s", "\u2019s"):
        return token.end - 2
    return token.end


def _joined(text: str, left: Token, right: Token) -> bool:
    return text[left.end:right.start] in NAME_GAPS


def _name_run(text: str, toks: list[Token], i: int, vocab: Optional[Vocabulary], dicts: Dictionaries, *, limit: int) -> int:
    """Index after the run of capitalised name tokens starting at toks[i] (0 length when toks[i] does not start one). Connectors join two name tokens."""
    j = i
    count = 0
    while j < len(toks) and count < limit:
        token = toks[j]
        if j > i and not _joined(text, toks[j - 1], token):
            break
        base = base_form(token.surface)
        if is_capitalised(token.surface) and base not in dicts.titles and not (vocab is not None and base in dicts.family_words):
            j += 1
            count += 1
            continue
        if base in CONNECTORS and j > i and j + 1 < len(toks) and is_capitalised(toks[j + 1].surface) and _joined(text, token, toks[j + 1]):
            j += 1
            continue
        break
    return j if count else i


def find_family_hits(text: str, toks: list[Token], dicts: Dictionaries) -> list[Hit]:
    """Role words for relatives, kept as they are."""
    return [Hit(t.start, core_end(t), "FAMILY", "dict", "keep", "F-FAMILY") for t in toks if base_form(t.surface) in dicts.family_words]


def find_dictionary_hits(text: str, toks: list[Token], dicts: Dictionaries, vocab: Vocabulary) -> list[Hit]:
    """Places and organisations from the phrase lists, then given names and surnames (adjacent name tokens form one span)."""
    hits: list[Hit] = []
    by_first: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for cls, phrases in (("ORG", dicts.orgs), ("PLACE", dicts.places)):
        for phrase in phrases:
            by_first.setdefault(phrase[0], []).append((cls, phrase))
    n = len(toks)
    for i, token in enumerate(toks):
        candidates = by_first.get(base_form(token.surface))
        if not candidates or not is_capitalised(token.surface):
            continue
        for cls, phrase in sorted(candidates, key=lambda c: -len(c[1])):
            k = len(phrase)
            if i + k > n or any(not _joined(text, toks[i + m - 1], toks[i + m]) for m in range(1, k)):
                continue
            if tuple(base_form(toks[i + m].surface) for m in range(k)) == phrase:
                hits.append(Hit(token.start, core_end(toks[i + k - 1]), cls, "dict", "replace", "D-" + cls))
                break
    flagged = [False] * n
    for i, token in enumerate(toks):
        base = base_form(token.surface)
        if base in dicts.given_names or base in dicts.surnames:
            flagged[i] = is_capitalised(token.surface) or not vocab.is_ordinary(base)
    i = 0
    while i < n:
        if not flagged[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flagged[j + 1] and _joined(text, toks[j], toks[j + 1]):
            j += 1
        hits.append(Hit(toks[i].start, core_end(toks[j]), "NAME", "dict", "replace", "D-NAME"))
        i = j + 1
    return hits


def find_context_name_hits(text: str, toks: list[Token], dicts: Dictionaries, vocab: Vocabulary) -> list[Hit]:
    """Names after a title (`Dr. Lange`), after a label (`Mother: ...`) or after a role word (`mother Marlene`, only when the word is not ordinary)."""
    hits: list[Hit] = []
    n = len(toks)
    for i, token in enumerate(toks):
        base = base_form(token.surface)
        if base in dicts.titles and is_capitalised(token.surface) and i + 1 < n and _TITLE_GAP.match(text[token.end:toks[i + 1].start]):
            j = _name_run(text, toks, i + 1, None, dicts, limit=MAX_CONTEXT_TOKENS)
            if j > i + 1:
                hits.append(Hit(toks[i + 1].start, core_end(toks[j - 1]), "NAME", "dict", "replace", "N-TITLE"))
    starts = {t.start: idx for idx, t in enumerate(toks)}
    for match in NAME_LABEL.finditer(text):
        idx = starts.get(match.end())
        if idx is None:
            continue
        j = _name_run(text, toks, idx, None, dicts, limit=MAX_CONTEXT_TOKENS + 1)
        if j > idx:
            hits.append(Hit(toks[idx].start, core_end(toks[j - 1]), "NAME", "dict", "replace", "N-LABEL"))
    for i in range(1, n):
        previous = base_form(toks[i - 1].surface)
        if previous not in WEAK_CONTEXT_WORDS and previous not in dicts.family_words:
            continue
        token = toks[i]
        base = base_form(token.surface)
        if not _joined(text, toks[i - 1], token) or text[toks[i - 1].end:token.start] != " ":
            continue
        if is_capitalised(token.surface) and not is_all_caps(token.surface) and not vocab.is_ordinary(base) and base not in dicts.titles:
            j = _name_run(text, toks, i, vocab, dicts, limit=MAX_CONTEXT_TOKENS)
            hits.append(Hit(token.start, core_end(toks[max(j, i + 1) - 1]), "NAME", "dict", "replace", "N-WEAK"))
    return hits
