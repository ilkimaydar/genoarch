"""Command line: `python -m genoarch_svcnv run <case.json>` prints the output as canonical-style JSON; `summary <case.json>` prints one line per event;
`selftest <case.json>` prints the harness lines.

Both read local files only. `selftest` loads the spec's reference script from the examples folder as the A1 oracle when `--oracle <file>` is given.
The oracle file is EXECUTED as Python: only a file inside the package examples folder is accepted unless `--trust-oracle` is added (VER11-028).
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .example import load_example, run_example, summary_lines
from .harness import exit_code, run_all, summary

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def load_oracle(path: Optional[str], *, trust_outside_examples: bool = False) -> Optional[Any]:
    """Import the spec's reference script (a file of any name; the shipped copy ends in `.txt`) as a module, or None.

    The file is executed as Python, so a path that does not resolve to a place inside the package examples folder is refused unless
    `trust_outside_examples` is true (the `--trust-oracle` flag). The check follows `..` and links.
    """
    if not path:
        return None
    if not trust_outside_examples and EXAMPLES_DIR not in Path(path).resolve().parents:
        raise SystemExit(
            "the oracle file is executed as Python code, so only a file inside the package examples folder is accepted; add --trust-oracle for another file"
        )
    loader = importlib.machinery.SourceFileLoader("s20_reference_oracle", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise SystemExit("the oracle file cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point; returns the process exit code."""
    parser = argparse.ArgumentParser(
        prog="genoarch_svcnv", description="S20 structural variant and copy-number analysis (research use only, synthetic examples)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the pipeline on an example case file")
    run.add_argument("case")
    brief = sub.add_parser("summary", help="print one line per event for an example case file")
    brief.add_argument("case")
    test = sub.add_parser("selftest", help="run the synthetic harness A1 to A8")
    test.add_argument("case")
    test.add_argument(
        "--oracle",
        default=None,
        help="path to a copy of the spec's s20_reference.py (the A1 oracle), e.g. examples/s20_reference.py.txt; the file is executed as Python code",
    )
    test.add_argument(
        "--trust-oracle", action="store_true", help="accept an oracle file from outside the package examples folder (it is executed: use only a file you trust)"
    )
    args = parser.parse_args(argv)
    bundle = load_example(Path(args.case))
    if args.command == "run":
        sys.stdout.write(json.dumps(run_example(bundle), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        return 0
    if args.command == "summary":
        sys.stdout.write("\n".join(summary_lines(run_example(bundle))) + "\n")
        return 0
    results = run_all(bundle, oracle=load_oracle(args.oracle, trust_outside_examples=args.trust_oracle))
    for item in results:
        sys.stdout.write(item.line() + "\n")
    sys.stdout.write(summary(results) + "\n")
    return exit_code(results)
