"""Shared helpers: the synthetic example input, small mutation helpers and a refusal-code reader."""

from __future__ import annotations

import copy
import functools
import json
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from genoarch_report import Refusal, Report, assemble_or_refuse

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
INPUT_FILE = EXAMPLES / "s17_input.synthetic.json"
CARD_INPUT_FILE = EXAMPLES / "card_inputs.synthetic.json"
PREFIX = "S17-REFUSE-"


def load_input() -> dict[str, Any]:
    """A fresh copy of the synthetic S17 input."""
    return json.loads(INPUT_FILE.read_text(encoding="utf-8"))


def load_card_inputs() -> dict[str, Any]:
    """A fresh copy of the synthetic 17e card inputs."""
    return json.loads(CARD_INPUT_FILE.read_text(encoding="utf-8"))


def envelope(raw: dict[str, Any], stage: str) -> dict[str, Any]:
    """The stage envelope of an input dictionary, by stage name."""
    return next(e for e in raw["envelopes"] if e["stage"] == stage)


def codes(refusals: Iterable[Refusal]) -> list[str]:
    """The refusal codes without the common prefix, sorted and de-duplicated."""
    return sorted({r.code[len(PREFIX) :] for r in refusals})


def assemble(mutate: Optional[Callable[[dict[str, Any]], None]] = None, **options: Any) -> tuple[Optional[Report], list[Refusal]]:
    """Assemble the example after applying a mutation to a deep copy of the input."""
    raw = load_input()
    if mutate is not None:
        mutate(raw)
    return assemble_or_refuse(raw, **options)


@functools.lru_cache(maxsize=1)
def _baseline() -> Report:
    report, refusals = assemble()
    assert report is not None, [(r.code, r.message) for r in refusals]
    return report


def built(mutate: Optional[Callable[[dict[str, Any]], None]] = None, **options: Any) -> Report:
    """Assemble and require success. The unmodified example is assembled once per run (a `Report` is immutable)."""
    if mutate is None and not options:
        return _baseline()
    report, refusals = assemble(mutate, **options)
    assert report is not None, [(r.code, r.message) for r in refusals]
    return report


def dump(report: Report) -> dict[str, Any]:
    """The plain dictionary of a report."""
    return copy.deepcopy(report.model_dump(mode="json"))
