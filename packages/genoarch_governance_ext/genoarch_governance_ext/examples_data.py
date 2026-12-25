"""Loader for the worked-example input (`examples/intake_to_purge.synthetic.json`) and the package folder paths.

The example is found relative to the source tree (this is a repository package that runs from its folder, not an installed wheel). A file whose
`synthetic_notice` is missing or different is refused: an example that does not say it is synthetic is not used (R13 brief item 7).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .constants import SYNTHETIC_NOTICE

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PATH = PACKAGE_ROOT / "examples" / "intake_to_purge.synthetic.json"


class ExampleRefused(ValueError):
    """The example file is missing its synthetic notice or is not an object."""


def load_example(path: "Path | None" = None) -> dict[str, Any]:
    """Read an example input and check its synthetic notice."""
    target = Path(path) if path is not None else EXAMPLE_PATH
    with open(target, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ExampleRefused("the example does not carry the synthetic notice")
    return data


def example_record(path: "Path | None" = None) -> dict[str, Any]:
    """The synthetic governance record inside the example."""
    return load_example(path)["record"]
