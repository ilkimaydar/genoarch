"""Command line over the package (SF4 task 10): `python -m genoarch_interop_ext.cli <command>`.

Commands: `build-openapi [--out FILE]`, `check-openapi FILE`, `diff-openapi OLD NEW --today YYYY-MM-DD [--changelog FILE]`, `import-check PROFILE
FILE [--build GRCh38]`,
`notebook RUN_ID --out FILE --lock-out FILE [--pin NAME=VERSION ...] [--include-genotypes]`. Nothing is sent anywhere. The diff command needs `--today` because
nothing here reads a clock; it exits 1 when the gate finds a breaking change. A real generated SDK (openapi-python-client) is not built.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import IO, Optional

from .api_contract import build_document, dump_document
from .api_diff import check_document, diff_documents
from .common import dump_json
from .notebook import NotebookError, build_notebook, check_notebook, dump_notebook
from .sdk import SdkError, validate_import_locally
from .settings import DEFAULT_SETTINGS


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="genoarch_interop_ext", description="Research use only. Interoperability helpers; nothing is sent anywhere.")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build-openapi", help="write the OpenAPI document")
    build.add_argument("--out")
    check = sub.add_parser("check-openapi", help="check a document's structure")
    check.add_argument("path")
    diff = sub.add_parser("diff-openapi", help="breaking-change gate between two documents")
    diff.add_argument("old")
    diff.add_argument("new")
    diff.add_argument("--today", required=True)
    diff.add_argument("--changelog")
    local = sub.add_parser("import-check", help="validate a file locally with the same library the server uses")
    local.add_argument("profile")
    local.add_argument("path")
    local.add_argument("--build")
    nb = sub.add_parser("notebook", help="write a notebook and its lock file for a run")
    nb.add_argument("run_id")
    nb.add_argument("--out", required=True)
    nb.add_argument("--lock-out", required=True)
    nb.add_argument("--pin", action="append", default=[])
    nb.add_argument("--include-genotypes", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, out: Optional[IO[str]] = None, err: Optional[IO[str]] = None) -> int:
    """Run one command; returns the exit status (0 pass, 1 a check or gate failed, 2 bad input)."""
    out, err = out or sys.stdout, err or sys.stderr
    try:
        args = _parser().parse_args(list(argv) if argv is not None else None)
    except SystemExit as exit_info:
        return int(exit_info.code or 0)
    try:
        if args.command == "build-openapi":
            text = dump_document(build_document(DEFAULT_SETTINGS))
            if args.out:
                Path(args.out).write_text(text, encoding="utf-8", newline="\n")
            else:
                out.write(text)
            return 0
        if args.command == "check-openapi":
            problems = check_document(json.loads(Path(args.path).read_text(encoding="utf-8")))
            for problem in problems:
                out.write(problem + "\n")
            out.write("openapi check: " + ("FAIL" if problems else "PASS") + "\n")
            return 1 if problems else 0
        if args.command == "diff-openapi":
            changelog = Path(args.changelog).read_text(encoding="utf-8") if args.changelog else ""
            old, new = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (args.old, args.new))
            report = diff_documents(old, new, today=date.fromisoformat(args.today), changelog=changelog)
            out.write(dump_json(report.to_dict()))
            return 0 if report.ok else 1
        if args.command == "import-check":
            raw = Path(args.path).read_text(encoding="utf-8")
            payload = json.loads(raw) if args.profile == "phenopacket-v2" else raw
            result = validate_import_locally(args.profile, payload, build=args.build)
            out.write(dump_json(result))
            return 0 if result["ok"] else 1
        if args.command == "notebook":
            pins = dict(item.split("=", 1) for item in args.pin)
            export = build_notebook(args.run_id, pins, include_genotypes=args.include_genotypes)
            problems = check_notebook(export.artefact, allow_genotypes=args.include_genotypes)
            if problems:
                err.write("notebook check failed\n")
                return 1
            Path(args.out).write_text(dump_notebook(export.artefact), encoding="utf-8", newline="\n")
            Path(args.lock_out).write_text(export.lock_text, encoding="utf-8", newline="\n")
            out.write(f"content_sha256 {export.content_sha256}\n")
            return 0
    except (OSError, ValueError, SdkError, NotebookError) as error:
        err.write(f"error: {type(error).__name__}\n")
        return 2
    return 2  # pragma: no cover - argparse requires a command


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
