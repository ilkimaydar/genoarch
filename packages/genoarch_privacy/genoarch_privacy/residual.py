"""The residual detector: what no rule or dictionary resolved (SF3 section 4.3, L3).

A capitalised word (or an all-capitals word of three letters or more) that is not ordinary vocabulary, not an abbreviation, not a gene symbol or
eponym kept by the guard, and not already covered by another span becomes UNRESOLVED with action `review`. Adjacent unknown words form one span.
Long digit runs that no rule classed (six to eight digits outside a public-accession context) are flagged too.
"""
from __future__ import annotations

import re

from .data import Dictionaries
from .hits import Hit
from .names import NAME_GAPS, core_end
from .textutil import Token, base_form, is_all_caps, is_capitalised
from .vocab import Vocabulary

DIGIT_RUN = re.compile(r"(?<![0-9A-Za-z_.+/:#-])[0-9]{6,8}(?![0-9A-Za-z_]|\.[0-9])")
ACCESSION_CONTEXT = re.compile(
    r"(?:HP|HPO|OMIM|MIM|ORPHA|ORPHANET|PMID|PMCID|PMC|GENEID|GENE[ ]ID|MONDO|DOID|RCV|VCV|SCV|CLINVAR|DECIPHER|NCT|PUBMED|DOI)[ ]*[:#]?[ ]*$", re.IGNORECASE,
)
MIN_UNKNOWN_LETTERS = 3


def _covered(start: int, end: int, intervals: list[tuple[int, int]]) -> bool:
    return any(s < end and start < e for s, e in intervals)


def find_residual_hits(text: str, toks: list[Token], covered: list[tuple[int, int]], dicts: Dictionaries, vocab: Vocabulary) -> list[Hit]:
    """UNRESOLVED hits over words and numbers that nothing else explains. `covered` holds the intervals of the hits found so far."""
    hits: list[Hit] = []
    unknown: list[Token] = []
    for token in toks:
        surface = token.surface
        base = base_form(surface)
        if len(base) < MIN_UNKNOWN_LETTERS or not (is_capitalised(surface) or is_all_caps(surface)):
            unknown.append(None)  # type: ignore[arg-type]
            continue
        end = core_end(token)
        if _covered(token.start, end, covered) or vocab.is_ordinary(base) or vocab.is_abbreviation(surface) or vocab.is_gene(surface):
            unknown.append(None)  # type: ignore[arg-type]
            continue
        if base in dicts.titles or base in dicts.family_words:
            unknown.append(None)  # type: ignore[arg-type]
            continue
        unknown.append(token)
    i = 0
    n = len(toks)
    while i < n:
        token = unknown[i]
        if token is None:
            i += 1
            continue
        j = i
        while j + 1 < n and unknown[j + 1] is not None and text[toks[j].end:toks[j + 1].start] in NAME_GAPS:
            j += 1
        hits.append(Hit(token.start, core_end(toks[j]), "UNRESOLVED", "rule", "review", "U-UNKNOWN"))
        i = j + 1
    for match in DIGIT_RUN.finditer(text):
        if _covered(match.start(), match.end(), covered) or ACCESSION_CONTEXT.search(text[max(0, match.start() - 14):match.start()]):
            continue
        hits.append(Hit(match.start(), match.end(), "UNRESOLVED", "rule", "review", "U-DIGITS"))
    return hits
