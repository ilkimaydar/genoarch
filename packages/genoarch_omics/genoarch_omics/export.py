"""JSON Schema export for the strict models (S07 backlog task 1; SB6-01). Draft 2020-12, sorted keys, LF line ends.

`python -m genoarch_omics.export --write DIR` writes one file per model; `--check DIR` exits 1 when a committed file differs from what the models
generate. A JSON Schema cannot compare fields, so the cross-field rules (unique ids, a row naming a known candidate, gate_power not above
contradict_power) stay in the Python models, which remain the validator of record.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .longread import LongReadCase
from .methylation import Methylation7dCase, SignatureRegistry
from .models import S07Input
from .outputs import S07Output

MODELS: dict[str, type[BaseModel]] = {
    "S07Input": S07Input,
    "S07Output": S07Output,
    "SignatureRegistry": SignatureRegistry,
    "Methylation7dCase": Methylation7dCase,
    "LongReadCase": LongReadCase,
}


def json_schema(name: str) -> dict[str, Any]:
    return MODELS[name].model_json_schema()


def render(name: str) -> str:
    return json.dumps(json_schema(name), indent=2, sort_keys=True) + "\n"


def write_schemas(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name in sorted(MODELS):
        path = directory / f"{name}.schema.json"
        path.write_text(render(name), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def check_schemas(directory: Path) -> list[str]:
    """Names of the models whose committed schema file is missing or differs from the generated one."""
    return [
        name
        for name in sorted(MODELS)
        if not (directory / f"{name}.schema.json").exists() or (directory / f"{name}.schema.json").read_text(encoding="utf-8") != render(name)
    ]


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--write":
        for path in write_schemas(Path(argv[2])):
            print(path.name)
        return 0
    if len(argv) == 3 and argv[1] == "--check":
        stale = check_schemas(Path(argv[2]))
        print("stale: " + ", ".join(stale) if stale else "schemas match the models")
        return 1 if stale else 0
    print("usage: python -m genoarch_omics.export (--write | --check) DIR")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
