"""Command line for the QA gate: validate files, run the T1 runner, check wording, sync the registry, render the numbers section.

    python -m genoarch_qa validate FILE
    python -m genoarch_qa t1 SPEC_DIR [--target R2] [--release-id ID] [--property-cases N] [--out FILE]
    python -m genoarch_qa headline FILE...
    python -m genoarch_qa registry-sync SPEC_DIR
    python -m genoarch_qa numbers-moved OLD_MANIFEST NEW_MANIFEST REGISTER [--causes FILE]

Every command reads files and prints; none uses the network and none writes into the spec directory.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from pydantic import ValidationError

from . import t1
from .models import GateVerdict, GateVerdictFile, GoldenCase, GoldenManifest, LeakageRecordFile
from .notes import NumbersRegister, render_numbers_moved
from .registry import load_registry, registry_sync
from .wording import check_headline_pair_files


def _read(path: str) -> object:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def verdict_json(verdict: GateVerdict) -> str:
    """The verdict as stable JSON text: wire names, sorted keys, two-space indent, trailing newline."""
    return json.dumps(verdict.model_dump(mode="json", by_alias=True), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _kind(doc: object) -> str:
    if isinstance(doc, dict):
        if "verdicts" in doc:
            return "gate_verdict_file"
        if "records" in doc:
            return "leakage_record_file"
        if "cases" in doc:
            return "golden_manifest"
        if "rows" in doc and "verdict" in doc:
            return "gate_verdict"
        if "case_id" in doc:
            return "golden_case"
    return "unknown"


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate one JSON file against the model its top-level keys name; print the rule ids of any failure."""
    models = {"gate_verdict_file": GateVerdictFile, "leakage_record_file": LeakageRecordFile, "golden_manifest": GoldenManifest, "gate_verdict": GateVerdict,
              "golden_case": GoldenCase}
    doc = _read(args.file)
    kind = _kind(doc)
    if kind == "unknown":
        print("not a gate verdict, golden manifest, golden case or leakage record file")
        return 2
    try:
        models[kind].model_validate(doc)
    except ValidationError as exc:
        print(f"{kind}: INVALID")
        for e in exc.errors():
            print(f"  {e['type']} at {'.'.join(str(p) for p in e['loc'])}: {e['msg']}")
        return 1
    print(f"{kind}: ok")
    return 0


def cmd_t1(args: argparse.Namespace) -> int:
    """Run the T1 runner over a spec directory and print the counts; write the verdict JSON with --out."""
    spec_dir = Path(args.spec_dir)
    if not spec_dir.is_dir():
        print("spec directory not found")
        return 2
    registry = load_registry()
    run = t1.run_t1(spec_dir, property_cases=args.property_cases)
    verdict = t1.t1_verdict(registry, run, args.target, args.release_id)
    for line in run.log:
        print(line)
    counts = t1.status_counts(verdict)
    print(f"target {verdict.target}: {len(verdict.rows)} criteria; " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    print(f"verdict: {verdict.verdict}")
    if verdict.message:
        print(verdict.message)
    if args.out:
        Path(args.out).write_text(verdict_json(verdict), encoding="utf-8")
        print(f"verdict written to {args.out}")
    return 0


def cmd_headline(args: argparse.Namespace) -> int:
    """Check text files for a headline figure without its strict sibling."""
    found = check_headline_pair_files([Path(p) for p in args.files])
    for path, findings in sorted(found.items()):
        for f in findings:
            print(f"{path}:{f.line}: {f.code} {f.match}: {f.detail}")
    print(f"{len(args.files)} file(s) checked, {sum(len(v) for v in found.values())} finding(s)")
    return 1 if found else 0


def cmd_registry_sync(args: argparse.Namespace) -> int:
    """Check every registry quote against the spec directory."""
    report = registry_sync(load_registry(), Path(args.spec_dir))
    print(f"missing files: {report.missing_files or 'none'}; missing quotes: {report.missing_quotes or 'none'}; "
          f"changed specs: {report.changed_specs or 'none'}")
    return 0 if report.ok else 1


def cmd_numbers_moved(args: argparse.Namespace) -> int:
    """Print the "Numbers that moved" section for two manifests and a register."""
    causes = _read(args.causes) if args.causes else None
    sys.stdout.write(render_numbers_moved(GoldenManifest.model_validate(_read(args.old)), GoldenManifest.model_validate(_read(args.new)),
                                          NumbersRegister.model_validate(_read(args.register)), causes))  # type: ignore[arg-type]
    return 0


def build_parser() -> argparse.ArgumentParser:
    """The argument parser."""
    parser = argparse.ArgumentParser(prog="genoarch-qa", description="Genoarch quality gate, release-1 slice (research use only)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="validate a gate verdict, golden manifest or leakage record file")
    p.add_argument("file")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("t1", help="run the T1 runner over the stage spec examples")
    p.add_argument("spec_dir")
    p.add_argument("--target", choices=("R1", "R2"), default="R2")
    p.add_argument("--release-id", default="T1-SYNTHETIC-RUN")
    p.add_argument("--property-cases", type=int, default=t1.PROPERTY_CASES)
    p.add_argument("--out")
    p.set_defaults(func=cmd_t1)
    p = sub.add_parser("headline", help="check text files for a headline figure without its strict sibling")
    p.add_argument("files", nargs="+")
    p.set_defaults(func=cmd_headline)
    p = sub.add_parser("registry-sync", help="check the registry quotes against a spec directory")
    p.add_argument("spec_dir")
    p.set_defaults(func=cmd_registry_sync)
    p = sub.add_parser("numbers-moved", help="render the Numbers that moved section")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("register")
    p.add_argument("--causes")
    p.set_defaults(func=cmd_numbers_moved)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
