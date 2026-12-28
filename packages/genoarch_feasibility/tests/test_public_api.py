"""The public API of the package: names, version, and that nothing a note could need is missing or private."""

from __future__ import annotations

import genoarch_feasibility as package


def test_version_and_all_names_resolve():
    assert package.__version__ == "0.1.0"
    assert len(package.__all__) == len(set(package.__all__)) and all(hasattr(package, name) for name in package.__all__)


def test_the_documented_entry_points_exist():
    for name in (
        "run",
        "build_note",
        "parse_request",
        "render_json",
        "render_markdown",
        "render_run_json",
        "check_note",
        "lint",
        "append_run",
        "classify",
        "build_ladder",
    ):
        assert callable(getattr(package, name)), name


def test_the_note_model_has_no_verdict_field():
    fields = set(package.Note.model_fields)
    assert not fields & set(package.vocab.FORBIDDEN_OUTPUT_KEYS) if hasattr(package, "vocab") else True
    from genoarch_feasibility.vocab import FORBIDDEN_OUTPUT_KEYS

    assert not fields & set(FORBIDDEN_OUTPUT_KEYS) and not set(package.Row.model_fields) & set(FORBIDDEN_OUTPUT_KEYS)
