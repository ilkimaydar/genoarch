"""Apply or restore the mutation flips of IMP107 (R15-07). Run from the repository root; reads flips.json beside this file.

    python3 docs/impl/IMP107/flips.py check            every old string occurs exactly once in its file (on an unflipped tree)
    python3 docs/impl/IMP107/flips.py apply F003 F004  replace old by new for the listed ids (refuses a file that is already flipped)
    python3 docs/impl/IMP107/flips.py restore          git checkout of every source file the table names

A flip changes one constant of a package source file; nothing here is committed (restore with git checkout after every run).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLIPS = {item["id"]: item for item in json.loads((HERE / "flips.json").read_text(encoding="utf-8"))}


def _text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _forget_bytecode(path: str) -> int:
    """Delete the cached bytecode of one source file: a flip that keeps the file size and lands in the same second as the restore would otherwise be reused."""
    source = Path(path)
    stale = list(source.parent.glob(f"__pycache__/{source.stem}.*.pyc"))
    for item in stale:
        item.unlink()
    return len(stale)


def check() -> int:
    bad = 0
    for flip in FLIPS.values():
        count = _text(flip["file"]).count(flip["old"])
        if count != 1:
            bad += 1
            print(f"{flip['id']}: old string occurs {count} times in {flip['file']}")
    print(f"checked {len(FLIPS)} flips, {bad} problems")
    return 1 if bad else 0


def apply(ids: list[str]) -> int:
    for flip_id in ids:
        flip = FLIPS[flip_id]
        text = _text(flip["file"])
        if text.count(flip["old"]) != 1:
            print(f"{flip_id}: old string not found exactly once (already flipped?)")
            return 1
        Path(flip["file"]).write_text(text.replace(flip["old"], flip["new"]), encoding="utf-8")
        _forget_bytecode(flip["file"])
        print(f"applied {flip_id} in {flip['file']}")
    return 0


def restore() -> int:
    files = sorted({flip["file"] for flip in FLIPS.values()})
    subprocess.run(["git", "checkout", "--", *files], check=True)
    for name in files:
        _forget_bytecode(name)
    print(f"restored {len(files)} files")
    return 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "check":
        sys.exit(check())
    if command == "restore":
        sys.exit(restore())
    sys.exit(apply(sys.argv[2:]) if command == "apply" else 2)
