"""FIX04 item 2: the headline-pair file scan skips, with its reason, in a folder that is not a git work tree, and is unchanged inside one.

A plain ``git archive`` export has no .git folder, so ``git ls-files`` fails there. CLOSE11B found the root suite at 1295 passed and 1 failed in such an
export. The scan test now skips with a stated reason; inside a work tree it still lists the tracked files and still fails when git does.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tests" / "core" / "test_strict_pair_beside_headline.py"
TEST_NAME = "test_every_public_text_that_holds_a_headline_value_holds_its_strict_partner_beside_it"


def _load():
    spec = importlib.util.spec_from_file_location("_fix04_strict_pair_helpers", SOURCE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_fix04_strict_pair_helpers"] = mod
    spec.loader.exec_module(mod)
    return mod


helpers = _load()


def _run_in_plain_folder(tmp: Path) -> subprocess.CompletedProcess:
    """Copy the test file into tmp/tests/core and run only the scan test there, with git told not to look above tmp."""
    target = tmp / "tests" / "core"
    target.mkdir(parents=True)
    shutil.copy(SOURCE, target / SOURCE.name)
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp.parent), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-rs", "-k", TEST_NAME, str(target / SOURCE.name)],
                          cwd=tmp, env=env, capture_output=True, text=True, timeout=120)


def test_in_a_plain_export_the_scan_test_skips_and_says_why():
    with tempfile.TemporaryDirectory(prefix="fix04_plain_") as name:
        proc = _run_in_plain_folder(Path(name))
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "1 skipped" in out and "failed" not in out and "passed" not in out, out
    assert "not a git work tree" in out and "plain git archive export" in out, out


def test_inside_a_work_tree_the_check_says_yes_and_a_git_failure_still_raises(monkeypatch):
    if not helpers.is_own_git_work_tree(ROOT):
        pytest.skip(helpers.NOT_A_WORK_TREE)
    files = helpers.tracked_files()
    assert "README.md" in files and "web/index.html" in files and len(files) > 100
    real_run = subprocess.run

    def failing(cmd, *args, **kwargs):
        if list(cmd[:2]) == ["git", "ls-files"]:
            raise subprocess.CalledProcessError(128, cmd)
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(helpers.subprocess, "run", failing)
    with pytest.raises(subprocess.CalledProcessError):
        helpers.tracked_files()


def test_a_folder_without_git_and_a_folder_inside_another_repository_are_not_work_trees():
    with tempfile.TemporaryDirectory(prefix="fix04_plain_") as name:
        tmp = Path(name)
        old = os.environ.get("GIT_CEILING_DIRECTORIES")
        os.environ["GIT_CEILING_DIRECTORIES"] = str(tmp.parent)
        try:
            assert helpers.is_own_git_work_tree(tmp) is False
        finally:
            if old is None:
                os.environ.pop("GIT_CEILING_DIRECTORIES", None)
            else:
                os.environ["GIT_CEILING_DIRECTORIES"] = old
    if helpers.is_own_git_work_tree(ROOT):
        assert helpers.is_own_git_work_tree(ROOT / "tests") is False, "a sub-folder of a work tree is not the top of one"
