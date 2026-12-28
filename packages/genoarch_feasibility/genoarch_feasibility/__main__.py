"""Command line: run one synthetic example bundle and print the notes.

    python -m genoarch_feasibility examples/s18_example.synthetic.json          # Markdown, one note per target
    python -m genoarch_feasibility examples/s18_example.synthetic.json --json   # the whole run as JSON

The bundle is a JSON file with `request` (the S18 request), `precedent_fixtures` (stored source results by target id), `regulatory_table` and an optional
`_label` line. Nothing is read from the network and no clock is read. Research use only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .documents import RegulatoryTable
from .engine import run
from .models import RequestRejected, RunResult, parse_request
from .precedent import PrecedentFixture, ReplayPrecedentSource
from .render import render_markdown, render_run_json

BUNDLE_KEYS = {"_label", "request", "precedent_fixtures", "regulatory_table"}


def run_bundle(bundle: dict[str, Any]) -> RunResult:
    """Run a bundle (see the module docstring) and return the result. An unknown top-level key or a request outside the closed schema is refused."""
    if set(bundle) - BUNDLE_KEYS:
        raise RequestRejected("bundle: unknown top-level key")
    request = parse_request(bundle["request"])
    source = ReplayPrecedentSource({key: PrecedentFixture.model_validate(value) for key, value in bundle.get("precedent_fixtures", {}).items()})
    table = RegulatoryTable.model_validate(bundle["regulatory_table"]) if "regulatory_table" in bundle else None
    return run(request, precedent_source=source, regulatory_table=table)


def render_run_markdown(result: RunResult, label: Optional[str] = None) -> str:
    """Every note as Markdown, separated by a rule line, then the audit events as one line each (metadata only)."""
    parts = [render_markdown(note) for note in result.notes]
    text = "\n---\n\n".join(parts)
    if result.audit_events:
        text += (
            "\n---\n\nAudit events (metadata only)\n\n" + "\n".join(f"- {e.action}; rule {e.rule_id}; target {e.target_id}" for e in result.audit_events) + "\n"
        )
    return (f"{label}\n\n" if label else "") + text


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point; returns the exit code (0 ran, 2 the bundle was refused)."""
    parser = argparse.ArgumentParser(prog="genoarch_feasibility", description="Run a synthetic S18 bundle offline (research use only).")
    parser.add_argument("bundle", type=Path, help="path to a bundle JSON file")
    parser.add_argument("--json", action="store_true", help="print the whole run as JSON instead of Markdown")
    args = parser.parse_args(argv)
    bundle = json.loads(args.bundle.read_text(encoding="utf-8"))
    try:
        result = run_bundle(bundle)
    except RequestRejected as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    label = bundle.get("_label")
    sys.stdout.write(render_run_json(result, label) if args.json else render_run_markdown(result, label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
