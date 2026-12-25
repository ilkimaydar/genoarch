"""Command line: `python -m genoarch_landscape_ext {summary,report} --input FILE [--stop-mode soft|hard]`. Offline; the input is a SYNTHETIC example file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .defaults import Settings
from .pipeline import dump_report, load_input, run_pipeline, summary_lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="genoarch_landscape_ext", description="S21 landscape leftovers: ingest, hard stop, seed checks. Research use only; synthetic input only."
    )
    parser.add_argument("command", choices=("summary", "report"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--stop-mode", choices=("soft", "hard"), default=None, help="override decision D-S21-2 (default: the value in the input file)")
    args = parser.parse_args(argv)
    settings = Settings(**load_input(args.input)["settings"])
    if args.stop_mode:
        settings = settings.with_values(stop_mode=args.stop_mode)
    result = run_pipeline(args.input, settings)
    sys.stdout.write(("\n".join(summary_lines(result)) + "\n") if args.command == "summary" else dump_report(result))
    return 0
