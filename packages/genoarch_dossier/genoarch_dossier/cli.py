"""Command line: `python -m genoarch_dossier render input.json --format md|html|json --out DIR` and `python -m genoarch_dossier check input.json`.

Exit codes: 0 done; 1 the output folder cannot be written; 2 usage error; 3 input unreadable or invalid;
4 PII guard refusal; 5 wording guard failure; 6 numbers guard failure.
Nothing is written to the output folder unless every guard passes for every requested format.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .errors import DossierError, InputError
from .pipeline import FORMATS, build, load_json, render


def _read(path: str) -> str:
    try:
        return Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise InputError("V01", "", "the input file cannot be read as UTF-8 text") from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="genoarch_dossier", description="Render a research findings dossier from stage results (research use only).")
    sub = parser.add_subparsers(dest="command", required=True)
    render_cmd = sub.add_parser("render", help="validate, guard and render an input file")
    render_cmd.add_argument("input", help="input JSON file (schema genoarch.dossier.input/1)")
    render_cmd.add_argument("--format", action="append", choices=FORMATS, dest="formats", help="output format; repeat for several (default: html)")
    render_cmd.add_argument("--out", required=True, help="output folder; files are named dossier.json, dossier.md and dossier.html")
    check_cmd = sub.add_parser("check", help="validate and guard an input file without writing anything")
    check_cmd.add_argument("input")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command line; returns the exit code."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return int(stop.code or 0)
    try:
        dossier = build(load_json(_read(args.input)))
        if args.command == "check":
            print("ok: the input passes validation and the PII, wording and numbers guards")
            return 0
        formats = list(dict.fromkeys(args.formats or ["html"]))
        outputs = {fmt: render(dossier, fmt) for fmt in formats}
    except DossierError as error:
        print(str(error), file=sys.stderr)
        return error.exit_code
    out = Path(args.out)
    try:
        out.mkdir(parents=True, exist_ok=True)
        for fmt, text in outputs.items():
            target = out / f"dossier.{fmt}"
            target.write_bytes(text.encode("utf-8"))
            print(f"wrote {target}")
    except OSError:
        print("Dossier not written: the output folder cannot be created or written", file=sys.stderr)
        return 1
    return 0
