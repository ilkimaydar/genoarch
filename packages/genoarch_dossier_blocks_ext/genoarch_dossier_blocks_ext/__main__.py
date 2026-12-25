"""``python -m genoarch_dossier_blocks_ext --out DIR`` writes the worked example's files (see ``example.py``). Offline, deterministic, research use only."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .example import build_files, default_paths, load_inputs, write_files


def main(argv: Optional[List[str]] = None) -> int:
    paths = default_paths()
    parser = argparse.ArgumentParser(prog="genoarch_dossier_blocks_ext", description="Write the synthetic worked example (drafts only; nothing is sent).")
    parser.add_argument("--data", type=Path, default=paths["data"], help="folder of the synthetic input documents")
    parser.add_argument("--input", type=Path, default=paths["input"], help="the extra example input file")
    parser.add_argument("--out", type=Path, required=True, help="folder to write the files to")
    args = parser.parse_args(argv)
    data, example, corpus = load_inputs(args.data, args.input)
    for name in write_files(build_files(data, example, corpus), args.out):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
