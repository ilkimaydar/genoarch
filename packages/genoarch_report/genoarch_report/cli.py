"""Command line: `python -m genoarch_report <command>`.

    build INPUT.json [--format json|md|html] [--out FILE] [--cards CARD_INPUTS.json] [--provenance-log LOG.json] [--template-version V]
    check REPORT.json --input INPUT.json [--provenance-log LOG.json]
    cards CARD_INPUTS.json [--out FILE]
    schema [--dir DIR] [--write | --check]
    examples [--dir DIR] [--write | --check]

Exit codes: 0 done, 1 a `--check` found a difference or a stored report failed verification, 2 the input was refused or the usage was wrong. Refusals print one
per line as `S17-REFUSE-<CODE>: <message> [<pointer>]` on standard error. Nothing is read from the network or the environment.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from .assemble import assemble_or_refuse
from .cards import build_cards, built_cards, card_gaps, card_refs, input_label, parse_card_inputs
from .errors import Refusal
from .examples import bundle_text, check_examples, write_examples
from .render import FORMATS, render
from .schema import check_schemas, write_schemas
from .templates import TEMPLATE_VERSION
from .verify import verify_report

PACKAGE_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _read(path: str) -> Any:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def _emit(text: str, out: Optional[str]) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _print_refusals(refusals: Sequence[Refusal]) -> None:
    for item in refusals:
        suffix = f" [{item.pointer}]" if item.pointer else ""
        print(f"{item.code}: {item.message}{suffix}", file=sys.stderr)


def _build(args: argparse.Namespace) -> int:
    raw = _read(args.input)
    log = _read(args.provenance_log) if args.provenance_log else None
    cards, refs, gaps = [], [], []
    if args.cards:
        results = build_cards(parse_card_inputs(_read(args.cards)))
        cards, refs, gaps = built_cards(results), card_refs(results), card_gaps(results)
    report, refusals = assemble_or_refuse(raw, provenance_log=log, template_version=args.template_version, card_refs=refs, card_gaps=gaps)
    if report is None:
        _print_refusals(refusals)
        return 2
    note = raw.get("_label") if isinstance(raw, dict) else None  # a note on the input travels with every rendering
    _emit(render(report, args.format, cards, note), args.out)
    return 0


def _check(args: argparse.Namespace) -> int:
    log = _read(args.provenance_log) if args.provenance_log else None
    refusals = verify_report(_read(args.report), _read(args.input), provenance_log=log)
    if refusals:
        _print_refusals(refusals)
        return 1
    print("report verified: every check passed")
    return 0


def _cards(args: argparse.Namespace) -> int:
    raw = _read(args.input)
    _emit(bundle_text(parse_card_inputs(raw), input_label(raw)), args.out)
    return 0


def _schema(args: argparse.Namespace) -> int:
    directory = Path(args.dir)
    if args.check:
        stale = check_schemas(directory)
        for name in stale:
            print(f"schema file differs or is missing: {name}", file=sys.stderr)
        return 1 if stale else 0
    for path in write_schemas(directory):
        print(f"wrote {path}")
    return 0


def _examples(args: argparse.Namespace) -> int:
    directory = Path(args.dir)
    if args.check:
        stale = check_examples(directory)
        for name in stale:
            print(f"example file differs or is missing: {name}", file=sys.stderr)
        return 1 if stale else 0
    for path in write_examples(directory):
        print(f"wrote {path}")
    return 0


def parser() -> argparse.ArgumentParser:
    """The argument parser."""
    top = argparse.ArgumentParser(prog="genoarch_report", description="Research findings report (S17): research use only, no clinical use.")
    sub = top.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="assemble a report from an input file and render it")
    build.add_argument("input", help="input JSON file, or - for standard input")
    build.add_argument("--format", choices=FORMATS, default="json")
    build.add_argument("--out", help="write here instead of standard output")
    build.add_argument("--cards", help="17e card inputs file: cards are built, named in the report and printed in its appendix")
    build.add_argument("--provenance-log", help="a hash-chained provenance log (JSON list of events) that every event id must belong to")
    build.add_argument("--template-version", default=TEMPLATE_VERSION)
    build.set_defaults(run=_build)

    check = sub.add_parser("check", help="verify a stored report against the input it was built from")
    check.add_argument("report")
    check.add_argument("--input", required=True)
    check.add_argument("--provenance-log")
    check.set_defaults(run=_check)

    cards = sub.add_parser("cards", help="build the 17e method cards of a card inputs file and print them with their three surfaces")
    cards.add_argument("input")
    cards.add_argument("--out")
    cards.set_defaults(run=_cards)

    for name, run, help_text in (
        ("schema", _schema, "write or check the JSON Schema files"),
        ("examples", _examples, "write or check the generated example files"),
    ):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("--dir", default=str(PACKAGE_EXAMPLES))
        mode = sp.add_mutually_exclusive_group()
        mode.add_argument("--write", action="store_true", help="write the files (the default)")
        mode.add_argument("--check", action="store_true", help="exit 1 if a file differs from what the code produces")
        sp.set_defaults(run=run)
    return top


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command line and return the exit code."""
    args = parser().parse_args(argv)
    try:
        return int(args.run(args))
    except (OSError, ValueError) as error:  # unreadable or malformed files, a card mismatch
        print(f"error: {error}", file=sys.stderr)
        return 2
