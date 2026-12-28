"""Composition with the sibling packages: the stage envelope of `genoarch_schema`, the abstention converter of `genoarch_interop`, and provenance events for
`genoarch_prov`.

* `to_abstention_objects` converts every abstention record of an output into IMP01's `Abstention` (or a `Denial` for a licence refusal) through
  `genoarch_interop.convert_to_abstention`. The converter keeps the specification's codes where S04 section 5 states a reason; the codes for which it does
  not are mapped by `S04_CODE_REASONS` below (my picks, UNVERIFIED, passed to the converter as its `code_reasons` argument).
* `to_stage_result` wraps the output as a `StageResult` with the hashes of the input and the output (plain SHA-256, or keyed when the caller passes a key).
* `provenance_events` returns the keyword arguments of the events that `genoarch_prov.ProvenanceLog.append` takes for one run of this stage. It carries
  counts, codes and hashes only, never case content. The caller passes the run id and the time; nothing here reads a clock.
"""

from __future__ import annotations

from typing import Any, Optional

from genoarch_interop import ConversionError, convert_to_abstention
from genoarch_schema import Abstention, DeterminismClass, StageResult, make_stage_result, sha256_hex

STAGE_NAME = (
    "classify"  # S04 section 2 names five stages (names are the specification's own pick); this package runs them as one, under the one that may abstain
)
STAGE_VERSION = "0.1.0"
S04_CODE_REASONS = {
    "PREDICTOR_DISCORDANT": ("evidence_conflict", "S04 section 5 gives no reason; evidence_conflict is the nearest existing one"),
    "ASOF_BEFORE_TABLE": ("input_out_of_domain", "S04 section 7 names the behaviour, not a reason; this package's pick"),
    "ASOF_NO_VERSION": ("input_out_of_domain", "this package's pick"),
    "PREDICTOR_NOT_SUPPLIED": ("no_evidence_found", "this package's pick"),
}


def to_abstention_objects(output: dict[str, Any]) -> list[Any]:
    """IMP01 `Abstention` (or `Denial`) objects for every abstention record of an output, in order. Raises `ConversionError` for a code with no mapping."""
    converted = []
    for record in output["abstentions"]:
        shape = {"code": record["code"], "message": record["message"], "resolves_with": record["resolves_with"]}
        result = convert_to_abstention(shape, stage="S04", code_reasons=S04_CODE_REASONS, allow_inferred=True)
        converted.append(result.abstention if result.abstention is not None else result.denial)
    return converted


def to_stage_result(stage_input: dict[str, Any], output: dict[str, Any], *, key: Optional[bytes] = None) -> Optional[StageResult]:
    """The stage envelope of one run. A run whose verdict is `abstained` is wrapped as an abstention (its first abstention that is not a licence denial);
    `None` when every abstention of such a run is a licence denial, because a denial is a stage state of its own and not an abstention."""
    if output["verdict"] != "abstained":
        return make_stage_result(STAGE_NAME, STAGE_VERSION, stage_input, DeterminismClass.EXACT, payload=output, key=key)
    for item in to_abstention_objects(output):
        if isinstance(item, Abstention):
            return make_stage_result(STAGE_NAME, STAGE_VERSION, stage_input, DeterminismClass.EXACT, abstention=item, key=key)
    return None


def provenance_events(stage_input: dict[str, Any], output: dict[str, Any], *, run_id: str, at: str) -> list[dict[str, Any]]:
    """Two events for one run, as keyword arguments of `ProvenanceLog.append`: `stage_started`, then `stage_succeeded` or `stage_abstained`."""
    codes = sorted({a["code"] for a in output["abstentions"]})
    started = {
        "kind": "stage_started",
        "run_id": run_id,
        "at": at,
        "stage": STAGE_NAME,
        "activity": f"stage:{STAGE_NAME}@{STAGE_VERSION}",
        "params_hash": sha256_hex(stage_input),
    }
    ended = {
        "kind": "stage_abstained" if output["verdict"] == "abstained" else "stage_succeeded",
        "run_id": run_id,
        "at": at,
        "stage": STAGE_NAME,
        "activity": f"stage:{STAGE_NAME}@{STAGE_VERSION}",
        "output_hash": sha256_hex(output),
        "detail": {
            "verdict": output["verdict"],
            "variants": len(output["variants"]),
            "abstention_codes": codes,
            "ruleset": f"{output['ruleset']['id']}@{output['ruleset']['version']}",
        },
    }
    return [started, ended]


__all__ = ["ConversionError", "S04_CODE_REASONS", "STAGE_NAME", "provenance_events", "to_abstention_objects", "to_stage_result"]
