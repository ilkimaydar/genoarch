"""The intake ledger and the restart logic (task IMP17, S19 backlog task 4).

Three parts, all computed from the shipped contracts and never stored:

* **Answers and declines.** For every item the intake asks about, one of four answer classes: ANSWERED, NONE_DONE (the person said "none"), UNKNOWN
  (said "not known", or left it open) and DECLINED. The shipped `CaseIntake` can say DECLINED only for ancestry; every other decline is recorded by the
  caller as a `DeclineRecord` (the browser form of S19 task 12 offers it for every optional question). A declined item is never asked again: its
  request is moved from the open list to the suppressed list, and the item stays a limit, because a missing answer is still missing.
* **What has been done.** A summary of the prior tests (method, scope, result, strong negative, raw data held) and of the reported variants.
* **Restart plan.** The restart reasons of the shipped ledger rows (elapsed time, phenotype updated, variants reported; stages S03, S01, S04) plus the
  technology-driven restart at primary analysis (2a), which S19 does not compute because no era table existed. The era table shipped here
  (`data/s19_eras.yaml`) holds the verified trigger (AT22 Table 2) and NO boundary years: every row is UNVERIFIED, so by default the 2a restart is
  reported as NOT_COMPUTED with a reason. A reviewed table with years fills it in; a row marked VERIFIED needs a source.

Not built: a restart for family history added since a test (S19 has no field for it).

Everything is deterministic and pure; nothing reads the clock, the network or the environment.
"""
from __future__ import annotations

import re
import typing
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Optional, Union

from genoarch_schema import CaseIntake, CaseSpec, TriageResult, sha256_hex
from genoarch_schema.case import RAW_DATA_KINDS, Method, PriorTest
from genoarch_schema.intake import PriorVariant, TriageRequest
from pydantic import Field, StrictInt, StringConstraints, ValidationError, model_validator

from ._models import StrictModel, safe_error_paths
from .table import TableError, load_yaml_text

DEFAULT_ERA_PATH = Path(__file__).resolve().parent / "data" / "s19_eras.yaml"
ERA_FORMAT = "genoarch-technology-era-table/1"

# ---- stages and reasons ---------------------------------------------------------------------------------------------------------
Stage = Literal["2a", "S01", "S03", "S04"]
STAGE_ORDER: tuple[str, ...] = ("2a", "S01", "S03", "S04")  # my pick: the order of the stage numbers, with primary analysis first; UNVERIFIED
ReasonName = Literal["ELAPSED_OVER_1Y", "ELAPSED_POSSIBLY_OVER_1Y", "PHENOTYPE_UPDATED_SINCE_TEST", "VARIANTS_REPORTED", "TECHNOLOGY_ERA_SUPERSEDED"]
EraOutcome = Literal["SUPERSEDED", "NOT_SUPERSEDED", "NOT_APPLICABLE", "NOT_COMPUTED"]
EraReason = Literal["ERA_BOUNDARY_UNVERIFIED", "ERA_ROW_UNVERIFIED_NOT_USED", "REPORT_YEAR_UNKNOWN", "METHOD_NOT_SPECIFIC", "NO_ERA_ROW"]
RowStatus = Literal["VERIFIED", "UNVERIFIED"]
METHODS: tuple[str, ...] = typing.get_args(Method)


# ---- the era table --------------------------------------------------------------------------------------------------------------
class EraRow(StrictModel):
    method: Method
    applies: Optional[bool]
    superseded_before_year: Optional[Annotated[StrictInt, Field(ge=1990, le=2100)]]
    status: RowStatus
    source: Optional[Annotated[str, StringConstraints(min_length=3, max_length=200)]]
    note: Annotated[str, StringConstraints(min_length=3, max_length=200)]


class EraTrigger(StrictModel):
    source: str
    verified: bool
    summary: str


class EraDoc(StrictModel):
    format: Literal["genoarch-technology-era-table/1"]
    profile: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{3,40}$")]
    as_of: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    stage: Literal["2a"]
    reason: Literal["TECHNOLOGY_ERA_SUPERSEDED"]
    trigger: EraTrigger
    sources: list[str] = Field(min_length=1)
    unverified: list[str] = Field(min_length=1)
    methods: list[EraRow] = Field(min_length=1)


@dataclass(frozen=True)
class EraTable:
    """The compiled era table: rows by method, the trigger text and a content digest."""

    profile: str
    as_of: str
    rows: dict[str, EraRow]
    trigger_source: str
    sources: tuple[str, ...]
    unverified: tuple[str, ...]
    digest: str

    @property
    def has_boundaries(self) -> bool:
        """True when at least one row carries a boundary year."""
        return any(row.superseded_before_year is not None for row in self.rows.values())

    @property
    def verified_rows(self) -> tuple[str, ...]:
        return tuple(sorted(m for m, row in self.rows.items() if row.status == "VERIFIED"))


def compile_era_table(text: str) -> EraTable:
    """Parse and validate an era table; raises `TableError` listing every problem."""
    raw = load_yaml_text(text, "era table")
    try:
        doc = EraDoc.model_validate(raw)
    except ValidationError as exc:
        raise TableError([f"shape: {path}" for path in safe_error_paths(exc)], "era table") from exc
    problems: list[str] = []
    seen = [row.method for row in doc.methods]
    if len(set(seen)) != len(seen):
        problems.append("methods: a method is listed twice")
    missing = sorted(set(METHODS) - set(seen))
    if missing:
        problems.append("methods: no row for " + ", ".join(missing))
    if not doc.trigger.verified:
        problems.append("trigger: the AT22 trigger is the one verified fact of this table and must say verified")
    for row in doc.methods:
        where = f"method {row.method}"
        if row.status == "VERIFIED" and (row.superseded_before_year is None or not row.source):
            problems.append(f"{where}: a VERIFIED row needs a boundary year and a source")
        if row.superseded_before_year is None and row.status != "UNVERIFIED":
            problems.append(f"{where}: a row without a boundary year is UNVERIFIED")
        if row.superseded_before_year is not None and row.applies is not True:
            problems.append(f"{where}: a boundary year only makes sense for a method the trigger applies to")
    if problems:
        raise TableError(sorted(set(problems)), "era table")
    return EraTable(
        profile=doc.profile, as_of=doc.as_of, rows={row.method: row for row in doc.methods}, trigger_source=doc.trigger.source, sources=tuple(doc.sources),
        unverified=tuple(doc.unverified), digest="sha256:" + sha256_hex(doc),
    )


def load_era_table(path: Union[str, Path]) -> EraTable:
    """Load an era table file."""
    return compile_era_table(Path(path).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def default_era_table() -> EraTable:
    """The table shipped with the package: the verified trigger and no boundary years."""
    return load_era_table(DEFAULT_ERA_PATH)


class EraAssessment(StrictModel):
    """Whether a test's report year falls before its method's technology boundary (the 2a restart trigger)."""

    outcome: EraOutcome
    reason: Optional[EraReason] = None
    method: Method
    report_year: Optional[int] = None
    threshold_year: Optional[int] = None
    row_status: Optional[RowStatus] = None


def assess_era(method: str, report_year: Optional[int], table: Optional[EraTable] = None, *, allow_unverified: bool = False) -> EraAssessment:
    """The era outcome of one test. NOT_COMPUTED always carries a reason; an UNVERIFIED row is used only with `allow_unverified=True`."""
    era = table or default_era_table()
    row = era.rows.get(method)

    def out(outcome: str, reason: Optional[str] = None) -> EraAssessment:
        return EraAssessment(
            outcome=outcome, reason=reason, method=method, report_year=report_year,  # type: ignore[arg-type]
            threshold_year=None if row is None else row.superseded_before_year, row_status=None if row is None else row.status,
        )

    if row is None:
        return out("NOT_COMPUTED", "NO_ERA_ROW")
    if row.applies is False:
        return out("NOT_APPLICABLE")
    if row.applies is None:
        return out("NOT_COMPUTED", "METHOD_NOT_SPECIFIC")
    if report_year is None:
        return out("NOT_COMPUTED", "REPORT_YEAR_UNKNOWN")
    if row.superseded_before_year is None:
        return out("NOT_COMPUTED", "ERA_BOUNDARY_UNVERIFIED")
    if row.status != "VERIFIED" and not allow_unverified:
        return out("NOT_COMPUTED", "ERA_ROW_UNVERIFIED_NOT_USED")
    return out("SUPERSEDED" if report_year < row.superseded_before_year else "NOT_SUPERSEDED")


# ---- answers and declines -------------------------------------------------------------------------------------------------------
AnswerClass = Literal["ANSWERED", "NONE_DONE", "UNKNOWN", "DECLINED"]
ItemKey = Literal[
    "f1_gate", "phenotype_terms", "onset", "phenotype_review", "assembly", "prior_tests", "test_year", "test_build", "test_coverage", "test_raw_data",
    "report_copy", "prior_variants", "variant_detail", "variant_assembly", "parents", "relatives", "consanguinity", "pedigree", "sample_proband_dna",
    "sample_proband_rna", "sample_parent_dna", "sample_relative_dna", "sample_resampling", "ancestry",
]
ITEM_ORDER: tuple[str, ...] = typing.get_args(ItemKey)
PER_TEST_KEYS = frozenset({"test_year", "test_build", "test_coverage", "test_raw_data", "report_copy"})
PER_VARIANT_KEYS = frozenset({"variant_detail", "variant_assembly"})
UNDECLINABLE_KEYS = frozenset({"f1_gate", "phenotype_terms"})  # the two items that block; S19: "only two items block"
# the rule that reports each item as missing, and the items each rule's request covers (used to suppress a request whose open items are all declined)
KEY_RULE: dict[str, str] = {
    "f1_gate": "R01", "phenotype_terms": "R03", "onset": "R05", "phenotype_review": "R06", "assembly": "R19", "prior_tests": "R07", "test_year": "R08",
    "test_build": "R09", "test_coverage": "R10", "test_raw_data": "R11", "report_copy": "R20", "prior_variants": "R12", "variant_detail": "R13",
    "variant_assembly": "R13", "parents": "R14", "relatives": "R15", "consanguinity": "R15", "pedigree": "R16", "sample_proband_dna": "R17",
    "sample_proband_rna": "R17", "sample_parent_dna": "R17", "sample_relative_dna": "R17", "sample_resampling": "R17", "ancestry": "R18",
}
RULE_KEYS: dict[str, tuple[str, ...]] = {}
for _key, _rule in KEY_RULE.items():
    RULE_KEYS[_rule] = RULE_KEYS.get(_rule, ()) + (_key,)
_TEST_SUBJECT = re.compile(r"^T[0-9]{2}$")
_VARIANT_SUBJECT = re.compile(r"^V[0-9]{2}$")
Subject = Annotated[str, StringConstraints(pattern=r"^[TV][0-9]{2}$")]
NoteCode = Literal["DECLINE_IGNORED_ANSWERED", "DECLINE_IGNORED_NOT_APPLICABLE", "DECLINE_IGNORED_NO_SUCH_SUBJECT"]


class DeclineRecord(StrictModel):
    """The person declined to answer one item (for a per-test or per-variant item, `subject` is the T or V id)."""

    key: ItemKey
    subject: Optional[Subject] = None

    @model_validator(mode="after")
    def _shape(self) -> "DeclineRecord":
        if self.key in UNDECLINABLE_KEYS:
            raise ValueError("this item cannot be declined")
        if self.key in PER_TEST_KEYS and not (self.subject and _TEST_SUBJECT.match(self.subject)):
            raise ValueError("a per-test item needs a test id as subject")
        if self.key in PER_VARIANT_KEYS and not (self.subject and _VARIANT_SUBJECT.match(self.subject)):
            raise ValueError("a per-variant item needs a variant id as subject")
        if self.key not in PER_TEST_KEYS and self.key not in PER_VARIANT_KEYS and self.subject is not None:
            raise ValueError("a case-level item has no subject")
        return self


class AnswerEntry(StrictModel):
    key: ItemKey
    subject: Optional[Subject] = None
    answer: AnswerClass


class LedgerNote(StrictModel):
    code: NoteCode
    key: ItemKey
    subject: Optional[Subject] = None


class DoneTest(StrictModel):
    test_id: str
    method: Method
    analysis_scope: str
    result: str
    report_year: Optional[int]
    strong_negative: bool
    raw_data_held: bool


class DoneSummary(StrictModel):
    """What has been done, from the prior-testing ledger."""

    tests_status: Literal["LISTED", "NONE_DONE", "UNKNOWN"]
    tests: list[DoneTest]
    methods: list[Method]
    strong_negative_test_ids: list[str]
    variants_status: Literal["LISTED", "NONE_REPORTED", "UNKNOWN"]
    prior_variant_ids: list[str]


class IntakeLedger(StrictModel):
    """Answers (with declines applied), what has been done, the declines that were applied or ignored, and what may still be asked."""

    answers: list[AnswerEntry]
    declined: list[DeclineRecord]
    notes: list[LedgerNote]
    done: DoneSummary
    ask_next: list[AnswerEntry]


def _tri(value: str) -> str:
    return "UNKNOWN" if value == "UNKNOWN" else "ANSWERED"


def _none_or_unknown(value: str, none_value: str) -> str:
    return "UNKNOWN" if value == "UNKNOWN" else "NONE_DONE" if value == none_value else "ANSWERED"


STATUS_ANSWER = {"LISTED": "ANSWERED", "NONE_DONE": "NONE_DONE", "NONE_REPORTED": "NONE_DONE", "UNKNOWN": "UNKNOWN"}
REPORT_OR_RAW = frozenset({"REPORT_ON_FILE"}) | RAW_DATA_KINDS


def _applicable_subjects(result: TriageResult, rule: str) -> list[Optional[str]]:
    """Subjects of the checklist items of a rule that are not NOT_APPLICABLE (None for a case-level item); deduplicated, in checklist order."""
    found: list[Optional[str]] = []
    for item in result.checklist:
        if item.rule == rule and item.status != "NOT_APPLICABLE" and item.subject not in found:
            found.append(item.subject)
    return found


def _answers(case: CaseSpec, intake: CaseIntake, result: TriageResult) -> list[AnswerEntry]:
    tests: dict[str, PriorTest] = {t.test_id: t for t in case.prior_tests}
    variants: dict[str, PriorVariant] = {v.variant_id: v for v in intake.prior_variants}
    family, samples = intake.family, intake.samples
    entries: list[AnswerEntry] = []

    def add(key: str, answer: str, subject: Optional[str] = None) -> None:
        entries.append(AnswerEntry(key=key, subject=subject, answer=answer))  # type: ignore[arg-type]

    add("f1_gate", _tri(intake.f1_gate))
    add("phenotype_terms", "ANSWERED" if case.present_phenotypes else "UNKNOWN")
    add("onset", "ANSWERED" if case.onset_hpo is not None else "UNKNOWN")
    add("phenotype_review", "ANSWERED" if intake.phenotyping.last_review_year is not None else "UNKNOWN")
    if case.variants:
        add("assembly", "ANSWERED" if case.assembly is not None else "UNKNOWN")
    add("prior_tests", STATUS_ANSWER[case.prior_tests_status])
    for rule, key in (("R08", "test_year"), ("R09", "test_build"), ("R10", "test_coverage"), ("R11", "test_raw_data"), ("R20", "report_copy")):
        for subject in _applicable_subjects(result, rule):
            test = tests.get(subject) if subject else None
            if test is None:
                continue
            if key == "test_year":
                answer = "ANSWERED" if test.report_year is not None else "UNKNOWN"
            elif key == "test_build":
                answer = _tri(test.genome_build)
            elif key == "test_coverage":
                answer = "UNKNOWN" if test.coverage == "UNKNOWN" else "NONE_DONE" if test.coverage == "NONE" else "ANSWERED"
            elif key == "test_raw_data":
                answer = "NONE_DONE" if not test.data_available else "ANSWERED"
            else:
                answer = "ANSWERED" if REPORT_OR_RAW & set(test.data_available) else "UNKNOWN"
            add(key, answer, subject)
    add("prior_variants", STATUS_ANSWER[intake.prior_variants_status])
    for subject in _applicable_subjects(result, "R13"):
        variant = variants.get(subject) if subject else None
        if variant is None:
            continue
        add("variant_detail", "UNKNOWN" if "UNKNOWN" in (variant.origin, variant.zygosity) else "ANSWERED", subject)
        if variant.hgvs_g is not None:
            add("variant_assembly", _tri(variant.assembly), subject)
    add("parents", _none_or_unknown(family.parents_available, "NONE"))
    add("relatives", _none_or_unknown(family.affected_relatives, "NONE"))
    add("consanguinity", _tri(family.parental_consanguinity))
    if _applicable_subjects(result, "R16"):
        add("pedigree", _none_or_unknown(family.pedigree, "NONE"))
    for key, value in (
        ("sample_proband_dna", samples.proband_dna), ("sample_proband_rna", samples.proband_rna_or_tissue), ("sample_parent_dna", samples.parent_dna),
        ("sample_relative_dna", samples.affected_relative_dna), ("sample_resampling", samples.resampling_possible),
    ):
        add(key, _tri(value))
    add("ancestry", {"NOT_DECLARED": "UNKNOWN", "DECLINED": "DECLINED"}.get(intake.ancestry_status, "ANSWERED"))
    return entries


def _done_summary(case: CaseSpec, intake: CaseIntake, result: TriageResult) -> DoneSummary:
    negatives = {row.test_id for row in result.ledger if row.strong_negative}
    return DoneSummary(
        tests_status=case.prior_tests_status,
        tests=[
            DoneTest(
                test_id=t.test_id, method=t.method, analysis_scope=t.analysis_scope, result=t.result, report_year=t.report_year,
                strong_negative=t.test_id in negatives, raw_data_held=bool(RAW_DATA_KINDS & set(t.data_available)),
            )
            for t in case.prior_tests
        ],
        methods=sorted({t.method for t in case.prior_tests}),
        strong_negative_test_ids=sorted(negatives),
        variants_status=intake.prior_variants_status,
        prior_variant_ids=[v.variant_id for v in intake.prior_variants],
    )


def build_ledger(case: CaseSpec, intake: Optional[CaseIntake], result: TriageResult, declines: Iterable[DeclineRecord] = ()) -> IntakeLedger:
    """The answers ledger for a case that passed the schema checks (`result` is its triage result). Raises `ValueError` when there is no intake.

    A decline applies only to an item that is UNKNOWN: a decline of an answered item, of an item that does not apply to the case, or of a test or variant
    that does not exist is ignored and noted. Ancestry already declared DECLINED in the intake stays DECLINED.
    """
    if intake is None:
        raise ValueError("the intake ledger needs an intake and the case has none")
    entries = _answers(case, intake, result)
    index = {(e.key, e.subject): i for i, e in enumerate(entries)}
    applied: list[DeclineRecord] = []
    notes: list[LedgerNote] = []
    for record in sorted(set(declines), key=lambda d: (ITEM_ORDER.index(d.key), d.subject or "")):
        position = index.get((record.key, record.subject))
        if position is None:
            known_subject = record.subject is None or any(e.subject == record.subject for e in entries)
            code = "DECLINE_IGNORED_NOT_APPLICABLE" if known_subject else "DECLINE_IGNORED_NO_SUCH_SUBJECT"
            notes.append(LedgerNote(code=code, key=record.key, subject=record.subject))  # type: ignore[arg-type]
        elif entries[position].answer == "UNKNOWN":
            entries[position] = AnswerEntry(key=record.key, subject=record.subject, answer="DECLINED")
            applied.append(record)
        elif entries[position].answer == "DECLINED":
            applied.append(record)
        else:
            notes.append(LedgerNote(code="DECLINE_IGNORED_ANSWERED", key=record.key, subject=record.subject))
    order = {k: i for i, k in enumerate(ITEM_ORDER)}
    entries.sort(key=lambda e: (order[e.key], e.subject or ""))
    declined_now = [DeclineRecord(key=e.key, subject=e.subject) for e in entries if e.answer == "DECLINED" and e.key not in UNDECLINABLE_KEYS]
    return IntakeLedger(
        answers=entries, declined=declined_now, notes=notes, done=_done_summary(case, intake, result), ask_next=[e for e in entries if e.answer == "UNKNOWN"],
    )


def is_suppressed(item_rule: str, subject: Optional[str], ledger: IntakeLedger) -> bool:
    """True when every open item that a rule's request covers (for this subject) is DECLINED and at least one is: the request is not asked again."""
    keys = RULE_KEYS.get(item_rule, ())
    open_classes = [
        entry.answer for entry in ledger.answers
        if entry.key in keys and entry.answer in ("UNKNOWN", "DECLINED") and (entry.subject is None or entry.subject == subject)
    ]
    return bool(open_classes) and all(c == "DECLINED" for c in open_classes)


# ---- restart plan ---------------------------------------------------------------------------------------------------------------
class RestartReason(StrictModel):
    reason: ReasonName
    stage: Stage


class PriorTestRestart(StrictModel):
    """Restart reasons of one prior test: the shipped ledger's reasons plus the 2a era reason where it is computed."""

    test_id: str
    reasons: list[RestartReason]
    restart_from: list[Stage]
    era: EraAssessment


class RestartPlan(StrictModel):
    era_table_profile: str
    era_table_digest: str
    allow_unverified_eras: bool
    tests: list[PriorTestRestart]
    restart_from: list[Stage]
    earliest: Optional[Stage]
    era_outcomes: dict[str, int]


def restart_plan(case: CaseSpec, result: TriageResult, era_table: Optional[EraTable] = None, *, allow_unverified_eras: bool = False) -> RestartPlan:
    """Merge the shipped ledger's rerun reasons with the technology-era reason for each prior test.

    The era reason (stage 2a, TECHNOLOGY_ERA_SUPERSEDED) is added only when the era outcome is SUPERSEDED. With the shipped table no row has a boundary year,
    so every applicable test is NOT_COMPUTED and the plan equals the shipped ledger's reasons.
    """
    era = era_table or default_era_table()
    tests = {t.test_id: t for t in case.prior_tests}
    rows: list[PriorTestRestart] = []
    outcomes: dict[str, int] = {}
    stage_rank = {s: i for i, s in enumerate(STAGE_ORDER)}
    for ledger_row in result.ledger:
        test = tests[ledger_row.test_id]
        assessment = assess_era(test.method, test.report_year, era, allow_unverified=allow_unverified_eras)
        outcomes[assessment.outcome] = outcomes.get(assessment.outcome, 0) + 1
        reasons = [RestartReason(reason=r.reason, stage=r.restart_stage) for r in ledger_row.rerun]
        if assessment.outcome == "SUPERSEDED":
            reasons.append(RestartReason(reason="TECHNOLOGY_ERA_SUPERSEDED", stage="2a"))
        reasons.sort(key=lambda r: (stage_rank[r.stage], r.reason))
        stages = sorted({r.stage for r in reasons}, key=stage_rank.__getitem__)
        rows.append(PriorTestRestart(test_id=ledger_row.test_id, reasons=reasons, restart_from=stages, era=assessment))
    union = sorted({s for row in rows for s in row.restart_from}, key=stage_rank.__getitem__)
    return RestartPlan(
        era_table_profile=era.profile, era_table_digest=era.digest, allow_unverified_eras=allow_unverified_eras, tests=rows, restart_from=union,
        earliest=union[0] if union else None, era_outcomes=dict(sorted(outcomes.items())),
    )


def partition_requests(result: TriageResult, ledger: IntakeLedger) -> tuple[list[TriageRequest], list[TriageRequest]]:
    """(open, suppressed) requests of a triage result: a request is suppressed when every item it covers that is still open is DECLINED."""
    open_requests: list[TriageRequest] = []
    suppressed: list[TriageRequest] = []
    for request in result.requests:
        subject = request.item_code.split(":", 1)[1] if ":" in request.item_code else None
        (suppressed if is_suppressed(request.rule, subject, ledger) else open_requests).append(request)
    return open_requests, suppressed


__all__ = [
    "AnswerClass", "AnswerEntry", "DEFAULT_ERA_PATH", "DeclineRecord", "DoneSummary", "DoneTest", "EraAssessment", "EraTable", "IntakeLedger", "ITEM_ORDER",
    "LedgerNote", "PriorTestRestart", "RestartPlan", "RestartReason", "STAGE_ORDER", "assess_era", "build_ledger", "compile_era_table", "default_era_table",
    "is_suppressed", "load_era_table", "partition_requests", "restart_plan",
]
