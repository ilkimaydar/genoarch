"""Shared helpers for the tests. Nothing here runs at import time except path arithmetic."""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Iterator

from genoarch_target_sub_ext import example
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS, DecisionSettings

PACKAGE_DIR = Path(__file__).resolve().parent.parent
LIBRARY = PACKAGE_DIR / "genoarch_target_sub_ext"
EXAMPLES = PACKAGE_DIR / "examples"
FIXTURES = PACKAGE_DIR / "tests" / "fixtures"
EXAMPLE_INPUT = EXAMPLES / "worked_example.synthetic.json"
SIBLINGS_DIR = PACKAGE_DIR.parent
SYNTHETIC_LINE = "SYNTHETIC, not a real person"


def load(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def example_doc() -> dict[str, Any]:
    return load(EXAMPLE_INPUT)


def sb9(name: str) -> Any:
    return load(FIXTURES / "sb9" / name)


@functools.lru_cache(maxsize=None)
def _report_text(settings: DecisionSettings) -> str:
    return json.dumps(example.run_example(EXAMPLE_INPUT, settings), sort_keys=True)


def report(settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """A fresh copy of the worked-example report. The run is cached; each caller gets its own copy to change."""
    return json.loads(_report_text(settings))


def changed_paths(first: Any, second: Any, path: str = "") -> list[str]:
    """Paths at which two JSON-like trees differ (a changed list length counts as one change at the list)."""
    if isinstance(first, dict) and isinstance(second, dict):
        out: list[str] = []
        for key in sorted(set(first) | set(second)):
            if key not in first or key not in second:
                out.append(f"{path}/{key}")
            else:
                out.extend(changed_paths(first[key], second[key], f"{path}/{key}"))
        return out
    if isinstance(first, list) and isinstance(second, list) and len(first) == len(second):
        return [p for i, (a, b) in enumerate(zip(first, second)) for p in changed_paths(a, b, f"{path}[{i}]")]
    return [] if first == second else [path or "/"]


def walk_strings(tree: Any) -> Iterator[str]:
    """Every string in a JSON-like tree, keys included."""
    if isinstance(tree, dict):
        for key, value in tree.items():
            yield str(key)
            yield from walk_strings(value)
    elif isinstance(tree, list):
        for item in tree:
            yield from walk_strings(item)
    elif isinstance(tree, str):
        yield tree
