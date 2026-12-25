"""SB4-11 leftover: the point tables of PS2, PM6 and PM3 as two independent transcriptions that must agree, and the phenotype-match level under SB4:D5.

The sibling package drafts the case-evidence items from tables that a caller passes in and ships only a PLACEHOLDER table. The real ClinGen documents were
not read (UNVERIFIED), so this module does not hold any real number either. It adds the procedure that makes a table usable: two different people
transcribe the table from a cited source, the two copies are diffed, and only a copy with zero differences becomes a `PointTables` (otherwise nothing is
confirmed and the person is told how many entries differ). The numbers themselves always come from the people; the tests use invented ones.

Decision SB4:D5 (who states the phenotype-match level). Default `person_states_level`: only a person's statement picks a row of the table, as in the sibling
package. Option `band_s05_score`: when no person has stated a level, the S05 score is banded into a level with cut-offs the caller supplies (this module has
no cut-off of its own). A stated level always wins, a banded level is marked as coming from an uncalibrated score, and without cut-offs nothing is derived.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from genoarch_curation import BridgeInput, PointTables, bridge
from genoarch_curation.shims import TOKEN

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, abstention

D5 = "SB4:D5"
TABLE_NAMES = ("ps2", "pm6", "pm3")


@dataclass(frozen=True)
class Transcription:
    """One person's copy of the tables. `transcriber_ref` is a pseudonymous reference, `citation_ref` names the public source the person read and
    `transcribed_on` is a day. `ps2` and `pm6` map a level label to points, `pm3` maps an in-trans count to points."""

    transcriber_ref: str
    citation_ref: str
    transcribed_on: str
    ps2: Mapping[str, float] = field(default_factory=dict)
    pm6: Mapping[str, float] = field(default_factory=dict)
    pm3: Mapping[int, float] = field(default_factory=dict)

    def complete(self) -> bool:
        """True when the person, the source and the day are all stated in their allowed forms."""
        try:
            date.fromisoformat(self.transcribed_on)
        except (TypeError, ValueError):
            return False
        return all(isinstance(v, str) and TOKEN.match(v) for v in (self.transcriber_ref, self.citation_ref))


def diff_transcriptions(a: Transcription, b: Transcription) -> list[dict[str, Any]]:
    """Every entry on which two copies differ, sorted: `{table, key, a, b}`; an entry present in one copy only has `None` on the other side."""
    changes: list[dict[str, Any]] = []
    for name in TABLE_NAMES:
        left, right = getattr(a, name), getattr(b, name)
        for key in sorted(set(left) | set(right), key=str):
            if left.get(key) != right.get(key):
                changes.append({"table": name, "key": str(key), "a": left.get(key), "b": right.get(key)})
    return changes


def confirm_tables(a: Transcription, b: Transcription) -> dict[str, Any]:
    """`{status, differences, abstention, tables}`. `status` is `confirmed` only when both copies are complete and hold an entry, made by two different
    people from the same cited source, and equal in every entry. `tables` is then a `PointTables` whose ruleset label names the source; otherwise it is None."""
    out: dict[str, Any] = {"status": "abstained", "differences": [], "abstention": None, "tables": None, "notice": RUO_NOTICE}
    if not (a.complete() and b.complete()):
        out["abstention"] = abstention("TRANSCRIPTION_INCOMPLETE", ["complete_transcription"])
        return out
    if not all(any(getattr(copy, name) for name in TABLE_NAMES) for copy in (a, b)):
        out["abstention"] = abstention("TRANSCRIPTION_EMPTY", ["complete_transcription"])  # two empty copies agree on nothing
        return out
    if a.transcriber_ref == b.transcriber_ref:
        out["abstention"] = abstention("TRANSCRIBERS_NOT_DISTINCT", ["second_transcriber"])
        return out
    diffs = diff_transcriptions(a, b)
    out["differences"] = diffs
    if a.citation_ref != b.citation_ref:
        diffs.append({"table": "source", "key": "citation_ref", "a": a.citation_ref, "b": b.citation_ref})
    if diffs:
        out["abstention"] = abstention("TRANSCRIPTION_NOT_CONFIRMED", ["resolve_differences"], n=len(diffs))
        return out
    out["status"] = "confirmed"
    out["tables"] = PointTables(ruleset="TRANSCRIBED_TWICE:" + a.citation_ref, ps2=dict(a.ps2), pm6=dict(a.pm6), pm3=dict(a.pm3))
    return out


def band_level(score: Optional[float], cutoffs: Optional[Sequence[tuple[float, str]]]) -> Optional[str]:
    """The level whose lower bound is the highest one at or below `score`; None when there is no score, no cut-off or the score is below all of them.
    A cut-off is `(lower_bound, level_label)`; the caller supplies them."""
    if score is None or isinstance(score, bool) or not cutoffs:
        return None
    for bound, label in sorted(cutoffs, key=lambda c: c[0], reverse=True):
        if score >= bound:
            return label
    return None


def draft_case_evidence(
    inp: BridgeInput,
    tables: PointTables,
    *,
    s05_score: Optional[float] = None,
    cutoffs: Optional[Sequence[tuple[float, str]]] = None,
    settings: ExtSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """The sibling's 4f output with the level handled under SB4:D5 and the decision stamp added. Under the default the score and cut-offs are ignored."""
    notes: list[dict[str, Any]] = []
    level_source = "person" if inp.person.phenotype_level else "none"
    if settings.value(D5) == "band_s05_score" and not inp.person.phenotype_level:
        banded = band_level(s05_score, cutoffs)
        if cutoffs is None or not cutoffs:
            notes.append(abstention("BAND_CUTOFFS_NOT_SUPPLIED", ["supply_cutoffs"]))
        elif banded is not None:
            inp = replace(inp, person=replace(inp.person, phenotype_level=banded))
            level_source = "banded_from_uncalibrated_score"
            notes.append({"code": "LEVEL_FROM_UNCALIBRATED_BAND", "message": abstention("LEVEL_FROM_UNCALIBRATED_BAND", ["person_states_level"])["message"]})
    out = dict(bridge(inp, tables))
    out["notice"] = RUO_NOTICE
    out.pop("risk_ledger", None)
    out["level_source"] = level_source
    out["level_notes"] = notes
    out["decisions"] = settings.stamps(D5)
    return out
