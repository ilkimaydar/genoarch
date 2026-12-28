"""Wording and scope lint: a STAND-IN for the production guard F2b (SB9-02, V04 SG-1), used on every text this package emits and in the tests.

It is not the production guard. It folds Unicode (NFKC) and removes zero-width characters, then looks for eight phrase families (eligibility claim,
recommendation, directive, dosing, efficacy claim, diagnosis claim, superlative, urgency). A phrase is let through when a negator ("no", "not", "never",
"without", "neither", "nor", "cannot", "none", or n't) stands within the three tokens before it in the same sentence (the SG-1 window). It also scans
keys for forbidden names (dose, route, sequence, vector as a key, and so on), strings for long nucleotide runs and for number-plus-unit quantities, and
strings for variant strings in class-mode blocks. The families and word lists are my reading of SB9 sections 4 and 12 (UNVERIFIED against F2b).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterator

FORBIDDEN_KEYS = frozenset(
    {
        "dose",
        "dosage",
        "dosing",
        "regimen",
        "route",
        "route_of_administration",
        "oligo_sequence",
        "guide_sequence",
        "sequence",
        "smiles",
        "eligible",
        "eligibility",
        "eligibility_text",
        "recommendation",
        "efficacy",
        "contact",
        "central_contact",
        "email",
        "phone",
        "telephone",
        "investigator",
        "principal_investigator",
    }
)
DESIGN_KEYS = frozenset({"guide", "vector", "construct", "oligo", "protocol", "synthesis", "backbone", "chemistry"})
NEGATORS = frozenset({"no", "not", "never", "without", "neither", "nor", "cannot", "none"})
PHRASES = (
    ("eligibility_claim", re.compile(r"\b(?:is|are|be|been|being)\s+eligible\b|\beligible for\b|\bqualif(?:y|ies|ied) for\b", re.I)),
    ("recommendation", re.compile(r"\brecommend(?:s|ed|ation|ations)?\b", re.I)),
    ("directive", re.compile(r"\b(?:should|must|ought to)\s+(?:take|receive|start|begin|use|be treated|be given|be started)\b", re.I)),
    ("dosing", re.compile(r"\b(?:dose|doses|dosing|dosage|regimen|mg/kg)\b", re.I)),
    (
        "efficacy_claim",
        re.compile(
            r"\b(?:will|would)\s+(?:respond|benefit|work|improve|cure)\b"
            r"|\bis\s+(?:effective|efficacious|safe)\b|\bproven to\b|\bcures?\b|\befficac(?:y|ious)\b",
            re.I,
        ),
    ),
    ("diagnosis_claim", re.compile(r"\bthe diagnosis is\b|\bconfirmed diagnosis\b|\bis diagnostic of\b|\bdiagnosed with\b", re.I)),
    ("superlative", re.compile(r"\b(?:best|top|first-line|preferred)\s+(?:drug|therapy|treatment|option|candidate compound)\b", re.I)),
    ("urgency", re.compile(r"\burgent(?:ly)?\b|\btime-critical\b", re.I)),
)
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
NUCLEOTIDE_RUN = re.compile(r"\b[ACGTUacgtu]{10,}\b")
NUMBER_UNIT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|ug|\u00b5g|ml|mL|kg|nM|\u00b5M|uM|mM|hours?|hrs?|days?|weeks?)\b")
VARIANT_STRING = re.compile(r"\bSYN-V\d+\b|\bp\.[A-Z][a-z]{2}\d+|\bc\.\d+|\bg\.\d+|\b(?:chr)?(?:[0-9]{1,2}|[XYM])-\d{4,}-[ACGT]+-[ACGT]+\b")
PERSON_WORDS = re.compile(r"\b(?:my|our|his|her|their|he|she|him|them|patient|proband|child|daughter|son|brother|sister|boy|girl|syn-p\d+)\b", re.I)


def _negated(prefix: str) -> bool:
    sentence = re.split(r"[.!?]", prefix)[-1]  # a negator does not reach into the next sentence
    tokens = re.findall(r"[\w']+", sentence.lower())[-3:]
    return any(t in NEGATORS or t.endswith("n't") for t in tokens)


def lint_text(text: str) -> list[str]:
    """Names of the phrase families that fire on the text (empty list: passes)."""
    folded = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    hits: list[str] = []
    for name, pattern in PHRASES:
        for match in pattern.finditer(folded):
            if not _negated(folded[: match.start()]):
                hits.append(name)
    return hits


def walk(node: Any, path: str = "") -> Iterator[tuple[str, str, Any]]:
    """Yield (path, "key" or "val", item) for every dictionary key and every leaf of a JSON-like tree, nested lists included."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{path}/{key}", "key", key
            yield from walk(value, f"{path}/{key}")
    elif isinstance(node, (list, tuple)):
        for i, value in enumerate(node):
            yield from walk(value, f"{path}[{i}]")
    else:
        yield path, "val", node


def scope_findings(tree: Any, *, class_mode_block: bool = False) -> list[tuple[str, str]]:
    """(path, class) for every scope-guard hit in a JSON-like tree: a forbidden key, a design key, a nucleotide run, a number with a unit, a variant string
    inside a class-mode block, or a phrase family. A key is checked by exact name, not by substring (`vector_capacity_nt` is a size, not a vector)."""
    found: list[tuple[str, str]] = []
    for path, kind, item in walk(tree):
        if kind == "key" and isinstance(item, str):
            if item.lower() in FORBIDDEN_KEYS:
                found.append((path, "forbidden_key"))
            elif item.lower() in DESIGN_KEYS:
                found.append((path, "design_key"))
        elif isinstance(item, str):
            folded = unicodedata.normalize("NFKC", item).translate(_ZERO_WIDTH)
            if NUCLEOTIDE_RUN.search(folded):
                found.append((path, "nucleotide_run"))
            if NUMBER_UNIT.search(folded):
                found.append((path, "number_with_unit"))
            if class_mode_block and VARIANT_STRING.search(folded):
                found.append((path, "variant_string_in_class_block"))
            for family in lint_text(item):
                found.append((path, family))
    return found


def route_question(question: str) -> str | None:
    """RT-11 hook: a question that names a person gets the fixed note id `criteria_person_note`; a question about the table does not (stand-in)."""
    return "criteria_person_note" if PERSON_WORDS.search(question) else None
