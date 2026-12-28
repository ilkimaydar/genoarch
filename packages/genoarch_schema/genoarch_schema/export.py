"""JSON Schema export: one file per contract model, byte-stable, with the cross-field rules listed beside the shape.

The schema is generated from the pydantic models (`model_json_schema(by_alias=True, mode="validation")`) and written as JSON Schema draft
2020-12, which is the dialect pydantic targets. It states the SHAPE: field names, types, enumerations, patterns, ranges, list sizes and
`additionalProperties: false`. Rules that compare fields (a term both present and excluded, a pedigree without the proband, an INV-xx
invariant) cannot be written in a schema, so each such rule's id and wording are listed under `x-genoarch-rules`, and the Python models stay
the validator of record. Known differences between a JSON Schema validator and the models are documented in the README and tested.

Run `python -m genoarch_schema.export [directory]` to write the files (without a directory: the `schemas/` folder of a source checkout) or add
`--check` to compare the files with what the models generate now. Nothing here touches the network or the clock.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional, Union

from pydantic import BaseModel

from .case import CASE_SPEC_RULES, CaseSpec
from .governance import INVARIANTS, GovernanceRecord
from .intake import INTAKE_RULES, CaseIntake, TriageResult
from .phenopacket import PHENOPACKET_RULES, ImportResult
from .runs import RUN_RULES, RunRecord, RunRequest, StageRun
from .stage import STAGE_RULES, Abstention, StageResult

DRAFT = "https://json-schema.org/draft/2020-12/schema"
DEFAULT_DIR = Path(__file__).resolve().parent.parent / "schemas"

# The contract models, one schema file each (`<name>.schema.json`). Sub-models are embedded in `$defs`.
SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "CaseSpec": CaseSpec,
    "CaseIntake": CaseIntake,
    "GovernanceRecord": GovernanceRecord,
    "TriageResult": TriageResult,
    "Abstention": Abstention,
    "StageResult": StageResult,
    "RunRequest": RunRequest,
    "StageRun": StageRun,
    "RunRecord": RunRecord,
    "ImportResult": ImportResult,
}
# Every cross-field rule of the package, by id (the id prefixes are disjoint, which the import-time check below keeps true).
RULE_CATALOGUE: dict[str, str] = {**CASE_SPEC_RULES, **INTAKE_RULES, **INVARIANTS, **STAGE_RULES, **RUN_RULES, **PHENOPACKET_RULES}
_RULE_COUNT = len(CASE_SPEC_RULES) + len(INTAKE_RULES) + len(INVARIANTS) + len(STAGE_RULES) + len(RUN_RULES) + len(PHENOPACKET_RULES)
if len(RULE_CATALOGUE) != _RULE_COUNT:  # pragma: no cover - a build-time guard against two tables sharing an id
    raise ImportError("two rule tables share a rule id")

# The rules a document of each model can break, including the rules of the models it embeds (an Abstention carries ST-01 into every model that
# holds one; a StageRun holds an Abstention and a Denial; a RunRecord holds StageRuns and pins; an ImportResult holds a CaseSpec and a refusal).
_RUN_STAGE_RULES = tuple(r for r in RUN_RULES if r <= "RN-08")
_RUN_RECORD_RULES = (*RUN_RULES, "ST-01", "ST-02")
RULE_IDS: dict[str, tuple[str, ...]] = {
    "CaseSpec": tuple(CASE_SPEC_RULES),
    "CaseIntake": tuple(INTAKE_RULES),
    "GovernanceRecord": tuple(INVARIANTS),
    "Abstention": ("ST-01",),
    "StageResult": tuple(STAGE_RULES),
    "TriageResult": (),
    "RunRequest": (),
    "StageRun": (*_RUN_STAGE_RULES, "ST-01"),
    "RunRecord": _RUN_RECORD_RULES,
    "ImportResult": (*PHENOPACKET_RULES, "ST-01", *CASE_SPEC_RULES),
}


def _close_keyed_objects(node: Any) -> None:
    """Add `additionalProperties: false` to every object that constrains its keys by pattern only.

    Pydantic writes a dictionary with a constrained key type as `patternProperties` alone, which lets a key that matches no pattern through;
    the model rejects such a key, so the schema must too.
    """
    if isinstance(node, dict):
        if "patternProperties" in node and "properties" not in node and "additionalProperties" not in node:
            node["additionalProperties"] = False
        for value in node.values():
            _close_keyed_objects(value)
    elif isinstance(node, list):
        for value in node:
            _close_keyed_objects(value)


def json_schema(name: str) -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of one contract model by name, with `x-genoarch-rules` where the model has cross-field rules."""
    model = SCHEMA_MODELS[name]
    schema: dict[str, Any] = {"$schema": DRAFT, **model.model_json_schema(by_alias=True, mode="validation")}
    _close_keyed_objects(schema)
    if RULE_IDS.get(name):
        schema["x-genoarch-rules"] = {rule_id: RULE_CATALOGUE[rule_id] for rule_id in RULE_IDS[name]}
    return schema


def schema_text(name: str) -> str:
    """The exact text of a schema file: sorted keys, two-space indent, UTF-8, LF line ends and one trailing newline."""
    return json.dumps(json_schema(name), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_json_schemas(directory: Union[Path, str]) -> list[Path]:
    """Write `<ModelName>.schema.json` for every contract model into `directory`, which is created when missing.

    The committed copies are in `packages/genoarch_schema/schemas/` (`DEFAULT_DIR`). Existing files of the same name are replaced; other files are
    left alone. Returns the written paths, sorted by name.
    """
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in sorted(SCHEMA_MODELS):
        path = target / f"{name}.schema.json"
        path.write_text(schema_text(name), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def check_json_schemas(directory: Union[Path, str]) -> list[str]:
    """Names of schema files that are missing from `directory` or differ from what the models generate now (empty when all match)."""
    target = Path(directory)
    stale = []
    for name in sorted(SCHEMA_MODELS):
        path = target / f"{name}.schema.json"
        if not path.exists() or path.read_text(encoding="utf-8") != schema_text(name):
            stale.append(path.name)
    return stale


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command line: `python -m genoarch_schema.export [--check] [directory]`; exit status 1 when `--check` finds a stale file."""
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in args
    rest = [a for a in args if a != "--check"]
    if len(rest) > 1:
        print("usage: python -m genoarch_schema.export [--check] [directory]", file=sys.stderr)
        return 2
    if not rest and not (DEFAULT_DIR.parent / "pyproject.toml").is_file():
        print("this is not a source checkout, so there is no default folder: pass the directory to use", file=sys.stderr)
        return 2
    directory = rest[0] if rest else DEFAULT_DIR
    if check:
        stale = check_json_schemas(directory)
        for name in stale:
            print(f"stale or missing: {name}")
        return 1 if stale else 0
    for path in export_json_schemas(directory):
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
