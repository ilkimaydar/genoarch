"""The plain-language explanation store: written once, used by the product and by the docs (SL11 section 4.3; backlog B9 and B10, offline parts).

One catalogue (`data/abstention_catalogue.json`, a copy of the SL11 example content) holds a card for each normalised (stage, code) pair, a generic card
for each of the eight A10 abstention reasons, a plain label for each of the nine A10 statuses, and the confidence sentence template. The wording is the
SL11 author's draft and needs review by a domain expert and by readers who are not statisticians (the file's own label says so); nothing here
changes it.

What this module does: load and check the catalogue (coverage, verbatim sync with the stage specs, wording rules), render a card for an abstention with its
placeholders filled from the stage's own fields, fall back to the raw message plus a logged defect when no card exists, and build the natural-frequency
sentence for a confidence figure from a reliability table. Cards never invent a next step: `what_would_change_it` is filled from the stage's `next_action`.
A rendered card holds plain strings; whoever shows it (a page, a Markdown file) must escape them (`md_text` does).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from genoarch_qa.constants import A10_REASONS

from ._base import DEFECT_SENTENCE
from .policy import Problem
from .readability import MAX_GRADE, reading_grade

CATALOGUE_FILE = Path(__file__).resolve().parent / "data" / "abstention_catalogue.json"
# The nine A10 stage_run.status values (the catalogue's status_vocabulary names them; SL11 section 4.3).
A10_STATUSES = ("PENDING", "READY", "RUNNING", "SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED")
PLAIN_PARTS = ("headline", "what_happened", "not_meaning", "what_would_change_it", "read_more")
# From the SL11 prototype: phrases a headline or what_happened may not use (SL11 section 5 names the first three of the kind).
BANNED_IN_WHAT_HAPPENED = ("ruled out", "rule out", "rules out", "healthy", "negative result", "no disease", "nothing wrong")
NO_NEXT_ACTION = "No next step was reported by this step"  # this package's wording for an absent next_action; a draft for the reviewer
NOT_AVAILABLE = "(not available)"
# What a stage-supplied next action may not hold (V17-IMP49-007): a number with a dose unit, treatment or dose wording, and markup or control characters.
# This package's own pick (UNVERIFIED against the SCOPE02 list, a spec section that this package cannot import). The words are built from pieces so that the
# sweep over the library files finds none of them written out. A text that matches is shown as the not-available text and never repeated.
NEXT_ACTION_BLOCKED = (
    re.compile(r"\d\s*(?:m" r"g|mc" r"g|u" r"g|k" r"g|m" r"l|i" r"u|units?)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:dos" r"(?:e|es|ed|age|ing)|pre" r"scri(?:be|bed|bes|ption)|treat" r"(?:ment|ments|ed|ing)?|cur" r"e[sd]?|diag" r"nos(?:is|ed|e|es))\b",
        re.IGNORECASE,
    ),
    re.compile(r"[<>\x00-\x1f\x7f]"),
)

CATALOGUE_RULES: dict[str, str] = {
    "CT-01": "every A10 reason has a generic card",
    "CT-02": "no generic card names something that is not an A10 reason (no orphan)",
    "CT-03": "every A10 status has a label and a plain sentence",
    "CT-04": "no (stage, code) key appears twice",
    "CT-05": "every card has all five plain parts, including the does-not-mean line",
    "CT-06": "every verbatim string appears in its stage spec (text as normalised for spaces and quotes)",
    "CT-07": "no banned phrase in a headline or in what_happened",
    "CT-08": "the plain parts read at or below the grade limit (heuristic; a smoke test, not WCAG 3.1.5)",
    "CT-09": "the catalogue maps each spec_exact card to the same A10 reason as the single abstention-code map",
}
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class CatalogueError(ValueError):
    """The catalogue file is not in the expected shape."""


@dataclass(frozen=True)
class RenderedCard:
    """A card with its placeholders filled. `source` is stage, generic or fallback; a fallback carries a `notice` and a `defect` to log."""

    key: tuple[str, str]
    source: str
    headline: str
    what_happened: str
    not_meaning: str
    what_would_change_it: str
    read_more: str
    verbatim: tuple[str, ...] = ()
    notice: str = ""
    defect: Optional[str] = None
    unfilled: tuple[str, ...] = field(default=())

    def parts(self) -> list[tuple[str, str]]:
        """(name, text) of the non-empty plain parts in reading order."""
        return [(name, getattr(self, name)) for name in PLAIN_PARTS if getattr(self, name)]


class Catalogue:
    """A loaded catalogue with lookup helpers. The raw dictionary stays available as `data`."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        try:
            self.data = data
            self.cards: list[Mapping[str, Any]] = list(data["cards"])
            self.status_vocabulary: Mapping[str, Any] = data["status_vocabulary"]
            self.confidence_template: Mapping[str, Any] = data["confidence_template"]
        except (KeyError, TypeError) as exc:
            raise CatalogueError("the catalogue needs cards, status_vocabulary and confidence_template") from exc

    def find(self, stage: str, code: str) -> Optional[Mapping[str, Any]]:
        """The card for an exact (stage, code) pair, or None."""
        for card in self.cards:
            if card["key"]["stage"] == stage and card["key"]["code"] == code:
                return card
        return None

    def generic(self, reason: str) -> Optional[Mapping[str, Any]]:
        """The generic card of an A10 reason (stage `*`), or None."""
        return self.find("*", reason)


def load_catalogue(path: Optional[Path] = None) -> Catalogue:
    """Read the catalogue file (the packaged copy by default)."""
    return Catalogue(json.loads(Path(path or CATALOGUE_FILE).read_text(encoding="utf-8")))


# ------------------------------------------------------------------------------------------------------------------------------------- checks
def coverage_problems(cat: Catalogue, reasons: Sequence[str] = A10_REASONS, statuses: Sequence[str] = A10_STATUSES) -> list[Problem]:
    """CT-01 to CT-05: every reason and status covered, no orphan, no duplicate key, no empty plain part."""
    problems: list[Problem] = []

    def add(rule: str, path: str) -> None:
        problems.append(Problem(rule, path, CATALOGUE_RULES[rule]))

    generic = {c["key"]["code"] for c in cat.cards if c["key"]["stage"] == "*"}
    for reason in reasons:
        if reason not in generic:
            add("CT-01", f"/cards/*/{reason}")
    for code in sorted(generic - set(reasons)):
        add("CT-02", f"/cards/*/{code}")
    for status in statuses:
        entry = cat.status_vocabulary.get(status)
        if not isinstance(entry, Mapping) or not entry.get("label") or not entry.get("plain"):
            add("CT-03", f"/status_vocabulary/{status}")
    seen: set[tuple[str, str]] = set()
    for card in cat.cards:
        key = (card["key"]["stage"], card["key"]["code"])
        if key in seen:
            add("CT-04", f"/cards/{key[0]}/{key[1]}")
        seen.add(key)
        for part in PLAIN_PARTS:
            if not str(card.get("plain", {}).get(part, "")).strip():
                add("CT-05", f"/cards/{key[0]}/{key[1]}/plain/{part}")
    return problems


def _norm(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip()


def sync_problems(cat: Catalogue, stages_dir: Path) -> list[Problem]:
    """CT-06: each `spec_exact` card's verbatim strings must appear in the stage spec file it names (read from `stages_dir`)."""
    problems: list[Problem] = []
    cache: dict[str, Optional[str]] = {}
    for card in cat.cards:
        if card.get("source_kind") != "spec_exact":
            continue
        name = card["verbatim_source"]["file"]
        if name not in cache:
            path = Path(stages_dir) / name
            cache[name] = _norm(path.read_text(encoding="utf-8")) if path.is_file() else None
        where = f"/cards/{card['key']['stage']}/{card['key']['code']}"
        if cache[name] is None:
            problems.append(Problem("CT-06", where, CATALOGUE_RULES["CT-06"] + " (spec file not found)"))
            continue
        for part in card["verbatim_parts"]:
            if _norm(part) not in cache[name]:  # type: ignore[operator]
                problems.append(Problem("CT-06", where, CATALOGUE_RULES["CT-06"]))
    return problems


def wording_problems(cat: Catalogue, max_grade: float = MAX_GRADE) -> tuple[list[Problem], dict[str, float]]:
    """CT-07 and CT-08: banned phrases, and the reading grade of the three explanatory parts. Returns the findings and every grade measured."""
    problems: list[Problem] = []
    grades: dict[str, float] = {}
    for card in cat.cards:
        key = f"{card['key']['stage']}/{card['key']['code']}"
        plain = card["plain"]
        for part in ("what_happened", "not_meaning", "what_would_change_it"):
            grade = reading_grade(plain[part])
            grades[f"{key}:{part}"] = round(grade, 1)
            if grade > max_grade:
                problems.append(Problem("CT-08", f"/cards/{key}/plain/{part}", CATALOGUE_RULES["CT-08"]))
        low = (plain["headline"] + " " + plain["what_happened"]).lower()
        if any(phrase in low for phrase in BANNED_IN_WHAT_HAPPENED):
            problems.append(Problem("CT-07", f"/cards/{key}/plain", CATALOGUE_RULES["CT-07"]))
    return problems, grades


def map_problems(cat: Catalogue) -> list[Problem]:
    """CT-09: the six `spec_exact` cards of the SL11 catalogue and `genoarch_qa`'s abstention-code map name the same A10 reason."""
    from genoarch_qa import load_map  # imported here: the map is only needed for this check

    mapping = load_map()
    problems: list[Problem] = []
    for card in cat.cards:
        if card.get("source_kind") != "spec_exact":
            continue
        stage, code = card["key"]["stage"], card["key"]["code"]
        if mapping.lookup(stage, code) != card.get("a10_reason"):
            problems.append(Problem("CT-09", f"/cards/{stage}/{code}", CATALOGUE_RULES["CT-09"]))
    return problems


def unlabelled_statuses(cat: Catalogue, statuses: Sequence[str]) -> list[str]:
    """Statuses (for example the values of `genoarch_schema.StageStatus`) that the catalogue has no label for. Report-only: the spec lists nine."""
    return [s for s in statuses if not isinstance(cat.status_vocabulary.get(s), Mapping)]


# ------------------------------------------------------------------------------------------------------------------------------------ render
def _fill(text: str, values: Mapping[str, str], unfilled: list[str]) -> str:
    def replace(match: "re.Match[str]") -> str:
        name = match.group(1)
        value = values.get(name)
        if value is None or not str(value).strip():
            unfilled.append(name)
            return NO_NEXT_ACTION if name == "next_action" else NOT_AVAILABLE
        return str(value)

    return _PLACEHOLDER.sub(replace, text)


def render_card(
    cat: Catalogue,
    stage: str,
    code: Optional[str],
    *,
    reason: Optional[str] = None,
    params: Optional[Mapping[str, Any]] = None,
    detail: Optional[str] = None,
    next_action: Optional[str] = None,
    raw_message: Optional[str] = None,
) -> RenderedCard:
    """The card for an abstention. Order of choice: the exact (stage, code) card; else the generic card of the A10 `reason`; else the fallback (the raw
    message, the sentence "We have no plain-language text for this yet" and a defect to log; SL11 section 5). Placeholders come from `params`, `detail` and
    `next_action`; a placeholder with no value is shown as "(not available)" and listed in `unfilled`, never guessed."""
    values: dict[str, str] = {k: str(v) for k, v in (params or {}).items()}
    if detail is not None:
        values["detail"] = detail
    if next_action is not None:
        screened = unicodedata.normalize("NFKC", str(next_action))
        blocked = any(pattern.search(screened) for pattern in NEXT_ACTION_BLOCKED)
        values["next_action"] = "" if blocked else next_action  # blank: the card shows the absent-action text
    card, source = (cat.find(stage, code), "stage") if code is not None else (None, "stage")
    if card is None and reason is not None:
        card, source = cat.generic(reason), "generic"
    key = (stage, code or "")
    if card is None:
        defect = f"documentation defect: no card for ({stage}, {code}) and no generic card for reason {reason}"
        return RenderedCard(key, "fallback", "", raw_message or "(no message)", "", "", "", notice=DEFECT_SENTENCE, defect=defect)
    unfilled: list[str] = []
    plain = card["plain"]
    filled = {part: _fill(plain[part], values, unfilled) for part in PLAIN_PARTS}
    return RenderedCard(key=key, source=source, verbatim=tuple(card.get("verbatim_parts", ())), unfilled=tuple(dict.fromkeys(unfilled)), **filled)


def status_label(cat: Catalogue, status: str) -> tuple[str, str]:
    """(label, plain sentence) of an A10 status. ABSTAINED reads "Declined to answer" and is called a result, not an error. Raises KeyError for a status
    the catalogue does not label."""
    entry = cat.status_vocabulary[status]
    if not isinstance(entry, Mapping):
        raise KeyError(status)
    return entry["label"], entry["plain"]


# ------------------------------------------------------------------------------------------------------- natural frequency and confidence
@dataclass(frozen=True)
class ReliabilityBin:
    """One bin of a reliability table: confidence range [lo, hi), the number of past test cases and the share whose top answer was right.

    Integration shim: the shape is that of `web/data/eval_reliability.json` (key `reliability_10`); no spec defines it.
    """

    lo: float
    hi: float
    n: int
    accuracy: float

    def __post_init__(self) -> None:
        """Refuse a bin that is not a range inside 0..1 with at least one test case and a share in 0..1 (V17-IMP49-003); the text repeats no value."""
        try:
            ok = (
                isinstance(self.n, int) and not isinstance(self.n, bool) and self.n >= 1 and 0.0 <= self.lo < self.hi <= 1.0 and 0.0 <= self.accuracy <= 1.0
            )
        except TypeError:
            ok = False
        if not ok:
            raise CatalogueError("a reliability bin must be a range inside 0..1 with n of at least 1 and an accuracy in 0..1")

    @property
    def k(self) -> int:
        """The count of right answers, `round(accuracy * n)`."""
        return round(self.accuracy * self.n)


def load_reliability(path: Path, key: str = "reliability_10") -> list[ReliabilityBin]:
    """Read the bins of a reliability table file; raises CatalogueError for a bin that is not a range with a positive n and an accuracy in 0..1."""
    rows = json.loads(Path(path).read_text(encoding="utf-8")).get(key)
    if not isinstance(rows, list) or not rows:
        raise CatalogueError("the reliability file has no bins under that key")
    bins: list[ReliabilityBin] = []
    for row in rows:
        try:
            lo, hi = row["bin"]
            item = ReliabilityBin(float(lo), float(hi), int(row["n"]), float(row["accuracy"]))  # the range, count and share are checked by the bin itself
        except CatalogueError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise CatalogueError("a reliability bin needs bin, n and accuracy") from exc
        bins.append(item)
    return bins


def natural_frequency_sentence(row: ReliabilityBin, template: Optional[str] = None) -> str:
    """The sentence of the confidence template for one bin: counts, not a bare percentage (natural frequencies; SL11 section 4.3). Generated, never typed."""
    template = template or "Of {n} past test cases where the tool showed {lo} to {hi} confidence, the top-ranked disease was the right one in {k}."
    text = template.format(n=f"{row.n:,}", lo=f"{row.lo:.0%}", hi=f"{row.hi:.0%}", k=f"{row.k:,}")
    return text.replace("past test cases", "past test case", 1) if row.n == 1 else text  # one case reads in the singular (V17-IMP49-003)


def confidence_text(cat: Catalogue, confidence: float, bins: Sequence[ReliabilityBin]) -> tuple[str, str]:
    """(sentence, caveat) for a confidence figure: the sentence from the bin that holds it, the caveat the template requires. Raises ValueError outside 0..1."""
    if not (0.0 <= confidence <= 1.0) or confidence != confidence:
        raise ValueError("confidence is a number from 0 to 1")
    for row in bins:
        if row.lo <= confidence < row.hi or (confidence == 1.0 and row.hi == 1.0):
            return natural_frequency_sentence(row, cat.confidence_template.get("sentence")), str(cat.confidence_template["required_caveat"])
    raise ValueError("no reliability bin holds this confidence")
