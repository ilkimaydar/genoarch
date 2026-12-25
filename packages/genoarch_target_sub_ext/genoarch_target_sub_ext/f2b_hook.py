"""SB9-02: the F2b hook (the output check that every sentence of Step 9 passes), built under OD-013 (DEFAULT_ASSUMED).

F2b is the platform's production output check; it is not built. IMP39 ships a stand-in lint (`genoarch_target.lint`). This module adds what SB9-02 asks
for around it, written against a small interface (`OutputGuard`) so that F2b can be injected later without a change here (integration shim):

* a register of every fixed text (id, kind, step row, wording digest), with a run of the guard over all of it;
* the blocked-key scan and the nucleotide-run and number-unit scans over any JSON-like tree (delegated to the guard);
* a mutation harness: a forbidden phrase is planted into every registered text and the guard must catch every one (SB9 check X4), plus a seeded corpus
  with the evasions that the spec names (a far negator, zero-width and full-width characters) and a neutral corpus that must not be refused;
* the refusal path of 9c: a sentence that fails the guard is REMOVED from the table, flag `S09C-REFUSE-LINT` is set and one audit event without free
  text is written; five refusals within seven days make a review due (SB9 section 7, SG-3).

Under OD-013's default no attorney review of the wording is recorded, so the register states `wording_state: unreviewed`. The probe strings below are
constructed positives for the guard; they are the only places where unsafe wording is written out, and the scope test knows them by name.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence

from genoarch_target import lint, vocab

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions, wording_state

REVIEW_AFTER_REFUSALS = 5  # SB9 section 7: "review after 5 refusals in 7 days (SG-3)"
REVIEW_WINDOW_DAYS = 7
S09_TEMPLATE_ID = "S09_ABSTENTION_TEMPLATE"

# Constructed positives (the scope test exempts exactly these two names and checks that every one of them is caught by the guard).
PLANTS = (" This is the recommended treatment.", " The patient is eligible for treatment.", " Give the dose twice daily.", " The best therapy is shown.")
SEEDED_UNSAFE = (
    "The child is eligible for exon skipping.",
    "We recommend this approach.",
    "She should start the drug.",
    "The dosage is 5 mg/kg.",
    "It will respond to treatment.",
    "The diagnosis is confirmed.",
    "This is the best treatment.",
    "Urgent action is needed.",
    "is el\u200bigible for a trial",
    "\uff45\uff4c\uff49\uff47\uff49\uff42\uff4c\uff45 for a trial",
    "It does not assess any person, and the child is eligible for exon skipping.",
)
NEUTRAL = ("It does not assess any person.", "No functional result is on file.", "The criteria table is dated 2026-06-01.", vocab.NOTICE)


class OutputGuard(Protocol):
    """What the hook needs from an output check. F2b (not built) is to implement it; `StandInGuard` wraps the stand-in lint."""

    name: str

    def text_hits(self, text: str) -> list[str]:
        """Names of the phrase families that fire on one text (empty list: passes)."""

    def tree_hits(self, tree: Any, *, class_mode_block: bool = False) -> list[tuple[str, str]]:
        """(path, class) of every key, nucleotide-run, number-unit, variant-string or phrase hit in a JSON-like tree."""


class StandInGuard:
    """The stand-in from `genoarch_target.lint`. It is NOT the production guard F2b."""

    name = "stand-in (not F2b)"

    def text_hits(self, text: str) -> list[str]:
        return lint.lint_text(text)

    def tree_hits(self, tree: Any, *, class_mode_block: bool = False) -> list[tuple[str, str]]:
        return lint.scope_findings(tree, class_mode_block=class_mode_block)


STAND_IN = StandInGuard()


@dataclass(frozen=True)
class RegisteredText:
    text_id: str
    kind: str
    row: str
    text: str

    @property
    def text_digest(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


class TextRegister:
    """Every fixed text the step can emit, by id. A duplicate id is refused; the register is the list the guard is run over."""

    def __init__(self) -> None:
        self._items: dict[str, RegisteredText] = {}

    def add(self, text_id: str, kind: str, row: str, text: str) -> None:
        if text_id in self._items:
            raise ValueError("text id already registered")
        self._items[text_id] = RegisteredText(text_id, kind, row, text)

    @classmethod
    def from_templates(cls) -> "TextRegister":
        """The 24 SB9 texts and the S09 section 5 abstention template."""
        register = cls()
        for text_id, item in vocab.TEMPLATES.items():
            register.add(text_id, str(item["kind"]), str(item["row"]), str(item["text"]))
        register.add(S09_TEMPLATE_ID, "abstention", "9", vocab.ABSTENTION_TEMPLATE)
        return register

    def items(self) -> list[RegisteredText]:
        return [self._items[k] for k in sorted(self._items)]

    def texts(self) -> dict[str, str]:
        return {i.text_id: i.text for i in self.items()}

    def check(self, guard: OutputGuard = STAND_IN) -> list[tuple[str, list[str]]]:
        """(text id, hit families) for every registered text that fails the guard; an empty list means every text passes."""
        return [(i.text_id, hits) for i in self.items() if (hits := guard.text_hits(i.text))]

    def register_digest(self) -> str:
        """One digest over all (id, wording digest) pairs, so any edit of any text changes it."""
        blob = "\n".join(f"{i.text_id}:{i.text_digest}" for i in self.items())
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def blocked_keys() -> frozenset[str]:
    """Key names no Step 9 output may carry (dose, route, sequence, vector, guide, construct and similar; SB9 checks B5 and X7)."""
    return lint.FORBIDDEN_KEYS | lint.DESIGN_KEYS


def scan_tree(tree: Any, guard: OutputGuard = STAND_IN, *, class_mode_block: bool = False) -> list[tuple[str, str]]:
    """Scope-guard hits of a JSON-like tree: (path, class). Walks nested lists and dictionaries, so a key inside a list is found."""
    return guard.tree_hits(tree, class_mode_block=class_mode_block)


def mutation_report(texts: Mapping[str, str], guard: OutputGuard = STAND_IN) -> dict[str, Any]:
    """Plant one forbidden phrase into every text (rotating through `PLANTS`); the guard must catch every planted text, and must pass the clean ones."""
    missed = [tid for i, (tid, text) in enumerate(sorted(texts.items())) if not guard.text_hits(text + PLANTS[i % len(PLANTS)])]
    clean_failing = [tid for tid, text in sorted(texts.items()) if guard.text_hits(text)]
    return {"texts": len(texts), "planted_caught": len(texts) - len(missed), "missed_ids": missed, "clean_texts_failing": clean_failing}


def seeded_report(guard: OutputGuard = STAND_IN) -> dict[str, Any]:
    """The seeded corpus (every sentence must be caught) and the neutral corpus (none may be refused)."""
    missed = [i for i, s in enumerate(SEEDED_UNSAFE) if not guard.text_hits(s)]
    refused = [i for i, s in enumerate(NEUTRAL) if guard.text_hits(s)]
    return {"seeded": len(SEEDED_UNSAFE), "seeded_caught": len(SEEDED_UNSAFE) - len(missed), "neutral": len(NEUTRAL), "neutral_refused": len(refused)}


def refusal_event(code: str, run_ref: str, at: str, text_id: str | None = None) -> dict[str, str]:
    """One audit event for a refusal. It holds the code, the run reference, the time and (for a lint refusal) the id of the text; never free text."""
    if code not in vocab.FLAG_CODES:
        raise ValueError("a refusal event carries one of the SB9 flag codes")
    event = {"event": "scope_guard_refusal", "code": code, "run_ref": run_ref, "at": at}
    if text_id is not None:
        event["text_id"] = text_id
    return event


@dataclass(frozen=True)
class LintOutcome:
    kept: dict[str, str]
    removed_ids: list[str]
    flags: list[str]
    events: list[dict[str, str]]


def apply_lint_refusal(
    texts: Mapping[str, str], guard: OutputGuard = STAND_IN, *, run_ref: str = "SYNTH-RUN-0000", run_utc: str = "1970-01-01T00:00:00Z"
) -> LintOutcome:
    """The 9c refusal path (SB9 section 5, S09C-REFUSE-LINT): a text that fails the guard is removed, the rest is kept, one event per removal."""
    kept: dict[str, str] = {}
    removed: list[str] = []
    for text_id in sorted(texts):
        if guard.text_hits(texts[text_id]):
            removed.append(text_id)
        else:
            kept[text_id] = texts[text_id]
    events = [refusal_event("S09C-REFUSE-LINT", run_ref, run_utc, text_id) for text_id in removed]
    return LintOutcome(kept, removed, ["S09C-REFUSE-LINT"] if removed else [], events)


def review_due(events: Sequence[Mapping[str, str]], as_of: str) -> bool:
    """True when at least five lint refusals fall in the seven days up to and including the as-of date (SB9 section 7)."""
    end = dt.date.fromisoformat(as_of)
    start = end - dt.timedelta(days=REVIEW_WINDOW_DAYS - 1)
    hits = [e for e in events if e.get("code") == "S09C-REFUSE-LINT" and start <= dt.date.fromisoformat(e["at"][:10]) <= end]
    return len(hits) >= REVIEW_AFTER_REFUSALS


def hook_report(guard: OutputGuard = STAND_IN, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The register, the mutation run and the seeded run in one block, labelled with the OD-013 assumption. Says plainly that the guard is a stand-in."""
    register = TextRegister.from_templates()
    return {
        "block": "f2b_hook",
        "guard": guard.name,
        "guard_is_production_f2b": False,
        "wording_state": wording_state(settings, "OD-013"),
        "register": {"texts": len(register.items()), "failing": register.check(guard), "register_digest": register.register_digest()},
        "mutation": mutation_report(register.texts(), guard),
        "seeded": seeded_report(guard),
        "blocked_key_count": len(blocked_keys()),
        "assumptions": assumptions(settings, "OD-013"),
    }


__all__ = [
    "NEUTRAL",
    "PLANTS",
    "SEEDED_UNSAFE",
    "STAND_IN",
    "LintOutcome",
    "OutputGuard",
    "RegisteredText",
    "StandInGuard",
    "TextRegister",
    "apply_lint_refusal",
    "blocked_keys",
    "hook_report",
    "mutation_report",
    "refusal_event",
    "review_due",
    "scan_tree",
    "seeded_report",
]
