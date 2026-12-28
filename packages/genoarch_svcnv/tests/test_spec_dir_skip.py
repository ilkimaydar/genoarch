"""VER26-002: the byte comparison with the spec's example files skips, and says which folder it needs, when `GENOARCH_SPEC_DIR` names a folder that lacks the
file (a wrong folder used to fail with FileNotFoundError). When the file is there, the comparison still runs: equal bytes pass and different bytes fail."""

import pytest

from . import test_examples as examples


def _call(folder, name, original):
    examples.test_copies_of_the_spec_files_are_byte_identical(folder, name, original)


def test_a_spec_folder_without_the_file_skips_and_names_the_expected_folder(monkeypatch, tmp_path):
    (tmp_path / "S20_examples").mkdir()
    monkeypatch.setattr(examples, "SPEC_DIR", tmp_path / "S20_examples")
    folder, name, original = examples.COPIES[0]
    with pytest.raises(pytest.skip.Exception) as skipped:
        _call(folder, name, original)
    text = str(skipped.value)
    assert "stages" in text and "S20_examples" in text and original in text


def test_an_unset_or_missing_spec_folder_still_skips_and_names_the_expected_folder(monkeypatch, tmp_path):
    folder, name, original = examples.COPIES[0]
    for value in (None, tmp_path / "absent"):
        monkeypatch.setattr(examples, "SPEC_DIR", value)
        with pytest.raises(pytest.skip.Exception) as skipped:
            _call(folder, name, original)
        assert "stages" in str(skipped.value) and "S20_examples" in str(skipped.value)


def test_a_spec_folder_with_the_file_still_compares_the_bytes(monkeypatch, tmp_path):
    folder, name, original = examples.COPIES[0]
    monkeypatch.setattr(examples, "SPEC_DIR", tmp_path)
    (tmp_path / original).write_bytes((folder / name).read_bytes())
    _call(folder, name, original)  # equal bytes: no skip, no failure
    (tmp_path / original).write_bytes((folder / name).read_bytes() + b"x")
    with pytest.raises(AssertionError):
        _call(folder, name, original)
