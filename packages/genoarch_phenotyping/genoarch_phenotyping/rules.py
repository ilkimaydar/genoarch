"""Loader for `data/assertion_rules.json`: trigger phrases by class, scope windows and termination terms.

The rule file is data so that a JavaScript port loads the same file. Every phrase is cut into words by the package tokeniser (`text.tokenize`)
and compared on the lower-case form, so a trigger is a tuple of words. A phrase may belong to one class only; loading refuses a file in which
two classes share a phrase.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .text import tokenize

RULES_PATH = Path(__file__).resolve().parent / "data" / "assertion_rules.json"
PRE_POST_CLASSES = ("neg_pre", "neg_post", "unc_pre", "unc_post", "hyp_pre", "family_pre")
# Internal class names for the three groups that are not cues themselves.
PSEUDO, TERM, FAMILY_TERM = "pseudo", "term", "fterm"


@dataclass(frozen=True)
class RuleSet:
    """Trigger phrases (word tuple -> class), scope windows in words, and the file version."""

    version: int
    windows: dict[str, int]
    triggers: dict[tuple[str, ...], str]
    max_len: int


def _words(phrase: str) -> tuple[str, ...]:
    words = tuple(t.lower for t in tokenize(phrase))
    if not words:
        raise ValueError(f"trigger {phrase!r} has no words")
    return words


def load_rules(path: Optional[Path] = None) -> RuleSet:
    """Read the rule file (default: the one shipped in the package) and check it."""
    doc = json.loads(Path(path or RULES_PATH).read_text(encoding="utf-8"))
    if doc.get("format") != "genoarch-phenotyping-assertion-rules":
        raise ValueError("not an assertion rule file")
    windows = {k: int(v) for k, v in doc["windows"].items()}
    if set(windows) != set(PRE_POST_CLASSES) or any(v < 0 for v in windows.values()):
        raise ValueError("windows must give a non-negative width for each of the six cue classes")
    triggers: dict[tuple[str, ...], str] = {}
    groups = [(cls, doc["classes"][cls]) for cls in PRE_POST_CLASSES]
    groups += [(PSEUDO, doc["pseudo"]), (TERM, doc["terminators"]), (FAMILY_TERM, doc["family_terminators"])]
    for cls, phrases in groups:
        for phrase in phrases:
            key = _words(phrase)
            if key in triggers and triggers[key] != cls:
                raise ValueError(f"trigger {phrase!r} is in both {triggers[key]} and {cls}")
            triggers[key] = cls
    return RuleSet(version=int(doc["version"]), windows=windows, triggers=triggers, max_len=max(len(k) for k in triggers))
