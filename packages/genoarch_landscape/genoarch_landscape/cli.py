"""Command line: `python -m genoarch_landscape {summary,run,render} --input FILE --fixture FILE`. Offline; the fixture is a SYNTHETIC replay file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from .engine import run_landscape, run_population
from .render import render_markdown
from .sources import ReplaySources
from .synthetic import dump


def load_labelled(path: Path) -> dict[str, Any]:
    """Read a JSON example file. It must carry a `_label` that starts with SYNTHETIC; the label is removed before validation (the models reject
    unknown fields)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not str(data.get("_label", "")).startswith("SYNTHETIC"):
        raise SystemExit(f"{path.name}: the file has no SYNTHETIC label; this build runs on synthetic input only")
    return data


def run_files(input_path: Path, fixture_path: Path) -> tuple[Any, Any]:
    """Run both nodes over an example input file and a replay fixture file."""
    data, fixture = load_labelled(input_path), load_labelled(fixture_path)
    sources = ReplaySources(fixture)
    return run_landscape(data.get("landscape"), sources), run_population(data["population"], sources) if data.get("population") else None


def summary_lines(landscape: Any, population: Any) -> list[str]:
    lines = []
    for o in landscape.outputs:
        stratum = o.maturity.stratum if o.maturity else "none"
        lines.append(f"{o.candidate.rank} {o.candidate.disease.id} {o.status} mapping={o.mapping.status} stratum={stratum} stop={o.stop_rule.outcome}")
    for t in population.outputs if population else ():
        lines.append(f"{t.target.gene} group={t.group_definition} frame={t.frame.label} ({t.frame.rule_id})")
    lines += [f"banner: {b}" for b in landscape.banners]
    return lines


def dump_run(landscape: Any, population: Any) -> str:
    """Both nodes' outputs as one stable JSON text (sorted keys, two-space indent, LF), the text of the `run` command and of the golden file."""
    return dump(
        {
            "banners": list(landscape.banners),
            "landscape": [o.to_plain() for o in landscape.outputs],
            "population": [o.to_plain() for o in (population.outputs if population else ())],
        }
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="genoarch_landscape", description="S21 indication and unmet-need landscape. Research use only; synthetic input only.")
    parser.add_argument("command", choices=("summary", "run", "render"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--fixture", required=True, type=Path)
    args = parser.parse_args(argv)
    landscape, population = run_files(args.input, args.fixture)
    if args.command == "summary":
        sys.stdout.write("\n".join(summary_lines(landscape, population)) + "\n")
    elif args.command == "run":
        sys.stdout.write(dump_run(landscape, population))
    else:
        sys.stdout.write(render_markdown(landscape, population))
    return 0
