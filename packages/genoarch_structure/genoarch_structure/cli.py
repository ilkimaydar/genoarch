"""Command line: `python -m genoarch_structure` runs one SYNTHETIC case, the self-check, or prints the JSON Schemas. No network."""

import argparse
import json
import sys
from pathlib import Path

from .contract import schemas
from .harness import EXAMPLES_DIR, exit_code, format_rows, golden_text, load_case, run_case, selfcheck


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_structure", description="Step 10 (structure and binding site), offline, research use only.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one SYNTHETIC case file and print the golden text (output and trace)")
    run.add_argument("case", type=Path)
    check = sub.add_parser("selfcheck", help="run the offline checks over the examples; one PASS or FAIL line per check; exit 1 on any failure")
    check.add_argument("--examples", type=Path, default=EXAMPLES_DIR)
    sub.add_parser("schemas", help="print the JSON Schemas of the S10 input and output")
    args = parser.parse_args(argv)
    if args.command == "run":
        sys.stdout.write(golden_text(run_case(load_case(args.case))))
        return 0
    if args.command == "selfcheck":
        rows = selfcheck(args.examples)
        sys.stdout.write(format_rows(rows))
        return exit_code(rows)
    sys.stdout.write(json.dumps(schemas(), indent=2, sort_keys=True) + "\n")
    return 0
