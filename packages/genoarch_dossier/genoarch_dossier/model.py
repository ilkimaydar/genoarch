"""Typed records for the dossier input and the dossier itself, with the strict input loader (rules V01 to V17).

Every text field carries a `kind` in its metadata: "prose" (read by people, so the numbers guard checks it) or "structural" (ids, codes, dates,
labels from a registry). `iter_text` refuses a text field that has neither, so a new field cannot slip past the guards.

Local types of this package and the IMP01 type each stands for (IMP01 writes the canonical schema in `genoarch_schema`; nothing is imported from it):
Step ~ StageResult with StageRun, Gap ~ Abstention (and StageRun.denial), Resolution ~ ResolveWith, Pin ~ PinRef, Run ~ CaseSpec and RunRecord.
"""

from __future__ import annotations

import dataclasses
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterator, Optional, Sequence, Union

from . import constants as C
from .errors import InputError

PROSE = {"kind": "prose"}
STRUCT = {"kind": "structural"}
Number = Union[int, float]
MAX_TEXT = 2000
MAX_ID = 128
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+/-]{0,127}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
SAFE_KEY_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")


@dataclass(frozen=True)
class Resolution:
    """One action that would resolve a gap, as the stage stated it."""

    action: str = field(metadata=PROSE)
    detail: Optional[str] = field(metadata=PROSE)


@dataclass(frozen=True)
class Gap:
    """An abstention, denial, step that did not run, or a stated limit. `statistic` holds the numbers the detail text quotes."""

    stage: str = field(metadata=STRUCT)
    kind: str = field(metadata=STRUCT)
    code: str = field(metadata=STRUCT)
    detail: str = field(metadata=PROSE)
    resolves_with: tuple[Resolution, ...]
    blocked_by: tuple[str, ...] = field(metadata=STRUCT)
    statistic: dict[str, Number] = field(metadata=STRUCT)


@dataclass(frozen=True)
class Row:
    """One evidence row: a value with its source and as-of date."""

    stage: str = field(metadata=STRUCT)
    label: str = field(metadata=PROSE)
    value: Union[int, float, str] = field(metadata=PROSE)
    unit: Optional[str] = field(metadata=STRUCT)
    source: str = field(metadata=STRUCT)
    as_of: str = field(metadata=STRUCT)
    basis: str = field(metadata=STRUCT)
    pin: Optional[str] = field(metadata=STRUCT)
    prov: tuple[str, ...] = field(metadata=STRUCT)
    note: Optional[str] = field(metadata=PROSE)


@dataclass(frozen=True)
class Step:
    """One pipeline step. `upstream_status` is the A10 stage status as received; `status` is the dossier state."""

    stage: str = field(metadata=STRUCT)
    title: str = field(metadata=STRUCT)
    upstream_status: str = field(metadata=STRUCT)
    status: str = field(metadata=STRUCT)
    summary: Optional[str] = field(metadata=PROSE)
    note: Optional[str] = field(metadata=PROSE)
    model_version: Optional[str] = field(metadata=STRUCT)
    guarantee: Optional[str] = field(metadata=STRUCT)
    limits: tuple[str, ...] = field(metadata=PROSE)
    pins: tuple[str, ...] = field(metadata=STRUCT)
    prov: tuple[str, ...] = field(metadata=STRUCT)
    rows: tuple[Row, ...]
    gaps: tuple[Gap, ...]


@dataclass(frozen=True)
class Pin:
    """A resource version pin (A10 section 3.3): which release was read, its dates, licence class and attribution as the registry states it."""

    pin_id: str = field(metadata=STRUCT)
    resource: str = field(metadata=STRUCT)
    version_label: str = field(metadata=STRUCT)
    version_kind: str = field(metadata=STRUCT)
    published_at: str = field(metadata=STRUCT)
    retrieved_at: str = field(metadata=STRUCT)
    licence_class: str = field(metadata=STRUCT)
    attribution: str = field(metadata=STRUCT)
    digest: Optional[str] = field(metadata=STRUCT)


@dataclass(frozen=True)
class Coverage:
    """One gene's coverage state as a source reported it (S17 coverage table)."""

    gene: str = field(metadata=STRUCT)
    state: str = field(metadata=STRUCT)
    source: str = field(metadata=STRUCT)
    as_of: str = field(metadata=STRUCT)
    detail: Optional[str] = field(metadata=PROSE)


@dataclass(frozen=True)
class Review:
    """An investigator's recorded research decision on one candidate variant. `reviewer` is a display label, never an account id."""

    variant_id: str = field(metadata=STRUCT)
    state: str = field(metadata=STRUCT)
    decision: str = field(metadata=STRUCT)
    reason_code: str = field(metadata=STRUCT)
    reviewer: str = field(metadata=STRUCT)
    decided_at: str = field(metadata=STRUCT)


@dataclass(frozen=True)
class Run:
    """Run identity and the two dates (knowledge as of; assembled at). The assembly date is an input, never a clock reading."""

    case_id: str = field(metadata=STRUCT)
    run_id: str = field(metadata=STRUCT)
    knowledge_asof: str = field(metadata=STRUCT)
    assembled_at: str = field(metadata=STRUCT)


@dataclass(frozen=True)
class DossierInput:
    """The validated input: stage results in registry order plus pins, coverage rows and investigator reviews."""

    synthetic: bool
    synthetic_label: Optional[str] = field(metadata=PROSE)
    built_from: tuple[str, ...] = field(metadata=STRUCT)
    run: Run
    pins: tuple[Pin, ...]
    steps: tuple[Step, ...]
    coverage: tuple[Coverage, ...]
    reviews: tuple[Review, ...]


@dataclass(frozen=True)
class Section:
    """A dossier section. `rows` are section-level rows (coverage); stage rows live in `steps`. `gaps` holds the ledger entries."""

    id: str = field(metadata=STRUCT)
    title: str = field(metadata=STRUCT)
    status: str = field(metadata=STRUCT)
    status_note: Optional[str] = field(metadata=PROSE)
    notes: tuple[str, ...] = field(metadata=PROSE)
    limits: tuple[str, ...] = field(metadata=PROSE)
    steps: tuple[Step, ...]
    rows: tuple[Row, ...]
    reviews: tuple[Review, ...]
    gaps: tuple[Gap, ...]


@dataclass(frozen=True)
class Hashes:
    """`input_sha256` hashes the canonical form of the parsed input; `content_sha256` the dossier without this field."""

    input_sha256: str = field(metadata=STRUCT)
    content_sha256: str = field(metadata=STRUCT)


@dataclass(frozen=True)
class Dossier:
    """The research findings dossier: the canonical object every renderer reads."""

    schema: str = field(metadata=STRUCT)
    generator_name: str = field(metadata=STRUCT)
    generator_version: str = field(metadata=STRUCT)
    language: str = field(metadata=STRUCT)
    title: str = field(metadata=STRUCT)
    ruo_notice: str = field(metadata=PROSE)
    ai_use: str = field(metadata=PROSE)
    sharing_note: str = field(metadata=PROSE)
    synthetic: bool
    synthetic_label: Optional[str] = field(metadata=PROSE)
    run: Run
    built_from: tuple[str, ...] = field(metadata=STRUCT)
    hashes: Hashes
    sections: tuple[Section, ...]
    pins: tuple[Pin, ...]


@dataclass(frozen=True)
class TextField:
    """One text value found in a record: where it is, its kind and the text."""

    pointer: str
    kind: str
    text: str


def to_plain(obj: Any) -> Any:
    """Turn records into plain JSON values (dicts, lists, strings, numbers, booleans, None)."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_plain(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, (tuple, list)):
        return [to_plain(item) for item in obj]
    if isinstance(obj, dict):
        return {key: to_plain(value) for key, value in obj.items()}
    return obj


def iter_text(obj: Any, pointer: str = "") -> Iterator[TextField]:
    """Yield every text value of a record tree with its pointer and kind. A text field with no registered kind raises TypeError."""
    for f in dataclasses.fields(obj):
        value = getattr(obj, f.name)
        here = f"{pointer}/{f.name}"
        kind = f.metadata.get("kind")
        if isinstance(value, str):
            if kind is None:
                raise TypeError(f"text field {type(obj).__name__}.{f.name} has no kind")
            yield TextField(here, kind, value)
        elif isinstance(value, (tuple, list)):
            for index, item in enumerate(value):
                if isinstance(item, str):
                    if kind is None:
                        raise TypeError(f"text field {type(obj).__name__}.{f.name} has no kind")
                    yield TextField(f"{here}/{index}", kind, item)
                elif dataclasses.is_dataclass(item):
                    yield from iter_text(item, f"{here}/{index}")
        elif dataclasses.is_dataclass(value):
            yield from iter_text(value, here)


def numeric_leaves(value: Any) -> Iterator[Number]:
    """Yield every int and float (not bool) found anywhere in a parsed JSON value."""
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from numeric_leaves(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from numeric_leaves(item)


def date_strings(value: Any) -> Iterator[str]:
    """Yield every string in a parsed JSON value that is a full ISO date."""
    if isinstance(value, str):
        if DATE_RE.fullmatch(value):
            yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from date_strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from date_strings(item)


# ---------------------------------------------------------------------------------------------------------------------------- the loader
def safe_segment(key: Any) -> str:
    """Return a key for use in a pointer, or a placeholder when the key is long or could itself be personal data."""
    return key if isinstance(key, str) and SAFE_KEY_RE.fullmatch(key) else "<key>"


def _fail(rule: str, pointer: str, message: str) -> None:
    raise InputError(rule, pointer, message)


def _object(value: Any, pointer: str, required: Sequence[str], optional: Sequence[str] = ()) -> dict:
    if not isinstance(value, dict):
        _fail("V01", pointer, "expected an object")
    for key in value:
        if key not in required and key not in optional:
            _fail("V02", f"{pointer}/{safe_segment(key)}", "unknown field")
    for key in required:
        if key not in value:
            _fail("V03", pointer, f"missing field '{key}'")
    return value


def _list(value: Any, pointer: str) -> list:
    if not isinstance(value, list):
        _fail("V01", pointer, "expected a list")
    return value


def _text(value: Any, pointer: str, maximum: int = MAX_TEXT) -> str:
    if not isinstance(value, str):
        _fail("V01", pointer, "expected a string")
    if not value.strip():
        _fail("V11", pointer, "the text is empty")
    if len(value) > maximum:
        _fail("V11", pointer, "the text is too long")
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs") for ch in value):
        _fail("V11", pointer, "the text holds a control, format or surrogate character")
    return value


def _opt_text(obj: dict, key: str, pointer: str) -> Optional[str]:
    return _text(obj[key], f"{pointer}/{key}") if obj.get(key) is not None else None


def _ident(value: Any, pointer: str) -> str:
    text = _text(value, pointer, MAX_ID)
    if not ID_RE.fullmatch(text):
        _fail("V11", pointer, "the identifier has characters outside letters, digits and _ . : + / -")
    return text


def _date(value: Any, pointer: str) -> str:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        _fail("V06", pointer, "expected an ISO date, YYYY-MM-DD")
    try:
        date.fromisoformat(value)
    except ValueError:
        _fail("V06", pointer, "not a real calendar date")
    return value


def _number(value: Any, pointer: str) -> Number:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail("V07", pointer, "expected a number (a boolean is not a number)")
    if isinstance(value, float) and not math.isfinite(value):
        _fail("V07", pointer, "the number is not finite")
    return value


def _enum(value: Any, pointer: str, allowed: Sequence[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        _fail("V17", pointer, f"expected one of {', '.join(allowed)}")
    return value


def _idents(obj: dict, key: str, pointer: str) -> tuple[str, ...]:
    items = _list(obj.get(key, []), f"{pointer}/{key}")
    return tuple(_ident(item, f"{pointer}/{key}/{index}") for index, item in enumerate(items))


def _texts(obj: dict, key: str, pointer: str) -> tuple[str, ...]:
    items = _list(obj.get(key, []), f"{pointer}/{key}")
    return tuple(_text(item, f"{pointer}/{key}/{index}") for index, item in enumerate(items))


def _parse_resolution(raw: Any, pointer: str) -> Resolution:
    obj = _object(raw, pointer, ("action",), ("detail",))
    return Resolution(_text(obj["action"], f"{pointer}/action"), _opt_text(obj, "detail", pointer))


def _parse_gap(raw: Any, pointer: str, stage: str) -> Gap:
    obj = _object(raw, pointer, ("kind", "code", "detail"), ("resolves_with", "blocked_by", "statistic"))
    kind = _enum(obj["kind"], f"{pointer}/kind", C.GAP_KINDS)
    resolves = tuple(
        _parse_resolution(item, f"{pointer}/resolves_with/{i}") for i, item in enumerate(_list(obj.get("resolves_with", []), f"{pointer}/resolves_with"))
    )
    blocked = _idents(obj, "blocked_by", pointer)
    for index, other in enumerate(blocked):
        if other not in C.STAGE_IDS or other == stage:
            _fail("V04", f"{pointer}/blocked_by/{index}", "blocked_by names a registry stage other than this one")
    if blocked and kind != "not_run":
        _fail("V05", f"{pointer}/blocked_by", "only a not_run gap can name the steps that block it")
    statistic_raw = obj.get("statistic", {})
    if not isinstance(statistic_raw, dict):
        _fail("V01", f"{pointer}/statistic", "expected an object of numbers")
    statistic = {
        _ident(key, f"{pointer}/statistic/{safe_segment(key)}"): _number(value, f"{pointer}/statistic/{safe_segment(key)}")
        for key, value in statistic_raw.items()
    }
    return Gap(stage, kind, _ident(obj["code"], f"{pointer}/code"), _text(obj["detail"], f"{pointer}/detail"), resolves, blocked, statistic)


def _parse_row(raw: Any, pointer: str, stage: str) -> Row:
    obj = _object(raw, pointer, ("label", "value", "source", "as_of", "basis"), ("unit", "pin", "prov", "note"))
    value = obj["value"]
    value = _text(value, f"{pointer}/value") if isinstance(value, str) else _number(value, f"{pointer}/value")
    pin = _ident(obj["pin"], f"{pointer}/pin") if obj.get("pin") is not None else None
    unit = _text(obj["unit"], f"{pointer}/unit", MAX_ID) if obj.get("unit") is not None else None
    return Row(
        stage,
        _text(obj["label"], f"{pointer}/label"),
        value,
        unit,
        _text(obj["source"], f"{pointer}/source", MAX_ID),
        _date(obj["as_of"], f"{pointer}/as_of"),
        _enum(obj["basis"], f"{pointer}/basis", C.MEASURE_LABELS),
        pin,
        _idents(obj, "prov", pointer),
        _opt_text(obj, "note", pointer),
    )


def _parse_step(raw: Any, pointer: str) -> Step:
    obj = _object(raw, pointer, ("stage", "status"), ("summary", "rows", "gaps", "limits", "model_version", "guarantee", "pins", "prov"))
    stage = _enum(obj["stage"], f"{pointer}/stage", C.STAGE_IDS)
    upstream = _enum(obj["status"], f"{pointer}/status", tuple(C.UPSTREAM_STATUS))
    status = C.UPSTREAM_STATUS[upstream]
    rows = tuple(_parse_row(item, f"{pointer}/rows/{i}", stage) for i, item in enumerate(_list(obj.get("rows", []), f"{pointer}/rows")))
    gaps = tuple(_parse_gap(item, f"{pointer}/gaps/{i}", stage) for i, item in enumerate(_list(obj.get("gaps", []), f"{pointer}/gaps")))
    summary = _opt_text(obj, "summary", pointer)
    version = _text(obj["model_version"], f"{pointer}/model_version", MAX_ID) if obj.get("model_version") is not None else None
    guarantee = _ident(obj["guarantee"], f"{pointer}/guarantee") if obj.get("guarantee") is not None else None
    allowed_kinds = {C.REPORTED: ("abstention", "limit"), C.ABSTAINED: ("abstention", "limit"), C.DENIED: ("denial", "limit"), C.NOT_RUN: ("not_run", "limit")}[
        status
    ]
    required_kind = {C.ABSTAINED: "abstention", C.DENIED: "denial", C.NOT_RUN: "not_run"}.get(status)
    for index, gap in enumerate(gaps):
        if gap.kind not in allowed_kinds:
            _fail("V05", f"{pointer}/gaps/{index}/kind", f"a step with status {upstream} cannot carry a {gap.kind} gap")
    if required_kind and not any(gap.kind == required_kind for gap in gaps):
        _fail("V05", f"{pointer}/gaps", f"a step with status {upstream} needs a {required_kind} gap that says why")
    if status != C.REPORTED and (rows or summary is not None):
        _fail("V13", pointer, "a step that is not REPORTED shows no evidence rows and no summary; nothing is filled in for it")
    note = C.STEP_NOTES.get(upstream)
    return Step(
        stage,
        C.STAGE_TITLES[stage],
        upstream,
        status,
        summary,
        note,
        version,
        guarantee,
        _texts(obj, "limits", pointer),
        _idents(obj, "pins", pointer),
        _idents(obj, "prov", pointer),
        rows,
        gaps,
    )


def _parse_pin(raw: Any, pointer: str) -> Pin:
    obj = _object(
        raw, pointer, ("pin_id", "resource", "version_label", "version_kind", "published_at", "retrieved_at", "licence_class", "attribution"), ("digest",)
    )
    digest = _text(obj["digest"], f"{pointer}/digest", MAX_ID) if obj.get("digest") is not None else None
    return Pin(
        _ident(obj["pin_id"], f"{pointer}/pin_id"),
        _text(obj["resource"], f"{pointer}/resource", MAX_ID),
        _text(obj["version_label"], f"{pointer}/version_label", MAX_ID),
        _enum(obj["version_kind"], f"{pointer}/version_kind", C.VERSION_KINDS),
        _date(obj["published_at"], f"{pointer}/published_at"),
        _date(obj["retrieved_at"], f"{pointer}/retrieved_at"),
        _enum(obj["licence_class"], f"{pointer}/licence_class", C.LICENCE_CLASSES),
        _text(obj["attribution"], f"{pointer}/attribution"),
        digest,
    )


def _parse_coverage(raw: Any, pointer: str) -> Coverage:
    obj = _object(raw, pointer, ("gene", "state", "source", "as_of"), ("detail",))
    state = _enum(obj["state"], f"{pointer}/state", C.COVERAGE_STATES)
    detail = _opt_text(obj, "detail", pointer)
    if state in ("assessed_with_gaps", "not_assessed") and detail is None:
        _fail("V03", pointer, f"a coverage row in state {state} needs a detail that says what the gap is")
    return Coverage(
        _ident(obj["gene"], f"{pointer}/gene"), state, _text(obj["source"], f"{pointer}/source", MAX_ID), _date(obj["as_of"], f"{pointer}/as_of"), detail
    )


def _parse_review(raw: Any, pointer: str) -> Review:
    obj = _object(raw, pointer, ("variant_id", "state", "decision", "reason_code", "reviewer", "decided_at"))
    return Review(
        _ident(obj["variant_id"], f"{pointer}/variant_id"),
        _enum(obj["state"], f"{pointer}/state", C.REVIEW_STATES),
        _enum(obj["decision"], f"{pointer}/decision", C.REVIEW_DECISIONS),
        _enum(obj["reason_code"], f"{pointer}/reason_code", C.REASON_CODES),
        _text(obj["reviewer"], f"{pointer}/reviewer", MAX_ID),
        _date(obj["decided_at"], f"{pointer}/decided_at"),
    )


def parse_input(raw: Any) -> DossierInput:
    """Validate a parsed JSON value against schema genoarch.dossier.input/1 and return the typed input. Raises InputError with a rule id."""
    top = _object(raw, "", ("schema", "synthetic", "run", "pins", "steps"), ("synthetic_label", "built_from", "coverage", "reviews"))
    if top["schema"] != C.INPUT_SCHEMA:
        _fail("V01", "/schema", f"the schema id must be {C.INPUT_SCHEMA}")
    if not isinstance(top["synthetic"], bool):
        _fail("V01", "/synthetic", "expected true or false")
    label = _opt_text(top, "synthetic_label", "")
    if top["synthetic"] and label is None:
        _fail("V14", "/synthetic_label", "a synthetic input needs a label that says so")
    run_obj = _object(top["run"], "/run", ("case_id", "run_id", "knowledge_asof", "assembled_at"))
    run = Run(
        _ident(run_obj["case_id"], "/run/case_id"),
        _ident(run_obj["run_id"], "/run/run_id"),
        _date(run_obj["knowledge_asof"], "/run/knowledge_asof"),
        _date(run_obj["assembled_at"], "/run/assembled_at"),
    )
    if run.knowledge_asof > run.assembled_at:
        _fail("V08", "/run/knowledge_asof", "the knowledge as-of date is later than the assembly date")
    pins = tuple(_parse_pin(item, f"/pins/{i}") for i, item in enumerate(_list(top["pins"], "/pins")))
    ids = [pin.pin_id for pin in pins]
    if len(set(ids)) != len(ids):
        _fail("V09", "/pins", "pin ids are not unique")
    by_pin = {pin.pin_id: pin for pin in pins}
    for index, pin in enumerate(pins):
        if pin.published_at > run.knowledge_asof:
            _fail("V08", f"/pins/{index}/published_at", "the pin is dated after the knowledge as-of date")
        if pin.retrieved_at > run.assembled_at:
            _fail("V08", f"/pins/{index}/retrieved_at", "the pin was retrieved after the assembly date")
    steps = tuple(_parse_step(item, f"/steps/{i}") for i, item in enumerate(_list(top["steps"], "/steps")))
    seen = [step.stage for step in steps]
    for stage in C.STAGE_IDS:
        if seen.count(stage) != 1:
            _fail(
                "V04",
                "/steps",
                f"stage {stage} has {seen.count(stage)} result records, expected one; a step that did not run still sends a record that says so",
            )
    steps = tuple(sorted(steps, key=lambda step: C.STAGE_IDS.index(step.stage)))
    for step in steps:
        index = seen.index(step.stage)
        for pin_id in step.pins:
            if pin_id not in by_pin:
                _fail("V09", f"/steps/{index}/pins", "the step cites a pin that is not in the pin table")
        for row_index, row in enumerate(step.rows):
            where = f"/steps/{index}/rows/{row_index}"
            if row.pin is not None and row.pin not in by_pin:
                _fail("V09", f"{where}/pin", "the row cites a pin that is not in the pin table")
            if row.pin is not None and by_pin[row.pin].licence_class in C.WITHHELD_LICENCE_CLASSES:
                _fail("V12", f"{where}/pin", "a resource of licence class D or U may not back content; list it in the pin table only")
            if row.as_of > run.knowledge_asof:
                _fail("V08", f"{where}/as_of", "the row is dated after the knowledge as-of date")
            if row.basis in ("calibrated_stratum", "calibrated_marginal") and step.guarantee not in C.CALIBRATING_GUARANTEES:
                _fail("V10", f"{where}/basis", "a calibrated label needs a stage guarantee of stratum, marginal, class_conditional or gate")
    coverage = tuple(_parse_coverage(item, f"/coverage/{i}") for i, item in enumerate(_list(top.get("coverage", []), "/coverage")))
    if coverage and next(step for step in steps if step.stage == "S02").status != C.REPORTED:
        _fail("V15", "/coverage", "coverage rows need a REPORTED S02 step; coverage cannot be known when the variant step did not report")
    genes = [row.gene for row in coverage]
    if len(set(genes)) != len(genes):
        _fail("V15", "/coverage", "a gene appears in more than one coverage row")
    for index, row in enumerate(coverage):
        if row.as_of > run.knowledge_asof:
            _fail("V08", f"/coverage/{index}/as_of", "the coverage row is dated after the knowledge as-of date")
    reviews = tuple(_parse_review(item, f"/reviews/{i}") for i, item in enumerate(_list(top.get("reviews", []), "/reviews")))
    variants = [row.variant_id for row in reviews]
    if len(set(variants)) != len(variants):
        _fail("V16", "/reviews", "a variant appears in more than one review row")
    for index, row in enumerate(reviews):
        if row.decided_at > run.assembled_at:
            _fail("V16", f"/reviews/{index}/decided_at", "the decision is dated after the assembly date")
    built_from = _texts(top, "built_from", "")
    return DossierInput(
        top["synthetic"],
        label,
        built_from,
        run,
        tuple(sorted(pins, key=lambda pin: pin.pin_id)),
        steps,
        tuple(sorted(coverage, key=lambda row: row.gene)),
        tuple(sorted(reviews, key=lambda row: row.variant_id)),
    )
