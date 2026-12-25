"""Command line: run the worked example offline. `python -m genoarch_safety_ext INPUT.json [--format text|json]` (see the README)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

from genoarch_connectors import ReplayTransport
from genoarch_resources import Register
from genoarch_safety import ReplayReader

from .clingen import parse_table
from .defaults import LICENCE_AUTHORITIES, SYNTHETIC_NOTICE, UNRESOLVED_POLICIES, Settings
from .fixtures import build_fixtures, load_input
from .phewas import EMPTY_ORGAN_TABLE, OrganTable
from .pipeline import render_ext_text, screen_ext

CLOCK = lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)  # noqa: E731 - a fixed clock, so the output is the same on every run


def _register(directory: Optional[Path]):
    import genoarch_resources

    seed = directory or Path(genoarch_resources.__file__).resolve().parent.parent / "seed"
    paths = sorted(seed.glob("*.tsv")) if seed.is_dir() else []
    return Register.from_files(paths, strict=False) if paths else None


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_safety_ext", description="Run the S14 leftovers over a SYNTHETIC input, offline (research use only).")
    parser.add_argument("input", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--fixtures", type=Path, help="a directory of replay fixtures; the built-in SYNTHETIC set is used without it")
    parser.add_argument("--clingen-table", type=Path)
    parser.add_argument("--organ-table", type=Path)
    parser.add_argument("--register-dir", type=Path)
    parser.add_argument("--licence-authority", choices=LICENCE_AUTHORITIES, default="register")
    parser.add_argument("--unresolved-class", choices=UNRESOLVED_POLICIES, default="fail_closed")
    parser.add_argument("--platform-key", action="store_true", help="assume that a server-held key exists (decision S14:O2)")
    args = parser.parse_args(argv)

    inp = load_input(args.input)
    transport = ReplayTransport.from_directory(args.fixtures) if args.fixtures else ReplayTransport(build_fixtures(inp))
    table = parse_table(args.clingen_table.read_text(encoding="utf-8")) if args.clingen_table else None
    organs = EMPTY_ORGAN_TABLE
    if args.organ_table:
        data = json.loads(args.organ_table.read_text(encoding="utf-8"))
        if data.pop("synthetic_notice", None) != SYNTHETIC_NOTICE:
            raise SystemExit("an example organ table must carry synthetic_notice")
        organs = OrganTable.from_pairs(data["pairs"])
    settings = Settings(licence_authority=args.licence_authority, unresolved_class=args.unresolved_class, openfda_platform_key=args.platform_key)
    result = screen_ext(
        inp,
        ReplayReader(transport, CLOCK),
        clock=CLOCK,
        register=_register(args.register_dir),
        settings=settings,
        clingen_table=table,
        organ_table=organs,
        transport=transport,
    )
    if args.format == "json":
        sys.stdout.write(json.dumps(result.to_dict(synthetic_notice=SYNTHETIC_NOTICE), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(render_ext_text(result, synthetic_notice=SYNTHETIC_NOTICE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
