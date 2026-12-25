"""`python -m genoarch_report_ext [examples_dir]` prints the worked example summary (offline, deterministic)."""

from __future__ import annotations

import sys
from pathlib import Path

from .walkthrough import EXAMPLES, render, run_example


def main(argv: list[str]) -> int:
    directory = Path(argv[0]) if argv else EXAMPLES
    sys.stdout.write(render(run_example(directory)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
