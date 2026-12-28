"""The eponym and gene-symbol guard (SF3 task F3-03).

A disease name that contains a surname stays in the text (`Cornelia de Lange`), and so does a gene symbol (`SCN1A`), unless a name context
precedes it. Both lists come from the label table, which is built from the repository's HPO-derived index (labels.py); nothing is copied here.
A kept span is reported with class NAME, detector `dict` and action `keep`, so a reviewer sees what was deliberately left in place.

A one-word eponym (`Horner`) is kept only when a generic noun follows it (`Horner syndrome`, `Babinski sign`): the bare surname `Lange` after
`Dr.` is a person, not a disease. A name context outranks the guard when overlaps are resolved (detect.py).
"""
from __future__ import annotations

import re

from .data import Dictionaries
from .hits import Hit
from .labels import LabelTable
from .names import NAME_GAPS, core_end
from .textutil import Token, base_form, is_capitalised

GENE_TOKEN = re.compile(r"(?<![A-Za-z0-9_])[A-Z][A-Za-z0-9]{2,14}(?:-[A-Za-z0-9]{1,6})?(?![A-Za-z0-9_])")


def find_eponym_hits(text: str, toks: list[Token], table: LabelTable, dicts: Dictionaries) -> list[Hit]:
    """Keep spans over the head words of known eponymous labels."""
    hits: list[Hit] = []
    if not table.heads:
        return hits
    n = len(toks)
    i = 0
    while i < n:
        if not is_capitalised(toks[i].surface):
            i += 1
            continue
        matched = 0
        for length in range(min(table.max_head_len + 2, n - i), 0, -1):
            window = toks[i:i + length]
            if any(text[window[m - 1].end:window[m].start] not in NAME_GAPS for m in range(1, length)):
                continue
            key = tuple(base_form(t.surface) for t in window)
            if key not in table.heads:
                continue
            names = [t for t in window if base_form(t.surface) not in _CONNECTOR_SET]
            if not all(is_capitalised(t.surface) for t in names):
                continue
            if length == 1:
                follower = toks[i + 1] if i + 1 < n else None
                if follower is None or text[window[0].end:follower.start] not in (" ", "-") or base_form(follower.surface) not in dicts.eponym_suffixes:
                    continue
            matched = length
            break
        if matched:
            hits.append(Hit(toks[i].start, core_end(toks[i + matched - 1]), "NAME", "dict", "keep", "G-EPONYM"))
            i += matched
        else:
            i += 1
    return hits


def find_gene_hits(text: str, table: LabelTable) -> list[Hit]:
    """Keep spans over gene symbols (exact, case-sensitive, at least three characters)."""
    if not table.genes:
        return []
    return [Hit(m.start(), m.end(), "NAME", "dict", "keep", "G-GENE") for m in GENE_TOKEN.finditer(text) if m.group(0) in table.genes]


def _connectors() -> frozenset:
    from .names import CONNECTORS

    return CONNECTORS


_CONNECTOR_SET = _connectors()
