"""Helpers shared by the tests of this package (a name of its own, so that it cannot collide with another package's test helpers)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genoarch_reconcile import S05Input, S05Resources
from genoarch_reconcile.models_s05 import CalibrationCertificate

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
EXAMPLES = PACKAGE / "examples"
NOTICE = "SYNTHETIC, not a real person"


def load(name: str) -> dict[str, Any]:
    doc = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    doc.pop("synthetic_notice", None)
    return doc


def s05_input(name: str = "s05.input.synthetic.json", **changes: Any) -> S05Input:
    return S05Input(**{**load(name), **changes})


def s05_resources() -> S05Resources:
    return S05Resources(**load("s05_resources.synthetic.json"))


def certificate() -> CalibrationCertificate:
    return CalibrationCertificate(**load("s05_certificate.synthetic.json"))


def package_text_files() -> list[Path]:
    """Every text file of the package that is committed (no caches)."""
    out = []
    for path in sorted(PACKAGE.rglob("*")):
        if (
            path.is_file()
            and "__pycache__" not in path.parts
            and ".hypothesis" not in path.parts
            and path.suffix in {".py", ".md", ".json", ".toml", ".tsv", ".csv", ".txt"}
        ):
            out.append(path)
    return out
