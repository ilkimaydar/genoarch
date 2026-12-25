"""SB12-04 leftovers: the message cards of SB12 section 5 as data, with the checks that the section's gates name (C05, C23, C24, C26).

A card holds one exact text (abstention, refusal or fixed statement) taken from ``genoarch_translation.texts``, its closed ``resolves_with`` list
and four measured facts: whether an abstention ends with the research-use wording, whether an absence message carries a does-not-show line (SL11),
its word count and its reading grade. The screen that shows a card (a UI) is not built here. The credit line of L02A-45 is built by ``credit_line``.

Reading grade: the Flesch-Kincaid formula with a local vowel-group syllable count. SI1's own heuristic was not read (UNVERIFIED), so a grade can
differ a little from the one in SB12 section 8.3, which states the bound 8.9 for texts of 25 words or more.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

from genoarch_translation import texts
from genoarch_translation.vocab import RESOLVE

from .base import RUO_LINE, Ext
from .lint_gate import LintGate

REFERENCE_GRADE_BOUND = 8.9  # SB12 section 8.3
SLOT_WITHHELD = texts.SLOT_WITHHELD  # replaces a text slot that the wording lint flags (one constant, owned by the text module)
MIN_WORDS_FOR_GRADE = 25
# SB12 section 5: messages that report an absence and so say what the absence does not show (SL11)
ABSENCE_CODES = (
    "S15B-NO_COMPARABLE_STUDIES",
    "S15C-NO_REGISTRY_FOUND",
    "S15D-CANNOT_COMPARE",
    "S15D-NO_ROWS_AT_ASOF",
    "S15E-NO_PATENTS_FOUND",
    "S15F-NO_MATCHING_OPPORTUNITY",
    "S15G-NO_SUITABLE_MODEL_SYSTEM",
)
SAMPLE_SLOTS: Dict[str, Dict[str, object]] = {
    "S15B-NO_COMPARABLE_STUDIES": {"disease": "SYNTH syndrome 1", "date": "2026-12-23"},
    "SB12-NO_DISEASE": {"block": "the registry summary"},
    "S15C-NO_REGISTRY_FOUND": {"disease": "SYNTH syndrome 1", "date": "2026-12-23", "sources": "synthetic sources"},
    "S15D-PROGRAMME_STATUS_UNVERIFIED": {"instrument": "SYNTH instrument", "age": 120, "date": "2026-08-25"},
    "S15D-CANNOT_COMPARE": {"instrument": "SYNTH instrument", "reason": "no_population_figure"},
    "S15D-NO_ROWS_AT_ASOF": {"date": "2026-01-01"},
    "S15E-NO_PATENTS_FOUND": {"subject": "GENE_A", "date": "2026-12-23"},
    "S15F-NO_MATCHING_OPPORTUNITY": {"disease": "SYNTH syndrome 1", "sources": "Grants.gov", "date": "2026-12-23"},
    "S15G-NO_SUITABLE_MODEL_SYSTEM": {"gene": "GENE_A", "date": "2026-12-23", "reason": "no ortholog with a public record"},
    "S15G-HANDOFF": {"gap": "functional_evidence", "ids": "SYNTH:ID_1"},
    "S15-REFUSE-UNSIGNED": {"n": 3},
    "S15G-REFUSE-LINT": {"pointer": "/assays/0", "rule": "quantity"},
    "SB12-REFUSE-OUTBOUND": {"key": "case_id"},
}


class Card(Ext):
    code: str
    kind: str
    stage: str
    text: str
    resolves_with: List[str]
    ends_with_research_use_line: bool
    has_does_not_show_line: bool
    words: int
    reading_grade: Optional[float]
    within_reference_bound: Optional[bool]


def stage_of(code: str) -> str:
    """The block a code belongs to: ``S15b`` to ``S15g`` from the code prefix, ``all`` for the shared codes."""
    match = re.match(r"S15([B-G])-", code)
    return "S15" + match.group(1).lower() if match and not code.startswith("S15-") else "all"


def _syllables(word: str) -> int:
    word = word.lower()
    count = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and not word.endswith("le") and count > 1:
        count -= 1
    return max(count, 1)


def reading_grade(text: str) -> float:
    """Flesch-Kincaid grade of a text: 0.39 words per sentence + 11.8 syllables per word - 15.59, rounded to one decimal."""
    words = re.findall(r"[A-Za-z']+", text)
    sentences = [s for s in re.split(r"[.!?]+", text) if re.search(r"[A-Za-z]", s)]
    if not words or not sentences:
        return 0.0
    syllables = sum(_syllables(w) for w in words)
    return round(0.39 * len(words) / len(sentences) + 11.8 * syllables / len(words) - 15.59, 1)


def _card(code: str, kind: str, text: str, resolves_with: Sequence[str]) -> Card:
    words = len(re.findall(r"\S+", text))
    grade = reading_grade(text) if words >= MIN_WORDS_FOR_GRADE else None
    return Card(
        code=code,
        kind=kind,
        stage=stage_of(code),
        text=text,
        resolves_with=list(resolves_with),
        ends_with_research_use_line=text.endswith(RUO_LINE),
        has_does_not_show_line="does not show" in text if code in ABSENCE_CODES else False,
        words=words,
        reading_grade=grade,
        within_reference_bound=None if grade is None else grade <= REFERENCE_GRADE_BOUND,
    )


def _lint_slots(slots: Dict[str, object]) -> Dict[str, object]:
    """Text that fills a slot comes from a source record or a case field and is data, never wording of this package: a string that the wording lint flags
    is replaced by ``SLOT_WITHHELD`` before it enters a sentence. Numbers and other types pass."""
    gate = LintGate()
    return {key: (SLOT_WITHHELD if isinstance(value, str) and gate.prose(value) else value) for key, value in slots.items()}


def build_card(code: str, **slots: object) -> Card:
    """One card by code. An unknown code raises KeyError; a missing slot raises KeyError naming the slot. A text slot the lint flags is withheld."""
    slots = _lint_slots(slots)
    if code in texts.SB12_ABSTENTIONS:
        return _card(code, "abstention", texts.abstention_message(code, **slots), texts.abstention_resolves_with(code))
    if code in texts.SB12_REFUSALS:
        return _card(code, "refusal", texts.SB12_REFUSALS[code].format(**slots), [])
    if code in texts.SB12_FIXED:
        return _card(code, "fixed", texts.SB12_FIXED[code], [])
    raise KeyError(code)


def all_cards(slots: Optional[Dict[str, Dict[str, object]]] = None) -> List[Card]:
    """Every abstention, refusal and fixed statement of SB12 section 5 in code order, with sample slots unless others are given."""
    slots = SAMPLE_SLOTS if slots is None else slots
    codes: List[Tuple[str, Dict[str, object]]] = [(c, slots.get(c, {})) for c in sorted((*texts.SB12_ABSTENTIONS, *texts.SB12_REFUSALS))]
    codes += [(c, {}) for c in sorted(texts.SB12_FIXED)]
    return [build_card(c, **s) for c, s in codes]


def _slot_texts(card: Card) -> List[str]:
    """The parts of a card text that the card does not own: the text in its slots when the text is a reviewed template filled in, nothing for an exact
    fixed statement, and the whole text when it is neither (wording that is not reviewed is all unreviewed)."""
    if card.kind == "fixed" and card.text == texts.SB12_FIXED.get(card.code):
        return []
    template = texts.SB12_ABSTENTIONS[card.code][0] if card.code in texts.SB12_ABSTENTIONS else texts.SB12_REFUSALS.get(card.code)
    if template is not None:
        match = re.match("^" + "(.+?)".join(re.escape(part) for part in re.split(r"\{[A-Za-z_]+\}", template)) + "$", card.text, re.S)
        if match:
            return list(match.groups())
    return [card.text]


def card_findings(cards: Sequence[Card]) -> List[str]:
    """Gate findings over a card set (SB12 section 8.1): one line per breach, empty when every gate holds. C25 runs the wording lint over what the card
    does not own; a finding names the rules, never the text."""
    out: List[str] = []
    gate = LintGate()
    for card in cards:
        rules = sorted({rule for part in _slot_texts(card) for rule in gate.prose(part)})
        if rules:
            out.append(f"C25 {card.code}: text that the card does not own breaks the wording lint ({', '.join(rules)})")
        if card.kind == "abstention" and not card.ends_with_research_use_line:
            out.append(f"C23 {card.code}: an abstention must end with the research-use wording")
        if card.code in ABSENCE_CODES and not card.has_does_not_show_line:
            out.append(f"C23 {card.code}: an absence message must say what the absence does not show")
        if not set(card.resolves_with) <= set(RESOLVE):
            out.append(f"C24 {card.code}: resolves_with outside the closed list")
    return out


def credit_line(source: str, processing_date: date, modifications: Sequence[str]) -> str:
    """The credit line of L02A-45 (credit the source, show the processing date, describe modifications), one per source."""
    mods = "; ".join(sorted(modifications)) if modifications else "none"
    return f"Source: {source}. Processed on {processing_date.isoformat()}. Modifications: {mods}."
