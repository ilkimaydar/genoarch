"""Provenance and stage envelope for S21 (composes `genoarch_schema` and `genoarch_prov`; never edits them).

`to_stage_result` wraps a node's outputs in the stage envelope (payload XOR abstention, input and output hashes, resource pins). The input hash is
taken over the input
without its case id, so the same question asked in another case has the same hash and the case id is never part of a stored hash. `append_events`
writes the node's
events to a hash-chained `ProvenanceLog`: one `resource_called` per resource used, then `stage_succeeded` or `stage_abstained` with the output hash.
"""

from __future__ import annotations

from typing import Any, Sequence, Union

from genoarch_prov import ProvenanceLog
from genoarch_schema import Abstention, DeterminismClass, PinRef, ResolveWith, StageResult, canonical_json, make_stage_result, sha256_hex

from ._version import __version__
from .models import LandscapeInput, LandscapeOutput, PopulationInput, PopulationOutput
from .vocab import NODE_LANDSCAPE, NODE_POPULATION, RESOURCE_ORDER

Output = Union[LandscapeOutput, PopulationOutput]
_ACTION_TOKENS = {"ambiguous_mapping": "choose_identifier", "input_out_of_domain": "supply_identifier"}


def question_view(inp: Union[LandscapeInput, PopulationInput]) -> dict[str, Any]:
    """The input without its case id, and without local variants for node 2 (their ids never enter a hash)."""
    plain = inp.model_dump(mode="json", exclude_none=True)
    plain.pop("case_id", None)
    for target in plain.get("targets", []):
        target.pop("variants", None)
    return plain


def pins_of(outputs: Sequence[Output]) -> list[PinRef]:
    """One pin per resource used in any output, numbered in the canonical resource order. A full-date release becomes `published_at`; a month does not."""
    seen: dict[str, Any] = {}
    for output in outputs:
        for resource in output.resources:
            seen.setdefault(resource.name, resource)
    pins = []
    for number, name in enumerate((n for n in RESOURCE_ORDER if n in seen), start=1):
        resource = seen[name]
        pins.append(
            PinRef(
                pin_id=number,
                resource_id=name,
                version_label=resource.version,
                published_at=resource.released if resource.released and len(resource.released) == 10 else None,
            )
        )
    return pins


def to_stage_result(inp: Union[LandscapeInput, PopulationInput], outputs: Sequence[Output]) -> StageResult:
    """The stage envelope of one node run. Every candidate abstaining makes the node abstain; otherwise the outputs, abstentions included, are the payload."""
    node = NODE_LANDSCAPE if isinstance(inp, LandscapeInput) else NODE_POPULATION
    view = question_view(inp)
    if outputs and all(o.status == "ABSTAINED" for o in outputs):
        first = outputs[0].abstentions[0]  # type: ignore[union-attr]
        abstention = Abstention(
            reason=first.reason,
            detail="No candidate disease could be fixed to one identifier.",
            code=first.code,
            resolves_with=[ResolveWith(action=_ACTION_TOKENS.get(first.reason, "supply_identifier"))],
        )
        return make_stage_result(node, __version__, view, DeterminismClass.EXACT, abstention=abstention, provenance=pins_of(outputs))
    payload = {"node": node, "outputs": [o.to_plain() for o in outputs]}
    return make_stage_result(node, __version__, view, DeterminismClass.EXACT, payload=payload, provenance=pins_of(outputs))


def append_events(log: ProvenanceLog, outputs: Sequence[Output], *, run_id: str, at: str, node: str) -> list[dict[str, Any]]:
    """Append the node's events. `at` is passed in (the log reads no clock); the output hash is the SHA-256 of the canonical payload."""
    written = []
    for pin in pins_of(outputs):
        written.append(log.append("resource_called", run_id=run_id, at=at, stage=node, detail={"resource": pin.resource_id, "version": pin.version_label}))
    payload = [o.to_plain() for o in outputs]
    digest = sha256_hex(payload)
    abstained = bool(outputs) and all(o.status == "ABSTAINED" for o in outputs)
    kind = "stage_abstained" if abstained else "stage_succeeded"
    written.append(
        log.append(
            kind, run_id=run_id, at=at, stage=node, output_hash=digest, detail={"n_outputs": len(outputs), "canonical_bytes": len(canonical_json(payload))}
        )
    )
    return written
