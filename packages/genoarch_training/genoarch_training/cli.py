"""Command line for genoarch_training: lint a case, check the gallery, check stage outputs, render the cards, cite a run. Reads files and prints; the only
write is the output folder of `cards`. No network.

    python -m genoarch_training lint FILE...
    python -m genoarch_training gallery [DIR]
    python -m genoarch_training check OUTPUTS.json [--dir DIR] [--strict]
    python -m genoarch_training cards OUT_DIR [--registry FILE] [--draft]
    python -m genoarch_training cite RECORD.json [--citations FILE] [--spec-hash HASH] [--case-id ID] [--synthetic]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .cite import CitationTable, CiteError, build_cite_block, render_plain_text
from .docs import IncompleteCardError, render_limitations, render_method_cards
from .manifest import verify_manifest
from .policy import lint_envelope
from .registry import load_registry
from .runner import check_outputs, render_report


def _read_json(path: str) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _read_labelled(path: str) -> dict:
    """Read a JSON object that may carry a `_label`; the label must start with SYNTHETIC (every input file of the worked example does) and is dropped."""
    data = dict(_read_json(path))  # type: ignore[call-overload]
    label = data.pop("_label", None)
    if label is not None and not str(label).startswith("SYNTHETIC"):
        raise ValueError("the _label of an input file must start with SYNTHETIC")
    return data


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point. Exit status 0 on success, 1 when a check finds a problem, 2 for a usage or file error."""
    parser = argparse.ArgumentParser(
        prog="genoarch_training", description="L11 demo cases, documentation and the docs gate (research use only; every case is synthetic)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("lint", help="lint demo-case files against the policy")
    p.add_argument("files", nargs="+")
    p = sub.add_parser("gallery", help="check a demo-case folder against its manifest")
    p.add_argument("dir", nargs="?", default=None)
    p = sub.add_parser("check", help="compare stage outputs ({'<case>.<stage>': output}) with the expected outputs")
    p.add_argument("outputs")
    p.add_argument("--dir", default=None)
    p.add_argument("--strict", action="store_true", help="a pair with no output also fails")
    p = sub.add_parser("cards", help="render the method cards and the limitations page as Markdown")
    p.add_argument("out")
    p.add_argument("--registry", default=None)
    p.add_argument("--draft", action="store_true", help="write the pages even when required fields are empty (each says UNVERIFIED)")
    p = sub.add_parser("cite", help="print the Cite this run block for a run record")
    p.add_argument("record")
    p.add_argument("--citations", default=None)
    p.add_argument("--spec-hash", default=None)
    p.add_argument("--case-id", default=None)
    p.add_argument("--synthetic", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "lint":
            bad = 0
            for name in args.files:
                problems = lint_envelope(_read_json(name))
                print(("OK   " if not problems else "FAIL ") + name)
                for problem in problems:
                    print("  " + str(problem))
                bad += bool(problems)
            return 1 if bad else 0
        if args.command == "gallery":
            problems = verify_manifest(Path(args.dir) if args.dir else None)
            print("gallery: " + ("OK" if not problems else f"{len(problems)} finding(s)"))
            for problem in problems:
                print("  " + str(problem))
            return 1 if problems else 0
        if args.command == "check":
            problems = verify_manifest(Path(args.dir) if args.dir else None)  # an expected file edited after the manifest was written is not compared silently
            if problems:
                print(f"check: the folder fails its manifest ({len(problems)} finding(s)); nothing was compared")
                for problem in problems:
                    print("  " + str(problem))
                return 1
            outputs = _read_labelled(args.outputs)
            reports = check_outputs(outputs, Path(args.dir) if args.dir else None)
            sys.stdout.write(render_report(reports))
            return 1 if any(r.status == "MISMATCH" or (args.strict and r.status == "NOT_RUN") for r in reports) else 0
        if args.command == "cards":
            registry = load_registry(Path(args.registry) if args.registry else None)
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            pages = render_method_cards(registry, strict=not args.draft)
            pages["known_limitations.md"] = render_limitations(registry)
            for name, text in pages.items():
                (out / name).write_text(text, encoding="utf-8")
            print(f"wrote {len(pages)} page(s) to {out}")
            return 0
        if args.command == "cite":
            table = CitationTable.model_validate(_read_labelled(args.citations)) if args.citations else CitationTable()
            block = build_cite_block(_read_json(args.record), table, spec_hash=args.spec_hash, case_id=args.case_id, synthetic_case=args.synthetic)  # type: ignore[arg-type]
            sys.stdout.write(render_plain_text(block))
            return 0
    except IncompleteCardError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, CiteError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
