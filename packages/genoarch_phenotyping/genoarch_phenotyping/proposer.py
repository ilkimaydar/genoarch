"""1a: the lexical text-to-HPO proposer (longest match over labels and synonyms, light stemming, rule-based assertion).

Design after S01 section 4 ("a longest-match dictionary over labels and synonyms of the pinned release, with light stemming and rule-based
negation triggers", the FastHPOCR design, Groza 2024, 10.1093/bioinformatics/btae406 as cited in S01). The code is this package's own.

What it does, per text: cut it into sentences and words (`text`), find every dictionary key in each sentence (`lexicon`), keep the longest
non-overlapping matches, decide for each match whether it is negated, uncertain, hypothetical or about a relative (`assertion`), give it a
confidence (`confidence`) and group matches into s1a terms. A term needs review when its assertion is not a plain "present" or its
confidence is low; such a term is shown to the person and held back from ranking by 1b.

What it does not do: it reads no onset or inheritance, it does not understand context beyond the cue rules, it does not correct spelling beyond a
short list of British spellings, and it has not been validated on real clinical text. The metrics in the report are on a synthetic corpus only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from . import constants as C
from ._version import LEXICAL_RULES_VERSION, __version__
from .assertion import assert_mention, find_cues
from .confidence import match_kind, mention_conf_milli, review_reasons
from .lexicon import LABEL, Lexicon
from .models import Abstain, S1aResult, S1aTerm
from .rules import RuleSet, load_rules
from .text import STOPWORDS, split_sentences, tokenize

EXTRACTOR_NAME = "lexical"


@dataclass(frozen=True)
class Mention:
    """One match in the text: where, which term, how it matched, what the rules said and the confidence."""

    start: int
    end: int
    term: int
    label: bool
    exact: bool
    abbreviation: bool
    n_candidates: int
    n_content: int
    excluded: bool
    reasons: tuple[str, ...]
    cues: tuple[str, ...]
    conf_milli: int
    review: tuple[str, ...]


class LexicalProposer:
    """Find HPO terms in English text. Build once from a lexicon and reuse; it holds no state between calls."""

    def __init__(self, lexicon: Lexicon, rules: Optional[RuleSet] = None) -> None:
        self.lexicon = lexicon
        self.rules = rules or load_rules()

    @classmethod
    def from_kb(cls, kb: Any) -> "LexicalProposer":
        """Build from a `genoarch_core.knowledge.KnowledgeBase` (or any object with `term_ids`, `names`, `synonyms` and `ic`)."""
        return cls(Lexicon.from_kb(kb))

    def revision(self) -> str:
        """Label for `provenance.models.lexical_matcher`: package version, rule-set version, rule-file version and dictionary fingerprint."""
        return f"genoarch_phenotyping {__version__}; rules {LEXICAL_RULES_VERSION}.{self.rules.version}; lexicon {self.lexicon.fingerprint()[:16]}"

    # ------------------------------------------------------------------------------------------------------------------------ mentions
    @staticmethod
    def _check(text: object) -> str:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        if len(text) > C.MAX_TEXT_CHARS:
            raise ValueError(f"text is longer than {C.MAX_TEXT_CHARS} characters")
        return text

    def mentions(self, text: str) -> list[Mention]:
        """Every match in `text`, in text order, with its assertion and confidence (before grouping into terms)."""
        text = self._check(text)
        tokens = tokenize(text)
        out: list[Mention] = []
        i = 0
        for start, end in split_sentences(text):
            while i < len(tokens) and tokens[i].start < start:
                i += 1
            j = i
            while j < len(tokens) and tokens[j].end <= end:
                j += 1
            out.extend(self._sentence(text, (start, end), tokens[i:j]))
            i = j
        return out

    def _sentence(self, text: str, sentence: tuple[int, int], sent: list) -> list[Mention]:
        lex = self.lexicon
        n = len(sent)
        stems = [t.stem for t in sent]
        candidates = []
        for a in range(n):
            if sent[a].upper:
                slot = lex.abbreviations.get(text[sent[a].start:sent[a].end])
                if slot:
                    candidates.append((a, a, slot, True))
            for length in range(min(lex.first_max.get(stems[a], 0), n - a), 0, -1):
                slot = lex.index.get(tuple(stems[a:a + length]))
                if slot:
                    candidates.append((a, a + length - 1, slot, False))
        candidates.sort(key=lambda c: (-(c[1] - c[0] + 1), c[0], c[3]))
        blocked = [False] * n
        chosen = []
        for a, b, slot, abbreviation in candidates:
            if any(blocked[a:b + 1]):
                continue
            for k in range(a, b + 1):
                blocked[k] = True
            chosen.append((a, b, slot, abbreviation))
        chosen.sort(key=lambda c: c[0])
        cues = find_cues([t.lower for t in sent], blocked, self.rules)
        mentions = []
        for a, b, slot, abbreviation in chosen:
            ranked = lex.ranked(slot)
            best = ranked[0]
            words = tuple(t.lower for t in sent[a:b + 1])
            exact = abbreviation or tuple(t.lower for t in tokenize(lex.phrase_of(best))) == words
            n_content = sum(1 for t in sent[a:b + 1] if t.lower not in STOPWORDS)
            asserted = assert_mention(a, b, cues, self.rules, text=text, start_char=sent[a].start, end_char=sent[b].end, sentence=sentence)
            conf = mention_conf_milli(
                kind=match_kind(label=best.kind == LABEL, exact=exact, abbreviation=abbreviation), n_content=n_content,
                ic6=lex.ic6[best.term], n_candidates=len(ranked), reasons=asserted.reasons,
            )
            mentions.append(Mention(
                start=sent[a].start, end=sent[b].end, term=best.term, label=best.kind == LABEL, exact=exact, abbreviation=abbreviation,
                n_candidates=len(ranked), n_content=n_content, excluded=asserted.excluded, reasons=asserted.reasons, cues=asserted.cues,
                conf_milli=conf, review=review_reasons(asserted.reasons, conf, len(ranked)),
            ))
        return mentions

    # ---------------------------------------------------------------------------------------------------------------------- s1a terms
    def propose(self, text: str, *, n_user_terms: int = 0) -> S1aResult:
        """s1a for `text`: grouped terms, and an abstention when too few reliable present terms were found.

        A term is one (id, assertion, about-a-relative) group. Its confidence is the highest among mentions that need no review (or among all
        when none is clean); it needs review only when every mention does. `n_user_terms` is the number of terms the person typed in directly:
        they count toward the minimum of `MIN_TERMS_FOR_1A`, since the abstention message tells the person to enter terms.
        """
        mentions = self.mentions(text)
        groups: dict[tuple[int, bool, bool], list[Mention]] = {}
        for m in mentions:
            groups.setdefault((m.term, m.excluded, "family" in m.reasons), []).append(m)
        terms: list[S1aTerm] = []
        confident = 0
        for (term, excluded, _family), members in groups.items():
            clean = [m for m in members if not m.review]
            held = not clean
            conf_milli = max(m.conf_milli for m in (clean or members))
            reasons = [r for r in C.REVIEW_REASONS if any(r in m.review for m in members)] if held else []
            spans = sorted({(m.start, m.end) for m in members})
            terms.append(S1aTerm(
                id=self.lexicon.term_ids[term], label=self.lexicon.names[term], assertion="excluded" if excluded else "present",
                conf=conf_milli / 1000, spans=spans, extractors=[EXTRACTOR_NAME], needs_review=held, review_reasons=reasons,
            ))
            if not excluded and not held and conf_milli >= C.TAU_TERM_MILLI:
                confident += 1
        terms.sort(key=lambda t: (t.spans[0][0], t.id, t.assertion, t.needs_review))
        abstain = None
        if confident + n_user_terms < C.MIN_TERMS_FOR_1A:
            abstain = Abstain(code=C.ABSTAIN_1A, message=C.MSG_1A)
        return S1aResult(terms=terms, abstain=abstain)
