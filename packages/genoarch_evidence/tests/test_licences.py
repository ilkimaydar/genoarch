"""A3 of S04 section 8: the licence gate.

Zero class D calls in `open_only` over 1,000 random configurations; version dates; the letters agree with the register package."""

from __future__ import annotations

import random

from genoarch_evidence import licences
from genoarch_resources import LicenceClass


def test_a3_no_class_d_predictor_is_allowed_in_open_only_over_1000_random_configurations():
    rng = random.Random(25)
    names = list(licences.REGISTER) + ["unknown_tool"]
    dates = [None, "2023-01-01", "2023-09-19", "2024-01-04", "2025-06-30", "2026-12-25"]
    allowed_classes = set()
    for _ in range(1000):
        decision = licences.gate(rng.choice(names), "open_only", rng.choice(dates))
        if decision.allowed:
            allowed_classes.add(decision.licence_class)
    assert allowed_classes <= {"A", "B"}


def test_modes_and_the_example_predictors():
    assert licences.gate("alphamissense", "open_only").allowed and licences.gate("alphamissense", "open_only").licence_class == "B"
    assert licences.gate("esm1b", "open_only").licence_class == "A"
    assert not licences.gate("revel", "open_only").allowed and licences.gate("revel", "open_only").reason == "MODE_FORBIDS"
    assert licences.gate("revel", "academic_nc").allowed and licences.gate("revel", "byo").allowed
    assert not licences.gate("bayesdel", "academic_nc").allowed and licences.gate("bayesdel", "byo").allowed
    assert not licences.gate("spliceai", "open_only").allowed and licences.gate("spliceai", "academic_nc").allowed


def test_fail_closed_on_unknown_inputs():
    assert licences.gate("nothing", "open_only").reason == "UNKNOWN_PREDICTOR"
    assert licences.gate("esm1b", "paid").reason == "UNKNOWN_MODE"


def test_dated_runs_use_only_versions_with_a_known_date():
    assert licences.gate("alphamissense", "open_only", "2024-01-04").reason == "MODE_FORBIDS"  # resolves to v1 (class D)
    assert licences.gate("alphamissense", "academic_nc", "2024-01-04").version.startswith("v1")
    assert licences.gate("alphamissense", "open_only", "2023-09-18").reason == "NO_VERSION_BY_ASOF"  # nothing published yet
    assert licences.gate("esm1b", "open_only", "2026-01-01").reason == "NO_VERSION_BY_ASOF"  # its date is not known: refused, never guessed
    assert licences.gate("alphamissense", "open_only", None).version.startswith("v3")


def test_the_class_letters_agree_with_the_resource_register():
    letters = {"A": {"OPEN_CC0"}, "B": {"OPEN_CC_BY", "OPEN_ATTRIBUTION_OTHER"}, "D": {"NONCOMMERCIAL_ONLY", "ACADEMIC_ONLY", "RESTRICTED_DUA", "PAID"}}
    for letter, names in letters.items():
        assert {LicenceClass(n).platform_class for n in names} == {letter}
    assert {v.licence_class for p in licences.REGISTER.values() for v in p.versions} <= {"A", "B", "D"}
