"""Detection: run every detector on a text, resolve overlaps, and check that the text is something these detectors can read.

Order of work for one text: existing placeholders are masked (so that redaction can be run again on its own output without change), the text is
folded to ASCII look-alikes of the same length (digits, dashes, spaces), chunked at line breaks when long, and scanned by the rule, date, age,
dictionary, context, guard and residual detectors. Overlaps are settled by `resolve`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Optional

from .constants import CHUNK_CHARS
from .data import Dictionaries, default_dictionaries
from .guard import find_eponym_hits, find_gene_hits
from .hits import CLASS_PRIORITY, Hit
from .labels import LabelTable, default_label_table
from .names import find_context_name_hits, find_dictionary_hits, find_family_hits
from .residual import find_residual_hits
from .rules import find_rule_hits
from .temporal import find_ages, find_dates
from .textutil import tokens
from .vocab import Vocabulary

PLACEHOLDER = re.compile(r"\[(?:NAME|CONTACT|ID|DATE|PLACE|ORG|URL_IP|UNRESOLVED)_[0-9]{1,4}(?::[ ][^\]\n]{1,24})?\]")
FILL = "\x00"
TIER = {"R": 3, "T": 3, "N": 3, "G": 2, "D": 1, "U": 0, "F": -1, "M": 3}
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"), "-")
_SPACES = dict.fromkeys(map(ord, "\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"), " ")
ENGLISH_FUNCTION_WORDS = frozenset(
    "the and of with in to a is was for on at by from as that this his her he she they it be are were has have had not no but or an which their there "
    "after before during since also".split()
)
MIN_TOKENS_FOR_RATIO = 30
MIN_FUNCTION_WORD_RATIO = 0.05
MAX_NOISE_RATIO = 0.10
MAX_NON_LATIN_RATIO = 0.30
_NOISE_OK = frozenset(".,;:!?()[]{}'\"-/%+=&@#_*<>|\\~^$\u2019\u2018\u201c\u201d\u2022\u00b0\u00b1\u00b5\u00d7")


@dataclass(frozen=True)
class DetectContext:
    """Everything a scan reads: the label table, the dictionaries and the vocabulary built from both."""

    table: LabelTable
    dictionaries: Dictionaries
    vocab: Vocabulary


def build_context(table: Optional[LabelTable] = None, dictionaries: Optional[Dictionaries] = None) -> DetectContext:
    table = table if table is not None else default_label_table()
    dictionaries = dictionaries if dictionaries is not None else default_dictionaries()
    return DetectContext(table, dictionaries, Vocabulary(dictionaries, table))


def fold_text(text: str) -> str:
    """A string of the same length in which Unicode digits, full-width ASCII, dashes and spaces are replaced by their ASCII look-alikes.

    Copy-pasted text often carries no-break spaces, en dashes and full-width digits; the patterns match ASCII only, so they are folded first.
    """
    out = []
    for char in text:
        code = ord(char)
        if code < 128:
            out.append(char)
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif char.translate(_DASHES) != char:
            out.append("-")
        elif char.translate(_SPACES) != char:
            out.append(" ")
        elif unicodedata.category(char) == "Nd":
            out.append(str(unicodedata.digit(char, 0)))
        else:
            out.append(char)
    return "".join(out)


def mask_placeholders(text: str) -> str:
    """The text with each existing placeholder replaced by filler characters of the same length."""
    return PLACEHOLDER.sub(lambda m: FILL * len(m.group(0)), text)


def strength(hit: Hit) -> tuple[int, int, int, int]:
    return (TIER.get(hit.rule[:1], 3), CLASS_PRIORITY[hit.cls], hit.length, -hit.start)


def _merge(group: list[Hit]) -> Hit:
    """The union of overlapping hits, labelled with the class of the longest non-keep member (ties: higher class priority)."""
    pool = [h for h in group if not h.is_keep] or group
    lead = max(pool, key=lambda h: (h.length, CLASS_PRIORITY[h.cls]))
    action = "keep" if all(h.is_keep for h in group) else ("review" if lead.cls == "UNRESOLVED" else "replace")
    return Hit(min(h.start for h in group), max(h.end for h in group), lead.cls, lead.detector, action, "M-MERGED")


def resolve(hits: list[Hit]) -> list[Hit]:
    """Non-overlapping hits in text order. The strongest hit wins an overlap; a hit inside a stronger one is dropped; a partial overlap becomes a union."""
    accepted: list[Hit] = []
    for hit in sorted(hits, key=strength, reverse=True):
        current: Optional[Hit] = hit
        while current is not None:
            overlapping = [a for a in accepted if a.start < current.end and current.start < a.end]
            if not overlapping:
                break
            if any(a.start <= current.start and current.end <= a.end for a in overlapping):
                current = None
                break
            accepted = [a for a in accepted if a not in overlapping]
            current = _merge([current, *overlapping])
        if current is not None:
            accepted.append(current)
    return sorted(accepted, key=lambda h: (h.start, h.end))


def scan_chunk(chunk: str, ctx: DetectContext) -> list[Hit]:
    """All hits of one chunk (offsets relative to the chunk), before overlap resolution."""
    hits = find_rule_hits(chunk) + find_dates(chunk) + find_ages(chunk)
    toks = tokens(chunk)
    hits += find_family_hits(chunk, toks, ctx.dictionaries)
    hits += find_dictionary_hits(chunk, toks, ctx.dictionaries, ctx.vocab)
    hits += find_context_name_hits(chunk, toks, ctx.dictionaries, ctx.vocab)
    hits += find_eponym_hits(chunk, toks, ctx.table, ctx.dictionaries) + find_gene_hits(chunk, ctx.table)
    # the residual detector sees the intervals of every hit that is not itself a keep span of a guard, plus the guard's keep spans
    covered = [(h.start, h.end) for h in hits if h.rule[:1] != "F"]
    hits += find_residual_hits(chunk, toks, covered, ctx.dictionaries, ctx.vocab)
    return hits


def split_chunks(text: str, size: int = CHUNK_CHARS) -> list[tuple[int, str]]:
    """(offset, chunk) pairs. Long text is cut at line breaks; a line longer than `size` is cut at the last space before the limit, else at the limit."""
    if len(text) <= size:
        return [(0, text)]
    chunks: list[tuple[int, str]] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind("\n", start, end)
            if cut <= start:
                cut = text.rfind(" ", start, end)
            if cut > start:
                end = cut + 1
        chunks.append((start, text[start:end]))
        start = end
    return chunks


def _clip_around(hit: Hit, holes: list[tuple[int, int]]) -> list[Hit]:
    """The parts of a hit that lie outside every hole (the placeholders already in the text). A hit never swallows a placeholder, and never escapes by it."""
    pieces = [(hit.start, hit.end)]
    for low, high in holes:
        clipped: list[tuple[int, int]] = []
        for start, end in pieces:
            if high <= start or end <= low:
                clipped.append((start, end))
            else:
                clipped.extend([(start, min(end, low)), (max(start, high), end)])
        pieces = [(start, end) for start, end in clipped if start < end]
    return [replace(hit, start=start, end=end) for start, end in pieces]


def detect_text(text: str, ctx: DetectContext) -> list[Hit]:
    """Resolved hits of one text, offsets in Unicode code points of `text`."""
    holes = [(m.start(), m.end()) for m in PLACEHOLDER.finditer(text)]
    prepared = fold_text(mask_placeholders(text))
    hits: list[Hit] = []
    for offset, chunk in split_chunks(prepared):
        for h in scan_chunk(chunk, ctx):
            hits.extend(_clip_around(replace(h, start=h.start + offset, end=h.end + offset), holes))
    return resolve(hits)


def language_problem(text: str, lang: Optional[str]) -> Optional[str]:
    """`language_tag`, `script`, `language_ratio` or `noise` when the text is not something these detectors were built for, else None."""
    if lang is not None and not lang.lower().startswith("en"):
        return "language_tag"
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= MIN_TOKENS_FOR_RATIO and sum(ord(c) > 0x24F for c in letters) / len(letters) > MAX_NON_LATIN_RATIO:
        return "script"
    words = [t.surface.lower() for t in tokens(text)]
    if len(words) >= MIN_TOKENS_FOR_RATIO and sum(w in ENGLISH_FUNCTION_WORDS for w in words) / len(words) < MIN_FUNCTION_WORD_RATIO:
        return "language_ratio"
    if len(text) >= 100:
        odd = sum(1 for c in text if not (c.isalnum() or c.isspace() or c in _NOISE_OK))
        if odd / len(text) > MAX_NOISE_RATIO:
            return "noise"
    return None
