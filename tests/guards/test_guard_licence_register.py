"""Hook for the licence register check (ENG-005): docs/LICENCE_REGISTER.md must be a current generated file once it exists.

The register package (packages/genoarch_resources, IMP03) generates the document and has its own check command. This hook passes while
the document is absent. When the document exists it must carry the generated-file marker and heading, and when the package is also in the
repository its own check (``python -m genoarch_resources check``, exit status 1 when the document is out of date) must pass. The
integration step wires nothing else: the hook picks both files up on its own.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from guard_support import ROOT

MARKER = "<!-- GENERATED FILE: do not edit by hand"
HEADING = "# Licence register"


def check_register(root: Path) -> list[str]:
    register = root / "docs" / "LICENCE_REGISTER.md"
    if not register.is_file():
        return []
    problems = []
    lines = register.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith(MARKER):
        problems.append("line 1 is not the generated-file marker; regenerate the document instead of editing it")
    if HEADING not in lines[:8]:
        problems.append(f"the heading {HEADING!r} is missing near the top")
    package = root / "packages" / "genoarch_resources"
    if (package / "genoarch_resources" / "__main__.py").is_file():
        run = subprocess.run([sys.executable, "-m", "genoarch_resources", "check"], cwd=root, capture_output=True, text=True, timeout=120,
                             env={**os.environ, "PYTHONPATH": str(package)})
        if run.returncode != 0:
            problems.append(f"python -m genoarch_resources check exited {run.returncode}: {(run.stdout + run.stderr)[-300:]}")
    return problems


def make_repo(tmp: Path, document: str | None, package_exit: int | None) -> Path:
    if document is not None:
        (tmp / "docs").mkdir()
        (tmp / "docs" / "LICENCE_REGISTER.md").write_text(document, encoding="utf-8")
    if package_exit is not None:
        pkg = tmp / "packages" / "genoarch_resources" / "genoarch_resources"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "__main__.py").write_text(f"import sys\nsys.exit({package_exit} if sys.argv[1:] == ['check'] else 2)\n", encoding="utf-8")
    return tmp


GOOD = MARKER + ". Regenerate with the command. -->\n\n# Licence register\n\nRows follow.\n"


def test_the_licence_register_hook_passes_on_this_repository():
    assert check_register(ROOT) == []  # absent today, or current once the register package has generated it


def test_the_hook_passes_while_the_document_is_absent(tmp_path):
    assert check_register(make_repo(tmp_path, None, None)) == []
    with_package = tmp_path / "with_package"
    with_package.mkdir()
    assert check_register(make_repo(with_package, None, 1)) == []  # a package without a document is fine


def test_the_hook_checks_the_marker_and_heading_of_a_present_document(tmp_path):
    assert check_register(make_repo(tmp_path, GOOD, None)) == []
    for name, text in (("no marker", GOOD.replace("GENERATED FILE", "NOTES")), ("no heading", GOOD.replace("# Licence register", "# Register")), ("empty", "")):
        folder = tmp_path / name.replace(" ", "_")
        folder.mkdir()
        assert check_register(make_repo(folder, text, None)) != [], name


def test_the_hook_runs_the_package_check_and_fails_when_the_document_is_out_of_date(tmp_path):
    ok, stale = tmp_path / "ok", tmp_path / "stale"
    ok.mkdir()
    stale.mkdir()
    assert check_register(make_repo(ok, GOOD, 0)) == []
    problems = check_register(make_repo(stale, GOOD, 1))
    assert len(problems) == 1 and "exited 1" in problems[0]
