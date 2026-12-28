"""Command line: replay the SYNTHETIC worked example and print the result.

    python -m genoarch_safety examples/s14_input.synthetic.json --fixtures examples/fixtures --format text

The transport is a `ReplayTransport` over the fixture folder: nothing here opens a connection, and a request with no stored fixture becomes a typed gap.
The clock is fixed (`EXAMPLE_CLOCK`) so the output is the same every time.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

from genoarch_connectors import ReplayTransport

from .assemble import screen
from .fixtures import load_example_input
from .render import render_step15, render_text
from .sources import ReplayReader

EXAMPLE_CLOCK = datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)


def run(input_path: Path, fixtures: Path, fmt: str) -> str:
    """Screen the subjects of an example input file against a fixture folder and return the text, step15 JSON or output JSON."""
    inp = load_example_input(input_path)
    reader = ReplayReader(ReplayTransport.from_directory(fixtures), lambda: EXAMPLE_CLOCK)
    result = screen(inp, reader)
    if fmt == "text":
        return "\n".join(render_text(o) for o in result.outputs)
    if fmt == "step15":
        return json.dumps([render_step15(o) for o in result.outputs], indent=2, sort_keys=True) + "\n"
    return json.dumps([o.to_dict() for o in result.outputs], indent=2, sort_keys=True) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m genoarch_safety", description="Replay the SYNTHETIC S14 worked example (research use only).")
    parser.add_argument("input", type=Path, help="example input file (must start with the SYNTHETIC header)")
    parser.add_argument("--fixtures", type=Path, required=True, help="folder that holds synthetic/SYNTHETIC_*.json fixtures")
    parser.add_argument("--format", choices=("text", "step15", "output"), default="text")
    args = parser.parse_args(argv)
    sys.stdout.write(run(args.input, args.fixtures, args.format))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
