"""JSON Schema export for the two contract models, byte-stable, with the cross-field rules listed beside the shape.

Same pattern as `genoarch_schema.export`: the schema is generated from the pydantic models (draft 2020-12), states the shape (names, types, enumerations,
patterns, ranges, list sizes, `additionalProperties: false`), and lists each cross-field rule's id and wording under `x-genoarch-rules`, because a schema
cannot compare fields. The Python models stay the validator of record.

    python -m genoarch_privacy.export [--check] [directory]
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional, Union

from pydantic import BaseModel

from .models import REPORT_RULES, REQUEST_RULES, PrivacyReport, PrivacyRequest

DRAFT = "https://json-schema.org/draft/2020-12/schema"
DEFAULT_DIR = Path(__file__).resolve().parent.parent / "schemas"
SCHEMA_MODELS: dict[str, type[BaseModel]] = {"PrivacyRequest": PrivacyRequest, "PrivacyReport": PrivacyReport}
RULE_CATALOGUE: dict[str, dict[str, str]] = {"PrivacyRequest": REQUEST_RULES, "PrivacyReport": REPORT_RULES}


def _close_keyed_objects(node: Any) -> None:
    """Add `additionalProperties: false` to every object that constrains its keys by pattern only (pydantic writes `patternProperties` alone)."""
    if isinstance(node, dict):
        if "patternProperties" in node and "properties" not in node and "additionalProperties" not in node:
            node["additionalProperties"] = False
        for value in node.values():
            _close_keyed_objects(value)
    elif isinstance(node, list):
        for value in node:
            _close_keyed_objects(value)


def json_schema(name: str) -> dict[str, Any]:
    """The JSON Schema of one contract model, with `x-genoarch-rules`."""
    schema: dict[str, Any] = {"$schema": DRAFT, **SCHEMA_MODELS[name].model_json_schema(by_alias=True, mode="validation")}
    _close_keyed_objects(schema)
    schema["x-genoarch-rules"] = dict(RULE_CATALOGUE[name])
    return schema


def schema_text(name: str) -> str:
    """Sorted keys, two-space indent, UTF-8, LF line ends, one trailing newline."""
    return json.dumps(json_schema(name), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_json_schemas(directory: Union[Path, str]) -> list[Path]:
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in sorted(SCHEMA_MODELS):
        path = target / f"{name}.schema.json"
        path.write_text(schema_text(name), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def check_json_schemas(directory: Union[Path, str]) -> list[str]:
    """Names of schema files that are missing or differ from what the models generate now."""
    target = Path(directory)
    return [
        f"{name}.schema.json" for name in sorted(SCHEMA_MODELS)
        if not (target / f"{name}.schema.json").exists() or (target / f"{name}.schema.json").read_text(encoding="utf-8") != schema_text(name)
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in args
    rest = [a for a in args if a != "--check"]
    if len(rest) > 1:
        print("usage: python -m genoarch_privacy.export [--check] [directory]", file=sys.stderr)
        return 2
    if not rest and not (DEFAULT_DIR.parent / "pyproject.toml").is_file():
        print("this is not a source checkout, so there is no default folder: pass the directory to use", file=sys.stderr)
        return 2
    directory = rest[0] if rest else DEFAULT_DIR
    if check:
        stale = check_json_schemas(directory)
        if stale:
            print("stale or missing: " + ", ".join(stale), file=sys.stderr)
            return 1
        print("schemas are current")
        return 0
    for path in export_json_schemas(directory):
        print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
