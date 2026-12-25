"""Command line: `python -m genoarch_target run BUNDLE.json [--out FILE]` assesses every target of a SYNTHETIC worked-example bundle and prints a summary table.

The output file (or stdout with `--json`) is canonical, sorted and indented JSON, byte-stable for the same bundle. No network is used.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .assess import assess_bundle
from .models import CaseBundle


def dump(outputs: Sequence[dict[str, Any]]) -> str:
    """The golden-file form: a list of outputs, sorted keys, two-space indent, UTF-8, final newline."""
    return json.dumps(list(outputs), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def summary_lines(outputs: Sequence[dict[str, Any]]) -> list[str]:
    """One line per target: gene, decision, direction, set and tier, offered rows, gate and abstention code."""
    lines = []
    for out in outputs:
        gene = out["target"]["gene"].get("symbol", out["target"]["gene"]["ensembl"])
        offered = out["modalities"]["supported"] + [c["id"] for c in out["modalities"]["conditional"]]
        gate = out.get("validity_gate", {}).get("gate", "-")
        code = out["abstentions"][0]["code"] if out["abstentions"] else "-"
        lines.append(
            f"{gene:8} {out['decision']:19} {out['direction']:12} set={'+'.join(out['mechanism']['set']) or '-':8} tier={out['mechanism']['tier']} "
            f"gate={gate:16} abstention={code} offered={','.join(offered) or '-'}"
        )
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m genoarch_target", description="Target assessment (research use only)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="assess a worked-example bundle")
    run.add_argument("bundle", type=Path)
    run.add_argument("--out", type=Path, help="write the full outputs as JSON here")
    run.add_argument("--json", action="store_true", help="print the full outputs instead of the summary")
    args = parser.parse_args(argv)
    bundle = CaseBundle.model_validate(json.loads(args.bundle.read_text(encoding="utf-8")))
    outputs = [a.output for a in assess_bundle(bundle)]
    if args.out:
        args.out.write_text(dump(outputs), encoding="utf-8")
    if args.json:
        sys.stdout.write(dump(outputs))
    else:
        print("\n".join(summary_lines(outputs)))
        print("Research use only; not a treatment recommendation.")
    return 0
