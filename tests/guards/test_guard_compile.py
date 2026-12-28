"""Every tracked Python file compiles with ``python -m compileall`` and parses with the Python 3.10 grammar (the lowest supported version).

The files are copied to a scratch folder first, so the check leaves no bytecode in the repository.
"""
from __future__ import annotations

import ast
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from guard_support import ROOT, rel, repo_files

PYTHON_FILES = [p for p in repo_files() if p.suffix == ".py"]


def compile_all(files: list[Path], root: Path, scratch: Path) -> subprocess.CompletedProcess:
    for path in files:
        target = scratch / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return subprocess.run([sys.executable, "-m", "compileall", "-q", str(scratch)], capture_output=True, text=True)


def test_there_are_python_files_to_check():
    assert len(PYTHON_FILES) >= 20


def test_every_tracked_python_file_passes_compileall(tmp_path):
    result = compile_all(PYTHON_FILES, ROOT, tmp_path / "copy")
    assert result.returncode == 0, (result.stdout + result.stderr)[-1500:]


@pytest.mark.parametrize("path", PYTHON_FILES, ids=rel)
def test_python_file_parses_with_the_python_310_grammar(path):
    ast.parse(path.read_text(encoding="utf-8"), filename=rel(path), feature_version=(3, 10))


def test_compileall_check_fails_on_a_broken_file(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "good.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "broken.py").write_text("def f(:\n    pass\n", encoding="utf-8")
    result = compile_all(sorted((tmp_path / "src").glob("*.py")), tmp_path / "src", tmp_path / "copy")
    assert result.returncode != 0 and "broken.py" in result.stdout + result.stderr


def test_the_310_grammar_check_fails_on_a_newer_construct():
    with pytest.raises(SyntaxError):
        ast.parse("type Point = tuple[float, float]\n", feature_version=(3, 10))
