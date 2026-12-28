"""Command line: `python -m genoarch_target_ext run FILE [--out FILE]` runs the worked example; `decisions` prints the DEFAULT_ASSUMED table. Offline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .defaults import decision_table
from .example_run import ExampleInputError, dumps, run_worked_example


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="genoarch_target_ext", description="Research triage helpers for the target and structure steps (research use only; no network)."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a SYNTHETIC worked-example document")
    run.add_argument("input", help="path to a JSON document that carries the synthetic_notice field")
    run.add_argument("--out", help="write the output here instead of standard output")
    commands.add_parser("decisions", help="print the DEFAULT_ASSUMED decisions")
    args = parser.parse_args(argv)
    if args.command == "decisions":
        sys.stdout.write(dumps(decision_table()))
        return 0
    try:
        doc = json.loads(Path(args.input).read_text(encoding="utf-8"))
        text = dumps(run_worked_example(doc))
    except (OSError, ValueError, KeyError, ExampleInputError) as error:
        sys.stderr.write(f"refused: {type(error).__name__}\n")  # the type only: a value from the input is never echoed
        return 2
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
