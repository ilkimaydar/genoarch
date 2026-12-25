"""A new finding of this change (found while writing the VER18-027 tests): three wrappers let a raw TypeError out for a list field that is not a list.

`s11_target` (modalities.supported, modalities.blocked, handoff.s11.blocked_rows), `s14_subject` (modalities.supported) and `s21_decision`
(modalities.supported, mechanism.set) turn these fields into lists with `list(...)`; a number there raised a TypeError, which the wrappers did not catch
(they caught KeyError, ValidationError and ValueError), so the caller saw an error of the language and not the closed refusal of the package. The wrappers now
catch TypeError too and refuse with HO_BAD_SHAPE and a detail that names the error type only.
"""

from __future__ import annotations

import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.gate import s11_target, s14_subject, s21_decision

from .helpers import s09_mondo, s09_outputs

FIELDS = [("modalities", "supported"), ("modalities", "blocked"), ("handoff.s11", "blocked_rows")]
OTHERS = [
    (s14_subject, "modalities", "supported", "IFC03-L032"),
    (s21_decision, "modalities", "supported", "IFC03-L052"),
    (s21_decision, "mechanism", "set", "IFC03-L052"),
]


def with_value(path, key, value):
    out = s09_mondo()
    node = out
    for step in path.split("."):
        node = node.setdefault(step, {})
    node[key] = value
    return out


def test_the_unchanged_object_passes_the_gate_and_the_wrapper():
    assert s11_target(s09_mondo()) is not None


@pytest.mark.parametrize("path,key", FIELDS, ids=[f"{path}.{key}" for path, key in FIELDS])
@pytest.mark.parametrize("value", [5, 2.5, True], ids=["int", "float", "bool"])
def test_a_list_field_that_is_not_a_list_is_refused_with_the_closed_code(path, key, value):
    with pytest.raises(HandoffRefused) as caught:
        s11_target(with_value(path, key, value))
    refusal = caught.value.refusal
    assert refusal.code == "HO_BAD_SHAPE" and refusal.detail.endswith("TypeError") and refusal.rows == ("IFC03-L022",)


@pytest.mark.parametrize("function,path,key,row", OTHERS, ids=[f"{fn.__name__}.{path}.{key}" for fn, path, key, _ in OTHERS])
def test_the_s14_subject_and_the_s21_view_refuse_a_list_field_that_is_not_a_list_too(function, path, key, row):
    out = s09_outputs()[0]
    assert function(out) is not None
    out[path][key] = 5
    with pytest.raises(HandoffRefused) as caught:
        function(out)
    refusal = caught.value.refusal
    assert refusal.code == "HO_BAD_SHAPE" and refusal.detail.endswith("TypeError") and refusal.rows == (row,)
