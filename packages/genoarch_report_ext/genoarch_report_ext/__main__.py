"""`python -m genoarch_report_ext [examples_dir]` prints the worked example summary (offline, deterministic).

Run it from this package's folder. The sibling packages and `core/` of the repository are put on the import path first, as `conftest.py` does for the
tests, because the packages are not installed; the library itself never changes the import path.
"""
from __future__ import annotations

import sys
from pathlib import Path


def bootstrap_paths() -> None:
    """Append `core/` and every `packages/<name>` folder of the repository to `sys.path` (after the entries that are already there)."""
    packages = Path(__file__).resolve().parents[2]
    candidates = [packages.parent / "core"] + sorted(p for p in packages.iterdir() if p.is_dir() and p.name.startswith("genoarch_"))
    for entry in candidates:
        if entry.is_dir() and str(entry) not in sys.path:
            sys.path.append(str(entry))


def main(argv: list[str]) -> int:
    bootstrap_paths()
    from .walkthrough import EXAMPLES, render, run_example

    directory = Path(argv[0]) if argv else EXAMPLES
    sys.stdout.write(render(run_example(directory)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
