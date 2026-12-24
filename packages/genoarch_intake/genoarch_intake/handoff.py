"""The c. to g. hand-off contract between S19, S04 and F4 (task IMP17, S19 backlog task 5, second half).

S19 keeps the variants a laboratory reported (`PriorVariant`) as the laboratory wrote them: a gene, an `hgvs_c` on a transcript, an `hgvs_g` on a stated
assembly. S04 re-interprets variants by genomic key (`chrom-pos-ref-alt` on the case's assembly), so a reported c. change has to be placed on the genome
first. That needs a transcript set pinned to a date (an F5 snapshot) and a mapper; S19 owns neither (S19 section 7: "S04 and F4 normalise"). This module
is the interface between them, and nothing more:

* `HandoffRequest`: what S19 asks for, per reported variant, built from the case and the intake.
* `TranscriptSnapshotRef`: which transcript set the mapper used (supplied by F4, never guessed here).
* `TranscriptMapper`: a protocol (`map_c_to_g`) that F4 implements; nothing in this package implements it.
* `HandoffOutcome`: PASSED_THROUGH (a coordinate on the case's own assembly needs no mapping), MAPPED (the mapper's answer, checked against the variant
  key format) or ABSTAINED with a code. **Until a transcript snapshot is supplied, every c.-only variant is ABSTAINED with
  `HANDOFF_NO_TRANSCRIPT_SNAPSHOT`.** There is no liftover here: a coordinate on another assembly than the case's is ABSTAINED.

The contract is this package's proposal and has not been agreed with S04 or F4: UNVERIFIED. No network call is made and no mapper is shipped.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal, Optional, Protocol, runtime_checkable

from genoarch_schema import CaseIntake, CaseSpec
from genoarch_schema.case import VariantKey, Year
from genoarch_schema.intake import Gene, HgvsC, HgvsG, PriorVariant, VarId
from pydantic import StringConstraints, TypeAdapter, ValidationError, model_validator

from ._models import StrictModel
from .bridge import hgvs_g_to_key

HANDOFF_VERSION = "1"
TestRef = Annotated[str, StringConstraints(pattern=r"^T[0-9]{2}$")]
SnapshotId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:-]{3,64}$")]
Released = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
Build = Literal["GRCh37", "GRCh38"]
Status = Literal["PASSED_THROUGH", "MAPPED", "ABSTAINED"]
AbstainCode = Literal[
    "HANDOFF_NO_TRANSCRIPT_SNAPSHOT", "HANDOFF_ASSEMBLY_UNKNOWN", "HANDOFF_TARGET_ASSEMBLY_UNKNOWN", "HANDOFF_LIFTOVER_NEEDED", "HANDOFF_NO_HGVS",
    "HANDOFF_NON_CODING_FORM", "HANDOFF_G_NOT_REPRESENTABLE", "HANDOFF_SNAPSHOT_BUILD_MISMATCH", "HANDOFF_MAPPER_NOT_WIRED", "HANDOFF_MAPPER_NO_RESULT",
    "HANDOFF_MAPPER_RESULT_INVALID",
]
ABSTAIN_MESSAGES: dict[str, str] = {
    "HANDOFF_NO_TRANSCRIPT_SNAPSHOT": "No transcript snapshot was supplied, so a reported c. change cannot be placed on the genome.",
    "HANDOFF_ASSEMBLY_UNKNOWN": "The reported genomic coordinate has no stated assembly.",
    "HANDOFF_TARGET_ASSEMBLY_UNKNOWN": "The case has no assembly to place the variant on.",
    "HANDOFF_LIFTOVER_NEEDED": "The reported coordinate is on another assembly than the case's; liftover is not done here.",
    "HANDOFF_NO_HGVS": "The report names a gene only; there is no change to place.",
    "HANDOFF_NON_CODING_FORM": "The reported change is a non-coding or mitochondrial form (n. or m.), which is not mapped here.",
    "HANDOFF_G_NOT_REPRESENTABLE": "The reported coordinate cannot be written as a chrom-pos-ref-alt key.",
    "HANDOFF_SNAPSHOT_BUILD_MISMATCH": "The transcript snapshot is for another assembly than the case's.",
    "HANDOFF_MAPPER_NOT_WIRED": "A transcript snapshot was supplied but no mapper, so nothing could be mapped.",
    "HANDOFF_MAPPER_NO_RESULT": "The mapper gave no genomic position for this change.",
    "HANDOFF_MAPPER_RESULT_INVALID": "The mapper's answer is not a genomic change that fits the variant key format.",
}
ABSTAIN_CODES: tuple[str, ...] = tuple(ABSTAIN_MESSAGES)
# when the g. route and the c. route both abstain, these c. reasons say less than the g. reason, so the g. reason is the one reported
_LESS_INFORMATIVE = ("HANDOFF_NO_TRANSCRIPT_SNAPSHOT", "HANDOFF_MAPPER_NOT_WIRED")
_KEY = TypeAdapter(VariantKey)


class TranscriptSnapshotRef(StrictModel):
    """Names the transcript set a mapper used: an id, the assembly it is on, and the release date (an F5 snapshot id and its date)."""

    snapshot_id: SnapshotId
    build: Build
    released: Released


class HandoffRequest(StrictModel):
    """What S19 asks of F4 for one reported variant. The reported strings have the shapes the intake already enforces."""

    variant_id: VarId
    test_id: TestRef
    gene: Optional[Gene]
    hgvs_c: Optional[HgvsC]
    hgvs_g: Optional[HgvsG]
    reported_assembly: Literal["GRCh37", "GRCh38", "UNKNOWN"]
    target_assembly: Optional[Build]
    report_year: Optional[Year]


class HandoffOutcome(StrictModel):
    """The result for one reported variant: the key on the case's assembly, or an abstention with a code and its fixed message."""

    variant_id: VarId
    status: Status
    source: Optional[Literal["hgvs_g", "hgvs_c"]] = None
    key: Optional[VariantKey] = None
    code: Optional[AbstainCode] = None
    message: Optional[str] = None
    snapshot_id: Optional[SnapshotId] = None

    @model_validator(mode="after")
    def _consistent(self) -> "HandoffOutcome":
        if self.status == "ABSTAINED":
            if self.key is not None or self.code is None or self.message != ABSTAIN_MESSAGES[self.code]:
                raise ValueError("an abstention has a code, its fixed message and no key")
        else:
            expected = "hgvs_g" if self.status == "PASSED_THROUGH" else "hgvs_c"
            if self.key is None or self.code is not None or self.message is not None or self.source != expected:
                raise ValueError("a placed variant has a key and its source, and no code or message")
            if self.status == "MAPPED" and self.snapshot_id is None:
                raise ValueError("a mapped variant names the snapshot it was mapped with")
        return self


class HandoffReport(StrictModel):
    version: Literal["1"] = HANDOFF_VERSION
    snapshot_id: Optional[SnapshotId] = None
    outcomes: list[HandoffOutcome]
    counts: dict[str, int]


@runtime_checkable
class TranscriptMapper(Protocol):
    """What F4 implements: place a reported c. change on the genome using one transcript snapshot.

    Return an HGVS g. string on the snapshot's assembly (for example `chr1:g.1000000A>G`), or None when the change cannot be placed. An exception raised by
    the mapper is a bug in the mapper and is not caught here.
    """

    def map_c_to_g(self, request: HandoffRequest, snapshot: TranscriptSnapshotRef) -> Optional[str]: ...


def build_requests(case: CaseSpec, intake: Optional[CaseIntake]) -> list[HandoffRequest]:
    """One request per reported variant, in the intake's order, with the case's assembly and the report year of the variant's test.

    A case without an intake has no reported variants, so it has no requests.
    """
    if intake is None:
        return []
    years = {test.test_id: test.report_year for test in case.prior_tests}
    return [
        HandoffRequest(
            variant_id=v.variant_id, test_id=v.test_id, gene=v.gene, hgvs_c=v.hgvs_c, hgvs_g=v.hgvs_g, reported_assembly=v.assembly,
            target_assembly=case.assembly, report_year=years.get(v.test_id),
        )
        for v in intake.prior_variants
    ]


def is_c_form(variant: PriorVariant) -> bool:
    """True when the variant has a coding (c.) change on a versioned NM transcript, the one form this contract maps."""
    return variant.hgvs_c is not None and variant.hgvs_c.startswith("NM_")


def _valid_key(key: Optional[str]) -> bool:
    if key is None:
        return False
    try:
        _KEY.validate_python(key)
    except ValidationError:
        return False
    return True


def _abstain(
    request: HandoffRequest, code: AbstainCode, snapshot: Optional[TranscriptSnapshotRef], source: Optional[Literal["hgvs_g", "hgvs_c"]]
) -> HandoffOutcome:
    return HandoffOutcome(
        variant_id=request.variant_id, status="ABSTAINED", source=source, code=code, message=ABSTAIN_MESSAGES[code],
        snapshot_id=None if snapshot is None else snapshot.snapshot_id,
    )


class Handoff:
    """Runs the contract: pass coordinates through, map c. changes with a mapper and a snapshot, otherwise abstain with a code.

    `Handoff()` has no snapshot and no mapper, so it abstains on every c.-only variant. `Handoff(snapshot, mapper)` maps them.
    """

    def __init__(self, snapshot: Optional[TranscriptSnapshotRef] = None, mapper: Optional[TranscriptMapper] = None) -> None:
        self.snapshot = snapshot
        self.mapper = mapper

    def _from_g(self, request: HandoffRequest) -> HandoffOutcome:
        if request.reported_assembly == "UNKNOWN":
            return _abstain(request, "HANDOFF_ASSEMBLY_UNKNOWN", self.snapshot, "hgvs_g")
        if request.target_assembly is None:
            return _abstain(request, "HANDOFF_TARGET_ASSEMBLY_UNKNOWN", self.snapshot, "hgvs_g")
        if request.reported_assembly != request.target_assembly:
            return _abstain(request, "HANDOFF_LIFTOVER_NEEDED", self.snapshot, "hgvs_g")
        key = hgvs_g_to_key(request.hgvs_g or "")
        if not _valid_key(key):
            return _abstain(request, "HANDOFF_G_NOT_REPRESENTABLE", self.snapshot, "hgvs_g")
        return HandoffOutcome(variant_id=request.variant_id, status="PASSED_THROUGH", source="hgvs_g", key=key)

    def _from_c(self, request: HandoffRequest) -> HandoffOutcome:
        if not (request.hgvs_c or "").startswith("NM_"):
            return _abstain(request, "HANDOFF_NON_CODING_FORM", self.snapshot, "hgvs_c")
        if self.snapshot is None:
            return _abstain(request, "HANDOFF_NO_TRANSCRIPT_SNAPSHOT", None, "hgvs_c")
        if request.target_assembly is None:
            return _abstain(request, "HANDOFF_TARGET_ASSEMBLY_UNKNOWN", self.snapshot, "hgvs_c")
        if self.snapshot.build != request.target_assembly:
            return _abstain(request, "HANDOFF_SNAPSHOT_BUILD_MISMATCH", self.snapshot, "hgvs_c")
        if self.mapper is None:
            return _abstain(request, "HANDOFF_MAPPER_NOT_WIRED", self.snapshot, "hgvs_c")
        answer = self.mapper.map_c_to_g(request, self.snapshot)
        if answer is None:
            return _abstain(request, "HANDOFF_MAPPER_NO_RESULT", self.snapshot, "hgvs_c")
        key = hgvs_g_to_key(answer) if isinstance(answer, str) else None
        if not _valid_key(key):
            return _abstain(request, "HANDOFF_MAPPER_RESULT_INVALID", self.snapshot, "hgvs_c")
        return HandoffOutcome(variant_id=request.variant_id, status="MAPPED", source="hgvs_c", key=key, snapshot_id=self.snapshot.snapshot_id)

    def resolve(self, request: HandoffRequest) -> HandoffOutcome:
        """The outcome for one request.

        A coordinate on the case's own assembly wins and the mapper is not called. Otherwise a c. change is mapped. When both routes abstain, the g. reason is
        reported unless the c. reason is only that no snapshot or mapper is wired.
        """
        by_g: Optional[HandoffOutcome] = None
        if request.hgvs_g is not None:
            by_g = self._from_g(request)
            if by_g.status == "PASSED_THROUGH":
                return by_g
        if request.hgvs_c is None:
            return by_g if by_g is not None else _abstain(request, "HANDOFF_NO_HGVS", self.snapshot, None)
        by_c = self._from_c(request)
        if by_c.status == "MAPPED" or by_g is None:
            return by_c
        return by_g if by_c.code in _LESS_INFORMATIVE else by_c

    def report(self, requests: Sequence[HandoffRequest]) -> HandoffReport:
        """The outcome of every request, in order, with counts by status."""
        outcomes = [self.resolve(request) for request in requests]
        counts: dict[str, int] = {}
        for outcome in outcomes:
            counts[outcome.status] = counts.get(outcome.status, 0) + 1
        return HandoffReport(snapshot_id=None if self.snapshot is None else self.snapshot.snapshot_id, outcomes=outcomes, counts=dict(sorted(counts.items())))

    def run(self, case: CaseSpec, intake: Optional[CaseIntake]) -> HandoffReport:
        """The outcomes for every reported variant of the intake (an empty report when there is no intake)."""
        return self.report(build_requests(case, intake))


__all__ = [
    "ABSTAIN_CODES", "ABSTAIN_MESSAGES", "AbstainCode", "HANDOFF_VERSION", "Handoff", "HandoffOutcome", "HandoffReport", "HandoffRequest", "TranscriptMapper",
    "TranscriptSnapshotRef", "build_requests", "is_c_form",
]
