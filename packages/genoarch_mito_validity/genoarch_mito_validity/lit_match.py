"""Variant-name forms, count phrases, candidate labels, local overlap and dedup groups for sub-step 4d (SB3 section 4d; backlog SB3-12 to SB3-14).

Matching is regular-expression text matching on injected text; no language model sits in matching, counting or labels (SB3 section 4d, SB3-D8).
Candidate rules (which words make a PS4, PM3, PS3 or PP1 candidate) are NOT specified by SB3: the rules below are this package's picks, UNVERIFIED, and a
label is only a pointer for a person to read the paper. Counts are `unconfirmed` and never summed across a group.
"""

from __future__ import annotations

import re
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

AA3_TO_1: Dict[str, str] = {
    "Ala": "A",
    "Arg": "R",
    "Asn": "N",
    "Asp": "D",
    "Cys": "C",
    "Gln": "Q",
    "Glu": "E",
    "Gly": "G",
    "His": "H",
    "Ile": "I",
    "Leu": "L",
    "Lys": "K",
    "Met": "M",
    "Phe": "F",
    "Pro": "P",
    "Ser": "S",
    "Thr": "T",
    "Trp": "W",
    "Tyr": "Y",
    "Val": "V",
}
WORDS: Dict[str, int] = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
COUNT_RE = re.compile(
    r"\b(\d{1,6}|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:unrelated\s+)?(probands?|patients?|individuals?|families|family|cases?)\b", re.I
)
_PM3_RE = re.compile(r"\b(in trans|compound heterozyg\w*)\b", re.I)
_PP1_RE = re.compile(r"\b(co-?segregat\w*|segregat\w*|affected (?:relatives|family members))\b", re.I)
_PROTEIN_3 = re.compile(r"^p\.\(?([A-Z][a-z]{2})([0-9]+)([A-Z][a-z]{2}|Ter|\*)\)?$")
_PROTEIN_1 = re.compile(r"^p\.\(?([ACDEFGHIKLMNPQRSTVWY])([0-9]+)([ACDEFGHIKLMNPQRSTVWY*])\)?$")
_PREFIX = re.compile(r"^(?:NM_[0-9]+\.[0-9]+|NC_[0-9]+\.[0-9]+|NP_[0-9]+\.[0-9]+|ENST[0-9]+(?:\.[0-9]+)?):")
_RSID = re.compile(r"^rs[0-9]{1,12}$", re.I)
_VCV = re.compile(r"^(?:VCV|RCV)[0-9]{9}(?:\.[0-9]+)?$")
MAX_TEXT = 20000


def variant_forms(variant: str) -> List[str]:
    """Forms of one variant name to look for in text: as written, without a transcript or chromosome prefix, protein changes in three- and one-letter style.

    Handles `c.`, `g.`, `m.` and `p.` strings, rsIDs and ClinVar ids (VCV or RCV). Unrecognised strings give an empty list (never a guess). Sorted, unique.
    """
    text = variant.strip()
    if not text or len(text) > 200:
        return []
    forms = set()
    if _RSID.match(text):
        forms.add(text.lower())
        return sorted(forms)
    if _VCV.match(text):
        forms.add(text)
        forms.add(text.split(".")[0])
        return sorted(forms)
    bare = _PREFIX.sub("", text)
    if not re.match(r"^[cgmnp]\.", bare):
        return []
    forms.update({text, bare})
    three = _PROTEIN_3.match(bare)
    one = _PROTEIN_1.match(bare)
    if three and three.group(1) in AA3_TO_1 and (three.group(3) in AA3_TO_1 or three.group(3) in ("Ter", "*")):
        ref, alt = AA3_TO_1[three.group(1)], AA3_TO_1.get(three.group(3), "*")
        forms.update({f"p.{ref}{three.group(2)}{alt}", f"p.({three.group(1)}{three.group(2)}{three.group(3)})"})
    elif one:
        inverse = {v: k for k, v in AA3_TO_1.items()}
        ref3, alt3 = inverse.get(one.group(1)), inverse.get(one.group(3), "Ter")
        if ref3:
            forms.update({f"p.{ref3}{one.group(2)}{alt3}", f"p.({ref3}{one.group(2)}{alt3})"})
    return sorted(forms)


def find_forms(text: str, forms: Sequence[str]) -> List[str]:
    """The forms that occur in the text as whole names (not as the start of a longer position or inside a word), sorted."""
    if not text or not forms:
        return []
    haystack = text[:MAX_TEXT]
    found = []
    for form in forms:
        pattern = r"(?<![A-Za-z0-9.])" + re.escape(form) + r"(?![A-Za-z0-9])"
        if re.search(pattern, haystack, flags=re.I if _RSID.match(form) else 0):
            found.append(form)
    return sorted(found)


def extract_counts(text: str) -> List[Dict[str, object]]:
    """Count phrases with their offsets, every one `unconfirmed`. A person confirms a count in step 4g; nothing here sums or scores."""
    out: List[Dict[str, object]] = []
    for match in COUNT_RE.finditer(text[:MAX_TEXT]):
        word = match.group(1).lower()
        out.append({"n": int(word) if word.isdigit() else WORDS[word], "unit": match.group(2).lower(), "offset": match.start(), "status": "unconfirmed"})
    return out


def candidate_codes(design: Optional[str], forms: Sequence[str], counts: Sequence[Mapping[str, object]], text: str) -> List[str]:
    """PS4, PM3, PS3 and PP1 candidate labels (this package's picks, UNVERIFIED). A record that names no form of the variant gets none."""
    if not forms:
        return []
    found = []
    if design in ("case_report", "cohort") and counts:
        found.append("PS4")
    if _PM3_RE.search(text[:MAX_TEXT]):
        found.append("PM3")
    if design == "functional":
        found.append("PS3")
    if _PP1_RE.search(text[:MAX_TEXT]):
        found.append("PP1")
    return sorted(found)


def infer_design(pubtypes: Sequence[str], text: str) -> str:
    """Design class from publication types and text: case_report, review, cohort, functional or other (this package's picks, UNVERIFIED)."""
    kinds = {p.lower() for p in pubtypes}
    low = text[:MAX_TEXT].lower()
    if "case reports" in kinds:
        return "case_report"
    if "review" in kinds:
        return "review"
    if re.search(r"\bcohort\b|\bseries of\b", low):
        return "cohort"
    if re.search(r"\bfunctional\b|\bcybrid\b|\bknock-?in\b", low):
        return "functional"
    return "other"


def local_overlap(case_hpo: Sequence[str], record_hpo: Sequence[str]) -> float:
    """Fraction of the case's HPO terms the record is annotated with (this package's pick, UNVERIFIED); 0.0 for an empty case. Used after retrieval only."""
    case = set(case_hpo)
    if not case:
        return 0.0
    return round(len(case & set(record_hpo)) / len(case), 6)


def build_groups(links: Mapping[str, Tuple[Optional[str], Optional[str]]]) -> Dict[str, str]:
    """Group labels by record id. `links` maps an id to (explicit group label, id of the record it is a version of). Linked records share one group.

    A group has at least two members. Its label is the smallest explicit label among members, else `L<n>` numbered by the smallest member id.
    Singletons get none.
    """
    parent = {rid: rid for rid in links}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    labelled: Dict[str, str] = {}
    for rid in sorted(links):
        label, version_of = links[rid]
        if version_of is not None and version_of in parent:
            union(rid, version_of)
        if label is not None:
            if label in labelled:
                union(rid, labelled[label])
            else:
                labelled[label] = rid
    members: Dict[str, List[str]] = {}
    for rid in sorted(links):
        members.setdefault(find(rid), []).append(rid)
    result: Dict[str, str] = {}
    counter = 0
    for root in sorted(members):
        group = members[root]
        if len(group) < 2:
            continue
        explicit = sorted(links[r][0] for r in group if links[r][0] is not None)
        counter += 1
        label = explicit[0] if explicit else f"L{counter}"
        for rid in group:
            result[rid] = label
    return result
