"""Wording lint for the report body (S17 section 5, S17 task 5).

INTEGRATION SHIM for SX1 F2b: the shared output-class guard is IMP32's and does not exist yet; this module is S17's own lint, the one the S17 reference
assembler carries (families, `excluded` and `ruled out`, clinical voice, unguarded negative claims, forbidden keys; a negator within 60 characters before a
match exempts the guarded families). When the shared guard exists, `scan_text` is the one function to replace. Text is first folded the way SX1 section 4
describes (Unicode NFKC, zero-width and bidirectional characters removed) so that an invisible character does not hide a phrase; the full look-alike fold and
the three-token negator window of F2b are not built here (UNVERIFIED which window the shared guard will use; SX1 lists the disagreement as a conflict).

Known limit, reported as measured by the spec: the lint refuses some neutral sentences (for example one that opens with "Dose-response" and negates later).
There is no override: the source wording is fixed instead (S17 section 7).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from .constants import FORBIDDEN_KEYS

_INVISIBLE = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff\u00ad\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"}
WINDOW = 60  # characters before a match in which a negator exempts the guarded families (S17 section 5)

GUARDED = (  # a match preceded by a negator within WINDOW characters is allowed
    ("eligibility_claim", re.compile(r"\b(?:is|are|be|been|being)\s+eligible\b|\beligible for\b|\bqualif(?:y|ies|ied) for\b", re.I)),
    ("recommendation", re.compile(r"\brecommend(?:s|ed|ation|ations)?\b", re.I)),
    ("directive", re.compile(r"\b(?:should|must|ought to)\s+(?:take|receive|start|begin|use|be treated|be given|be started)\b", re.I)),
    ("dosing", re.compile(r"\b(?:dose|doses|dosing|dosage|regimen|mg/kg)\b", re.I)),
    ("efficacy_claim", re.compile(r"\b(?:will|would)\s+(?:respond|benefit|work|improve|cure)\b|\bis\s+(?:effective|safe)\b|\bproven to\b|\bcures?\b", re.I)),
    ("diagnosis_claim", re.compile(r"\bthe diagnosis is\b|\bconfirmed diagnosis\b|\bis diagnostic of\b|\bdiagnosed with\b", re.I)),
    ("urgency", re.compile(r"\burgent(?:ly)?\b|\btime-critical\b", re.I)),
    ("exclusion_claim", re.compile(r"\b(?:excluded|excludes|ruled out|rules out|rule out|exclusion)\b", re.I)),
    ("clinical_voice", re.compile(r"\b(?:clinically significant|clinically actionable|reportable|is a carrier|tested positive|tested negative)\b", re.I)),
)
UNGUARDED = (  # the negation is part of the match, so no guard applies
    (
        "negative_claim",
        re.compile(
            r"\bno\s+(?:(?:pathogenic|causative|disease-causing|significant|relevant|candidate|likely pathogenic)\s+){0,2}"
            r"(?:variants?|mutations?|findings?|abnormalit(?:y|ies))\s+(?:(?:was|were|are|is)\s+)?(?:found|identified|detected|seen|present)\b",
            re.I,
        ),
    ),
    (
        "negative_label",
        re.compile(
            r"\bnegative for\b|\bunremarkable\b|\bnormal (?:result|findings?|exome|genome|sequence)\b|"
            r"\b(?:result|status)\s*:\s*(?:positive|negative)\b|\b(?:positive|negative) (?:result|exome|genome|test)\b|\bnot detected\b",
            re.I,
        ),
    ),
)
NEGATORS = re.compile(r"\b(?:no|not|never|without|neither|nor|cannot|does not|do not|did not|makes no|is not|are not)\b|n't", re.I)
HGVS_RE = re.compile(r"\bN[MRP]_[A-Za-z0-9]+\.\d+(?::|\()[cgnpm]\.[^\s;,]+")


@dataclass(frozen=True)
class Hit:
    """One lint hit. `kind` `negative` maps to the refusal code NEGATIVE, `forbidden` to FORBIDDEN."""

    rule: str
    kind: Literal["forbidden", "negative"]


def fold(text: str) -> str:
    """NFKC and no invisible characters, so that a zero-width character or a compatibility form does not hide a phrase."""
    return unicodedata.normalize("NFKC", text).translate(_INVISIBLE)


def scan_text(text: str) -> list[Hit]:
    """All lint hits in one string, in rule order."""
    folded = fold(text)
    hits: list[Hit] = []
    for name, rx in UNGUARDED:
        if rx.search(folded):
            hits.append(Hit(name, "negative"))
    for name, rx in GUARDED:
        for match in rx.finditer(folded):
            if not NEGATORS.search(folded[max(0, match.start() - WINDOW) : match.start()]):
                hits.append(Hit(name, "negative" if name == "exclusion_claim" else "forbidden"))
    return hits


def is_forbidden_key(key: str) -> bool:
    """True for a key that may never appear in the report (S17 section 2)."""
    return key.lower() in FORBIDDEN_KEYS


def hgvs_strings(text: str) -> list[str]:
    """Nomenclature-looking strings in a text (transcript accession plus `c.`, `p.`, `g.`, `n.` or `m.` description)."""
    return [m.group(0) for m in HGVS_RE.finditer(fold(text))]
