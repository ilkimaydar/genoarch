"""JSON Schemas, the stage envelope, the cascade record and the golden writer.

`stage_result` wraps an output in `genoarch_schema.StageResult` (payload with its hashes and the resource pins). `cascade_record` builds the stage record that
`genoarch_interop.export_stage_entries` reads, so the one-way cascade check (no exported field more positive than the stage) can be run on it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genoarch_schema import DeterminismClass, PinRef, StageResult, make_stage_result

from .abstain import A10_REASON
from .constants import STAGE_NAME
from .models import S06Input, S06Output, to_jsonable

VERSION = "0.1.0"


def json_schemas() -> dict[str, dict[str, Any]]:
    """The JSON Schema of the input and of the output, with aliases as keys (`_prov`, `from`)."""
    return {"S06Input": S06Input.model_json_schema(by_alias=True), "S06Output": S06Output.model_json_schema(by_alias=True)}


def stage_result(inp: S06Input, out: S06Output) -> StageResult:
    """The stage envelope: payload is the output; one pin per resource stamp that has a release date. The class is `exact` because a seeded run
    repeats byte for byte."""
    pins = []
    for number, stamp in enumerate((s for s in out.resources if s.release_date), start=1):
        pins.append(
            PinRef(pin_id=number, resource_id=f"s06:{stamp.name.lower()}", version_label=stamp.version, published_at=stamp.release_date, date_quality="release")
        )  # type: ignore[arg-type]
    return make_stage_result(STAGE_NAME, VERSION, to_jsonable(inp), DeterminismClass.EXACT, payload=to_jsonable(out), provenance=pins)


def cascade_record(out: S06Output) -> dict[str, Any]:
    """The stage record for `export_stage_entries`: SUCCEEDED, with item-level abstentions (which make the entry partial) and the ledger.

    Free-text `resolves_with` actions are not tokens in the A10 shape, so only the code, the A10 reason and a short detail travel; the converter
    lists the rest as lost.
    """
    items = []
    for verdict in out.verdicts:
        for entry in verdict.abstentions:
            if entry.code in A10_REASON:
                items.append({"reason": A10_REASON[entry.code], "detail": f"{verdict.gene}: {entry.code}", "code": entry.code})
    ledger = {
        "stage": STAGE_NAME,
        "guarantee": out.risk_ledger.guarantee,
        "stratum": out.risk_ledger.stratum,
        "n_cal": out.risk_ledger.n_cal,
        "alpha_spent": out.risk_ledger.alpha_spent,
    }
    return {"stage": STAGE_NAME, "status": "SUCCEEDED", "item_abstentions": items, "ledger": {k: v for k, v in ledger.items() if v is not None}}


def dump_json(obj: Any) -> str:
    """The serialisation of golden files: sorted keys, two-space indent, UTF-8, final newline."""
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_golden(path: Path, out: S06Output) -> None:
    """Write the output as a golden file (byte-stable for identical input, fixtures, tables, clock and seed)."""
    path.write_text(dump_json(to_jsonable(out)), encoding="utf-8")
