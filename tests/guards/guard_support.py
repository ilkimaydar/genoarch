"""Shared helpers of the guard tests: the repository root, the list of files to check, and text detection. Standard library only.

Guards look at every file git tracks plus every new file that is not ignored, so a file is checked before it is committed.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARDS = Path(__file__).resolve().parent
SKIP_DIRS = {".git", "dist", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv"}
MAX_TEXT_BYTES = 64_000_000


def repo_files(root: Path = ROOT) -> list[Path]:
    """Absolute paths of tracked files and new files that are not git-ignored, sorted. Falls back to a walk without git."""
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                             capture_output=True, check=True).stdout
        rels = sorted({name for name in out.decode("utf-8", "surrogateescape").split("\0") if name})
    except (OSError, subprocess.CalledProcessError):
        rels = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not SKIP_DIRS & set(p.relative_to(root).parts))
    return [root / rel for rel in rels if (root / rel).is_file()]


def rel(path: Path, root: Path = ROOT) -> str:
    return path.relative_to(root).as_posix()


def read_text_file(path: Path) -> str | None:
    """The file's text, or None when it is binary, unreadable or larger than MAX_TEXT_BYTES."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) > MAX_TEXT_BYTES or b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def text_files(root: Path = ROOT) -> list[tuple[str, str]]:
    """(relative path, text) for every text file of repo_files()."""
    found = []
    for path in repo_files(root):
        text = read_text_file(path)
        if text is not None:
            found.append((rel(path, root), text))
    return found
