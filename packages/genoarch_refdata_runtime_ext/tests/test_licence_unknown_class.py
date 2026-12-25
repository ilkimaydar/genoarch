"""A class letter outside A to D never opens a route (VER20-08). Registry validation refuses such a letter, so this is the second line: the gate and the
reconciliation stay closed even for a registry that skipped validation. Every resource here is SYNTHETIC."""

from __future__ import annotations

import pytest
from genoarch_refdata_runtime_ext import Settings, check_resources, evaluate, reconcile
from genoarch_refdata_runtime_ext.licence import effective_class, mirror_ok
from genoarch_refdata_runtime_ext.models import Resource

from ._helpers import registry_of, resource_dict


def entry_with_class(letter):
    """A synthetic resource whose class letter was set after validation (the registry check would have refused it)."""
    entry = registry_of(resource_dict("synthetic.res", classes=("A",))).get("synthetic.res")
    return Resource(**{**entry.__dict__, "licence": {**entry.licence, "class": letter}})


@pytest.mark.parametrize("letter", ["X", "a", "", "AB", "None"])
def test_a_class_letter_outside_a_to_d_is_unresolved_and_closes_the_route(letter):
    gate = evaluate(entry_with_class(letter))
    assert (gate.licence_class, gate.route_open, gate.hash_only, gate.persist, gate.mirror, gate.export, gate.taint) == (
        "U",
        False,
        True,
        False,
        False,
        "id_hash_url",
        "C",
    )
    assert gate.code == "LICENCE_ROUTE_CLOSED" and gate.reason == "class_unresolved"
    assert effective_class(entry_with_class(letter)) == "U"
    assert not mirror_ok(entry_with_class(letter), None, Settings(mirror_classes=("A", "B", letter)))


@pytest.mark.parametrize("classes", [["X", "X"], ["A", "X"], ["?", "X"], ["x"], [""], ["U", "U"]])
def test_reconcile_maps_a_letter_outside_a_to_d_to_u(classes):
    assert reconcile([{"class": c} for c in classes]) == "U"


def test_a_registered_class_a_resource_still_opens_and_the_gate_list_closes_an_unknown_one():
    assert evaluate(entry_with_class("A")).route_open is True
    registry = registry_of(resource_dict("synthetic.res", classes=("A",)))
    assert [g.route_open for g in check_resources(registry, ["synthetic.res", "synthetic.missing"])] == [True, False]
