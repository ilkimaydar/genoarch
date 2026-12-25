"""Deterministic extraction for 11e (SB10 section 4 "Extract, deterministic"; backlog SB10-06). No language model: SB10-D3 defaults to none in v1.

Design comes from publication-type tags and abstract phrases; size from patterns ("n =", number words, "a 6-year-old girl" gives 1); interventions by
dictionary (names from the same run's S11 result, then a class lexicon); outcome from clause-level phrases with three-token negator binding; `not_separable`
when the text says other treatments continued; harm from a closed phrase list. Each value keeps a character offset into the original abstract and stays
`unconfirmed`; the text is fetched at display time, not stored.

A sentence that holds a dose, a frequency, a route or a duration is dropped before anything is kept, and no output field could hold it (SB10 section 4, risk
"Dose and construct leakage"). Nucleic-acid, cell and gene therapies get a class label only: no sequence, site or construct field exists.

The phrase lists below are STAND-INS taken from the example script of SB10 (`sb10_checks.py`): the production lexicon and its accuracy belong to the audit of
SB10-08 (200 labelled records, a second labeller), which is not built here. Nothing in this module is a measured accuracy.
"""

import re
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..scope import negated

Sentence = Tuple[int, int, str]

DOSE_SPAN = re.compile(
    r"\d+(?:\.\d+)?\s?(?:mg|mcg|µg|ug|g|ml|mL|IU|units?)\b(?:/(?:kg|day|d|m2|dose))?"
    r"|\b(?:once|twice|three times)\s+(?:daily|a day|per day)\b|\bdos(?:e|es|ing|age)\b|\bregimen\b",
    re.I,
)
SIZE_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
IMPROVE = r"\b(?:decreased|reduced|improved|improvement|fewer seizures|responded|resolved)\b"
WORSEN = r"\b(?:worse|worsened|worsening|deteriorat\w+)\b"
NOCHG = r"\b(?:no (?:significant )?(?:improvement|change|difference|response)|did not (?:differ|improve|respond)|unchanged)\b"
HARM = r"\b(?:somnolence|rash|irritability|vomiting|adverse events?|side effects?|neutropenia)\b"
COMBO = (
    r"\b(?:other|additional|concomitant|concurrent)\b[^.]*\b(?:medicines?|medications?|drugs?|therap(?:y|ies)|treatments?)\b"
    r"[^.]*\b(?:continued|maintained|unchanged|ongoing)\b"
)
TRIAL_ID = re.compile(r"\b(?:NCT\d{8}|SYN-NCT-\d{4})\b")


class Extracted(NamedTuple):
    """What was read from one abstract. `dropped` counts the sentences removed because they held a dose-like span."""

    n_reported: Optional[dict]
    design: str
    interventions: List[dict]
    outcome: Optional[dict]
    dropped: int
    trial_ids: List[str]


def split_sentences(text: str) -> List[Sentence]:
    """Sentences with their character offsets in `text`."""
    out: List[Sentence] = []
    for match in re.finditer(r"[^.!?]+[.!?]?", text):
        raw = match.group(0)
        lead = len(raw) - len(raw.lstrip())
        body = raw.strip()
        if body:
            out.append((match.start() + lead, match.start() + lead + len(body), body))
    return out


def drop_dose_sentences(sentences: Sequence[Sentence]) -> Tuple[List[Sentence], int]:
    """Keep the sentences with no dose-like span; return them and how many were dropped."""
    kept = [s for s in sentences if not DOSE_SPAN.search(s[2])]
    return kept, len(sentences) - len(kept)


def size_band(n: Optional[int]) -> str:
    """The size band of a reported number (SB10 section 2): n1, n2_9, n10_49, n50_plus, or not_stated."""
    if n is None:
        return "not_stated"
    if n < 1:
        raise ValueError("a reported size is at least 1")
    return "n1" if n == 1 else "n2_9" if n <= 9 else "n10_49" if n <= 49 else "n50_plus"


def extract_n(kept: Sequence[Sentence]) -> Optional[dict]:
    """The reported size from the kept sentences, with its size band and character offset, or None when none is stated."""
    patterns = (
        (re.compile(r"\b[Nn]\s*=\s*(\d+)\b"), lambda m: int(m.group(1))),
        (
            re.compile(r"\b(\d+|" + "|".join(SIZE_WORDS) + r")\s+(?:patients|children|individuals|participants|infants|subjects|cases|people)\b", re.I),
            lambda m: int(m.group(1)) if m.group(1).isdigit() else SIZE_WORDS[m.group(1).lower()],
        ),
        (re.compile(r"\ba\s+\d+-(?:year|month|week)-old\s+(?:girl|boy|man|woman|child|infant|patient)\b", re.I), lambda m: 1),
        (re.compile(r"\ba single patient\b", re.I), lambda m: 1),
    )
    for start, _end, sentence in kept:
        for pattern, value in patterns:
            match = pattern.search(sentence)
            if match:
                n = value(match)
                if n >= 1:
                    return {"value": n, "size_band": size_band(n), "offset": [start + match.start(), start + match.end()]}
    return None


def classify_design(pub_types: Sequence[str], text: str, n: Optional[int]) -> str:
    """Design from publication-type tags first, then abstract phrases (SB10 section 4). Never read from the outcome."""
    tags, low = set(pub_types), text.lower()
    if "Randomized Controlled Trial" in tags or re.search(r"\brandomi[sz]ed\b", low):
        return "randomized_trial"
    if "Clinical Trial" in tags or re.search(r"\b(?:open-label|single-arm|non-randomi[sz]ed)\b", low):
        return "nonrandomized_trial"
    if re.search(r"\bn-of-1\b", low):
        return "n_of_1_trial"
    if "Case Reports" in tags:
        return "case_report"
    if re.search(r"\b(?:cohort|series)\b", low) or (n is not None and n >= 2):
        return "cohort_or_series"
    if n == 1:
        return "case_report"
    return "unclassified"


def extract_interventions(kept: Sequence[Sentence], names: Dict[str, str], lexicon: Dict[str, List[str]]) -> List[dict]:
    """Names from the same run's S11 result (small molecules, with the parent id), then the class lexicon. One entry per label, in order of first mention."""
    found: List[dict] = []
    for start, _end, sentence in kept:
        for label, parent in sorted(names.items()):
            match = re.search(r"\b" + re.escape(label) + r"\b", sentence, re.I)
            if match:
                found.append({"label": label, "class": "small_molecule", "parent_chembl": parent, "offset": [start + match.start(), start + match.end()]})
        for cls, words in sorted(lexicon.items()):
            for word in words:
                match = re.search(r"\b" + re.escape(word) + r"\b", sentence, re.I)
                if match:
                    found.append({"label": word, "class": cls, "offset": [start + match.start(), start + match.end()]})
    seen, out = set(), []
    for item in sorted(found, key=lambda f: (f["offset"][0], f["label"])):
        if item["label"] not in seen:
            seen.add(item["label"])
            out.append(item)
    return out


def _first_unnegated(pattern: str, sentence: str) -> bool:
    return any(not negated(sentence, m.start()) for m in re.finditer(pattern, sentence, re.I))


def extract_outcome(kept: Sequence[Sentence], n_interventions: int) -> Optional[dict]:
    """The authors' stated outcome as a category. Mixed when sentences state more than one; `not_separable` when the text says other treatments
    continued; `single` for one intervention, `unclear` otherwise. A category is what the authors report, never an effect estimate."""
    categories, first, harm, combo = set(), None, False, False
    for start, end, sentence in kept:
        found = set()
        if re.search(NOCHG, sentence, re.I):
            found.add("no_improvement_reported")
        if _first_unnegated(IMPROVE, sentence):
            found.add("improvement_reported")
        if _first_unnegated(WORSEN, sentence):
            found.add("worsening_reported")
        if found and first is None:
            first = [start, end]
        categories |= found
        harm = harm or _first_unnegated(HARM, sentence)
        combo = combo or bool(re.search(COMBO, sentence, re.I))
    if not categories:
        return None
    category = "mixed" if len(categories) > 1 else next(iter(categories))
    attribution = "not_separable" if combo else ("single" if n_interventions == 1 else "unclear")
    return {"category": category, "attribution": attribution, "harm_reported": harm, "offset": first}


def extract_record(abstract: str, pub_types: Sequence[str], names: Dict[str, str], lexicon: Dict[str, List[str]]) -> Extracted:
    """Run the whole extraction on one abstract. The trial ids come from the full text (they are opaque pointers, never resolved here)."""
    kept, dropped = drop_dose_sentences(split_sentences(abstract))
    text = " ".join(s[2] for s in kept)
    n = extract_n(kept)
    interventions = extract_interventions(kept, names, lexicon)
    return Extracted(
        n_reported=n,
        design=classify_design(pub_types, text, n["value"] if n else None),
        interventions=interventions,
        outcome=extract_outcome(kept, len(interventions)),
        dropped=dropped,
        trial_ids=sorted(set(TRIAL_ID.findall(abstract))),
    )
