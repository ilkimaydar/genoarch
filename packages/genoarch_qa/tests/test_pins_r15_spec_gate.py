"""R15 (VER26-002): the spec-gated tests skip with one sentence that names the folder they expect, instead of failing in the test body.

The tests here need no spec folder: they build a throw-away folder of empty entries under tmp_path and call the conftest helper that the
`spec_root` fixture uses. No behaviour of the package is tested; the gate is test setup. SYNTHETIC, not a real person: nothing here holds any case data.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from genoarch_qa.registry import load_registry

CONFTEST = Path(__file__).resolve().parent.parent / "conftest.py"


@pytest.fixture(scope="module")
def gate():
    """A private copy of the package conftest module, loaded by path so the test does not depend on the import mode."""
    spec = importlib.util.spec_from_file_location("genoarch_qa_conftest_copy_r15", CONFTEST)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _complete_folder(root: Path, gate) -> Path:
    for name in gate.SPEC_EXAMPLE_FOLDERS:
        (root / name).mkdir()
    for info in load_registry().sources.values():
        (root / info.file).write_text("synthetic stand-in\n", encoding="utf-8")
    return root


def test_unset_variable_gives_one_sentence_that_names_the_stages_folder(gate):
    """VER26-002: an unset or empty variable skips with a sentence that says which folder the tests expect (the stages folder of the plan)."""
    for value in (None, ""):
        reason = gate.spec_skip_reason(value)
        assert reason is not None and reason.startswith("GENOARCH_SPEC_DIR is not set;") and "stages folder" in reason
        assert "\n" not in reason


def test_a_folder_that_lacks_the_example_folders_skips_and_names_the_first_missing_entry(gate, tmp_path):
    """VER26-002: a folder of another package (here an empty one) used to fail inside the test; now the sentence names SL10_examples and the expected folder."""
    reason = gate.spec_skip_reason(str(tmp_path))
    assert reason is not None and "without SL10_examples" in reason and "stages folder" in reason
    assert str(tmp_path) not in reason and "\n" not in reason


def test_another_packages_example_folder_is_refused_not_run(gate, tmp_path):
    """VER26-002: the SF1 example folder that genoarch_gov reads has no SL10_examples, so it is the wrong folder for this package."""
    (tmp_path / "SF1_examples").mkdir()
    assert "without SL10_examples" in gate.spec_skip_reason(str(tmp_path))


def test_a_value_that_is_not_a_folder_is_said_so(gate, tmp_path):
    """VER26-002: a value that names a file or nothing is reported as not a folder, still with the expected folder named."""
    reason = gate.spec_skip_reason(str(tmp_path / "nothing_here"))
    assert reason is not None and reason.startswith("GENOARCH_SPEC_DIR is not a folder;") and "stages folder" in reason


def test_every_entry_the_tests_read_is_checked_one_by_one(gate, tmp_path):
    """VER26-002: dropping any one example folder or spec file from a complete folder turns the answer into a skip that names that entry."""
    complete = tmp_path / "complete"
    complete.mkdir()
    _complete_folder(complete, gate)
    assert gate.spec_skip_reason(str(complete)) is None
    names = [*gate.SPEC_EXAMPLE_FOLDERS, *(info.file for info in load_registry().sources.values())]
    assert len(names) == len(set(names)) and len(names) >= 20
    for index, name in enumerate(names):
        folder = tmp_path / f"case_{index}"
        folder.mkdir()
        _complete_folder(folder, gate)
        target = folder / name
        if target.is_dir():
            target.rmdir()
        else:
            target.unlink()
        assert f"without {name};" in gate.spec_skip_reason(str(folder))


def test_the_t1_runner_folders_are_all_in_the_gate_list(gate):
    """VER26-002: the gate list holds every example folder the T1 runner opens (t1.FOLDERS), so a folder without one cannot reach the runner."""
    from genoarch_qa import t1

    assert set(t1.FOLDERS) <= set(gate.SPEC_EXAMPLE_FOLDERS) and "SL10_examples" in gate.SPEC_EXAMPLE_FOLDERS
