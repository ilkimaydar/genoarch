"""Hard stop, acknowledgement and context card (task B9, spec 4.7 and 5; decision D-S21-2, register OD-086).

The R12 package already computes the stop outcome and the soft stop (a banner; Step 9 still runs). What was left is the hard stop: Step 9 waits until a
researcher acknowledges the notice. Decision D-S21-2 is built under its recommended default `soft` (label DEFAULT_ASSUMED); `hard` changes the output
(tests). A hard stop also needs an A10 change in the runner (spec 4.7): this module only decides, from the stop outcome of node 1, whether Step 9 may run;
the runner change is written as a proposed diff in docs/impl/IMP73/PATCH_NOTES.md.

An acknowledgement carries a role word and an injected UTC time, never a name, an address or a clock reading of its own. It counts only for the candidate
rank, disease identifier and reason set it was given for. Wording below is this package's own (spec 4.7 fixes no text) and goes to the A9 wording review
with the R12 texts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from genoarch_landscape.dated import parse_iso_utc
from genoarch_landscape.vocab import RUO, STOP_REASONS

from .defaults import Settings

ROLE_WORD = re.compile(r"^[a-z][a-z_ ]{1,39}$")
REASON_WORDS = {
    "AMBIGUOUS_MAPPING": "several identifiers fit the disease",
    "OUT_OF_DOMAIN": "no rare-disease entry was found",
    "THERAPY_RECORDED": "a therapy record exists in the sources searched",
    "MAPPING_NOT_EXACT": "the identifier maps to a wider or narrower disease entry",
}
# OWN wording (A9 review pending): every text ends with the research-use-only sentence, like the R12 templates.
T_SOFT = "Disease mapping for {disease_id} is not fixed ({reasons}). Step 9 continues and shows this notice beside its results. " + RUO
T_HARD = "Disease mapping for {disease_id} is not fixed ({reasons}). Step 9 waits until a researcher acknowledges this notice. " + RUO
T_ACKED = "A researcher acknowledged the notice for {disease_id}. Step 9 continues. " + RUO
T_CONTEXT = "Context for {disease_id}: {reasons}. The records are listed with their sources and dates, as sourced records. " + RUO
TEMPLATES = {"soft_stop": T_SOFT, "hard_stop": T_HARD, "acknowledged": T_ACKED, "context": T_CONTEXT}
assert set(REASON_WORDS) == set(STOP_REASONS)
OUTCOMES = ("proceed", "proceed_with_context", "stop_for_review")  # the closed set of node-1 stop outcomes (spec 4.7)


class GateInputError(ValueError):
    """The node-1 output carries an outcome or a reason the gate does not know. The message is a closed code and never holds the input value."""


@dataclass(frozen=True)
class Acknowledgement:
    """A researcher's acknowledgement of one notice. `role` is a role word; `acknowledged_at` is an injected UTC time (ISO)."""

    rank: int
    disease_id: str
    reasons: tuple[str, ...]
    acknowledged_at: str
    role: str = "researcher"

    def valid(self) -> bool:
        try:
            parse_iso_utc(self.acknowledged_at)
        except ValueError:
            return False
        return bool(ROLE_WORD.match(self.role)) and self.rank >= 1 and bool(self.reasons)


@dataclass(frozen=True)
class GateDecision:
    """Whether Step 9 may run for one candidate disease, and what the reader is told."""

    rank: int
    disease_id: str
    outcome: str
    reasons: tuple[str, ...]
    mode: str
    step9_may_run: bool
    needs_acknowledgement: bool
    acknowledged: bool
    ignored_acknowledgements: int
    notice: Optional[str]
    context: Optional[str]
    labels: tuple[dict[str, Any], ...]

    def to_plain(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "disease_id": self.disease_id,
            "outcome": self.outcome,
            "reasons": list(self.reasons),
            "mode": self.mode,
            "step9_may_run": self.step9_may_run,
            "needs_acknowledgement": self.needs_acknowledgement,
            "acknowledged": self.acknowledged,
            "ignored_acknowledgements": self.ignored_acknowledgements,
            "notice": self.notice,
            "context": self.context,
            "decisions": [dict(label) for label in self.labels],
        }


def _plain(output: Any) -> Mapping[str, Any]:
    return output.to_plain() if hasattr(output, "to_plain") else output


def _reasons_text(reasons: Sequence[str]) -> str:
    return "; ".join(REASON_WORDS[r] for r in reasons)


def _checked_stop_rule(plain: Mapping[str, Any]) -> tuple[str, tuple[str, ...]]:
    """The outcome and reasons of node 1, or GateInputError (closed code) when either is not in the closed vocabulary. An unknown outcome must never
    fall through to a decision that lets Step 9 run: the gate fails closed on what it cannot read."""
    try:
        stop_rule = plain["stop_rule"]
        outcome, reasons = stop_rule["outcome"], tuple(stop_rule["reasons"])
    except (KeyError, TypeError):
        raise GateInputError("missing_stop_rule") from None
    if not isinstance(outcome, str) or outcome not in OUTCOMES:
        raise GateInputError("unknown_stop_outcome")
    if any(not isinstance(r, str) or r not in REASON_WORDS for r in reasons):
        raise GateInputError("unknown_stop_reason")
    return outcome, reasons


def gate_candidate(output: Any, settings: Settings = Settings(), acknowledgements: Sequence[Acknowledgement] = ()) -> GateDecision:
    """The gate for one node-1 output (a model or its plain form). `proceed` and `proceed_with_context` never wait; `stop_for_review` waits only in hard
    mode."""
    plain = _plain(output)
    try:
        rank, disease_id = int(plain["candidate"]["rank"]), plain["candidate"]["disease"]["id"]
    except (KeyError, TypeError, ValueError):
        raise GateInputError("missing_candidate") from None
    outcome, reasons = _checked_stop_rule(plain)
    labels = tuple(settings.labels("D-S21-2"))
    matching = [a for a in acknowledgements if a.valid() and a.rank == rank and a.disease_id == disease_id and set(a.reasons) == set(reasons)]
    ignored = len(acknowledgements) - len(matching)
    if outcome != "stop_for_review":
        context = T_CONTEXT.format(disease_id=disease_id, reasons=_reasons_text(reasons)) if outcome == "proceed_with_context" else None
        return GateDecision(rank, disease_id, outcome, reasons, settings.stop_mode, True, False, False, ignored, None, context, labels)
    shown = _reasons_text(reasons)
    if settings.stop_mode == "soft":
        return GateDecision(
            rank, disease_id, outcome, reasons, "soft", True, False, False, ignored, T_SOFT.format(disease_id=disease_id, reasons=shown), None, labels
        )
    if matching:
        return GateDecision(rank, disease_id, outcome, reasons, "hard", True, True, True, ignored, T_ACKED.format(disease_id=disease_id), None, labels)
    return GateDecision(
        rank, disease_id, outcome, reasons, "hard", False, True, False, ignored, T_HARD.format(disease_id=disease_id, reasons=shown), None, labels
    )


def gate_run(outputs: Sequence[Any], settings: Settings = Settings(), acknowledgements: Sequence[Acknowledgement] = ()) -> list[GateDecision]:
    """One decision per candidate output, in the order given."""
    return [gate_candidate(o, settings, acknowledgements) for o in outputs]


def blocked_disease_ids(decisions: Sequence[GateDecision]) -> tuple[str, ...]:
    """Disease identifiers for which Step 9 must not run yet."""
    return tuple(d.disease_id for d in decisions if not d.step9_may_run)
