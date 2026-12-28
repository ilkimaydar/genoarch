"""Shared helpers for the tests: example loaders, a synthetic reference key built at run time, fixed times."""
import json
from pathlib import Path
from typing import Any, Dict

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
DATA = Path(__file__).resolve().parent / "data"
REGISTER_FILE = PACKAGE_DIR.parent / "genoarch_resources" / "examples" / "SYNTHETIC_register_10.tsv"

NOW = "2026-12-23T12:00:00Z"
LATER = "2026-12-23T12:30:00Z"


def load_example(name: str) -> Dict[str, Any]:
    """Read one SYNTHETIC example file from the examples folder."""
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def load_data(name: str) -> Dict[str, Any]:
    """Read one copied specification fixture from tests/data."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def reference_bytes() -> bytes:
    """A synthetic 32-byte value for the keyed case reference, built at run time so no secret-looking literal sits in a file."""
    return bytes(range(32, 64))
