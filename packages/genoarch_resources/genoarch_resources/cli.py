"""Command line: ``python -m genoarch_resources <command>``.

Commands: ``gen-docs`` (write docs/LICENCE_REGISTER.md), ``check`` (exit 1 when that file is out of date, the ENG-005 guard),
``list`` (a table of rows that pass the filters), ``summary``, ``owner-actions`` and ``conflicts``.

Exit codes: 0 success; 1 the document is out of date (``check``) or a BLOCK was found (``conflicts``); 2 a usage or validation error.
Nothing here reaches the network.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from .asof import ON_OR_BEFORE, RULES
from .docs import check_licence_register, class_counts_by_source, count_rows, text_table, write_licence_register
from .enums import Cost, IntendedUse, Kind, LicenceClass, Severity, Status
from .errors import AmbiguousReleaseError, RegisterValidationError
from .loaders import parse_iso_date
from .register import Register

PACKAGE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SEED_DIR = PACKAGE_DIR / "seed"
DEFAULT_DOC = PACKAGE_DIR.parent.parent / "docs" / "LICENCE_REGISTER.md"
NAME_LIMIT = 44


def _non_empty(value: str) -> str:
    """argparse type: refuse an empty string, so an unset shell variable cannot silently switch an option off."""
    if not value.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def _out(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def _err(text: str) -> None:
    sys.stderr.write(text + "\n")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="genoarch_resources", description="Resource register, licence conflicts and the licence register document (research use only)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--register",
            action="append",
            type=_non_empty,
            default=None,
            metavar="PATH",
            help=f"register TSV file (repeatable); default: every *.tsv in {DEFAULT_SEED_DIR.name}/",
        )
        p.add_argument("--lenient", action="store_true", help="skip invalid rows and report them on stderr instead of failing")

    gen = sub.add_parser("gen-docs", help="write the licence register document")
    common(gen)
    gen.add_argument("--output", type=_non_empty, default=None, metavar="PATH", help="document to write (default: docs/LICENCE_REGISTER.md of the repository)")

    chk = sub.add_parser("check", help="exit 1 when the committed document differs from a fresh one")
    common(chk)
    chk.add_argument("--doc", type=_non_empty, default=None, metavar="PATH", help="committed document (default: docs/LICENCE_REGISTER.md of the repository)")

    lst = sub.add_parser("list", help="print the rows that pass the filters")
    common(lst)
    lst.add_argument("--free", action="store_true", help="only rows whose cost is known to be FREE (no account needed)")
    lst.add_argument(
        "--max-cost", choices=[str(c) for c in Cost if c is not Cost.UNKNOWN], default=None, help="cost ceiling (a row with UNKNOWN cost never passes)"
    )
    lst.add_argument("--commercial", action="store_true", help="only rows whose commercial use is YES")
    lst.add_argument("--asof", type=_non_empty, default=None, metavar="YYYY-MM-DD", help="newest release of each series dated on or before this day")
    lst.add_argument("--asof-rule", choices=list(RULES), default=ON_OR_BEFORE)
    lst.add_argument(
        "--status",
        action="append",
        default=None,
        choices=[str(s) for s in Status],
        help="keep this status (repeatable); default leaves out CANDIDATE and REJECTED",
    )
    lst.add_argument("--include-unverified", action="store_true", help="also list CANDIDATE rows")
    lst.add_argument("--kind", choices=[str(k) for k in Kind], default=None)
    lst.add_argument(
        "--class", dest="licence_class", action="append", default=None, choices=[str(c) for c in LicenceClass], help="keep this licence class (repeatable)"
    )
    lst.add_argument("--format", choices=["table", "tsv"], default="table")

    summ = sub.add_parser("summary", help="counts by licence class, status and kind")
    common(summ)

    own = sub.add_parser("owner-actions", help="rows that wait for a person (nothing is accepted or requested by this tool)")
    common(own)

    con = sub.add_parser("conflicts", help="licence conflicts of a stage's resources for an intended use; exit 1 when any is a BLOCK")
    common(con)
    con.add_argument("--use", required=True, choices=[str(u) for u in IntendedUse])
    con.add_argument("ids", nargs="+", metavar="RESOURCE_ID")
    return parser


def _paths(args: argparse.Namespace) -> List[Path]:
    if args.register:
        return [Path(p) for p in args.register]
    found = sorted(DEFAULT_SEED_DIR.glob("*.tsv")) if DEFAULT_SEED_DIR.is_dir() else []
    return found


def _load(args: argparse.Namespace) -> Optional[Register]:
    paths = _paths(args)
    if not paths:
        _err(f"no register files: pass --register PATH or put TSV files in {DEFAULT_SEED_DIR}")
        return None
    missing = [p for p in paths if not p.is_file()]
    if missing:
        _err("register file not found: " + ", ".join(str(p) for p in missing))
        return None
    try:
        register = Register.from_files(paths, strict=not args.lenient)
    except RegisterValidationError as exc:
        _err(str(exc))
        return None
    if args.lenient:
        for issue in register.issues:
            _err(str(issue))
    return register


def _cmd_gen_docs(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    target = Path(args.output) if args.output is not None else DEFAULT_DOC
    write_licence_register(register, target)
    _out(f"wrote {count_rows(len(register))} to {target}")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    ok, message = check_licence_register(register, Path(args.doc) if args.doc is not None else DEFAULT_DOC)
    _out(message)
    return 0 if ok else 1


def _cmd_list(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    if args.free and args.max_cost:
        _err("use either --free or --max-cost, not both")
        return 2
    ceiling = Cost.FREE if args.free else (Cost.parse(args.max_cost) if args.max_cost else None)
    asof: Optional[date] = None
    if args.asof is not None:
        try:
            asof = parse_iso_date(args.asof)
        except ValueError as exc:
            _err(str(exc))
            return 2
    try:
        rows = register.select(
            asof=asof,
            asof_rule=args.asof_rule,
            max_cost=ceiling,
            commercial=args.commercial or None,
            kind=Kind.parse(args.kind) if args.kind else None,
            licence_classes=[LicenceClass.parse(c) for c in args.licence_class] if args.licence_class else None,
            status=[Status.parse(s) for s in args.status] if args.status else None,
            include_unverified=args.include_unverified,
        )
    except AmbiguousReleaseError as exc:
        _err(str(exc))
        return 2
    headers = ["Id", "Resource", "Kind", "Class", "Cost", "Commercial", "Status", "Release date"]
    table = [
        [
            r.id,
            " ".join(r.name.split())[:NAME_LIMIT],
            str(r.kind),
            f"{r.licence_class} ({r.platform_class})",
            str(r.cost),
            str(r.commercial_use),
            str(r.status),
            r.release_date.isoformat() if r.release_date else "-",
        ]
        for r in rows
    ]
    if args.format == "tsv":
        _out("\t".join(headers))
        for row in table:
            _out("\t".join(row))
    else:
        for line in text_table(headers, table):
            _out(line)
        _out(f"{len(rows)} of {count_rows(len(register))}")
    if ceiling is not None:
        unknown = sum(1 for r in register if r.cost is Cost.UNKNOWN)
        if unknown:
            _err(f"note: rows with an UNKNOWN cost never pass a cost ceiling (here: {unknown})")
    if asof is not None:
        undated = sum(1 for r in register if r.release_date is None)
        if undated:
            _err(f"note: rows without a release date are withheld by --asof (here: {undated})")
    return 0


def _cmd_summary(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    _out(f"Rows loaded: {len(register)}")
    for source in register.sources:
        _out(f"  {source.file}: {source.rows} rows ({source.dialect} layout, sha256 {source.sha256[:12]})")
    _out()
    headers, rows = class_counts_by_source(register)
    for line in text_table(headers, rows):
        _out(line)
    _out()
    for line in text_table(["Status", "Rows"], [[k, str(v)] for k, v in register.counts_by_status().items()]):
        _out(line)
    _out()
    for line in text_table(["Kind", "Rows"], [[k, str(v)] for k, v in register.counts_by_kind().items()]):
        _out(line)
    return 0


def _cmd_owner_actions(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    actions = register.owner_actions()
    table = [
        [a.resource_id, " ".join(a.name.split())[:NAME_LIMIT], str(a.kind), str(a.licence_class), a.evidence_url or a.landing_url or "not recorded"]
        for a in actions
    ]
    for line in text_table(["Id", "Resource", "Action", "Class", "Read first"], table):
        _out(line)
    _out(f"Rows waiting for a person: {len(actions)}. This tool accepts no terms and requests no access.")
    return 0


def _cmd_conflicts(args: argparse.Namespace) -> int:
    register = _load(args)
    if register is None:
        return 2
    found = register.licence_conflicts(args.ids, IntendedUse.parse(args.use))
    for item in found:
        _out(f"{item.severity}  {item.resource_id}  {item.code}  [{item.rule_id}; source {item.source_row or 'none'}]")
        _out(f"    {item.message}")
    blocks = sum(1 for item in found if item.severity is Severity.BLOCK)
    _out(f"Findings: {len(found)}, blocking: {blocks}, for use {args.use}")
    return 1 if blocks else 0


_COMMANDS = {
    "gen-docs": _cmd_gen_docs,
    "check": _cmd_check,
    "list": _cmd_list,
    "summary": _cmd_summary,
    "owner-actions": _cmd_owner_actions,
    "conflicts": _cmd_conflicts,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run one command and return its exit code. A usage error from argparse raises ``SystemExit(2)``."""
    args = _parser().parse_args(list(argv) if argv is not None else None)
    return _COMMANDS[args.command](args)


def run(argv: Optional[Sequence[str]] = None) -> int:
    """``main`` for the command line: a closed pipe (for example ``| head``) ends the program quietly with exit code 1."""
    try:
        code = main(argv)
        sys.stdout.flush()
        return code
    except BrokenPipeError:
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # keep the interpreter's final flush from failing again
        except (OSError, ValueError):
            pass
        return 1
