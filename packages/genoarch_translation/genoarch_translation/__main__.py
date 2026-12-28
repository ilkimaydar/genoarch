"""Command line: ``python -m genoarch_translation INPUT.json [--json OUT.json] [--markdown OUT.md]``.

Reads an input file, assembles the dossier and writes the renderings. Offline and deterministic. A refusal prints the exact message and exits with 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .assemble import DossierRefused, assemble_from_dict
from .render import render_json, render_markdown


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="genoarch_translation", description="Assemble a research-use-only translation dossier from a synthetic or prepared input file."
    )
    parser.add_argument("input", help="input JSON file (see examples/dossier_input.synthetic.json)")
    parser.add_argument("--json", dest="json_out", help="write the dossier as JSON to this path")
    parser.add_argument("--markdown", dest="md_out", help="write the dossier as Markdown to this path")
    args = parser.parse_args(argv)
    document = json.loads(Path(args.input).read_text(encoding="utf-8"))
    try:
        dossier = assemble_from_dict(document)
    except DossierRefused as refused:
        print(f"{refused.code}: {refused.message}", file=sys.stderr)
        return 2
    if args.json_out:
        Path(args.json_out).write_text(render_json(dossier), encoding="utf-8", newline="\n")
    if args.md_out:
        Path(args.md_out).write_text(render_markdown(dossier), encoding="utf-8", newline="\n")
    print(f"assembled {dossier.header.dossier_id} {dossier.header.content_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
