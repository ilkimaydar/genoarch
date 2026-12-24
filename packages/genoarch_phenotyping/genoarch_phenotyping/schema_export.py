"""JSON Schema export for the three output blocks, in the conventions of `genoarch_schema.export` (draft 2020-12, sorted keys, indent 2).

Run `python -m genoarch_phenotyping.schema_export [--check] [directory]`. Without a directory the committed `schemas/` folder of a source checkout
is used. `--check` exits 1 when a committed file differs from what the models generate now. Cross-field rules a schema cannot state are listed
under `x-genoarch-rules`; the pydantic models stay the validator of record. Nothing here touches the network or the clock.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from .models import PHENOTYPING_RULES, S1aResult, S1bResult, S1dResult

DRAFT = "https://json-schema.org/draft/2020-12/schema"
DEFAULT_DIR = Path(__file__).resolve().parent / "schemas"
SCHEMA_MODELS: dict[str, type[BaseModel]] = {"s1a": S1aResult, "s1b": S1bResult, "s1d": S1dResult}
RULE_IDS = {"s1a": ("S1-01",), "s1b": (), "s1d": ("S1-02", "S1-03")}


def json_schema(name: str) -> dict[str, Any]:
    """The schema of one block (`s1a`, `s1b` or `s1d`)."""
    schema: dict[str, Any] = {"$schema": DRAFT, **SCHEMA_MODELS[name].model_json_schema(by_alias=True, mode="validation")}
    if RULE_IDS[name]:
        schema["x-genoarch-rules"] = {rule: PHENOTYPING_RULES[rule] for rule in RULE_IDS[name]}
    return schema


def schema_text(name: str) -> str:
    """The exact text of a schema file."""
    return json.dumps(json_schema(name), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def export_json_schemas(directory: Path | str) -> list[Path]:
    """Write `<block>.schema.json` for each block into `directory` (created when missing)."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in sorted(SCHEMA_MODELS):
        path = target / f"{name}.schema.json"
        path.write_text(schema_text(name), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def check_json_schemas(directory: Path | str) -> list[str]:
    """Names of schema files missing from `directory` or different from what the models generate now."""
    target = Path(directory)
    return [
        f"{name}.schema.json" for name in sorted(SCHEMA_MODELS)
        if not (target / f"{name}.schema.json").exists() or (target / f"{name}.schema.json").read_text(encoding="utf-8") != schema_text(name)
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command line; exit status 1 when `--check` finds a stale file."""
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in args
    rest = [a for a in args if a != "--check"]
    if len(rest) > 1:
        print("usage: python -m genoarch_phenotyping.schema_export [--check] [directory]", file=sys.stderr)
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
