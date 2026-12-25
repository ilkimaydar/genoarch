"""Command line: run S06 on a SYNTHETIC case file against replay fixtures and print the output as JSON.

    python -m genoarch_mechanism run --case examples/case_scenario1.synthetic.json --examples-dir examples [--min-null-size 20] [--out golden.json]

The clock is fixed by `--clock` (default 2026-12-25T12:00:00Z) so the output repeats byte for byte. There is no live option: the only transport is
the replay one.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from genoarch_connectors import ReplayTransport
from pydantic import ValidationError

from .calibration import CalibrationTables
from .engine import output_digest, run_s06
from .export import dump_json
from .models import S06Input, to_jsonable
from .modules import RunContext
from .reference import load_bundle, load_json

DEFAULT_CLOCK = "2026-12-25T12:00:00Z"


def _refuse(exc: ValidationError) -> int:
    """Say where an input is invalid and why (error type), never what the value was: a value may be a genotype, a name or free text."""
    lines = []
    for err in exc.errors():
        where = ".".join(str(p) if isinstance(p, int) or str(p).isidentifier() else "<key>" for p in err["loc"])
        if err["type"] == "extra_forbidden":
            where = where.rsplit(".", 1)[0] + ".<extra field>" if "." in where else "<extra field>"
        lines.append(f"  {where or '<input>'}: {err['type']}")
    sys.stderr.write(f"input refused: {len(lines)} problem(s); values are not shown\n" + "\n".join(lines[:20]) + "\n")
    return 2


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns the exit status."""
    parser = argparse.ArgumentParser(
        prog="genoarch_mechanism", description="Step 6 (mechanism and functional evidence), research use only, replay fixtures only."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one case")
    run.add_argument("--case", required=True, type=Path)
    run.add_argument("--examples-dir", required=True, type=Path, help="folder with reference/ and fixtures/")
    run.add_argument("--min-null-size", type=int, default=20)
    run.add_argument("--clock", default=DEFAULT_CLOCK)
    run.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    moment = datetime.strptime(args.clock, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    root: Path = args.examples_dir
    ctx = RunContext(
        transport=ReplayTransport.from_directory(root / "fixtures"),
        clock=lambda: moment,
        bundle=load_bundle(root / "reference" / "reference.synthetic.json"),
        tables=CalibrationTables.model_validate(load_json(root / "reference" / "calibration.synthetic.json")),
        min_null_size=args.min_null_size,
    )
    try:
        output = run_s06(S06Input.model_validate(load_json(args.case)), ctx)
    except ValidationError as exc:
        return _refuse(exc)
    text = dump_json(to_jsonable(output))
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    sys.stderr.write(f"output_digest {output_digest(output)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
