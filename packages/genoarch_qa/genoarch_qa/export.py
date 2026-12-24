"""JSON Schema export for the QA contracts, with the rule ids that the schema cannot express listed beside each schema (`x-genoarch-rules`).

`python -m genoarch_qa.export --write` rewrites `genoarch_qa/schemas/*.schema.json`; `--check` fails when a committed schema differs from the models.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .models import GC_RULES, GV_RULES, LK_RULES, QA_RULES, GateVerdict, GateVerdictFile, GoldenCase, GoldenManifest, LeakageRecord, LeakageRecordFile
from .notes import NumbersRegister
from .registry import REG_RULES, RegistryFile

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
DRAFT = "https://json-schema.org/draft/2020-12/schema"

MODELS: dict[str, tuple[type[BaseModel], dict[str, str]]] = {
    "golden_case": (GoldenCase, {k: v for k, v in GC_RULES.items() if k != "GC-10"}),
    "golden_manifest": (GoldenManifest, GC_RULES),
    "gate_verdict": (GateVerdict, GV_RULES),
    "gate_verdict_file": (GateVerdictFile, GV_RULES),
    "leakage_record": (LeakageRecord, LK_RULES),
    "leakage_record_file": (LeakageRecordFile, LK_RULES),
    "criteria_registry": (RegistryFile, REG_RULES),
    "numbers_register": (NumbersRegister, {}),
}


def build_schemas() -> dict[str, dict[str, Any]]:
    """name -> JSON Schema (draft 2020-12), keyed by wire names (aliases such as `class` and `_label`)."""
    out: dict[str, dict[str, Any]] = {}
    for name, (model, rule_ids) in MODELS.items():
        schema = model.model_json_schema(by_alias=True, mode="validation")
        schema["$schema"] = DRAFT
        schema["x-genoarch-rules"] = {rid: QA_RULES.get(rid) or rule_ids[rid] for rid in sorted(rule_ids)}
        out[name] = schema
    return out


def render(schema: dict[str, Any]) -> str:
    """The committed text of one schema: sorted keys, two-space indent, trailing newline."""
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    """`--write` writes the schemas; `--check` (default) compares them with the committed files."""
    schemas = build_schemas()
    if "--write" in argv:
        SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
        for name, schema in schemas.items():
            (SCHEMA_DIR / f"{name}.schema.json").write_text(render(schema), encoding="utf-8")
        print(f"wrote {len(schemas)} schemas to {SCHEMA_DIR}")
        return 0
    stale = []
    for name, schema in schemas.items():
        path = SCHEMA_DIR / f"{name}.schema.json"
        if not path.is_file() or path.read_text(encoding="utf-8") != render(schema):
            stale.append(name)
    print("schemas are current" if not stale else "schemas differ from the models: " + ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
