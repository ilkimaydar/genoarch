"""A reading-grade smoke test for the plain-language parts of a card (SL11 section 4.5, gate row DG11).

This is a Flesch-Kincaid grade computed by a crude syllable counter. It is a heuristic and NOT a WCAG 3.1.5 conformance test (SL11 section 4.5 says so);
the threshold of grade 9 is the spec's own pick and untuned. The counter is ported from the SL11 prototype `sl11_checks.py` (`reading_grade`).
"""

from __future__ import annotations

import re

MAX_GRADE = 9.0  # SL11 section 4.5 ("grade 9 or lower"), a pick by the spec author, untuned


def count_syllables(word: str) -> int:
    """Vowel groups in a word, minus a silent final e; at least one for any word with a letter, zero for none."""
    letters = re.sub(r"[^a-z]", "", word.lower())
    if not letters:
        return 0
    groups = len(re.findall(r"[aeiouy]+", letters))
    if letters.endswith("e") and not letters.endswith(("le", "ee")) and groups > 1:
        groups -= 1
    return max(groups, 1)


def reading_grade(text: str) -> float:
    """Flesch-Kincaid grade of a text; `{placeholders}` count as one short word. An empty text has grade 0.0."""
    cleaned = re.sub(r"\{[^}]*\}", "term", text)
    sentences = [s for s in re.split(r"[.!?]+(?:\s|$)", cleaned) if s.strip()]
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", cleaned)
    if not sentences or not words:
        return 0.0
    syllables = sum(count_syllables(w) for w in words)
    return 0.39 * len(words) / len(sentences) + 11.8 * syllables / len(words) - 15.59
