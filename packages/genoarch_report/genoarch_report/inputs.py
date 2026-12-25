"""Reading and checking the input: stage payload views (integration shims) and the input refusals (`INPUT`, `ASOF`).

A refusal names a stage or a pointer and the rule; it never repeats a value from a free-text field. The checks follow `check_inputs` of the S17
reference assembler: one record per stage, no stage hiding a status, pins that exist and are dated on or before the as-of date, S05 and S08 agreeing
about the cascade, and an explicit rank link from every S07 candidate to the S05 list (S17 section 4.2 and section 7).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Optional

from genoarch_interop import is_canonical_key
from pydantic import BaseModel, ValidationError

from .constants import PROFILES
from .errors import Refusal, refusal
from .hashing import sha_obj
from .lint import is_forbidden_key
from .model import Envelope, S04Payload, S05Payload, S06Payload, S07Payload, S08Payload, S17Input


@dataclass(frozen=True)
class Views:
    """The stage records of one run in profile order, with the payload views S17 reads (integration shims)."""

    by: Mapping[str, Envelope]
    s04: S04Payload
    s05: S05Payload
    s06: S06Payload
    s07: S07Payload
    s08: S08Payload


def parse_date(text: str) -> Optional[date]:
    """The calendar date at the start of an ISO date or timestamp, or None when it is not one."""
    try:
        return date.fromisoformat(text[:10])
    except (TypeError, ValueError):
        return None


def stage_map(inp: S17Input) -> dict[str, Envelope]:
    """Envelopes keyed by stage in profile order, so the report does not depend on the order the runner sent them. Stages outside the profile are left out."""
    got = {e.stage: e for e in inp.envelopes}
    return {stage: got[stage] for stage in PROFILES[inp.profile] if stage in got}


def error_pointers(error: ValidationError) -> list[str]:
    """JSON pointers of the failed fields of a pydantic error (locations only, never the input values)."""
    return ["/" + "/".join(str(part) for part in item["loc"]) for item in error.errors()]


def _input_refusal(pointer: str) -> Refusal:
    """A contract failure inside a sign-off record is a `SIGNOFF` refusal (a service session, a non-person reviewer or a free-text reason, S17 section 5); any
    other field is `INPUT`. The message names the field and never repeats the value."""
    if pointer.startswith("/signoffs/"):
        return refusal("SIGNOFF", "a sign-off record does not fit the S17 contract (field " + pointer + ").", pointer)
    return refusal("INPUT", "the input does not fit the S17 contract (field " + pointer + ").", pointer)


def validate_input(raw: Any) -> tuple[Optional[S17Input], list[Refusal]]:
    """Validate a parsed input dictionary against the contract. A failure names the fields and never repeats their values."""
    if isinstance(raw, S17Input):
        return raw, []
    if not isinstance(raw, Mapping):
        return None, [refusal("INPUT", "the input is not a JSON object.")]
    cleaned = {key: value for key, value in raw.items() if not str(key).startswith("_")}  # `_label` and other underscore keys are notes, not data
    try:
        return S17Input.model_validate(cleaned), []
    except ValidationError as error:
        return None, [_input_refusal(ptr) for ptr in error_pointers(error)[:20]]


VIEWED_STAGES = ("S04", "S05", "S06", "S07", "S08")  # the stages whose payload S17 reads through a view that ignores keys it does not use


def forbidden_keys_in(payload: Any) -> list[str]:
    """The forbidden keys (S17 section 2), as the lower-case words of the closed list, found anywhere inside a payload. Never a caller's own key text."""
    found: set[str] = set()
    seen: set[int] = set()  # a payload that contains itself must end the walk, not feed it forever
    pending = [payload]
    while pending:
        node = pending.pop()
        if not isinstance(node, (Mapping, list, tuple)) or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, Mapping):
            found.update(key.lower() for key in node if isinstance(key, str) and is_forbidden_key(key))
            pending.extend(node.values())
        else:
            pending.extend(node)
    return sorted(found)


def parse_views(by: Mapping[str, Envelope]) -> tuple[Optional[Views], list[Refusal]]:
    """Read each stage payload through its view. A payload that does not have the shape S17 reads is refused, not guessed. A forbidden key anywhere inside a
    viewed payload is refused first, because the views drop keys they do not use and would hide it (VER14-F22)."""
    found: dict[str, BaseModel] = {}
    problems: list[Refusal] = [
        refusal(
            "FORBIDDEN",
            f"stage {stage} sent a payload with the key {word}. This report states no diagnosis, dose, eligibility or recommendation, "
            "so the payload is refused.",
            f"{stage}/payload",
        )
        for stage in VIEWED_STAGES
        if stage in by
        for word in forbidden_keys_in(by[stage].payload)
    ]
    if problems:
        return None, problems
    for stage, view in (("S04", S04Payload), ("S05", S05Payload), ("S06", S06Payload), ("S07", S07Payload), ("S08", S08Payload)):
        try:
            found[stage] = view.model_validate(by[stage].payload)
        except ValidationError as error:
            problems.extend(
                refusal("INPUT", f"stage {stage} sent a payload that does not have the shape this report reads.", f"{stage}/payload{p}")
                for p in error_pointers(error)[:5]
            )
    if problems:
        return None, problems
    return Views(by, found["S04"], found["S05"], found["S06"], found["S07"], found["S08"]), []  # type: ignore[arg-type]


def check_inputs(inp: S17Input, raw: Optional[Mapping[str, Any]] = None) -> list[Refusal]:
    """The input refusals. `raw` is the parsed input as received, used only to check each stage's `output_hash` against the bytes it was computed over."""
    out: list[Refusal] = []
    stages = PROFILES[inp.profile]
    seen = [e.stage for e in inp.envelopes]
    for stage in stages:
        if seen.count(stage) != 1:
            out.append(
                refusal(
                    "INPUT",
                    f"stage {stage} has {seen.count(stage)} result records, expected one. A stage that did not run must still send a result record "
                    "that says so.",
                    stage,
                )
            )
    for stage in sorted(set(seen) - set(stages)):
        out.append(refusal("INPUT", f"stage {stage} is not part of the profile {inp.profile}.", stage))
    if raw is not None:
        for i, env_raw in enumerate(raw.get("envelopes", [])):
            if isinstance(env_raw, Mapping) and env_raw.get("output_hash") is not None:
                if env_raw["output_hash"] != sha_obj({k: v for k, v in env_raw.items() if k != "output_hash"}):
                    out.append(refusal("INPUT", f"stage {env_raw.get('stage')} output hash does not match its content.", f"envelopes/{i}"))
    pins = {}
    for p in inp.pins:
        if p.pin_id in pins:
            out.append(refusal("INPUT", f"pin {p.pin_id} appears twice in the pin table.", f"pins/{p.pin_id}"))
        pins[p.pin_id] = p
    if out:
        return out
    asof, assembled = parse_date(inp.knowledge_asof), parse_date(inp.assembled_at)
    if asof is None or assembled is None:
        return [refusal("INPUT", "the as-of date or the assembly date is not a calendar date.")]
    if asof > assembled:
        out.append(refusal("ASOF", "the as-of date is later than the assembly date."))
    for env in inp.envelopes:
        for pid in env.pins:
            if pid not in pins:
                out.append(refusal("INPUT", f"stage {env.stage} cites pin {pid}, which is not in the pin table.", env.stage))
    for p in pins.values():
        published = parse_date(p.published_at)
        if p.date_quality != "exact" or published is None or published > asof:
            out.append(
                refusal("ASOF", f"pin {p.pin_id} ({p.resource}) is dated after the as-of date {inp.knowledge_asof} or has no exact date.", f"pins/{p.pin_id}")
            )
    genes = [r.gene for r in inp.coverage.rows]
    for gene in sorted({g for g in genes if genes.count(g) > 1}):
        out.append(refusal("INPUT", f"coverage has two rows for gene {gene}; one state per gene.", "coverage/rows"))
    if out:
        return out
    by = stage_map(inp)
    views, problems = parse_views(by)
    if views is None:
        return problems
    out.extend(_check_stage_agreement(views))
    return out


def _check_stage_agreement(views: Views) -> list[Refusal]:
    out: list[Refusal] = []
    s05, s08 = views.by["S05"], views.s08
    gate = views.s05.gate
    if gate is None and s05.status in ("SUCCEEDED", "ABSTAINED"):
        out.append(refusal("INPUT", "S05 reports no gate.", "S05/payload"))
    elif gate is not None:
        if (s05.status == "SUCCEEDED") != gate.answered:
            out.append(refusal("INPUT", "S05 status and gate disagree.", "S05/payload/gate"))
        if s08.cascade_status is not None and (s08.cascade_status == "ANSWERED") != gate.answered:
            out.append(refusal("INPUT", "S05 and S08 disagree about the cascade status.", "S08/payload/cascade_status"))
        if gate.answered and not views.s05.hypotheses:
            out.append(refusal("INPUT", "S05 answered but lists no hypothesis.", "S05/payload/hypotheses"))
        if gate.answered and gate.confidence < gate.threshold:  # S05 section 5: answer only if the top posterior reaches tau (VER14-F09)
            message = "S05 reports answered, but its own confidence is below its own threshold; the gate record contradicts itself."
            out.append(refusal("INPUT", message, "S05/payload/gate"))
    ranks = [h.rank for h in views.s05.hypotheses]
    if len(set(ranks)) != len(ranks) or any(r < 1 for r in ranks):
        out.append(refusal("INPUT", "S05 hypothesis ranks must be distinct positive integers.", "S05/payload/hypotheses"))
    for i, cand in enumerate(views.s07.candidates):
        if cand.rank is None:
            out.append(refusal("INPUT", f"S07 candidate {cand.id} has no rank link to the S05 hypothesis list.", f"S07/payload/candidates/{i}"))
    ids = [v.id for v in views.s04.variants]
    for i, vid in enumerate(ids):
        if not is_canonical_key(vid):
            out.append(refusal("INPUT", "an S04 variant id is not a canonical chrom-pos-ref-alt key.", f"S04/payload/variants/{i}"))
    if len(set(ids)) != len(ids):
        out.append(refusal("INPUT", "S04 lists one variant id twice.", "S04/payload/variants"))
    return out
