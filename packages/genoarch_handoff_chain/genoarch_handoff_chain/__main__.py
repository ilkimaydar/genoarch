"""`python -m genoarch_handoff_chain INPUT.json` prints the worked example for a synthetic input file (see the README)."""
from __future__ import annotations

import json
import sys

from .errors import HandoffRefused
from .example import render, run_example


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: python -m genoarch_handoff_chain INPUT.json\n")
        return 2
    try:
        with open(argv[1], encoding="utf-8") as handle:
            data = json.load(handle)
        sys.stdout.write(render(run_example(data)))
    except HandoffRefused as refused:
        sys.stderr.write(f"refused: {refused.code}\n")
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        sys.stderr.write("refused: the input file could not be used\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
