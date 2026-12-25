"""JSON Schema export of the report contract and of the assembler input.

The typed models in `model.py` are the only source: `report_schema()` is generated from `Report` and `input_schema()` from `S17Input`, and the files in
`examples/` are written by `write_schemas` (command line: `python -m genoarch_report schema --write`). A test regenerates both and compares them with the
files, so the display page (IMP36) and the assembler cannot drift apart without a failing test.

The schema uses the 2020-12 dialect that pydantic emits. The one non-standard key is `x-generator`, which names this module and the pydantic version
that wrote the
file (unknown keywords are ignored by validators); the byte-for-byte comparison is only made when the installed pydantic is the recorded one.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pydantic

from .model import Report, S17Input

DIALECT = "https://json-schema.org/draft/2020-12/schema"
REPORT_FILE = "report.schema.json"
INPUT_FILE = "input.schema.json"


def _finish(schema: dict[str, Any], title: str, description: str) -> dict[str, Any]:
    out: dict[str, Any] = {"$schema": DIALECT}
    out.update(schema)
    out["title"] = title
    out["description"] = description
    out["x-generator"] = {"module": "genoarch_report.schema", "pydantic": pydantic.VERSION}
    return out


def report_schema() -> dict[str, Any]:
    """The JSON Schema of the report (S17 section 2 plus the `trace` block). Written as it is read: serialisation mode."""
    schema = Report.model_json_schema(mode="serialization")
    schema["patternProperties"] = {"^_": {}}  # a top-level underscore key is a note (`_label` on a synthetic example), not report content
    return _finish(
        schema,
        "Research findings report (research use only)",
        "The S17 research findings report as produced by genoarch_report. Every object forbids extra fields except `methods`, which keeps unknown keys. "
        "Not a clinical report: it states no diagnosis, no treatment, dose or recommendation.",
    )


def input_schema() -> dict[str, Any]:
    """The JSON Schema of the assembler input (the S17 section 2 input: stage envelopes, pins, coverage, sign-offs, HGVS checks, config)."""
    schema = S17Input.model_json_schema(mode="validation")
    schema["patternProperties"] = {"^_": {}}  # top-level underscore keys are notes (`_label`); the assembler drops them before validation
    return _finish(
        schema,
        "Research findings report input (synthetic or real, research use only)",
        "The input of genoarch_report: one envelope per stage, the pin table, coverage rows, sign-off records, nomenclature validator records and the "
        "configuration. "
        "Keys that start with an underscore are notes and are dropped before validation.",
    )


def schema_text(schema: dict[str, Any]) -> str:
    """The canonical text of a schema file: sorted keys, two-space indent, LF line ends, one final newline."""
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


SCHEMAS: dict[str, Callable[[], dict[str, Any]]] = {REPORT_FILE: report_schema, INPUT_FILE: input_schema}


def write_schemas(directory: Path) -> list[Path]:
    """Write both schema files into `directory` and return their paths."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, build in SCHEMAS.items():
        path = directory / name
        path.write_text(schema_text(build()), encoding="utf-8", newline="\n")
        paths.append(path)
    return paths


def check_schemas(directory: Path) -> list[str]:
    """Names of the schema files in `directory` that are missing or differ from the regenerated schema (empty when all match)."""
    stale = []
    for name, build in SCHEMAS.items():
        path = directory / name
        if not path.is_file() or path.read_text(encoding="utf-8") != schema_text(build()):
            stale.append(name)
    return stale


def recorded_pydantic_version(path: Path) -> str:
    """The pydantic version a schema file records in `x-generator` (empty text when the file has none)."""
    return str(json.loads(path.read_text(encoding="utf-8")).get("x-generator", {}).get("pydantic", ""))
