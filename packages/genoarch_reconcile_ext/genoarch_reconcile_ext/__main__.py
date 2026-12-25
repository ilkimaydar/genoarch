"""Command line: `python -m genoarch_reconcile_ext <command>`.

walkthrough      run the worked example and print the short reading (`--json` prints the full dictionary, `--write-golden` rewrites the golden files)
check-examples   one PASS or FAIL line per example file and golden file, then a SUMMARY line; exit code 1 on any FAIL
contract         print the stage registration proposal for the owner (nothing is registered)
decisions        print the table of DEFAULT_ASSUMED decisions

An error prints the field places of the failure and never the values; the exit code is then 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from pydantic import ValidationError

from . import contract, walkthrough
from ._base import SYNTHETIC_NOTICE, error_places
from .defaults import DECISIONS, DEFAULT_SETTINGS

TEXT_EXAMPLES = ("hpoa_slice.synthetic.tsv", "assay_upload.synthetic.csv")
JSON_EXAMPLES = (
    "worked_case.synthetic.json",
    "attestations.synthetic.json",
    "score_snapshot.synthetic.json",
    "s5b.input.synthetic.json",
    "s05.input.synthetic.json",
    "s05_resources.synthetic.json",
    "s05_certificate.synthetic.json",
)
GOLDEN_FILES = {"walkthrough.json": lambda out: walkthrough.to_json(out), "walkthrough.txt": lambda out: walkthrough.to_text(out)}


def check_examples(folder: Path = walkthrough.EXAMPLES) -> list[tuple[str, bool]]:
    """(name, passed) for every example: the notice is present, and every golden file equals what the walkthrough prints now, byte for byte."""
    results: list[tuple[str, bool]] = []
    for name in TEXT_EXAMPLES:
        first = (folder / name).read_text(encoding="utf-8").splitlines()[0]
        results.append((name, first == SYNTHETIC_NOTICE))
    for name in JSON_EXAMPLES:
        results.append((name, json.loads((folder / name).read_text(encoding="utf-8")).get("synthetic_notice") == SYNTHETIC_NOTICE))
    out = walkthrough.run(DEFAULT_SETTINGS, folder)
    for name, render in GOLDEN_FILES.items():
        path = folder / "golden" / name
        results.append((f"golden/{name}", path.exists() and path.read_bytes() == render(out).encode("utf-8")))
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="genoarch_reconcile_ext", description="Research-use-only extension of the reconciliation package; synthetic examples only."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("walkthrough")
    w.add_argument("--json", action="store_true")
    w.add_argument("--write-golden", action="store_true")
    sub.add_parser("check-examples")
    sub.add_parser("contract")
    sub.add_parser("decisions")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "walkthrough":
            out = walkthrough.run()
            if args.write_golden:
                for name, render in GOLDEN_FILES.items():
                    (walkthrough.GOLDEN / name).write_bytes(render(out).encode("utf-8"))
            sys.stdout.write(walkthrough.to_json(out) if args.json else walkthrough.to_text(out))
        elif args.cmd == "check-examples":
            res = check_examples()
            for name, ok in res:
                print(("PASS " if ok else "FAIL ") + name)
            bad = sum(not ok for _, ok in res)
            print(f"SUMMARY {len(res) - bad} passed, {bad} failed")
            return 1 if bad else 0
        elif args.cmd == "contract":
            sys.stdout.write(contract.registration_text(contract.a10_registration()) + "\n")
        else:
            for d in DECISIONS:
                print(f"{d.decision_id}\t{', '.join(d.settings) or 'structural'}\t{d.summary}")
    except ValidationError as exc:
        print("invalid input at: " + ", ".join(error_places(exc)), file=sys.stderr)
        return 2
    except (ValueError, OSError) as exc:
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
