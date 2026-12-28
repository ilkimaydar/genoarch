"""Command line: `python -m genoarch_evidence INPUT.json [--out FILE]` prints the research triage output of one synthetic or caller-supplied input file.

Top-level keys of the input that start with an underscore (the `_synthetic` header of the examples) are read, checked for the header and dropped. A file with no
`_synthetic` header is still accepted (a caller's own input); the output always carries the research-use-only notice. No network, no clock.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from genoarch_schema import canonical_json
from pydantic import ValidationError

from .engine import InputRefused, assess


def load_input(path: Path) -> dict:
    """Read a JSON input file and drop its underscore-prefixed header keys."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {key: value for key, value in data.items() if not key.startswith("_")}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry: assess one input file, print or write the output JSON, return 0, or 2 when the input is refused."""
    parser = argparse.ArgumentParser(prog="genoarch_evidence", description="Research triage of variant evidence (research use only).")
    parser.add_argument("input", type=Path, help="S04 input JSON (the examples carry a _synthetic header)")
    parser.add_argument("--out", type=Path, default=None, help="write canonical JSON here instead of printing indented JSON")
    args = parser.parse_args(argv)
    try:
        output = assess(load_input(args.input))
    except InputRefused as error:
        print(f"refused: {error.code}", file=sys.stderr)
        return 2
    except ValidationError as error:
        # The kinds of error only: pydantic's own text would repeat the refused value (an id, a free-text field) on the terminal.
        kinds = ", ".join(sorted({str(item["type"]) for item in error.errors()}))
        print(f"refused: INPUT_INVALID ({kinds})", file=sys.stderr)
        return 2
    if args.out is not None:
        args.out.write_text(canonical_json(output) + "\n", encoding="utf-8")
    else:
        print(json.dumps(output, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
