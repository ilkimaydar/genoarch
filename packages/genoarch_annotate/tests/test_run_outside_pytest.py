"""VER11-009: the README commands run outside pytest with the path line that the README gives, and pyproject lists the siblings that the library imports.

Before the fix pyproject named pydantic only and the README gave no path line, so the demo commands stopped with ModuleNotFoundError for genoarch_interop.
Every input is SYNTHETIC.
"""

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent
SOURCE = PACKAGE / "genoarch_annotate"
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
PYPROJECT = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
DEMOS = [
    ("s03 examples/s03_trio_input.synthetic.json examples/s03_annotation_fixture.synthetic.json", "examples/s03_trio_output.golden.json"),
    ("3b tests/data/synthetic_reference.json tests/data/hgvs_cases.json", "examples/3b_output.golden.json"),
    ("3c tests/data/synthetic_panels.json tests/data/case_3c_input.json", "examples/3c_output.golden.json"),
]


def imported_siblings():
    names = set()
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = [node.module or ""]
            else:
                continue
            names |= {m.split(".")[0] for m in modules if m.startswith("genoarch_") and m.split(".")[0] != "genoarch_annotate"}
    return {name.replace("_", "-") for name in names}


def listed_siblings():
    block = re.search(r"^dependencies\s*=\s*\[(.*?)\]", PYPROJECT, re.S | re.M).group(1)
    return {item for item in re.findall(r'"([A-Za-z0-9_.-]+)', block) if item.startswith("genoarch-")}


def test_pyproject_lists_exactly_the_sibling_packages_that_the_library_imports():
    assert imported_siblings() == {"genoarch-interop", "genoarch-schema"}  # the import list is read from the source, so a new import must be listed
    assert listed_siblings() == imported_siblings()
    assert '"pydantic>=2.5"' in PYPROJECT


@pytest.mark.parametrize("command,golden", DEMOS, ids=["s03", "3b", "3c"])
def test_the_demo_commands_of_the_readme_run_outside_pytest_with_the_path_line_of_the_readme(command, golden):
    line = re.search(r"^\s*export PYTHONPATH=(\S+)\s*$", README, re.M)
    assert line, "the README gives no PYTHONPATH line"
    path = os.pathsep.join(str((PACKAGE / part).resolve()) for part in line.group(1).split(":"))
    result = subprocess.run(
        [sys.executable, "-m", "genoarch_annotate.demo", *command.split()],
        cwd=str(PACKAGE),
        env={"PYTHONPATH": path, "PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stderr[-300:]
    assert json.loads(result.stdout) == json.loads((PACKAGE / golden).read_text(encoding="utf-8"))
