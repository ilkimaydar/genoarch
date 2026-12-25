"""T3 replay wiring and the R0 integrity check (SL10 task 5; SL10 sections 4.1, 8.1 and 8.3; S08 sections 4.4 (f) and 8 (a)).

T3 cases are the solved cases replayed as of their dates: the replayed output must have the same `output_hash` as the stored one (S08 8 (a): 20 of
20). The replay itself is injected as a function from a golden case to the output of its spec replayed as of `case.asof`; the default replay refuses,
so nothing runs (no network, no model, no clock) unless a caller supplies one. A replay can be wired to `genoarch_dag.replay` or
`genoarch_replay.ReplayGate` by the caller; this module does not import them.

The R0 integrity check is S08 4.4 (f): R0's spec replayed as of its date must reproduce R0's output hash. Its result uses the words of S08's
release-delta report ("reproduced", "mismatch", "not_run"), so it can be put into a delta and given to `genoarch_qa.attribute_change`. Research use
only; a match says the run can be repeated, not that the output is right.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NoReturn, Optional

from genoarch_qa import GoldenCase, GoldenManifest, Measurement, attribute_change, compare_case

from .constants import T3_COHORT_SIZE
from .hashing import digest

ReplayFn = Callable[[GoldenCase], Mapping[str, Any]]
CRITERION_ID = "S08-a"  # registry row of `genoarch_qa`: 20 of 20 replays identical output_hash


class ReplayUnavailable(RuntimeError):
    """No replay function was supplied, or the one supplied could not replay a case. The caller reports NOT_RUN, never a pass."""


def refusing_replay(case: GoldenCase) -> NoReturn:
    """The default replay: refuses, so a missing wiring is a NOT_RUN and not a silent pass."""
    raise ReplayUnavailable(f"no replay function was supplied for case {case.case_id}")


@dataclass(frozen=True)
class T3Outcome:
    """One T3 case: the hashes of its replays, whether they agree with each other, and whether the first equals the stored hash."""

    case_id: str
    asof: str
    run_hashes: tuple[str, ...]
    deterministic: bool
    identical: bool
    note: str = ""


@dataclass(frozen=True)
class T3Report:
    """All T3 cases of a run: the outcomes, the cases that could not be replayed, and the cohort size the criterion asks for."""

    outcomes: tuple[T3Outcome, ...]
    unreplayed: tuple[str, ...]
    cohort_size: int = T3_COHORT_SIZE

    @property
    def identical_count(self) -> int:
        """How many cases replayed with an identical output hash on every run."""
        return sum(1 for o in self.outcomes if o.identical)

    @property
    def mismatched(self) -> tuple[str, ...]:
        """Case ids that were replayed and did not reproduce the stored hash, sorted."""
        return tuple(sorted(o.case_id for o in self.outcomes if not o.identical))


def replay_case(case: GoldenCase, replay: ReplayFn = refusing_replay) -> T3Outcome:
    """Replay one T3 case `case.replay.runs` times. It is identical only when every run gives one hash and that hash is the stored `output_hash`."""
    if case.tier != "T3" or case.asof is None or case.replay is None:
        raise ValueError(f"case {case.case_id} is not a T3 case with an as-of date and a replay block")
    outputs = [replay(case) for _ in range(case.replay.runs)]
    hashes = tuple(digest(o) for o in outputs)
    deterministic = len(set(hashes)) == 1
    result = compare_case(case, outputs[0])
    if case.expected.output_hash is None:
        return T3Outcome(case.case_id, case.asof, hashes, deterministic, False, "the case stores no output hash to reproduce")
    if not deterministic:
        return T3Outcome(case.case_id, case.asof, hashes, False, False, "the replays of one case gave different hashes")
    return T3Outcome(
        case.case_id, case.asof, hashes, True, result.hash_match is True, "" if result.hash_match else "the output hash differs from the stored one"
    )


def run_t3(cases: Sequence[GoldenCase], replay: ReplayFn = refusing_replay, cohort_size: int = T3_COHORT_SIZE) -> T3Report:
    """Replay every T3 case of `cases` in case-id order. A case whose replay is unavailable is listed in `unreplayed`; other tiers are ignored."""
    outcomes: list[T3Outcome] = []
    unreplayed: list[str] = []
    for case in sorted((c for c in cases if c.tier == "T3"), key=lambda c: c.case_id):
        try:
            outcomes.append(replay_case(case, replay))
        except ReplayUnavailable:
            unreplayed.append(case.case_id)
    return T3Report(tuple(outcomes), tuple(unreplayed), cohort_size)


def t3_measurement(report: T3Report, pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `S08-a` measurement. FAIL on any replayed case that did not reproduce its hash; NOT_RUN when a case could not be replayed or fewer cases than
    the cohort were supplied (a smaller set is not "20 of 20"); PASS only for a full cohort with every replay identical."""
    pins_out = dict(pins) if pins is not None else None
    if report.mismatched:
        return Measurement(
            criterion_id=CRITERION_ID,
            status="FAIL",
            measured=f"{report.identical_count} of {len(report.outcomes)} replays identical",
            note=("first mismatch: " + report.mismatched[0])[:290],
            pins=pins_out,
        )
    seen = len(report.outcomes) + len(report.unreplayed)
    if report.unreplayed:
        return Measurement(
            criterion_id=CRITERION_ID,
            status="NOT_RUN",
            reason_code="NOT_RUN",
            pins=pins_out,
            note=f"{len(report.unreplayed)} of {seen} T3 cases could not be replayed (no replay function)",
        )
    if len(report.outcomes) < max(report.cohort_size, 1):  # VER20-59-1: a cohort of 0 or less must not turn "0 of 0 replays identical" into a PASS
        return Measurement(
            criterion_id=CRITERION_ID,
            status="NOT_RUN",
            reason_code="NOT_RUN",
            pins=pins_out,
            note=f"{len(report.outcomes)} T3 cases supplied; the criterion needs {max(report.cohort_size, 1)}",
        )
    return Measurement(
        criterion_id=CRITERION_ID, status="PASS", measured=f"{report.identical_count} of {len(report.outcomes)} replays identical", pins=pins_out
    )


def manifest_digest(manifest: GoldenManifest) -> str:
    """The digest of a golden manifest as written to JSON (field names as in the file), used to freeze R0."""
    return digest(manifest.model_dump(mode="json", by_alias=True))


def r0_integrity(r0: GoldenManifest, frozen_digest: Optional[str], replay: ReplayFn = refusing_replay) -> str:
    """S08 4.4 (f) for the R0 manifest: "reproduced" when the manifest still has its frozen digest and every T3 case replays to its stored hash,
    "mismatch" when the manifest was edited or any case differs, "not_run" when there is no frozen digest, no T3 case or no replay function (nothing
    is guessed)."""
    if frozen_digest is None:
        return "not_run"
    if manifest_digest(r0) != frozen_digest:
        return "mismatch"
    report = run_t3(r0.cases, replay, cohort_size=0)
    if report.unreplayed or not report.outcomes:
        return "not_run"
    return "reproduced" if not report.mismatched else "mismatch"


def delta_with_integrity(delta: Optional[Mapping[str, Any]], integrity: str) -> dict[str, Any]:
    """A copy of an S08-style release delta whose `integrity` is the measured one (the delta's own value is replaced, never trusted)."""
    if integrity not in ("reproduced", "mismatch", "not_run"):
        raise ValueError("integrity is reproduced, mismatch or not_run")
    out = dict(delta) if isinstance(delta, Mapping) else {}
    out["integrity"] = integrity
    return out


def attribute_cases(
    changed_case_ids: Sequence[str], delta: Optional[Mapping[str, Any]], integrity: str, resource_kinds: Optional[Mapping[str, str]] = None
) -> dict[str, str]:
    """Case id to cause for each changed case, from one release delta and the measured R0 integrity. Without a reproduced R0 every cause is "unattributable"."""
    cause = attribute_change(delta_with_integrity(delta, integrity), resource_kinds).cause
    return {case_id: cause for case_id in sorted(changed_case_ids)}


def synthetic_t3_case(case_id: str, asof: str, stored_output: Mapping[str, Any], runs: int = 2) -> GoldenCase:
    """A SYNTHETIC T3 golden case whose stored hash is the digest of `stored_output` (a stand-in for a public case by reference: the resource, tag and id
    are invented)."""
    return GoldenCase.model_validate(
        {
            "case_id": case_id,
            "tier": "T3",
            "synthetic": True,
            "stage_scope": ["S01"],
            "asof": asof,
            "source_ref": {"resource": "phenopacket_store", "tag": "0.1.27", "id": case_id, "sha256": "SYNTHETIC-HASH-" + case_id[-3:]},
            "replay": {"runs": runs, "must_match": "output_hash", "integrity_check": "R0 replayed as of its date reproduces R0"},
            "expected": {"output_hash": digest(stored_output)},
            "licence_class": "A",
            "use": "regression_only",
            "approved_by": ["owner", "second-reviewer"],
            "approved_on": "2026-12-25",
        }
    )
