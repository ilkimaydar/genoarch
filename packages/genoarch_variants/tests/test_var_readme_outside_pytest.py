"""VER11-029: the README examples run outside pytest with the path line that the README gives.

Before the fix the README named only the pytest command, so a reader who ran the two python blocks in a plain shell got ModuleNotFoundError for the siblings.
The test reads the siblings from the source, compares them with the README line, then runs each block in a fresh interpreter with only that line set.
Every input is SYNTHETIC.
"""

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from var_helpers import PACKAGE

ROOT = PACKAGE.parent.parent
README = (PACKAGE / "README.md").read_text(encoding="utf-8")


def imported_siblings():
    names = set()
    for path in (PACKAGE / "genoarch_variants").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = [node.module or ""]
            else:
                continue
            names |= {m.split(".")[0] for m in modules if m.startswith("genoarch_") and m.split(".")[0] != "genoarch_variants"}
    return names


def readme_path_line():
    line = re.search(r"^export PYTHONPATH=(\S+)\s*$", README, re.M)
    assert line, "the README gives no PYTHONPATH line"
    return line.group(1).split(":")


def test_the_readme_path_line_names_the_package_and_every_sibling_that_the_source_imports():
    parts = readme_path_line()
    assert parts[0] == "packages/genoarch_variants"
    assert {part.split("/")[-1] for part in parts[1:]} == imported_siblings()
    assert len(parts) == len(set(parts))


def test_each_readme_block_runs_in_a_fresh_interpreter_with_only_the_path_line_of_the_readme():
    path = os.pathsep.join(str((ROOT / part).resolve()) for part in readme_path_line())
    codes = re.findall(r"```python\n(.*?)```", README, re.S)
    texts = re.findall(r"```text\n(.*?)```", README, re.S)
    assert len(codes) == len(texts) == 2
    for code, expected in zip(codes, texts):
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(ROOT),
            env={"PYTHONPATH": path, "PATH": os.environ.get("PATH", "")},
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode == 0, result.stderr[-300:]
        assert result.stdout.strip() == expected.strip()


def test_the_package_folder_is_where_the_readme_says_it_is():
    assert (ROOT / "packages" / "genoarch_variants" / "genoarch_variants" / "__init__.py").is_file() and Path(PACKAGE).name == "genoarch_variants"
