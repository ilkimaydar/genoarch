"""The public surface: what `genoarch_entry` exports, the README table that lists it, the signatures the callers use, and the package metadata."""

from __future__ import annotations
import __future__

import inspect
import re
from pathlib import Path

import genoarch_entry as ge

PACKAGE_DIR = Path(__file__).resolve().parent.parent
README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_every_exported_name_exists_and_none_is_listed_twice():
    assert len(ge.__all__) == len(set(ge.__all__))
    for name in ge.__all__:
        assert hasattr(ge, name), name


def test_nothing_public_is_missing_from_all():
    exported = set(ge.__all__)
    for name, value in vars(ge).items():
        if name.startswith("_") or inspect.ismodule(value) or isinstance(value, __future__._Feature):
            continue
        assert name in exported, "public name not in __all__: " + name


def test_the_readme_api_table_lists_exactly_the_exported_names():
    section = re.search(r"^## Public API\n(.*?)(?=^## )", README, re.DOTALL | re.MULTILINE)
    assert section is not None
    rows = re.findall(r"^\| `([A-Za-z_][A-Za-z0-9_]*)` \| (.+?) \|$", section.group(1), re.MULTILINE)
    assert sorted(name for name, _ in rows) == sorted(ge.__all__)
    assert all(text.strip() for _, text in rows)


def test_the_exported_callables_and_classes_have_docstrings():
    for name in ge.__all__:
        value = getattr(ge, name)
        if inspect.isclass(value) or inspect.isfunction(value):
            assert inspect.getdoc(value), name


def test_the_signatures_the_callers_use():
    assert list(inspect.signature(ge.check_question).parameters) == ["raw", "allow", "gates", "audience"]
    run = inspect.signature(ge.run_question).parameters
    assert list(run) == ["raw", "allow", "gates", "audience", "client", "attestation_made", "drug_development_research", "prov", "at"]
    assert run["attestation_made"].kind is inspect.Parameter.KEYWORD_ONLY and run["attestation_made"].default is inspect.Parameter.empty
    apply = inspect.signature(ge.ConsentCase.apply).parameters
    assert (
        list(apply) == ["self", "raw_event", "raw_actor", "now"]
        and apply["now"].kind is inspect.Parameter.KEYWORD_ONLY
        and apply["now"].default is inspect.Parameter.empty
    )
    assert list(inspect.signature(ge.build_notice).parameters) == ["kind", "when", "n_acted", "n_sent"]
    assert list(inspect.signature(ge.verify_rows).parameters)[:1] == ["rows"]


def test_the_version_matches_the_project_file():
    pyproject = (PACKAGE_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-entry"' in pyproject and 'version = "%s"' % ge.__version__ in pyproject and ge.__version__ == "0.1.0"
    assert re.search(r"^dependencies = \[[^\]]*pydantic", pyproject, re.MULTILINE)


def test_the_closed_lists_are_the_specifications_own():
    assert ge.EVENT_KINDS == ("withdrawn", "scope_changed", "recontact_changed", "expired", "relative_withdrawn")
    assert len(ge.ARTEFACT_KINDS) == 8 and ge.GATE_IDS == ("SG-1", "SG-2", "SG-3", "SG-4", "SG-5")
    assert ge.ENVELOPE_STAGES == tuple("S%02d" % n for n in range(1, 15))


def test_matrix_for_returns_one_action_for_every_artefact_kind_of_every_event_kind():
    for kind in ge.EVENT_KINDS:
        row = ge.matrix_for(kind)
        assert set(row) == set(ge.ARTEFACT_KINDS) and all(row.values())
    assert ge.matrix_for("deceased") == {}  # an unknown kind gives an empty row, so every cell reads as a gap
