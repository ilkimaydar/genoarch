"""Command line: `python -m genoarch_pedigree REQUEST.json [--json] [--draw]` runs Step 16 on a request file and prints a short result or the full JSON.

The file is read here, not in the library. Nothing is written, nothing is sent. An input that is not an S16 request prints its code (never a value) and exits 2.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Optional

from genoarch_schema import sha256_hex

from .drawing import pedigree_drawing
from .genotype import clean_genotypes
from .model import S16InputError
from .parse import apply_ext, read_family
from .run import run
from .validate import echo_safe, validate

USAGE = "usage: python -m genoarch_pedigree REQUEST.json [--json] [--draw]"


def summary_lines(output: dict) -> list[str]:
    """Six or so plain lines: verdict, origin, the numbers and the notice."""
    lines = [
        f"verdict: {output['verdict']}  family: {output['family_id']}  synthetic: {output['synthetic']}",
        f"people: {output['pedigree']['n_persons']}, typed: {output['pedigree']['n_typed']}",
    ]
    if output.get("origin"):
        lines.append(f"origin: {output['origin']['proband_origin']}")
    seg = output.get("segregation")
    if seg and seg.get("status") == "OK":
        grid = seg["sensitivity"]["n"] if seg["sensitivity"] else 0
        lines.append(
            f"bayes factor {seg['bayes_factor']:.2f}, worst case over {grid} settings {seg['conservative_bf']:.2f}, "
            f"points {seg['points']} ({seg['criterion']}, {seg['strength_tavtigian']}), ruleset {seg['ruleset']}"
        )
        lines.append("research triage item: a human must confirm it before it is used")
    elif seg:
        lines.append(f"segregation: {seg['status']} ({seg['why']})")
    for abstention in output["abstentions"]:
        lines.append(f"abstained: {abstention['code']} ({abstention['reason']})")
    lines.append(output["notice"])
    return lines


def _drawing_of(request: dict) -> dict:
    """The drawing data of the request's family: its people, the cleaned genotype calls and the structural findings.

    Like the other outputs of this command, it never echoes an id that fails the id-shape rule (a name, a date or an identifier look): it raises E_ID_SHAPE,
    which the command reports as a code, without the value.
    """
    pedigree, _ = apply_ext(read_family(request["family"]).pedigree, request.get("ext"))
    pedigree = replace(pedigree, proband=request.get("proband_id") or pedigree.proband)
    genotypes, _ = clean_genotypes(pedigree, request.get("genotypes"))
    checks = validate(pedigree, mode=(request.get("candidate") or {}).get("inheritance"), require_proband=True)
    drawing = pedigree_drawing(pedigree, genotypes, checks=checks, synthetic=bool(request.get("synthetic", False)))
    shown = {value for row in drawing["table"] for value in (row["id"], row["father"], row["mother"]) if value}
    if any(echo_safe([value])[0] != value for value in shown):
        raise S16InputError("E_ID_SHAPE")
    return drawing


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point; returns the exit code (0 ran, 2 not a request)."""
    args = list(sys.argv[1:] if argv is None else argv)
    flags = {a for a in args if a.startswith("--")}
    files = [a for a in args if not a.startswith("--")]
    if len(files) != 1 or flags - {"--json", "--draw"}:
        print(USAGE)
        return 2
    try:
        request = json.loads(Path(files[0]).read_text(encoding="utf-8"))
        output = run(request, default_as_of=None)
        if "--draw" in flags:
            drawing = _drawing_of(request)
            drawing["family_id"] = output["family_id"]  # the safe family id that the other outputs show
            sys.stdout.write(json.dumps(drawing, indent=1, sort_keys=True, ensure_ascii=False) + "\n")  # the asked-for result, not a log line
            return 0
    except (OSError, ValueError, S16InputError) as error:
        print(f"not an S16 request: {getattr(error, 'code', type(error).__name__)}")
        return 2
    if "--json" in flags:
        print(json.dumps(output, indent=1, sort_keys=True, ensure_ascii=False))
        return 0
    print("\n".join(summary_lines(output)))
    print(f"output digest: {sha256_hex(output)[:16]}")
    return 0


__all__ = ["main", "summary_lines"]
