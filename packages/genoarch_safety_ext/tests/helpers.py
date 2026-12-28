"""Shared builders for the tests: the SYNTHETIC worked example, a fixed clock, a register stand-in and a run helper."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Optional

import genoarch_resources
from genoarch_connectors import ReplayTransport
from genoarch_resources import Register
from genoarch_safety import ReplayReader, S14Input
from genoarch_safety_ext import DEFAULTS, ExtResult, Settings, parse_table, screen_ext
from genoarch_safety_ext import fixtures as F
from genoarch_safety_ext.phewas import EMPTY_ORGAN_TABLE, OrganTable

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
GOLDEN = EXAMPLES / "golden"
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
SYNTHETIC_LINE = "SYNTHETIC, not a real person"


def clock() -> datetime:
    return datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)


def seed_register() -> Register:
    seed = Path(genoarch_resources.__file__).resolve().parent.parent / "seed"
    return Register.from_files(sorted(seed.glob("*.tsv")), strict=False)


def fake_register(classes: Mapping[str, str]) -> Any:
    """A stand-in with `get(id)`: register id to platform class letter; an id that is not listed has no row."""

    class _Register:
        def get(self, register_id: str) -> Any:
            letter = classes.get(register_id)
            return None if letter is None else SimpleNamespace(licence_class=SimpleNamespace(platform_class=letter))

    return _Register()


def example_input() -> S14Input:
    return F.load_input(EXAMPLES / "s14_ext_input.synthetic.json")


def run(
    settings: Settings = DEFAULTS, *, register: Any = "seed", table: bool = True, organs: bool = True, inp: Optional[S14Input] = None, **kwargs: Any
) -> ExtResult:
    inp = inp or example_input()
    transport = ReplayTransport(F.build_fixtures(inp))
    return screen_ext(
        inp,
        ReplayReader(transport, clock),
        clock=clock,
        register=seed_register() if register == "seed" else register,
        settings=settings,
        clingen_table=parse_table(F.clingen_table_text()) if table else None,
        organ_table=OrganTable.from_pairs(F.organ_table_dict()["pairs"]) if organs else EMPTY_ORGAN_TABLE,
        transport=transport,
        **kwargs,
    )


def subject(result: ExtResult, name: str):
    return next(s for s in result.subjects if s.name == name)


def flag_ids(result: ExtResult, name: str) -> list[str]:
    return [f.id for f in subject(result, name).output.flags]


def coverage_status(result: ExtResult, name: str) -> dict[str, str]:
    """Coverage source name to status for one subject."""
    return {c.source: str(getattr(c.status, "value", c.status)) for c in subject(result, name).output.coverage}
