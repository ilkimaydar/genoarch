"""Module registry: licence gate by profile, as-of pins (section 6), taint, attribution, cross-check against the seed register rows."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from genoarch_mechanism import registry as R
from genoarch_resources import Register
from mech_helpers import PACKAGE

SEED = PACKAGE.parent / "genoarch_resources" / "seed"


def test_tables_use_the_known_vocabularies():
    R.check_tables()
    assert set(R.RUNNABLE) <= set(R.MODULES)
    assert set(R.GATED_ONLY) <= set(R.MODULES)


@pytest.mark.parametrize(
    ("module", "profile", "blocked"),
    [
        ("gtex", "commercial", False),
        ("hpa", "commercial", False),
        ("string", "commercial", False),
        ("alliance", "commercial", False),
        ("ucsc", "commercial", False),
        ("spliceai", "commercial", True),
        ("spliceai", "non_commercial_org", False),
        ("alphagenome", "commercial", True),
        ("alphagenome", "non_commercial_org", False),
        ("pangolin", "commercial", True),
        ("pangolin", "non_commercial_org", True),  # fails closed: licence not read (UNVERIFIED)
        ("splicevault", "commercial", True),
        ("splicevault", "non_commercial_org", True),
    ],
)
def test_gate_by_profile(module, profile, blocked):
    block = R.gate(module, profile)
    assert (block is not None) is blocked
    if block is not None:
        assert block.reason.endswith(f"operator_profile={profile}")


def test_gate_rejects_unknown_profile_and_module():
    with pytest.raises(ValueError):
        R.gate("gtex", "academic")
    with pytest.raises(KeyError):
        R.gate("not_a_module", "commercial")


def test_licence_classes_match_section_3():
    assert {m: s.licence_class for m, s in R.MODULES.items()} == {
        "gtex": "D",
        "hpa": "C",
        "string": "B",
        "alliance": "B",
        "ucsc": "B",
        "spliceai": "D",
        "pangolin": "D",
        "splicevault": "D",
        "alphagenome": "D",
        "borzoi": "B",
    }
    assert R.MODULES["hpa"].taint == "CC-BY-SA-3.0"
    assert R.MODULES["gtex"].persist_values is False and R.MODULES["string"].persist_values is True


def test_hpa_release_list_is_section_6():
    assert R.HPA_RELEASES == (("24.0", "2024-10-22"), ("24.1", "2025-10-09"), ("25.0", "2025-11-15"), ("25.1", "2026-05-25"), ("26.0", "2026-11-11"))
    assert len(R.hpa_resources()) == 5


@pytest.mark.parametrize(
    ("as_of", "version"),
    [
        (None, "26.0"),
        ("2026-12-23", "26.0"),
        ("2026-11-11", "26.0"),
        ("2026-11-10", "25.1"),
        ("2025-12-31", "25.0"),
        ("2025-11-15", "25.0"),
        ("2024-10-22", "24.0"),
    ],
)
def test_hpa_pin_by_as_of(as_of, version):
    pin, block = R.resolve_pin("hpa", date.fromisoformat(as_of) if as_of else None, {})
    assert block is None and pin is not None and pin.version == version and pin.pin_kind == "release"


def test_hpa_before_the_first_release_is_stage_denied():
    pin, block = R.resolve_pin("hpa", date(2024, 1, 1), {})
    assert pin is None and block is not None and block.reason.startswith("stage_denied")


def test_gtex_is_excluded_from_as_of_runs_only():
    pin, block = R.resolve_pin("gtex", date(2026, 12, 23), {})
    assert pin is None and block is not None and block.reason.startswith("input_out_of_domain")
    pin, block = R.resolve_pin("gtex", None, {})
    assert block is None and pin is not None and pin.version == "gtex_v8" and pin.pin_kind == "dataset_id"


def test_table_pins_use_the_newest_row_not_after_the_date():
    pins = {"string": [{"version": "11.0", "published_at": "2023-05-01"}, {"version": "12.0", "published_at": "2024-07-01"}]}
    pin, _ = R.resolve_pin("string", date(2024, 1, 1), pins)
    assert pin is not None and pin.version == "11.0" and pin.snapshot_gap_days == (date(2024, 1, 1) - date(2023, 5, 1)).days
    pin, _ = R.resolve_pin("string", None, pins)
    assert pin is not None and pin.version == "12.0"
    pin, block = R.resolve_pin("string", date(2022, 1, 1), pins)
    assert pin is None and block is not None and block.reason.startswith("stage_denied")
    pin, block = R.resolve_pin("alliance", None, {})
    assert pin is None and block is not None


def test_attribution_text_comes_from_the_caller_and_gaps_are_listed():
    shown, missing = R.render_attribution({"HPA": "text-given-by-owner"}, ["HPA", "STRING", "GTEx"])
    assert shown == {"HPA": "text-given-by-owner"}
    assert missing == ["STRING"]  # class B or C without a string; GTEx (D) needs none


def test_crosscheck_against_the_seed_register_lists_the_differences():
    register = Register.from_files([Path(SEED / "L02A_data_resources.tsv"), Path(SEED / "L02B_models_services.tsv")], strict=False)
    rows = R.register_crosscheck(register)
    modules = {row[0] for row in rows}
    assert "hpa" in modules  # D1: class C here, CC BY 4.0 in the register
    assert all(len(row) == 4 for row in rows)
    for module, row_id, here, there in rows:
        assert here in "ABCD" and there != here
        assert row_id.startswith("L02")


def test_register_crosscheck_names_the_type_of_its_parameter():
    """VER13-026: the parameter carries an annotation (the Register of genoarch_resources), so a caller and a type checker can see what it takes."""
    import inspect

    parameter = inspect.signature(R.register_crosscheck).parameters["register"]
    assert parameter.annotation is not inspect.Parameter.empty
    assert "Register" in str(parameter.annotation)
