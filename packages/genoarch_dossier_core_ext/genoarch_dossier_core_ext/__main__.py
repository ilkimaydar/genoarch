"""Command line: ``python -m genoarch_dossier_core_ext run CASE.json [--packages DIR] [--out FILE]`` and ``... assumptions``.

``run`` reads one overlay file (the worked example is ``examples/core_ext_case.synthetic.json``) and prints or writes the summary document. ``assumptions``
prints the table of choices that carry the label DEFAULT_ASSUMED. Nothing here reads a network or a clock; both commands work offline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .assumptions import table
from .example import run_example, to_text


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_dossier_core_ext", description="Research use only: worked example and the table of assumed choices.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the worked example over an overlay file")
    run.add_argument("case", type=Path)
    run.add_argument("--packages", type=Path, default=None, help="folder that holds the sibling packages (default: two levels above this package)")
    run.add_argument("--out", type=Path, default=None, help="write the summary here instead of printing it")
    sub.add_parser("assumptions", help="print the table of choices labelled DEFAULT_ASSUMED")
    args = parser.parse_args(argv)
    if args.command == "assumptions":
        sys.stdout.write(json.dumps(table(), indent=2, sort_keys=True) + "\n")
        return 0
    packages = args.packages or Path(__file__).resolve().parents[2]
    case = json.loads(args.case.read_text(encoding="utf-8"))
    text = to_text(run_example(case, packages))
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
