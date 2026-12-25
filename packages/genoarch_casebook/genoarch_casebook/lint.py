"""Wording lint and reading grade for the limits view (17f).

STAND-IN: spec section 4.7 says "the shared lint (F2b) runs on every string at build and render". F2b (SX2) was not read when the spec was written,
and no package holds it yet, so this module is a small stand-in written from the rules the SX3 examples apply (V04 SG-1 style): Unicode NFKC and
zero-width stripping, forbidden claim families, a negator within 60 characters that sets a guarded family aside, and a quoted-source mode that
checks dosing words only. The production guard replaces it; the family names, the 60-character window and the families themselves are
UNVERIFIED against F2b. It is not a clinical-claim detector and it is not evidence that a text is safe.
"""

from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)

GUARDED_FAMILIES: dict[str, str] = {
    "diagnosis_claim": r"\bdiagnos\w*",
    "treatment": r"\b(treat|treats|treated|treatment|treatments|therapy|cure|cures)\b",
    "recommendation": r"\b(recommend\w*|should|advis\w+|ought)\b",
    "eligibility": r"\b(eligible|eligibility|qualif(?:y|ies|ied))\b",
    "dosing": r"\b(dose|doses|dosing|mg/kg)\b",
    "efficacy": r"\b(efficac\w*|effective|will help|benefit\w*)\b",
}
UNGUARDED_FAMILIES: dict[str, str] = {
    "result_word": r"\b(negative|positive)\b",
    "ruled_out": r"\b(ruled out|rule out|excluded|exclusion)\b",
    "healthy": r"\b(healthy|normal|unaffected|clear)\b",
    "clinical_voice": r"\b(reportable|clinically significant|pathogenic)\b",
    "urgency": r"\b(urgent|immediately|right away)\b",
}
NEGATION_WINDOW = 60  # characters on each side of a guarded match
_NEGATOR = re.compile(r"\b(not|no|never|without|cannot|nor|nothing)\b")
_SENTENCES = re.compile(r"(?<=[.;!?])\s+|\n")
_COMPILED = {name: re.compile(pattern) for name, pattern in {**GUARDED_FAMILIES, **UNGUARDED_FAMILIES}.items()}


def normalise(text: str) -> str:
    """NFKC, zero-width characters removed, lower case: the form every family is matched on."""
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()


def lint_families(text: str, *, quoted: bool = False) -> list[str]:
    """Names of the families that match `text`, sorted and without repeats.

    A guarded family is set aside when a negator stands within 60 characters of the match inside its sentence. A `quoted` source field (a
    registry title the platform did not write) is checked for dosing only.
    """
    hits: set[str] = set()
    for sentence in _SENTENCES.split(normalise(text)):
        for family, pattern in _COMPILED.items():
            if quoted and family != "dosing":
                continue
            for match in pattern.finditer(sentence):
                if family in GUARDED_FAMILIES:
                    before = sentence[max(0, match.start() - NEGATION_WINDOW) : match.start()]
                    after = sentence[match.end() : match.end() + NEGATION_WINDOW]
                    if _NEGATOR.search(before) or _NEGATOR.search(after):
                        continue
                hits.add(family)
    return sorted(hits)


def _syllables(word: str) -> int:
    letters = re.sub(r"[^a-z]", "", word.lower())
    if not letters:
        return 0
    count = len(re.findall(r"[aeiouy]+", letters))
    if letters.endswith("e") and not letters.endswith(("le", "ee")) and count > 1:
        count -= 1
    return max(1, count)


def flesch_kincaid_grade(text: str) -> float:
    """Flesch-Kincaid grade with a vowel-group syllable counter: 0.39 * words/sentences + 11.8 * syllables/words - 15.59.

    The coefficients are the commonly published ones and were not checked against a source in this work (UNVERIFIED); the counter is
    approximate, and the spec notes that short strings score unreliably (section 8). Text with no word scores 0.0.
    """
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n", text.strip()) if re.search(r"[A-Za-z]", part)]
    words = re.findall(r"[A-Za-z']+", text)
    if not sentences or not words:
        return 0.0
    return 0.39 * len(words) / len(sentences) + 11.8 * sum(_syllables(word) for word in words) / len(words) - 15.59
