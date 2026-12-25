"""Flag assembly: one S14 output per subject, from the readings of an injected `SourceReader`.

The assembly never computes a score, never reorders candidates by harm, and never turns a gap into a pass. For each subject it reads every source,
runs the modules over what was read, splits the flags by S09's direction, orders them by evidence level and id, and writes one coverage row per source
(plus the sources that are known to be unreachable, so the 'could not check' list is complete). Zero flags come with the fixed sentence that says this
does not show safety (section 5). S14 spends no risk: `risk_ledger` is `guarantee: none`, `alpha_spent: null`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional

from genoarch_connectors.results import format_timestamp
from genoarch_schema import DeterminismClass, PinRef, StageResult, canonical_json, make_stage_result, sha256_hex

from . import modules as M
from . import rules
from .models import (
    ContextItem,
    Coverage,
    Flag,
    Handoff,
    HandoffS15,
    NotApplicableFlag,
    Params,
    RegulatoryRef,
    Resource,
    RiskLedger,
    S14Input,
    S14Output,
    SharedAlikePanel,
    Subject,
    SubjectOut,
    Summary,
)
from .sources import (
    COMPOUND_ORDER,
    DAILYMED_NAME,
    DAILYMED_REASON,
    FIXED_GAPS_COMPOUND,
    FIXED_GAPS_TARGET,
    GTEX_AS_OF_NAME,
    REGULATORY_REFS,
    SOURCES,
    TARGET_ORDER,
    ShapeError,
    SourceOutcome,
    SourceReader,
    SourceReading,
)

STAGE_NAME = "safety_screen"
STAGE_VERSION = "0.1.0"
SHARE_ALIKE_OFF = "Share-alike panel is off (owner decision D1)"
TRIALS_OFF = "The trials module was switched off (include_trials is false)"
NAME_ONLY_ZERO = "Zero rows from a name-only join, which does not show that no record exists"
CHEMBL_LICENCE_LABEL = "CC BY-SA 3.0"

# The one context entry the worked example shows (spec section 8, Razuvayevskaya24; DOI as listed in the spec's reference line).
CONTEXT_CONSTRAINED_TARGETS = {
    "ref": "UDL-03253",
    "doi": "10.1038/s41588-024-01854-z",
    "kind": "population_base_rate",
    "statement": f"Across 28,561 stopped trials, safety stops were more common for highly constrained, broadly expressed targets. {rules.CONTEXT_SUFFIX}",
}

EventSink = Callable[..., Any]  # genoarch_prov.ProvenanceLog.append has this shape


@dataclass(frozen=True)
class SourceCall:
    """One source read, in the form that goes to the provenance log: codes and hashes, never identifiers."""

    subject_index: int
    key: str
    status: str
    reason: str
    request_key: Optional[str]
    content_hash: Optional[str]


@dataclass
class ScreenResult:
    """The outputs (one per subject, in input order), the source calls, and the readings the pins came from."""

    outputs: list[S14Output]
    calls: list[SourceCall] = field(default_factory=list)
    readings: list[SourceReading] = field(default_factory=list)


def screen(
    inp: S14Input,
    reader: SourceReader,
    *,
    clock: Optional[Callable[[], datetime]] = None,
    sink: Optional[EventSink] = None,
    run_id: Optional[str] = None,
) -> ScreenResult:
    """Screen every subject. With a `sink` (for example `ProvenanceLog.append`), a `run_id` and a `clock`, events are written for the run.

    The events carry codes, request keys and content hashes only: no case id, gene, compound name or statement text.
    """
    if sink is not None and (run_id is None or clock is None):
        raise ValueError("a sink needs a run_id and a clock")
    result = ScreenResult(outputs=[])
    stamp = (lambda: format_timestamp(clock())) if clock is not None else (lambda: "")
    if sink is not None:
        sink(
            "stage_started", run_id=run_id, at=stamp(), stage=STAGE_NAME, activity=f"stage:{STAGE_NAME}@{STAGE_VERSION}", detail={"subjects": len(inp.subjects)}
        )
    for index, subject in enumerate(inp.subjects):
        output, calls, readings = _screen_subject(inp, subject, reader, index)
        result.outputs.append(output)
        result.calls.extend(calls)
        result.readings.extend(readings)
        if sink is not None:
            for call in calls:
                detail = {"source": call.key, "status": call.status, "reason_code": call.reason[:60] if call.reason else None}
                sink(
                    "resource_called",
                    run_id=run_id,
                    at=stamp(),
                    stage=STAGE_NAME,
                    activity=f"source:{call.key}",
                    used=[SOURCES[call.key].register_id] if SOURCES[call.key].register_id else [],
                    detail={
                        **{k: v for k, v in detail.items() if v is not None},
                        **({"request_key": call.request_key, "content_hash": call.content_hash} if call.request_key else {}),
                    },
                )
    if sink is not None:
        sink(
            "stage_succeeded",
            run_id=run_id,
            at=stamp(),
            stage=STAGE_NAME,
            activity=f"stage:{STAGE_NAME}@{STAGE_VERSION}",
            output_hash=sha256_hex([o.to_dict() for o in result.outputs]),
            detail={"subjects": len(inp.subjects), "flags": sum(len(o.flags) for o in result.outputs)},
        )
    return result


# ------------------------------------------------------------------------------------------------------------------------------- one subject


def _available_as_of(key: str, reading: SourceReading, as_of: str) -> bool:
    """Could this reading have been read on `as_of`? Per-record dates where the source keeps one version (labels, trials), else the release date."""
    spec = SOURCES[key]
    if spec.history == "row_date":
        return True
    if spec.history == "window":
        window_end = reading.context.get("window_end")
        return isinstance(window_end, str) and rules.is_record_date(window_end) and rules.known_by(window_end, as_of)
    if key in ("fda_label", "ctgov"):
        field_name = "effective_time" if key == "fda_label" else "statusVerifiedDate"
        block = reading.blocks.get("labels" if key == "fda_label" else "studies")
        rows = block if isinstance(block, list) else []
        dates = [r.get(field_name) for r in rows if isinstance(r, dict)]
        return all(isinstance(d, str) and rules.is_record_date(d) and rules.known_by(d, as_of) for d in dates)
    return rules.known_by(reading.released, as_of)


def _gate(key: str, subject: Subject, params: Params, as_of: Optional[str], reader: SourceReader) -> SourceOutcome:
    """Switches first (licence, trials), then the read, then the as-of and zero-row checks."""
    spec = SOURCES[key]
    if key == "chembl" and not params.share_alike_panel:
        return SourceOutcome(key, "NOT_ASSESSED_LICENCE", SHARE_ALIKE_OFF)
    if key == "ctgov" and not params.include_trials:
        return SourceOutcome(key, "NOT_ASSESSABLE", TRIALS_OFF)
    outcome = reader.read(spec, subject, as_of=as_of)
    reading = outcome.reading
    if outcome.status != "ASSESSED" or reading is None:
        return outcome
    if as_of is not None and not _available_as_of(key, reading, as_of):
        return SourceOutcome(key, "NOT_ASSESSABLE", "no_historical_release", reading)
    if spec.scope == "compound" and reading.join == "name_only" and reading.total_rows == 0:
        return SourceOutcome(key, "NOT_ASSESSABLE", NAME_ONLY_ZERO, reading)
    if key == "clingen" and not reading.blocks.get("dosage"):
        return SourceOutcome(key, "NOT_ASSESSABLE", "no_clingen_record", reading)
    return outcome


def _module_plan(subject: Subject, params: Params, as_of: Optional[str], state: dict[str, bool]) -> list[tuple[str, str, Callable[..., M.ModuleResult]]]:
    """(source key, block name for gap messages, call) in the fixed order that ids follow. `state["ot_view"]` is set once the Open Targets view made a flag."""
    if subject.kind == "target":
        plan: list[tuple[str, str, Callable[..., M.ModuleResult]]] = [
            ("ot_target", "geneticConstraint", lambda r: M.constraint(r, params)),
            ("clingen", "dosage", M.dosage),
            ("ot_target", "mousePhenotypes", M.knockout),
        ]
        if as_of is None:  # GTEx stays out of as-of runs until a person records its dates (section 6)
            plan.append(("ot_target", "baselineExpression", lambda r: M.expression(r, params)))
        plan += [
            ("ot_target", "safetyLiabilities", M.safety_rows),
            ("ot_target", "isEssential", M.essentiality),
            ("gwas", "associations", lambda r: M.phewas(r, params, catalogue="GWAS Catalog")),
            ("finngen", "associations", lambda r: M.phewas(r, params, catalogue="FinnGen R12")),
        ]
        return plan
    return [
        ("fda_label", "labels", lambda r: M.label(r, subject)),
        ("drugsfda", "submissions", lambda r: M.submissions(r, as_of)),
        ("ctgov", "studies", M.trials),
        ("ot_drug", "adverseEvents", lambda r: M.faers_open_targets(r, params, subject)),
        ("faers", "reactions", lambda r: M.faers_raw(r, params, subject, beside_open_targets=state["ot_view"])),
        ("chembl", "safety_assays", M.chembl_panel),
    ]


def _screen_subject(inp: S14Input, subject: Subject, reader: SourceReader, index: int) -> tuple[S14Output, list[SourceCall], list[SourceReading]]:
    params, as_of = inp.params, inp.as_of
    order = TARGET_ORDER if subject.kind == "target" else COMPOUND_ORDER
    outcomes = {key: _gate(key, subject, params, as_of, reader) for key in order}
    calls = [
        SourceCall(index, key, o.status, o.reason, o.reading.request_key if o.reading else None, o.reading.content_hash if o.reading else None)
        for key, o in outcomes.items()
    ]

    candidates: list[dict[str, Any]] = []
    panel_rows: list[dict[str, str]] = []
    quarantined = 0
    block_gaps: dict[str, list[str]] = {}
    ot_view_index: Optional[int] = None
    state = {"ot_view": False}
    for key, block, call in _module_plan(subject, params, as_of, state):
        outcome = outcomes[key]
        if outcome.status != "ASSESSED" or outcome.reading is None:
            continue
        try:
            result = call(outcome.reading)
        except ShapeError:
            block_gaps.setdefault(key, []).append(block)
            continue
        if key == "ot_drug" and result.flags:
            ot_view_index = len(candidates)
            state["ot_view"] = True
        candidates.extend(result.flags)
        panel_rows.extend(result.panel_rows)
        quarantined += result.quarantined
    for key, outcome in outcomes.items():
        if outcome.status == "ASSESSED" and outcome.reading is not None:
            for missing in outcome.reading.missing_blocks:
                if missing not in block_gaps.get(key, []):
                    block_gaps.setdefault(key, []).append(missing)

    flags_raw: list[dict[str, Any]] = []
    for number, cand in enumerate(candidates, start=1):
        flags_raw.append({"id": f"F{number:02d}", **cand})
    if ot_view_index is not None:  # the raw-count view names the id of the Open Targets view it is shown beside
        ot_id = flags_raw[ot_view_index]["id"]
        for item in flags_raw:
            item["statement"] = item["statement"].replace(M.OT_VIEW_ID_TOKEN, ot_id)

    kept, not_applicable = rules.split_by_direction(flags_raw, subject.effective_direction)
    flags = [Flag(**item) for item in sorted(kept, key=rules.order_key)]

    coverage = _coverage(subject, params, as_of, outcomes, block_gaps, quarantined)
    assessed = sum(1 for c in coverage if c.status == "ASSESSED")
    by_level: dict[str, int] = {}
    for flag in flags:
        by_level[flag.evidence_level] = by_level.get(flag.evidence_level, 0) + 1
    readings = [o.reading for o in outcomes.values() if o.status == "ASSESSED" and o.reading is not None]

    lost = sum(1 for c in coverage if c.reason == "no_historical_release")
    knowledge = "full" if as_of is None or lost == 0 else ("partial" if assessed > 0 else "not_reproducible")

    share_panel = None
    if params.share_alike_panel and (panel_rows or outcomes.get("chembl", SourceOutcome("chembl", "")).status == "ASSESSED"):
        chembl = outcomes.get("chembl")
        release = chembl.reading.release if chembl and chembl.reading else None
        share_panel = SharedAlikePanel(licence_class="C", excluded_from_verdict=True, licence_label=CHEMBL_LICENCE_LABEL, release=release, rows=panel_rows)

    name = subject.name
    output = S14Output(
        case_id=inp.case_id,
        subject=_subject_out(subject),
        as_of=as_of,
        knowledge_asof=knowledge,
        status="COMPLETED",
        notice=rules.NOTICE,
        direction_note=rules.undetermined_note(name) if subject.kind == "target" and subject.effective_direction == "undetermined" else None,
        summary=Summary(
            n_flags=len(flags),
            by_level=by_level,
            sources_assessed=assessed,
            sources_total=len(coverage),
            headline=rules.headline(len(flags), by_level, assessed, len(coverage), name),
        ),
        flags=flags,
        not_applicable_flags=[NotApplicableFlag(**n) for n in not_applicable],
        coverage=coverage,
        context_panel=_context(subject, flags),
        regulatory_refs=[RegulatoryRef(**REGULATORY_REFS[r]) for r in sorted({f.regulatory_ref for f in flags if f.regulatory_ref})] or None,
        share_alike_panel=share_panel,
        resources=_resources(readings),
        risk_ledger=RiskLedger(stage="S14", guarantee="none", alpha_spent=None),
        handoff=Handoff(s15=HandoffS15(flag_ids=[f.id for f in flags], coverage_gaps=[c.source for c in coverage if c.is_gap])),
    )
    return output, calls, readings


def _subject_out(subject: Subject) -> SubjectOut:
    if subject.kind == "target":
        assert subject.gene is not None
        return SubjectOut(
            kind="target", name=subject.name, gene={"ensembl": subject.gene.ensembl, "symbol": subject.gene.symbol}, direction=subject.effective_direction
        )  # type: ignore[arg-type]
    assert subject.compound is not None
    ident = {"chembl_id": subject.compound.chembl_id} if subject.compound.chembl_id else {}
    return SubjectOut(kind="compound", name=subject.name, compound=ident or None, direction="not_applicable")


def _row_count(outcome: SourceOutcome) -> int:
    assert outcome.reading is not None
    return outcome.reading.total_rows


def _coverage(
    subject: Subject, params: Params, as_of: Optional[str], outcomes: dict[str, SourceOutcome], block_gaps: dict[str, list[str]], quarantined: int
) -> list[Coverage]:
    rows: list[Coverage] = []

    def gap(source: str, status: str, reason: str) -> Coverage:
        return Coverage(source=source, status=status, reason=reason, message=rules.gap_message(source, reason))  # type: ignore[arg-type]

    for key, outcome in outcomes.items():
        spec = SOURCES[key]
        if outcome.status == "ASSESSED" and outcome.reading is not None:
            missing = block_gaps.get(key)
            if missing:
                rows.append(gap(spec.coverage_name, "NOT_ASSESSABLE", "Response fields missing or malformed: " + ", ".join(sorted(missing))))
            else:
                rows.append(Coverage(source=spec.coverage_name, status="ASSESSED", n_rows=_row_count(outcome), pin=outcome.reading.pin))
        else:
            rows.append(gap(spec.coverage_name, outcome.status, outcome.reason))
        if key == "ot_target" and as_of is not None:
            rows.append(gap(GTEX_AS_OF_NAME, "NOT_ASSESSABLE", "no_historical_release"))
    if subject.kind == "compound":
        rows.append(gap(DAILYMED_NAME, "NOT_ASSESSABLE", DAILYMED_REASON))
        rows.extend(gap(name, "NOT_ASSESSABLE", reason) for name, reason in FIXED_GAPS_COMPOUND)
    else:
        rows.extend(gap(name, "NOT_ASSESSABLE", reason) for name, reason in FIXED_GAPS_TARGET)
    if quarantined and not params.share_alike_panel:
        rows.append(gap("Open Targets rows from share-alike sources", "NOT_ASSESSED_LICENCE", SHARE_ALIKE_OFF))
    return rows


def _context(subject: Subject, flags: list[Flag]) -> Optional[list[ContextItem]]:
    """The population-level entry of section 8 is shown beside a target whose flags include constraint or vital-organ exposure."""
    if subject.kind == "target" and any(f.kind in ("lof_constraint", "expression_vital") for f in flags):
        return [ContextItem(**CONTEXT_CONSTRAINED_TARGETS)]
    return None


def _resources(readings: list[SourceReading]) -> list[Resource]:
    seen: dict[tuple[str, str], Resource] = {}
    for reading in readings:
        spec = SOURCES[reading.source_key]
        version = reading.release or reading.pin
        ident = (spec.resource_name, version)
        if ident not in seen:
            seen[ident] = Resource(
                name=spec.resource_name, version=version[:64], released=reading.released, retrieved_utc=reading.retrieved_at, licence_class=spec.licence_class
            )  # type: ignore[arg-type]
    return list(seen.values())


# ------------------------------------------------------------------------------------------------------------------------------- stage envelope


def to_stage_result(inp: S14Input, result: ScreenResult) -> StageResult:
    """Wrap the outputs in the shared stage envelope (payload, not abstention: S14 never abstains) with one pin per distinct resource read.

    The input hash is over the case-free question: subjects, params and as_of, so the same question asked under another case id has the same hash.
    """
    question = {
        "as_of": inp.as_of,
        "params": inp.params.model_dump(mode="json"),
        "subjects": [s.model_dump(mode="json", exclude_none=True) for s in inp.subjects],
    }
    pins: dict[tuple[str, str], PinRef] = {}
    for reading in result.readings:
        spec = SOURCES[reading.source_key]
        version = re.sub(r"[^A-Za-z0-9 ._:+-]", "_", reading.release or reading.pin).lstrip(" ._:+-")[:63] or "unknown"
        ident = (spec.resource_name, version)
        if ident not in pins:
            slug = "".join(ch if ch.isalnum() else "_" for ch in spec.resource_name.lower()).strip("_")
            published = reading.released if len(reading.released) == 10 and rules.is_record_date(reading.released) else None
            pins[ident] = PinRef(
                pin_id=len(pins) + 1,
                resource_id=f"s14_{slug}"[:79],
                version_label=version,
                published_at=published,
                date_quality="release" if published else None,
                sha256=reading.content_hash.split(":")[-1],
            )
    payload = {"outputs": [o.to_dict() for o in result.outputs]}
    canonical_json(payload)  # fail early if the payload is not canonicalisable
    return make_stage_result(STAGE_NAME, STAGE_VERSION, question, DeterminismClass.EXACT, payload=payload, provenance=list(pins.values()))
