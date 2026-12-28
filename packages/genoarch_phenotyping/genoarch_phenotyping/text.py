"""Text layer of the lexical proposer: tokens with character offsets, spelling rules, a light stemmer and a sentence splitter.

Written for this package from the S01 section 4 description ("longest-match dictionary ... with light stemming"); no code or word list was
copied from another tool. Every rule is a plain character rule, so a JavaScript port can reproduce it exactly (see docs/js_port_notes.md).

Offsets are Python string indices, that is Unicode code points. A JavaScript string indexes UTF-16 code units; the two differ only for
characters outside the Basic Multilingual Plane, and a port must convert.

Scope: English text. A word is a run of ASCII letters and digits and Latin-1 and Latin Extended-A/B letters (U+00C0 to U+024F without the
multiplication and division signs), optionally joined by apostrophes inside the word. Text in other scripts yields no tokens.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_LETTERS = "0-9A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f"
WORD_RE = re.compile(rf"[{_LETTERS}]+(?:['\u2019][{_LETTERS}]+)*")

# Words that never count as content in a phrase (used for the span-length feature and to refuse phrases made only of them).
STOPWORDS = frozenset(
    "a an and are as at be by for from in is of on or the to was were with without".split()
)

# Ordered substring rewrites applied to a lower-case word before stemming, so British spellings meet the American ones HPO mostly uses.
# Applied identically to dictionary phrases and to text. A rewrite can only conflate two words that differ solely by these spellings.
SPELLING_RULES: tuple[tuple[str, str], ...] = (
    ("haem", "hem"), ("aemi", "emi"), ("oedem", "edem"), ("oesoph", "esoph"), ("foet", "fet"), ("paed", "ped"), ("gynaec", "gynec"),
    ("diarrhoe", "diarrhe"), ("anaesth", "anesth"), ("caec", "cec"), ("oestr", "estr"), ("coeliac", "celiac"), ("tumour", "tumor"),
    ("colour", "color"), ("centre", "center"),
)
IRREGULAR = {"feet": "foot", "teeth": "tooth", "children": "child"}
ABBREVIATION_DOTS = frozenset("dr mr mrs ms vs approx fig st yr yrs mo mos wk wks hx dx tx pt cf e.g i.e".split())


@dataclass(frozen=True)
class Token:
    """One word of the input: character range, lower-case form (spelling rules applied, apostrophes removed) and stem."""

    start: int
    end: int
    lower: str
    stem: str
    upper: bool  # the raw word has two or more letters and no lower-case letter (an abbreviation candidate)


def spell(word: str) -> str:
    """Lower-case a word, drop apostrophes and apply the spelling rules."""
    w = word.lower().replace("'", "").replace("\u2019", "")
    for old, new in SPELLING_RULES:
        if old in w:
            w = w.replace(old, new)
    if len(w) > 6 and w.endswith("ised"):
        w = w[:-4] + "ized"
    elif len(w) > 8 and w.endswith("isation"):
        w = w[:-7] + "ization"
    return w


def stem(word: str) -> str:
    """Light stemmer: plural and possessive endings only, plus three irregular plurals. `word` is already lower case.

    Rules in order: shorter than four letters or all digits is kept; `ies` becomes `y` (not after a or e); `sses` loses `es`; `ches`, `shes`,
    `xes`, `zes` lose `es`; a word ending in `ss`, `us`, `is` or `ous` is kept; any other final `s` is dropped.
    """
    n = len(word)
    if n < 4 or word.isdigit():
        return IRREGULAR.get(word, word)
    if word.endswith("ies") and n > 4 and word[-4] not in "ae":
        out = word[:-3] + "y"
    elif word.endswith("sses") or word.endswith(("ches", "shes", "xes", "zes")):
        out = word[:-2]
    elif word.endswith(("ss", "us", "is", "ous")):
        out = word
    elif word.endswith("s"):
        out = word[:-1]
    else:
        out = word
    return IRREGULAR.get(out, out)


def is_upper_word(raw: str) -> bool:
    """True for a word of two or more letters that has no lower-case letter ("GDD", "ASD"); digits are not letters here."""
    letters = [c for c in raw if c.isalpha()]
    return len(letters) >= 2 and all(c == c.upper() for c in letters)


def tokenize(text: str) -> list[Token]:
    """Tokens of `text` in order, with character offsets into `text`."""
    out = []
    for m in WORD_RE.finditer(text):
        raw = m.group(0)
        lower = spell(raw)
        out.append(Token(m.start(), m.end(), lower, stem(lower), is_upper_word(raw)))
    return out


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Character ranges `[start, end)` of the sentences of `text`, covering every non-blank stretch.

    A sentence ends after a line break or a semicolon; after `!` or `?` when the next character is whitespace or the end of the text; and after
    a full stop when the next character is whitespace or the end and the word before it is not a listed abbreviation. A full stop inside a
    number (4.5) or glued to the next word (e.g.) never ends a sentence. The ending character belongs to its sentence.
    """
    n = len(text)
    ranges: list[tuple[int, int]] = []
    start = 0
    i = 0
    while i < n:
        c = text[i]
        end_here = False
        if c in "\n\r;":
            end_here = True
        elif c in "!?":
            end_here = i + 1 >= n or text[i + 1].isspace()
        elif c == ".":
            if i + 1 >= n or text[i + 1].isspace():
                j = i
                while j > start and (text[j - 1].isalpha() or text[j - 1] == "."):
                    j -= 1
                word = text[j:i].lower()
                end_here = word not in ABBREVIATION_DOTS
        if end_here:
            ranges.append((start, i + 1))
            start = i + 1
        i += 1
    if start < n:
        ranges.append((start, n))
    return [(a, b) for a, b in ranges if text[a:b].strip()]
