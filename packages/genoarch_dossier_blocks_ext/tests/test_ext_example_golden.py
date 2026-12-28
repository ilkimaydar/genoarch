"""The worked example: golden files byte for byte, the README command, determinism across hash seeds, and the acceptance self-check."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_dossier_blocks_ext import render_checks, run_all
from genoarch_dossier_blocks_ext.example import GOLDEN_FILES, build_files, default_paths, load_inputs

PACKAGE_DIR = Path(__file__).resolve().parents[1]
GOLDEN = PACKAGE_DIR / "examples" / "golden"
REPO_ROOT = PACKAGE_DIR.parent.parent


def inputs():
    paths = default_paths()
    return load_inputs(paths["data"], paths["input"])


def test_the_golden_folder_holds_exactly_the_listed_files():
    assert sorted(p.name for p in GOLDEN.iterdir()) == sorted(GOLDEN_FILES)


def test_the_built_files_equal_the_golden_files_byte_for_byte():
    data, example, corpus = inputs()
    files = build_files(data, example, corpus)
    assert sorted(files) == sorted(GOLDEN_FILES)
    for name, text in files.items():
        assert text.encode("utf-8") == (GOLDEN / name).read_bytes(), name


def test_building_twice_gives_the_same_bytes():
    first, second = build_files(*inputs()), build_files(*inputs())
    assert first == second


def test_every_acceptance_check_passes_and_the_summary_is_the_golden_one():
    checks = run_all(inputs()[0])
    assert [c.id for c in checks if not c.ok] == [] and len(checks) == 42
    text = render_checks(checks)
    assert text.splitlines()[-1] == "SUMMARY: 42 PASS, 0 FAIL"
    assert text.endswith((GOLDEN / "acceptance_checks.txt").read_text(encoding="utf-8").split("\n", 1)[1])


def readme_path_list():
    """The PYTHONPATH list that the README prints for the worked-example command."""
    match = re.search(
        r"^PYTHONPATH=(\S+) python -m genoarch_dossier_blocks_ext --out OUT_DIR$", (PACKAGE_DIR / "README.md").read_text(encoding="utf-8"), re.MULTILINE
    )
    assert match, "the README must print the example command with its path list"
    return match.group(1)


@pytest.mark.parametrize("seed", ["1", "2"])
def test_the_readme_command_writes_the_golden_files_under_another_hash_seed(tmp_path, seed):
    env = {key: value for key, value in os.environ.items() if key not in {"PYTHONPATH", "GENOARCH_ALLOW_NETWORK"}}
    env["PYTHONPATH"] = os.pathsep.join(str(REPO_ROOT / part) for part in readme_path_list().split(":"))
    env["PYTHONHASHSEED"] = seed
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_dossier_blocks_ext", "--out", str(tmp_path)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp_path),
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-400:]
    assert sorted(done.stdout.split()) == sorted(GOLDEN_FILES)
    for name in GOLDEN_FILES:
        assert (tmp_path / name).read_bytes() == (GOLDEN / name).read_bytes(), name


def test_the_readme_path_list_names_the_sibling_packages_the_conftest_adds():
    listed = {Path(part).name for part in readme_path_list().split(":")}
    assert {"genoarch_dossier_blocks_ext", "genoarch_translation", "genoarch_connectors", "genoarch_resources", "genoarch_prov", "genoarch_schema"} <= listed
