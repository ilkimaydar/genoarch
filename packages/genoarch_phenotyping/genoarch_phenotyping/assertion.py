"""Rule-based assertion of a mention: negated, uncertain, hypothetical or attributed to a relative.

Design in words (the design family is the trigger-phrase-with-scope idea of NegEx, Chapman et al., J Biomed Inform 2001;34(5):301-310,
doi 10.1006/jbin.2001.1029, a reference checked against Crossref; the description of its method was not checked against the paper; the lists
and the code here are the package's own). Per sentence:

1. Cue phrases (`rules.RuleSet.triggers`) are found among the lower-case words, longest first, left to right, never overlapping each other
   and never overlapping a concept span. A pseudo phrase ("no change", "mother reports") only blocks the shorter cue it overlaps.
2. A "pre" cue acts on a concept that starts after the cue, and a "post" cue on a concept that ends before it, when the number of words
   between them is at most the class window and no termination term lies between them. A relative's cue is also ended by a subject word
   ("he", "patient").
3. A question mark glued to the end of a concept, or to its start, makes the mention uncertain.
4. Classes map to reasons: neg to negation (the mention becomes `excluded`), unc to uncertain, hyp to hypothetical, family_pre to family.

The rules are lexical. They have not been validated on real clinical text, and clinical text is full of constructions they do not handle.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .rules import FAMILY_TERM, PRE_POST_CLASSES, TERM, RuleSet

REASON_OF_CLASS = {
    "neg_pre": "negation", "neg_post": "negation", "unc_pre": "uncertain", "unc_post": "uncertain", "hyp_pre": "hypothetical",
    "family_pre": "family",
}
REASON_ORDER = ("negation", "uncertain", "hypothetical", "family")


@dataclass(frozen=True)
class Cue:
    """A cue, terminator or pseudo phrase found in a sentence (word indices are inclusive and relative to the sentence's word list)."""

    cls: str
    first: int
    last: int
    text: str


@dataclass(frozen=True)
class Assertion:
    """What the rules say about one mention: reasons in `REASON_ORDER` and the cue texts that caused them."""

    reasons: tuple[str, ...]
    cues: tuple[str, ...]

    @property
    def excluded(self) -> bool:
        """True when a negation cue reaches the mention (the term is then reported as excluded)."""
        return "negation" in self.reasons


def find_cues(lowers: Sequence[str], blocked: Sequence[bool], rules: RuleSet) -> list[Cue]:
    """All non-overlapping cue, terminator and pseudo phrases in a sentence, ordered by position.

    `blocked[i]` is True for a word that belongs to a concept mention; such words are never part of a cue.
    """
    n = len(lowers)
    candidates: list[tuple[int, int, str]] = []
    for i in range(n):
        if blocked[i]:
            continue
        for length in range(min(rules.max_len, n - i), 0, -1):
            j = i + length - 1
            if any(blocked[i:j + 1]):
                continue
            cls = rules.triggers.get(tuple(lowers[i:j + 1]))
            if cls is not None:
                candidates.append((i, j, cls))
    candidates.sort(key=lambda c: (-(c[1] - c[0] + 1), c[0]))
    taken = [False] * n
    chosen: list[Cue] = []
    for i, j, cls in candidates:
        if any(taken[i:j + 1]):
            continue
        for k in range(i, j + 1):
            taken[k] = True
        chosen.append(Cue(cls, i, j, " ".join(lowers[i:j + 1])))
    chosen.sort(key=lambda c: c.first)
    return chosen


def assert_mention(
    first: int,
    last: int,
    cues: Sequence[Cue],
    rules: RuleSet,
    *,
    text: str,
    start_char: int,
    end_char: int,
    sentence: tuple[int, int],
) -> Assertion:
    """Reasons for the mention that spans words `first` to `last` (inclusive) of the sentence `sentence` of `text`.

    `start_char` and `end_char` are the mention's character range (used for the glued question mark).
    """
    stops = [c for c in cues if c.cls == TERM]
    family_stops = [c for c in cues if c.cls in (TERM, FAMILY_TERM)]
    reasons: set[str] = set()
    texts: list[str] = []
    for cue in cues:
        if cue.cls not in PRE_POST_CLASSES:
            continue
        window = rules.windows[cue.cls]
        limits = family_stops if cue.cls == "family_pre" else stops
        if cue.cls.endswith("_pre"):
            if cue.last >= first:
                continue
            gap = first - cue.last - 1
            ended = any(cue.last < t.first and t.last < first for t in limits)
        else:
            if cue.first <= last:
                continue
            gap = cue.first - last - 1
            ended = any(last < t.first and t.last < cue.first for t in limits)
        if gap <= window and not ended:
            reasons.add(REASON_OF_CLASS[cue.cls])
            texts.append(f"{cue.cls}:{cue.text}")
    after = text[end_char:sentence[1]]
    before = text[sentence[0]:start_char]
    if after.startswith("?") or after.startswith(" ?"):
        reasons.add("uncertain")
        texts.append("unc_post:?")
    if before.endswith("?"):
        reasons.add("uncertain")
        texts.append("unc_pre:?")
    ordered = tuple(r for r in REASON_ORDER if r in reasons)
    return Assertion(ordered, tuple(texts))


__all__ = ["Assertion", "Cue", "REASON_OF_CLASS", "REASON_ORDER", "assert_mention", "find_cues"]
