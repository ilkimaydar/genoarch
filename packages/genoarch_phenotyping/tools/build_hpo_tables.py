"""Write `aspects.json` and `replaced_by.json` from an HPO release file.

    python tools/build_hpo_tables.py PATH/TO/hp.json [OUT_DIR]

OUT_DIR defaults to the package's `data` folder. No network is used.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from genoarch_phenotyping.hpo_tables import load_graph, release_of, write_tables  # noqa: E402


def main(argv: list[str]) -> int:
    if not argv or len(argv) > 2:
        print(__doc__)
        return 2
    out = Path(argv[1]) if len(argv) == 2 else HERE.parent / "genoarch_phenotyping" / "data"
    print("release", release_of(load_graph(argv[0])))
    for path in write_tables(argv[0], out):
        print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
