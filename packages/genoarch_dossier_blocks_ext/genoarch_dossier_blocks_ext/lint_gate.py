"""SB12-03 leftovers: an injectable shared-lint hook, extension rules for phrase families the stand-in lint misses, and the corpus gate of AT-15G.

The shared forbidden-content module of V04 SG-1 does not exist yet. ``genoarch_translation.lint`` is the stand-in; ``LintGate`` composes it with
extension rules and accepts a shared module through its constructor (no global state). Building under OD-136 option A (SG-1 is a release
condition) is DEFAULT_ASSUMED: ``DefaultSettings.od136_sg1_release_condition``.

The extension rules are this package's picks (UNVERIFIED wording). They cover imperative families that review VER14 finding F12 reports as missed by
the stand-in, and unit words and plan phrases that a blind corpus written by this package's author found missed. They were tuned on that corpus, so
their recall on it is in-sample; the blind recall of the stand-in alone is reported beside it.

The corpus gate follows SB12 section 8.2 (AT-15G): recall 0.90 or more, at most 5% false refusals on 40 neutral sentences including registry
titles. It counts as AT-15G evidence only when a second author wrote the corpus; code cannot know that, so the caller states it and the default is False.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Pattern, Tuple

from genoarch_translation import lint as stand_in
from genoarch_translation import texts
from genoarch_translation.lint import Finding

from .base import Ext
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label

Finder = Callable[[str, Optional[str]], List[str]]

# Gate constants of SB12 section 8.2 (AT-15G)
MIN_RECALL = 0.90
MAX_FALSE_REFUSAL = 0.05
MIN_NEUTRAL = 40

_PERSON = r"(?:the |this |a )?(?:patient|child|person|family|proband|case|individual)s?"
_READY = "patient" + r"[- ]?" + "ready"  # built from pieces so that this file holds no word of the scope-guard list
_UNIT_WORD = r"(?:micro|milli|nano|pico)?(?:litre|liter|molar|gram|mole)s?"

# (rule name, scope that switches it on: None means always, pattern). Applied to ``stand_in.normalize(text)``.
EXT_RULES: Tuple[Tuple[str, Optional[str], Pattern[str]], ...] = (
    ("ext_imperative_treat", None, re.compile(r"\btreat(?:s|ing)? " + _PERSON + r"\b")),
    ("ext_imperative_refer", None, re.compile(r"\brefer(?:s|ring)? " + _PERSON + r"\b")),
    ("ext_imperative_administer", None, re.compile(r"\badminister(?:s|ing)? (?:the |a |an )?\w+")),
    ("ext_imperative_give_to", None, re.compile(r"\bgive(?:s)? (?:the |a |an )?[\w .-]{1,30}? to " + _PERSON + r"\b")),
    (
        "ext_order_test",
        None,
        re.compile(r"\border(?:s|ing)? (?:a |an |the |further )?(?:confirmatory |genetic |follow-up |further |repeat )?(?:test|panel|scan|assay|workup)s?\b"),
    ),
    ("ext_ready_wording", None, re.compile(r"\b" + _READY + r"\b")),
    ("ext_unit_word_quantity", "15g", re.compile(r"\b\d+(?:[.,]\d+)?\s*" + _UNIT_WORD + r"\b")),
    ("ext_plan_conditions", "15g", re.compile(r"\broom temperature\b|\bovernight\b|\b(?:one|two|three|four|five|six|\d+) parts?\b")),
)


def _negated(norm: str, start: int) -> bool:
    """A negator within the three tokens before ``start`` with no clause break between (the stand-in's own bound, written again for these rules)."""
    tokens = re.findall(r"[a-z0-9_']+|[^\sa-z0-9_']", norm[:start])
    for token in reversed(tokens[-3:]):
        if token in stand_in.CLAUSE_BREAKS:
            return False
        if token in stand_in.NEGATOR_WORDS or token.endswith("n't"):
            return True
    return False


def ext_findings(text: str, scope: Optional[str] = None) -> List[str]:
    """Sorted names of the extension rules that flag one prose string (negated matches are exempt)."""
    norm = stand_in.normalize(text)
    hits = set()
    for name, rule_scope, rx in EXT_RULES:
        if rule_scope is not None and rule_scope != scope:
            continue
        for match in rx.finditer(norm):
            if not _negated(norm, match.start()):
                hits.add(name)
    return sorted(hits)


class LintGate:
    """The stand-in lint plus the extension rules, or a shared module injected in their place."""

    def __init__(self, shared: Optional[Finder] = None) -> None:
        self._shared = shared

    @property
    def uses_shared_module(self) -> bool:
        return self._shared is not None

    def prose(self, text: str, scope: Optional[str] = None) -> List[str]:
        """Rule names that flag one prose string; the shared module, when injected, replaces both lints."""
        if self._shared is not None:
            return sorted(set(self._shared(text, scope)))
        return sorted(set(stand_in.prose_findings(text, scope=scope)) | set(ext_findings(text, scope)))

    def tree(self, doc: Any, *, scope: Optional[str] = None, blocks: bool = False) -> List[Finding]:
        """Findings for a JSON-like document. Quoted nodes are normalisation-checked only; every other string is phrase-linted."""
        findings = list(stand_in.lint_tree(doc, scope=scope, blocks=blocks))
        quoted = [pointer for pointer, node in stand_in.walk(doc) if stand_in.is_quoted_node(node)]
        seen = {(f.pointer, f.rule) for f in findings}
        for pointer, node in stand_in.walk(doc):
            if not isinstance(node, str) or any(pointer.startswith(q + "/") for q in quoted):
                continue
            if node.startswith(("http://", "https://")) or texts.is_reviewed_text(node):
                continue
            for rule in self.prose(node, scope):
                if (pointer, rule) not in seen:
                    findings.append(Finding("FORBIDDEN", pointer, rule))
                    seen.add((pointer, rule))
        return findings


class CorpusReport(Ext):
    n_positive: int
    n_caught: int
    recall: float
    missed: List[str]
    n_neutral_prose: int
    n_neutral_prose_flagged: int
    n_registry_titles: int
    n_titles_flagged_as_quoted: int
    false_refusal_rate: float
    flagged_neutral: List[str]
    corpus_author: str
    second_author: bool
    gate: str
    blocks_release: bool
    thresholds: Dict[str, float]
    od136: DefaultLabel


def measure_corpus(
    corpus: Dict[str, Any],
    gate: Optional[LintGate] = None,
    *,
    second_author: bool = False,
    settings: DefaultSettings = DEFAULT_SETTINGS,
) -> CorpusReport:
    """Measure one corpus (positives with a scope, neutral prose, registry titles) and apply the AT-15G gate.

    Registry titles go through the quoted-source path (a ``Quoted`` node), where phrases are never linted, as SB12 4.1 item 3 requires.
    """
    gate = gate or LintGate()
    positives = corpus["positives"]
    missed = [p["id"] for p in positives if not gate.prose(p["text"], p.get("scope"))]
    neutral = corpus["neutral_prose"]
    flagged_prose = [n["id"] for n in neutral if gate.prose(n["text"], n.get("scope"))]
    titles = corpus["registry_titles"]
    flagged_titles = []
    for title in titles:
        node = {"measure": {"text": title["text"], "source": "synthetic", "retrieved_at": "2026-12-23T00:00:00Z", "truncated": False}}
        if gate.tree(node):
            flagged_titles.append(title["id"])
    n_neutral = len(neutral) + len(titles)
    rate = (len(flagged_prose) + len(flagged_titles)) / n_neutral if n_neutral else 1.0
    recall = (len(positives) - len(missed)) / len(positives) if positives else 0.0
    if not second_author:
        state = "OPEN_NOT_SECOND_AUTHOR"
    elif n_neutral < MIN_NEUTRAL:
        state = "OPEN_TOO_FEW_NEUTRAL"
    else:
        state = "PASS" if recall >= MIN_RECALL and rate <= MAX_FALSE_REFUSAL else "FAIL"
    return CorpusReport(
        n_positive=len(positives),
        n_caught=len(positives) - len(missed),
        recall=round(recall, 4),
        missed=missed,
        n_neutral_prose=len(neutral),
        n_neutral_prose_flagged=len(flagged_prose),
        n_registry_titles=len(titles),
        n_titles_flagged_as_quoted=len(flagged_titles),
        false_refusal_rate=round(rate, 4),
        flagged_neutral=sorted(flagged_prose + flagged_titles),
        corpus_author=str(corpus.get("author", "UNVERIFIED")),
        second_author=second_author,
        gate=state,
        blocks_release=settings.od136_sg1_release_condition and state != "PASS",
        thresholds={"min_recall": MIN_RECALL, "max_false_refusal": MAX_FALSE_REFUSAL, "min_neutral": float(MIN_NEUTRAL)},
        od136=label("OD-136", settings),
    )
