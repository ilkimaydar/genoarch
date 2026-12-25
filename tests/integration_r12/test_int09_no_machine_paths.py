"""INT09 (integration of the R12 build wave): no file in the repository names a path of the machine that built it.

Three builders left one workspace path each (a spec folder in two package tests, a report file in one patch note). The tests that read spec files take the
folder from GENOARCH_SPEC_DIR instead and skip, with their reason, when it is not set. The pattern below is built from two pieces so that this file does not
match it.
"""

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_PATH = re.compile("/home/" + "claude/[A-Za-z0-9_.-]")
SCANNED = ("api", "core", "docs", "packages", "scripts", "tests", "web")
SKIPPED_DIRS = {"__pycache__", ".git", "node_modules", ".pytest_cache", ".ruff_cache", ".hypothesis"}
# Files that already named a workspace path before the R12 build wave (public pull request 4 at de79e04). They are not part of this merge and are listed so
# that the test is a ratchet: a new file may not add one, and an entry that no longer matches must be removed from this set.
# Three package test files left this list in the r15 integration: VER26-011 (commit 0365fd1) made them read the plan folder from GENOARCH_PLAN_DIR,
# or the sibling package by a relative path, so they carry no machine path any more.
KNOWN_AT_BASE = {
    "docs/evaluation/stats.json",
    "docs/evaluation/summary.json",
    "docs/impl/IMP03/PATCH_NOTES.md",
    "tests/js/test_references.py",
}


def _text_files():
    for top in SCANNED:
        for dirpath, dirnames, filenames in os.walk(ROOT / top):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS)
            for name in sorted(filenames):
                path = Path(dirpath) / name
                try:
                    yield path, path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue


def _files_with_a_workspace_path():
    return {path.relative_to(ROOT).as_posix() for path, text in _text_files() if any(WORKSPACE_PATH.search(line) for line in text.splitlines())}


def test_no_new_file_names_a_workspace_path():
    assert sorted(_files_with_a_workspace_path() - KNOWN_AT_BASE) == []


def test_the_known_list_holds_only_files_that_still_name_a_workspace_path():
    assert sorted(KNOWN_AT_BASE - _files_with_a_workspace_path()) == []


def test_the_two_package_tests_that_read_spec_files_take_the_folder_from_the_environment():
    for rel in ("packages/genoarch_svcnv/tests/test_examples.py", "packages/genoarch_target/tests/test_scope_guard.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "GENOARCH_SPEC_DIR" in text, rel
