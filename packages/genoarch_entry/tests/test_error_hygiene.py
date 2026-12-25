"""VER15-07 and VER15-26: a rejected value is never repeated in the text of an error.

Every pydantic model of this package carries `hide_input_in_errors=True`, so the text of a `ValidationError` names the field and the rule that failed
but not the value that was given (a gene, a disease id or a free string a caller typed). The check is made in two ways: by value (each of the nine models is
built with a stand-in marker in a field that must fail, and the marker is searched for in the error text) and by configuration (every model class found
in the package carries the flag, so a tenth model cannot be added without it). The marker is SYNTHETIC; it is not a real gene or person.
"""

from __future__ import annotations

import copy
import importlib
import inspect
import pkgutil

import genoarch_entry
import pytest
from genoarch_entry import AllowList, AllowListError, build_notice
from pydantic import BaseModel, ValidationError

from ._helpers import FIXTURES, load_json

MARKER = "STANDIN-GENE-VALUE-0001"  # SYNTHETIC stand-in for a gene or variant string typed by a caller

BAD_BUILDS = {
    "ConsentEvent": ("genoarch_entry.consent", {"event_id": "ev_1", "kind": "withdrawn", "record_version": MARKER, "effective_at": "2026-12-23T12:00:00Z"}),
    "Actor": ("genoarch_entry.consent", {"type": [MARKER]}),
    "Receipt": (
        "genoarch_entry.consent",
        {"receipt_id": "r1", "event_id": "ev_1", "artefact_kind": "cgr", "artefact_ref": "a", "action": "x", "outcome": "y", "audit_seq": MARKER},
    ),
    "ConsentResult": ("genoarch_entry.consent", {"ok": MARKER}),
    "QuestionAttestation": ("genoarch_entry.qrecord", {"scope": MARKER}),
    "QuestionLegalBasis": ("genoarch_entry.qrecord", {"basis": MARKER}),
    "QuestionRecord": ("genoarch_entry.qrecord", {"governance_id": MARKER}),
    "QuestionSpec": ("genoarch_entry.question", {"question_id": "q_1", "genes": MARKER}),
    "QuestionCheck": ("genoarch_entry.question", {"ok": MARKER}),
}


def package_models() -> dict:
    """Every pydantic model class defined inside the package, by name."""
    found = {}
    for info in pkgutil.walk_packages(genoarch_entry.__path__, "genoarch_entry."):
        if info.name.endswith(".__main__"):  # importing it would run the command line
            continue
        module = importlib.import_module(info.name)
        for name, member in inspect.getmembers(module, inspect.isclass):
            if issubclass(member, BaseModel) and member is not BaseModel and member.__module__ == module.__name__:
                found[name] = member
    return found


def test_the_package_defines_the_nine_models_the_finding_counted():
    assert set(package_models()) == set(BAD_BUILDS)


@pytest.mark.parametrize("name", sorted(BAD_BUILDS))
def test_a_rejected_value_is_not_repeated_in_the_error_text(name):
    module_name, kwargs = BAD_BUILDS[name]
    model = getattr(importlib.import_module(module_name), name)
    with pytest.raises(ValidationError) as caught:
        model(**kwargs)
    assert MARKER not in str(caught.value)
    assert "input_value" not in str(caught.value)
    assert all("input" not in error for error in caught.value.errors(include_input=False))


@pytest.mark.parametrize("name", sorted(package_models()))
def test_every_model_of_the_package_hides_its_input_in_errors(name):
    assert package_models()[name].model_config.get("hide_input_in_errors") is True


# ---- VER15-26: the two hand-written errors that repeated a value --------------------------------------------------------------------------------


def test_build_notice_with_an_unknown_kind_raises_a_fixed_text_error_that_does_not_repeat_the_kind():
    with pytest.raises(KeyError) as caught:
        build_notice(MARKER, "2026-12-23", 1, 0)
    assert MARKER not in str(caught.value) and MARKER not in repr(caught.value)
    assert build_notice("withdrawn", "2026-12-23", 3, 0)  # a known kind still builds the notice


def _bad_entries(valid: dict) -> list:
    return [
        {"kind": "no_such_kind"},
        dict(valid, outside_requires=["SG-9"]),
        dict(valid, question_capable="yes"),
        "not an object",
    ]


def test_an_invalid_allow_list_entry_is_refused_without_printing_the_entry_or_its_key():
    raw = load_json(FIXTURES / "question_allowlist.synthetic.json")
    valid = copy.deepcopy(next(iter(raw["stages"].values())))
    for bad in _bad_entries(valid):
        mutated = copy.deepcopy(raw)
        mutated["stages"][MARKER] = bad
        with pytest.raises(AllowListError) as caught:
            AllowList.from_mapping(mutated)
        assert MARKER not in str(caught.value) and "no_such_kind" not in str(caught.value) and "SG-9" not in str(caught.value)
