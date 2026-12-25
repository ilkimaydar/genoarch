"""One call from a case and its intake to every output of the S19 leftovers: the single glue object that IMP17 listed as not built.

`assess` runs the table-driven triage of `genoarch_intake` (or, when a gene allow-list is given, the guarded triage), builds the intake ledger so that a
declined question is not asked again, and returns the consumer feeds (S01, S02 and 2b, S03, S04, S08), the layer-L4 items, the restart plan, the order in
which reported variants are re-interpreted and the c. to g. hand-off report, with the DEFAULT_ASSUMED choices that were in use. Nothing here reads a
clock, the network or the environment. `assess_document` reads the SYNTHETIC example form (a case, an intake, declines and an optional pinned reference).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Literal, Optional

from genoarch_annotate import Reference
from genoarch_intake import triage
from genoarch_intake.handoff import Handoff, HandoffReport, TranscriptMapper, TranscriptSnapshotRef
from genoarch_intake.ledger import DeclineRecord, EraTable, RestartPlan, build_ledger, default_era_table, partition_requests, restart_plan
from genoarch_intake.priors import ReinterpretationRow, plan_prior_variants
from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, TriageResult, canonical_json, sha256_hex, triage_raw
from genoarch_schema.intake import DEFAULT_CONFIG, TriageAbstention
from pydantic import ValidationError

from ._models import StrictModel
from .allowlist import GeneAllowList, guarded_triage
from .l4 import L4Items, to_next_evidence
from .mapper import AnnotateTranscriptMapper, snapshot_for
from .policy import DEFAULT_POLICY, AdapterPolicy, Assumption, abstain
from .s01 import S01Feed, to_s01
from .s02 import S02Feed, to_s02
from .s03 import S03Feed, to_s03
from .s04 import S04Feed, to_s04
from .s08 import S08Baseline, to_s08

FORMAT = "genoarch-intake-assessment/1"
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
NOTICE = (
    "Research use only. A rule result for a researcher to read: not a probability, not advice about any person, "
    "and not a claim that the intake is correct."
)


class IntakeAssessment(StrictModel):
    """One S19 result and what each consumer adapter makes of it; a rule result for a researcher to read, never advice about a person."""

    format: Literal["genoarch-intake-assessment/1"] = FORMAT
    notice: str = NOTICE
    calibration: Literal["NOT_CALIBRATED_V0"] = "NOT_CALIBRATED_V0"  # S19 sections 2 and 5: the stage is not calibrated (VER19-002)
    synthetic_notice: Optional[str] = None  # set by `assess_document`, which reads only forms that carry it
    verdict: Literal["READY", "READY_WITH_LIMITS", "HOLD"]
    abstention: Optional[TriageAbstention]
    intake_supplied: bool
    spec_hash: Optional[str]
    intake_hash: Optional[str]
    s01: S01Feed
    s02: S02Feed
    s03: S03Feed
    s04: S04Feed
    s08: S08Baseline
    next_evidence: L4Items
    suppressed_request_codes: list[str]
    restart: RestartPlan
    reinterpretation: list[ReinterpretationRow]
    handoff: HandoffReport
    assumptions: list[Assumption]


def assess(
    case: CaseSpec, intake: Optional[CaseIntake], *, config: TriageConfig = DEFAULT_CONFIG, policy: AdapterPolicy = DEFAULT_POLICY,
    declines: Iterable[DeclineRecord] = (), snapshot: Optional[TranscriptSnapshotRef] = None, mapper: Optional[TranscriptMapper] = None,
    era_table: Optional[EraTable] = None, allow: Optional[GeneAllowList] = None,
) -> IntakeAssessment:
    """The assessment of a case and its intake. Without an intake the result is HOLD and every feed abstains (the shipped triage fails closed).

    Declines are applied only when there is an intake; a decline answers a question the person was asked, and a case without an intake was asked none.
    """
    result = guarded_triage(case, intake, allow, config=config) if allow is not None else triage(case, intake, config=config)
    if intake is None:  # the shipped ledger needs an intake; with none there is nothing a person could have declined
        open_requests, suppressed = list(result.requests), []
    else:
        open_requests, suppressed = partition_requests(result, build_ledger(case, intake, result, list(declines)))
    return IntakeAssessment(
        calibration=result.calibration,
        verdict=result.verdict,
        abstention=result.abstention,
        intake_supplied=result.intake_supplied,
        spec_hash=result.spec_hash,
        intake_hash=result.intake_hash,
        s01=to_s01(case, result, policy), s02=to_s02(case, result), s03=to_s03(result, policy), s04=to_s04(result), s08=to_s08(result),
        next_evidence=to_next_evidence(open_requests, policy), suppressed_request_codes=[r.item_code for r in suppressed],
        restart=restart_plan(case, result, era_table), reinterpretation=plan_prior_variants(result.prior_variants),
        handoff=Handoff(snapshot, mapper).run(case, intake), assumptions=policy.assumptions(),
    )


def _hold_schema_assessment(result: TriageResult, policy: AdapterPolicy = DEFAULT_POLICY) -> IntakeAssessment:
    """The assessment of a form that breaks the schema: the shipped HOLD_SCHEMA result (field paths only), every feed abstains, nothing read from the form."""
    held, era = abstain("ADAPT_INTAKE_HELD"), default_era_table()
    return IntakeAssessment(
        calibration=result.calibration, verdict="HOLD", abstention=result.abstention, intake_supplied=result.intake_supplied, spec_hash=None, intake_hash=None,
        s01=S01Feed(terms=[], universe=None, context=None, abstention=held),
        s02=S02Feed(
            declared_build=None, declared_sex=None, pedigree_declared=False, coverage_ingest_test_ids=[], coverage_unknown_test_ids=[], coverage_unknown=[],
            thin_tests=[], abstention=held,
        ),
        s03=to_s03(result, policy), s04=to_s04(result), s08=to_s08(result), next_evidence=to_next_evidence([], policy), suppressed_request_codes=[],
        restart=RestartPlan(
            era_table_profile=era.profile, era_table_digest=era.digest, allow_unverified_eras=False, tests=[], restart_from=[], earliest=None, era_outcomes={}
        ),
        reinterpretation=[], handoff=Handoff().report([]), assumptions=policy.assumptions(),
    )


def assess_document(doc: Mapping[str, Any]) -> IntakeAssessment:
    """The assessment of an example form: `synthetic_notice`, `case_spec`, `intake`, optional `declines`, and optional `reference`, `snapshot` and `run_utc`.

    A form without the synthetic marker is refused, so a real person's record cannot enter by accident. A `case_spec` or `intake` that breaks the schema (or no
    `case_spec`) gives a HOLD with the code HOLD_SCHEMA and field paths only, never a value. A form with a `reference` also needs `snapshot`
    (`snapshot_id`, `released`) and `run_utc`; the c. to g. mapper then runs over that SYNTHETIC reference.
    """
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("this release reads only forms that carry the synthetic notice")
    try:
        case = CaseSpec.model_validate(doc.get("case_spec"))
        intake = CaseIntake.model_validate(doc["intake"]) if doc.get("intake") is not None else None
    except ValidationError:  # the shipped triage reports the same failure as HOLD_SCHEMA with field paths only (S19 sections 2 and 7)
        held = _hold_schema_assessment(triage_raw(doc.get("case_spec"), doc.get("intake")))
        return held.model_copy(update={"synthetic_notice": SYNTHETIC_NOTICE})
    declines = [DeclineRecord.model_validate(d) for d in doc.get("declines", [])]
    snapshot = mapper = None
    if doc.get("reference") is not None:
        reference = Reference(doc["reference"])
        snapshot = snapshot_for(reference, doc["snapshot"]["snapshot_id"], doc["snapshot"]["released"])
        mapper = AnnotateTranscriptMapper(reference, doc["run_utc"])
    return assess(case, intake, declines=declines, snapshot=snapshot, mapper=mapper).model_copy(update={"synthetic_notice": SYNTHETIC_NOTICE})


def assessment_text(assessment: IntakeAssessment) -> str:
    """Canonical JSON text of an assessment with a final line feed (byte-stable; this is what the golden file holds)."""
    return canonical_json(assessment) + "\n"


def assessment_digest(assessment: IntakeAssessment) -> str:
    """`sha256:` plus the hex digest of the assessment's canonical JSON."""
    return "sha256:" + sha256_hex(assessment)
