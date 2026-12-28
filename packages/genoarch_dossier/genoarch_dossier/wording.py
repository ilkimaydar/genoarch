"""Wording guard: forbidden claim patterns and required limits sentences, from a rules table in `data/wording_rules.json`.

The guard reads normalised text (compatibility decomposition, no combining marks or format characters, case folded, look-alike letters, dashes and
apostrophes folded). A rule marked negatable is set aside only when a negator stands within three tokens before the match with no clause break between
them (or the match sits in a "does not show that ..." clause). Rules that are not negatable (dosing, eligibility, compound design, negative claims)
are never set aside. A text equal to a fixed text of this package is exempt only by exact equality.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import constants as C
from .errors import WordingFailure
from .model import Dossier, iter_text

DATA_FILE = Path(__file__).resolve().parent / "data" / "wording_rules.json"
EXCERPT_CONTEXT = 24
_FOLD = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
        "\ufe63": "-",
        "\uff0d": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201b": "'",
        "\u02bc": "'",
        "\u2032": "'",
        "`": "'",
        "\u00b4": "'",
        "\u0430": "a",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0443": "y",
        "\u0445": "x",
        "\u0456": "i",
        "\u0458": "j",
        "\u0455": "s",
        "\u0501": "d",
        "\u0261": "g",
        "\u03bf": "o",
        "\u03bd": "v",
        "\u03b9": "i",
        "\u0131": "i",
        "\u04bb": "h",
        "\u1d00": "a",
        "\u0432": "b",
    }
)
_BREAK = re.compile(r"[.;:,!?()\[\]]| but | however | although | whereas | yet ")
_THAT_CLAUSE = re.compile(
    r"(?:^|\s)(?:not|no|never|cannot|nothing|n't)\s+(?:\w+\s+){0,2}?(?:mean|means|show|shows|imply|implies|indicate|indicates|establish|establishes|"
    r"prove|proves|demonstrate|demonstrates|suggest|suggests|say|says)\s+that\b"
)


@dataclass(frozen=True)
class Rule:
    """One forbidden-claim rule from the table."""

    id: str
    family: str
    pattern: "re.Pattern[str]"
    negatable: bool
    sections: Optional[tuple[str, ...]]
    message: str
    positive: tuple[str, ...]
    negative: tuple[str, ...]


@dataclass(frozen=True)
class RuleSet:
    """The loaded table: rules, the negators, the token window, the phrases set aside for the dosing family and the required limits per section."""

    version: str
    rules: tuple[Rule, ...]
    negators: frozenset[str]
    window: int
    set_aside: tuple[str, ...]
    required_limits: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class Violation:
    """A rule broken in one place. `excerpt` is the normalised text around the match."""

    rule: str
    family: str
    section_id: Optional[str]
    section_title: Optional[str]
    pointer: str
    excerpt: str
    message: str


def normalise(text: str) -> str:
    """Return the text the rules read: decomposed, marks and format characters dropped, case folded, look-alikes mapped, spaces collapsed. Idempotent."""
    current, previous = text, None
    for _ in range(8):
        if current == previous:
            break
        previous = current
        current = unicodedata.normalize("NFKD", current)
        current = "".join(
            ch for ch in current if unicodedata.category(ch) not in ("Mn", "Me", "Cf", "Cs") and (unicodedata.category(ch) != "Cc" or ch.isspace())
        )
        current = current.casefold().translate(_FOLD)
        current = " ".join(current.split())
    return current


@lru_cache(maxsize=4)
def load_rules(path: Optional[str] = None) -> RuleSet:
    """Load and compile the rules table (cached). A bad pattern or a duplicate rule id raises ValueError."""
    raw = json.loads(Path(path or DATA_FILE).read_text(encoding="utf-8"))
    rules, seen = [], set()
    for item in raw["rules"]:
        if item["id"] in seen:
            raise ValueError(f"duplicate rule id {item['id']}")
        seen.add(item["id"])
        sections = tuple(item["sections"]) if item.get("sections") else None
        rules.append(
            Rule(
                item["id"],
                item["family"],
                re.compile(item["pattern"]),
                bool(item["negatable"]),
                sections,
                item["message"],
                tuple(item["positive"]),
                tuple(item["negative"]),
            )
        )
    return RuleSet(
        raw["version"],
        tuple(rules),
        frozenset(raw["negators"]),
        int(raw["negation_window_tokens"]),
        tuple(raw["set_aside"]),
        {section: tuple(sentences) for section, sentences in raw["required_limits"].items()},
    )


def required_limits(section_id: str, rules: Optional[RuleSet] = None) -> tuple[str, ...]:
    """Return the required limits sentences of a section."""
    return (rules or load_rules()).required_limits.get(section_id, ())


def _mask_set_aside(text: str, rules: RuleSet) -> str:
    for phrase in rules.set_aside:
        text = re.sub(re.escape(phrase), lambda m: " " * len(m.group(0)), text)
    return text


def _negated(text: str, start: int, rules: RuleSet) -> bool:
    clause = _BREAK.split(text[:start])[-1]
    tokens = clause.split()[-rules.window :]
    if any(token in rules.negators or token.endswith("n't") for token in tokens):
        return True
    return bool(_THAT_CLAUSE.search(clause))


def find_violations(text: str, rules: Optional[RuleSet] = None, section_id: Optional[str] = None) -> list[tuple[Rule, str]]:
    """Return (rule, excerpt) for every forbidden claim in a text. Does not apply the exact-text exemption; `check_dossier` does."""
    rules = rules or load_rules()
    normal = normalise(text)
    found = []
    for rule in rules.rules:
        if rule.sections is not None and section_id not in rule.sections:
            continue
        scan = _mask_set_aside(normal, rules) if rule.family == "dosing" else normal
        for match in rule.pattern.finditer(scan):
            if rule.negatable and _negated(scan, match.start(), rules):
                continue
            lo, hi = max(0, match.start() - EXCERPT_CONTEXT), min(len(scan), match.end() + EXCERPT_CONTEXT)
            found.append((rule, scan[lo:hi].strip()))
            break
    return found


def check_dossier(dossier: Dossier, rules: Optional[RuleSet] = None) -> list[Violation]:
    """Return every wording violation of a dossier: forbidden claims in any text, missing required limits, a changed section registry."""
    rules = rules or load_rules()
    out: list[Violation] = []
    ids = tuple(section.id for section in dossier.sections)
    if ids != C.SECTION_IDS:
        out.append(
            Violation("section_registry", "structure", None, None, "/sections", "", "the sections are not the registered sections in the registered order")
        )
    for index, section in enumerate(dossier.sections):
        base = f"/sections/{index}"
        if section.title in ("Results", "Interpretation", "Conclusion", "Conclusions"):
            out.append(
                Violation(
                    "forbidden_heading",
                    "structure",
                    section.id,
                    section.title,
                    f"{base}/title",
                    section.title,
                    "a section may not be titled Results, Interpretation or Conclusion",
                )
            )
        for sentence in rules.required_limits.get(section.id, ()):
            if sentence not in section.limits:
                out.append(
                    Violation(
                        "required_limits",
                        "limits",
                        section.id,
                        section.title,
                        f"{base}/limits",
                        sentence[:48],
                        "the required limits sentence of this section is missing",
                    )
                )
    titles = {section.id: section.title for section in dossier.sections}
    for field_ in iter_text(dossier):
        if field_.text in C.EXEMPT_TEXTS:
            continue
        section_id = None
        if field_.pointer.startswith("/sections/"):
            position = int(field_.pointer.split("/")[2])
            section_id = dossier.sections[position].id
        for rule, excerpt in find_violations(field_.text, rules, section_id):
            out.append(Violation(rule.id, rule.family, section_id, titles.get(section_id or ""), field_.pointer, excerpt, rule.message))
    return out


def enforce(dossier: Dossier, rules: Optional[RuleSet] = None) -> None:
    """Fail the build on the first violation (the rest are attached as `others`). The message names the section and the rule."""
    violations = check_dossier(dossier, rules)
    if not violations:
        return
    failures = [WordingFailure(v.rule, v.pointer, _describe(v), v.section_title) for v in violations]
    raise WordingFailure(violations[0].rule, violations[0].pointer, _describe(violations[0]), violations[0].section_title, failures[1:])


def _describe(violation: Violation) -> str:
    where = f"section '{violation.section_title}'" if violation.section_title else "the document"
    excerpt = f' near: "{violation.excerpt}"' if violation.excerpt else ""
    return f"{where} breaks rule '{violation.rule}' ({violation.family}): {violation.message}{excerpt}"
