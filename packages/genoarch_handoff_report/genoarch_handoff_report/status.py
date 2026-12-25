"""Status, skip, replay and verdict words (IFC02 adapters AD05, AD10, AD11, AD14, AD19, AD20, AD31; themes TH15, TH22, TH25, TH26; rows IF02-013, IF02-033,
IF02-040, IF02-056, IF02-057, IF02-067 to IF02-069, IF02-074, IF02-100, IF02-106).

One fact has several spellings across the stage specs: S05 writes `gate.answered` as a boolean, S08 writes `cascade_status` as ANSWERED or ABSTAINED, S17 writes
answered, candidate or abstained. These functions derive one from the other through a table, compare instead of copying, and stop on a real disagreement.
No word table here is a choice of a report model: that stays an owner item (`pending.report_model_choice`).
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from genoarch_dag.enums import SkipCode, Verdict
from genoarch_dossier.constants import STATUSES as DOSSIER_STATUSES
from genoarch_interop import ConversionError, normalise_status
from genoarch_interop.abstention import StatusMap

from .abstentions import fit_detail
from .codes import HandoffRefusal
from .picks import DEFAULT_PICKS, Picks, default_assumed


def _field(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


def cascade_from_gate(gate: Any) -> str:
    """`ANSWERED` when the S05 gate answered, `ABSTAINED` when it did not. The gate must hold a real boolean (a string or a number is refused)."""
    answered = _field(gate, "answered")
    if not isinstance(answered, bool):
        raise HandoffRefusal("HR-CASCADE-TYPE")
    return "ANSWERED" if answered else "ABSTAINED"


def cascade_agrees(s05_gate: Any, s08_output: Any) -> bool:
    """True when S08's cascade status equals the one the S05 gate gives. S08 copies the word; it is compared, not trusted."""
    return cascade_from_gate(s05_gate) == str(_field(s08_output, "cascade_status") or "").upper()


def require_cascade_agreement(s05_gate: Any, s08_output: Any) -> str:
    """The agreed cascade word, or `HR-CASCADE-DISAGREE`. A real disagreement stops report assembly (S17 section 4); it is never repaired silently."""
    if not cascade_agrees(s05_gate, s08_output):
        raise HandoffRefusal("HR-CASCADE-DISAGREE")
    return cascade_from_gate(s05_gate)


@default_assumed("TH15")
def composed_status(word: str, picks: Picks = DEFAULT_PICKS) -> StatusMap:
    """The composed S17 status word (answered, candidate, abstained) as a status the interop table knows (complete, partial, abstained). DEFAULT_ASSUMED TH15.

    Interop reads `candidate` as unmapped; the table in `picks.composed_status` is an IFC02 pick. Any other word fails closed with `HR-STATUS-WORD`.
    """
    try:
        return normalise_status(picks.composed_status[word])
    except (KeyError, ConversionError, TypeError):
        raise HandoffRefusal("HR-STATUS-WORD") from None


@default_assumed("TH15")
def s06_stage_word(verdicts: Iterable[Any], picks: Picks = DEFAULT_PICKS) -> str:
    """One stage word for S06, which emits per-gene verdicts only: all unassessable, some unassessable, or none. DEFAULT_ASSUMED TH15.

    An empty list is refused. The three words come from `picks.s06_stage_word` and are then checked against the interop status table.
    """
    kinds = [str(_field(verdict, "verdict")) for verdict in verdicts]
    if not kinds:
        raise HandoffRefusal("HR-S06-NO-VERDICTS")
    key = "all_unassessable" if set(kinds) == {"unassessable"} else "some_unassessable" if "unassessable" in kinds else "none_unassessable"
    word = picks.s06_stage_word[key]
    try:
        normalise_status(word)
    except ConversionError:
        raise HandoffRefusal("HR-STATUS-WORD") from None
    return word


@default_assumed("TH15")
def to_skip_code(word: str, detail: str = "", picks: Picks = DEFAULT_PICKS) -> tuple[SkipCode, str]:
    """An SX1 skip word (`no_case`, `not_offered`, `not_requested`) as a workflow-engine skip code plus a detail text. DEFAULT_ASSUMED TH15."""
    try:
        code = SkipCode(picks.skip_codes[word])
    except (KeyError, ValueError):
        raise HandoffRefusal("HR-SKIP-WORD") from None
    return code, fit_detail(f"was {word}; {detail}".strip().rstrip(";"))


@default_assumed("TH25")
def replay_verdict(word: str) -> Verdict:
    """An SX2 replay outcome word as the workflow engine's replay verdict. DEFAULT_ASSUMED TH25.

    `differs` is `mismatch` and `cannot_replay` is `replay_impossible`; the other shared words pass. `not_comparable_input_differs` has no engine word: a
    run with substituted inputs is a new run, not a replay, so it is refused here.
    """
    mapped = {"differs": "mismatch", "cannot_replay": "replay_impossible"}.get(word, word)
    try:
        return Verdict(mapped)
    except ValueError:
        raise HandoffRefusal("HR-REPLAY-WORD") from None


@default_assumed("TH22")
def s17_to_dossier_status(verdict: Any, picks: Picks = DEFAULT_PICKS) -> dict[str, Any]:
    """The S17 verdict word as a dossier step status plus a caveat flag for `candidate`. DEFAULT_ASSUMED TH22 (a word table, not a choice of report model).

    answered and candidate both read as REPORTED, and `candidate` adds the caveat `candidate_not_answered` so a viewer can show that the answer is withheld.
    """
    word = verdict if isinstance(verdict, str) else _field(verdict, "status")
    mapped = picks.dossier_status.get(word) if isinstance(word, str) else None
    if mapped is None or mapped not in DOSSIER_STATUSES:
        raise HandoffRefusal("HR-VERDICT-WORD")
    return {"status": mapped, "caveat": "candidate_not_answered" if word == "candidate" else None}


class ListGap(HandoffRefusal):
    """A list in one specification has a member that the other does not accept; `gaps` names them (specification words, not input values)."""

    def __init__(self, gaps: list[str]) -> None:
        super().__init__("HR-LIST-GAP")
        self.gaps = gaps


def list_gaps(first: Iterable[str], second: Iterable[str]) -> dict[str, list[str]]:
    """What is only in the first list and what is only in the second."""
    one, two = set(first), set(second)
    return {"only_in_first": sorted(one - two), "only_in_second": sorted(two - one)}


def assert_subset(sub: Iterable[str], whole: Iterable[str]) -> None:
    """Raise `ListGap` when a member of `sub` is not accepted by `whole` (for example every dossier review decision must be an S17 decision)."""
    gaps = sorted(set(sub) - set(whole))
    if gaps:
        raise ListGap(gaps)


__all__ = [
    "ListGap",
    "assert_subset",
    "cascade_agrees",
    "cascade_from_gate",
    "composed_status",
    "list_gaps",
    "replay_verdict",
    "require_cascade_agreement",
    "s06_stage_word",
    "s17_to_dossier_status",
    "to_skip_code",
]
