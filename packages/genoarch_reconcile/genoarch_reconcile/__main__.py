"""Command line: run one step on a JSON file, or re-run the shipped synthetic examples and compare them with their golden files.

    python -m genoarch_reconcile reconcile INPUT.json [--resources R.json] [--certificate C.json]
    python -m genoarch_reconcile 5a INPUT.json --ontology SLICE.json
    python -m genoarch_reconcile 5b INPUT.json
    python -m genoarch_reconcile 6a INPUT.json
    python -m genoarch_reconcile check-examples [--dir DIR]

Input files may carry a `_label` key (the SYNTHETIC header); it is read and dropped. Output is sorted, indented JSON on standard output. Research use only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ._base import dump
from .assay import run_6a
from .models_s05 import CalibrationCertificate, S05Input, S05Resources
from .models_sb5 import S5aInput, S5bInput, S6aInput
from .nextbest import rank_candidates
from .ontology import OntologyView
from .reconcile import reconcile
from .reverse import build_checklist

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def read_json(path: Path | str) -> dict[str, Any]:
    """A JSON object from a file; the `_label` header is dropped."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    doc.pop("_label", None)
    return doc


def render(obj: dict[str, Any]) -> str:
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def run_reconcile(input_path: str, resources: str | None = None, certificate: str | None = None) -> dict[str, Any]:
    cert = CalibrationCertificate(**read_json(certificate)) if certificate else None
    res = S05Resources(**read_json(resources)) if resources else None
    return dump(reconcile(S05Input(**read_json(input_path)), res, cert))


def check_examples(directory: Path = EXAMPLES) -> int:
    """Re-run every example named in `manifest.json` and compare with its golden file; print PASS or FAIL per example. Returns the number of failures."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    failures = 0
    for item in manifest["examples"]:
        args = {k: str(directory / v) for k, v in item["args"].items()}
        step = item["step"]
        if step == "reconcile":
            got = run_reconcile(args["input"], args.get("resources"), args.get("certificate"))
        elif step == "5a":
            got = dump(build_checklist(S5aInput(**read_json(args["input"])), OntologyView.from_slice(read_json(args["ontology"]))))
        elif step == "5b":
            got = dump(rank_candidates(S5bInput(**read_json(args["input"]))))
        else:
            got = dump(run_6a(S6aInput(**read_json(args["input"]))))
        want = (directory / item["golden"]).read_text(encoding="utf-8")
        ok = render(got) == want
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {item['id']}  [{item['golden']}]")
    print(f"SUMMARY {len(manifest['examples']) - failures} of {len(manifest['examples'])} examples reproduce their golden output")
    return failures


def _refuse(exc: ValidationError) -> int:
    """Say where an input is invalid and why (error type), never what the value was: a value may be a genotype, a name or free text."""
    lines = []
    for err in exc.errors():
        where = ".".join(str(p) if isinstance(p, int) or str(p).isidentifier() else "<key>" for p in err["loc"])
        if err["type"] == "extra_forbidden":
            where = where.rsplit(".", 1)[0] + ".<extra field>" if "." in where else "<extra field>"
        lines.append(f"  {where or '<input>'}: {err['type']}")
    sys.stderr.write(f"input refused: {len(lines)} problem(s); values are not shown\n" + "\n".join(lines[:20]) + "\n")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m genoarch_reconcile", description="Step 5 (S05, 5a, 5b, 6a). Research use only; synthetic examples only.")
    sub = parser.add_subparsers(dest="step", required=True)
    p = sub.add_parser("reconcile")
    p.add_argument("input")
    p.add_argument("--resources")
    p.add_argument("--certificate")
    p = sub.add_parser("5a")
    p.add_argument("input")
    p.add_argument("--ontology", required=True)
    for name in ("5b", "6a"):
        sub.add_parser(name).add_argument("input")
    p = sub.add_parser("check-examples")
    p.add_argument("--dir", default=str(EXAMPLES))
    args = parser.parse_args(argv)
    if args.step == "check-examples":
        return 1 if check_examples(Path(args.dir)) else 0
    try:
        if args.step == "reconcile":
            out = run_reconcile(args.input, args.resources, args.certificate)
        elif args.step == "5a":
            out = dump(build_checklist(S5aInput(**read_json(args.input)), OntologyView.from_slice(read_json(args.ontology))))
        elif args.step == "5b":
            out = dump(rank_candidates(S5bInput(**read_json(args.input))))
        else:
            out = dump(run_6a(S6aInput(**read_json(args.input))))
    except ValidationError as exc:
        return _refuse(exc)
    sys.stdout.write(render(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
