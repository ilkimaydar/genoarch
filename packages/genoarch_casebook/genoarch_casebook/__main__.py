"""`python -m genoarch_casebook demo [--out DIR]`: run the worked example on the synthetic inputs and print one line per output."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .worked_example import EXAMPLES_DIR, run_demo


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="genoarch_casebook", description="Case lookup, limits view and hypothesis ledger (research use only, synthetic examples)."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="run the worked example")
    demo.add_argument("--examples", type=Path, default=EXAMPLES_DIR, help="folder with the synthetic inputs (default: the package examples)")
    demo.add_argument("--out", type=Path, default=None, help="write the output files into this empty folder")
    args = parser.parse_args(argv)
    result = run_demo(args.examples, args.out)
    for line in result["lines"]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
