"""Command line: `python -m genoarch_mechanism_ext example` and `python -m genoarch_mechanism_ext s07-prep`.

Research use only. A refused input is reported by its place and its rule only: no input value is ever printed (VER13-002, -004 and -006 describe the defect this
avoids in the sibling packages). The exit status is 0 for success, 2 for a refusal and 64 for a command-line mistake. No network is used.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from genoarch_omics import BundleInvalid
from pydantic import ValidationError

from .example import render, run_example
from .s07_prep import PrepRefused, prepare


def _where(error: ValidationError) -> str:
    """Places and error types of a validation error. The input values are not part of it."""
    return "; ".join(f"{'.'.join(str(p) for p in item['loc'])}: {item['type']}" for item in error.errors(include_input=False, include_url=False))


def _refuse(message: str) -> int:
    print(f"refused: {message}", file=sys.stderr)
    return 2


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point; returns the exit status."""
    parser = argparse.ArgumentParser(prog="genoarch_mechanism_ext", description="Research use only. SYNTHETIC examples; no network.")
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("example", help="run the worked example and print its JSON")
    ex.add_argument("--case", type=Path, required=True)
    ex.add_argument("--base", type=Path, required=True, help="the examples folder (reference/ and fixtures/ live there)")
    ex.add_argument("--out", type=Path)
    prep = sub.add_parser("s07-prep", help="strip a local record to the S07 schema and write the bundle and its manifest (results mode only)")
    prep.add_argument("record", type=Path)
    prep.add_argument("--bundle-out", type=Path, required=True)
    prep.add_argument("--manifest-out", type=Path, required=True)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code else 0
    try:
        if args.command == "example":
            text = render(run_example(args.case, args.base))
            if args.out:
                args.out.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
            return 0
        record = json.loads(args.record.read_text(encoding="utf-8"))
        result = prepare(record)
        args.bundle_out.write_text(render(result.bundle), encoding="utf-8")
        args.manifest_out.write_text(render(result.manifest), encoding="utf-8")
        return 0
    except json.JSONDecodeError as exc:
        return _refuse(f"the file is not valid JSON (line {exc.lineno}, column {exc.colno})")
    except OSError:
        return _refuse("a file could not be read or written")
    except ValidationError as exc:
        return _refuse(_where(exc))
    except BundleInvalid as exc:
        return _refuse("bundle invalid at " + ", ".join(str(p) for p in getattr(exc, "paths", ())))
    except PrepRefused as exc:
        return _refuse(exc.code)


if __name__ == "__main__":
    sys.exit(main())
