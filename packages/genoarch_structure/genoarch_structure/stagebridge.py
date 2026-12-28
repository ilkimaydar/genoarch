"""Composition with `genoarch_schema`: the S10 gate as stage results and denials (research use only).

A10 splits Step 10 into `structure_resolve`, `structure_predict` and `site_detect`; the prediction stage is not built here. The spec says stops
reuse `Abstention.reason` plus a detail code (section 2). Two of the spec's reasons, `licence_forbids` and `insufficient_credits`, are no longer
abstention reasons in `genoarch_schema` (SF6 section 4.1 turned them into denial codes), so they come out as a `Denial`, not an `Abstention`.
`resolves_with` actions reuse the next-evidence kinds as tokens; the closed action list (V04 SG-7) was not read, so that is UNVERIFIED.
"""

from typing import Any, Union

from genoarch_schema import Abstention, AbstentionReason, DeterminismClass, PinRef, ResolveWith, StageResult, make_stage_result
from genoarch_schema.runs import Denial

from .contract import S10Input
from .pipeline import S10Result

STAGE_VERSION = "0.1.0"
REASONS = {
    "below_threshold": AbstentionReason.BELOW_THRESHOLD,
    "no_evidence_found": AbstentionReason.NO_EVIDENCE_FOUND,
    "ambiguous_mapping": AbstentionReason.AMBIGUOUS_MAPPING,
    "input_out_of_domain": AbstentionReason.INPUT_OUT_OF_DOMAIN,
    "sequence_too_long": AbstentionReason.SEQUENCE_TOO_LONG,
}
DENIAL_REASONS = ("licence_forbids", "insufficient_credits")


def _resolves(result: S10Result) -> list[ResolveWith]:
    return [ResolveWith(action=item.kind) for item in result.output.gate.next_evidence]


def _statistic(result: S10Result, alpha: float) -> dict[str, float] | None:
    conf = result.output.structure.confidence if result.output.structure is not None else None
    if conf is None or conf.p is None or conf.p_lower is None:
        return None
    return {"p": float(conf.p), "p_lower": float(conf.p_lower), "one_minus_alpha": float(round(1 - alpha, 12))}


def _detail(result: S10Result) -> str:
    gate = result.output.gate
    where = result.trace.get("subject", "the target")
    return f"{gate.detail_code or gate.reason}: step 10 stopped at the {gate.stopped_at} stage for {where}"


def to_stage_results(result: S10Result, inp: S10Input, pins: list[PinRef], *, key: bytes | None = None) -> dict[str, Union[StageResult, Denial]]:
    """`structure_resolve` and `site_detect` as stage envelopes (payload or abstention) or a `Denial`; both hashes come from `genoarch_schema`."""
    gate = result.output.gate
    stage_input: Any = inp.model_dump(mode="json")
    if not gate.answered and gate.reason in DENIAL_REASONS:
        denial = Denial(code=gate.reason, detail=_detail(result), resolves_with=_resolves(result))
        return {"structure_resolve": denial, "site_detect": denial}
    out: dict[str, Union[StageResult, Denial]] = {}
    if gate.stopped_at == "structure":
        abstain = Abstention(
            reason=REASONS[gate.reason], detail=_detail(result), code=gate.detail_code, statistic=_statistic(result, inp.alpha), resolves_with=_resolves(result)
        )
        out["structure_resolve"] = make_stage_result(
            "structure_resolve", STAGE_VERSION, stage_input, DeterminismClass.EXACT, abstention=abstain, provenance=pins, key=key
        )
        upstream = Abstention(
            reason=AbstentionReason.UPSTREAM_ABSTAINED, detail=f"structure_resolve abstained: {gate.detail_code or gate.reason}", code=gate.detail_code
        )
        out["site_detect"] = make_stage_result("site_detect", STAGE_VERSION, stage_input, DeterminismClass.EXACT, abstention=upstream, provenance=pins, key=key)
        return out
    structure_payload = {
        "structure": result.output.structure.model_dump(mode="json") if result.output.structure else None,
        "provenance": result.output.provenance.model_dump(mode="json"),
    }
    out["structure_resolve"] = make_stage_result(
        "structure_resolve", STAGE_VERSION, stage_input, DeterminismClass.EXACT, payload=structure_payload, provenance=pins, key=key
    )
    if gate.stopped_at == "site":
        abstain = Abstention(reason=REASONS[gate.reason], detail=_detail(result), code=gate.detail_code, resolves_with=_resolves(result))
        out["site_detect"] = make_stage_result("site_detect", STAGE_VERSION, stage_input, DeterminismClass.EXACT, abstention=abstain, provenance=pins, key=key)
    else:
        payload = {"sites": [s.model_dump(mode="json") for s in result.output.sites], "gate": gate.model_dump(mode="json")}
        out["site_detect"] = make_stage_result("site_detect", STAGE_VERSION, stage_input, DeterminismClass.EXACT, payload=payload, provenance=pins, key=key)
    return out
