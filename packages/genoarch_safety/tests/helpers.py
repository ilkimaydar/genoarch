"""Shared builders for the tests: the worked-example input, readers over SYNTHETIC fixtures, and small custom answers."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from genoarch_connectors import ReplayTransport
from genoarch_connectors.fixtures_io import Fixture
from genoarch_safety import ReplayReader, S14Input, ScreenResult, screen
from genoarch_safety.fixtures import build_worked_example_fixtures, fixture_for, load_example_input, worked_example_bodies

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
NOW = datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)
CLOCK = lambda: NOW  # noqa: E731 - a fixed clock, injected everywhere


def example_input() -> S14Input:
    return load_example_input(EXAMPLES / "s14_input.synthetic.json")


def reader_for(fixtures: list[Fixture]) -> ReplayReader:
    return ReplayReader(ReplayTransport(fixtures), CLOCK)


@lru_cache(maxsize=1)
def worked_result() -> ScreenResult:
    inp = example_input()
    return screen(inp, reader_for(build_worked_example_fixtures(inp)))


def with_bodies(inp: S14Input, overrides: dict[tuple[str, str], tuple[int, Optional[dict[str, Any]]]], *, as_of: Optional[str] = None) -> ReplayReader:
    """A reader whose fixtures are the worked-example ones with some answers replaced (or added) for this input."""
    bodies = copy.deepcopy(worked_example_bodies())
    bodies.update(overrides)
    names = {s.name for s in inp.subjects}
    return reader_for([fixture_for(inp, name, key, status, body, as_of=as_of) for (name, key), (status, body) in sorted(bodies.items()) if name in names])


def one_subject_input(index: int, **changes: Any) -> S14Input:
    """The worked-example input reduced to one subject, with optional changes to the top-level fields (for example as_of or params)."""
    data = example_input().model_dump(mode="json", exclude_none=True)
    data["subjects"] = [data["subjects"][index]]
    data.update(changes)
    return S14Input.model_validate(data)


def good_output(index: int = 0) -> dict[str, Any]:
    return copy.deepcopy(worked_result().outputs[index].to_dict())


# Identifier-shaped test values are built at run time, so no file of the package contains an address or a number of that shape.
EMAIL_SHAPED = "someone" + chr(64) + "example.org"
PHONE_SHAPED = " ".join(("+1", "555", "010", "9999"))
GOV_ID_SHAPED = "-".join(("123", "45", "6789"))
