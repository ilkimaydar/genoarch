"""VER15-07: a rejected value is never repeated in the text of a validation error.

Every pydantic model of this package carries `hide_input_in_errors=True`, so the text of a `ValidationError` names the field and the rule that failed
but not the value that was given (a gene, a disease id or a free string a caller typed). The check is made in two ways: by value (each of the nine models is
built with a stand-in marker in a field that must fail, and the marker is searched for in the error text) and by configuration (every model class found
in the package carries the flag, so a tenth model cannot be added without it). The marker is SYNTHETIC; it is not a real gene or person.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil

import genoarch_entry
import pytest
from pydantic import BaseModel, ValidationError

MARKER = "STANDIN-GENE-VALUE-0001"  # SYNTHETIC stand-in for a gene or variant string typed by a caller

BAD_BUILDS = {
    "ConsentEvent": ("genoarch_entry.consent", {"event_id": "ev_1", "kind": "withdrawn", "record_version": MARKER, "effective_at": "2026-12-23T12:00:00Z"}),
    "Actor": ("genoarch_entry.consent", {"type": [MARKER]}),
    "Receipt": ("genoarch_entry.consent", {"receipt_id": "r1", "event_id": "ev_1", "artefact_kind": "cgr", "artefact_ref": "a", "action": "x", "outcome": "y", "audit_seq": MARKER}),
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
