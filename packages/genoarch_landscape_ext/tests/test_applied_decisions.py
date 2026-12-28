"""VER23-006: D-S21-1 (two nodes), D-S21-3 (no class C source) and D-S21-6 (strata thresholds 5 and 5) are built under a default in the R12 package; here each
one has a named constant, a label record with its register id, a place in the report and the summary, and a test that another value changes the output.

The values are read from the R12 package at call time. They are not `Settings` fields: the R12 engine keeps its own constants (see PATCH_NOTES), so a setting
here could not change what it does.
"""

import json

import genoarch_landscape_ext.defaults as defaults
import pytest
from genoarch_landscape import epidemiology, maturity, registry
from genoarch_landscape.engine import run_landscape
from genoarch_landscape.models import LandscapeParams
from genoarch_landscape.sources import ReplaySources
from genoarch_landscape_ext.pipeline import dump_report, run_pipeline, summary_lines

from .helpers import EXAMPLES, base, r12_fixture

INPUT = EXAMPLES / "input.synthetic.json"


def by_id(records):
    return {record["decision_id"]: record for record in records}


def test_each_decision_has_a_named_constant_with_the_recommended_value():
    assert defaults.RECOMMENDED_NODES == ("addressable_population", "indication_landscape")
    assert defaults.RECOMMENDED_CLASS_C_SOURCE is False
    assert defaults.RECOMMENDED_STRATA_THRESHOLDS == {"pubs_min": 5, "discordance_ratio": 5}


def test_the_default_records_carry_the_label_the_register_id_and_the_value_read_from_the_r12_package():
    records = by_id(defaults.applied_labels())
    assert list(records) == ["D-S21-1", "D-S21-3", "D-S21-6"]
    assert {record["label"] for record in records.values()} == {"DEFAULT_ASSUMED"}
    assert [record["register_id"] for record in records.values()] == ["OD-044;OD-050", "OD-017", "OD-089"]
    assert records["D-S21-1"]["value"] == ["addressable_population", "indication_landscape"]
    assert records["D-S21-3"]["value"] is False
    assert records["D-S21-6"]["value"] == {"discordance_ratio": 5, "pubs_min": 5}
    assert all(record["applied_in"].startswith("genoarch_landscape") for record in records.values())


def test_another_threshold_in_the_r12_package_changes_the_label_and_the_stratum(monkeypatch):
    facts = maturity.MaturityFacts(3, False, 0, 0, 0, ("ASSESSED", "ASSESSED", "ASSESSED", "ASSESSED"))
    assert maturity.assess(facts)["stratum"] == "K0"
    monkeypatch.setattr(maturity, "PUBS_MIN", 3)
    assert maturity.assess(facts)["stratum"] == "K1"
    record = by_id(defaults.applied_labels())["D-S21-6"]
    assert record["label"] == "OVERRIDDEN" and record["value"] == {"discordance_ratio": 5, "pubs_min": 3}
    assert record["recommended"] == {"discordance_ratio": 5, "pubs_min": 5}
    monkeypatch.setattr(maturity, "PUBS_MIN", 5)
    monkeypatch.setattr(epidemiology, "DISCORDANCE_RATIO", 10)
    assert by_id(defaults.applied_labels())["D-S21-6"]["label"] == "OVERRIDDEN"


def test_another_node_placement_in_the_r12_registry_changes_the_label(monkeypatch):
    monkeypatch.setattr(registry, "NODE_POPULATION", "addressable_population_b")
    record = by_id(defaults.applied_labels())["D-S21-1"]
    assert record["label"] == "OVERRIDDEN" and record["value"] == ["addressable_population_b", "indication_landscape"]
    assert record["recommended"] == ["addressable_population", "indication_landscape"]


def test_the_class_c_default_is_the_request_default_and_another_value_changes_the_therapy_scope():
    plain = base.landscape_input()
    assert plain["params"]["drugcentral"] is False and LandscapeParams().drugcentral is False
    requested = base.landscape_input()
    requested["params"]["drugcentral"] = True
    first = run_landscape(plain, ReplaySources(r12_fixture())).outputs[1].therapy_triage
    second = run_landscape(requested, ReplaySources(r12_fixture())).outputs[1].therapy_triage
    assert (first.status, second.status) == ("NO_THERAPY_FOUND_IN_SCOPE", "NOT_ASSESSED_LICENCE")
    assert by_id(defaults.applied_labels())["D-S21-3"]["label"] == "DEFAULT_ASSUMED"


def test_a_value_given_by_the_caller_replaces_the_one_read_and_the_label_follows():
    records = by_id(defaults.applied_labels({"D-S21-3": True, "D-S21-1": ("indication_landscape",)}))
    assert [records[key]["label"] for key in ("D-S21-1", "D-S21-3", "D-S21-6")] == ["OVERRIDDEN", "OVERRIDDEN", "DEFAULT_ASSUMED"]
    with pytest.raises(ValueError):
        defaults.applied_labels({"D-S21-9": 1})


def test_the_report_and_the_summary_carry_the_three_labels():
    result = run_pipeline(INPUT)
    records = by_id(result.report["decisions_applied_in_r12"])
    assert list(records) == ["D-S21-1", "D-S21-3", "D-S21-6"] and {r["label"] for r in records.values()} == {"DEFAULT_ASSUMED"}
    lines = summary_lines(result)
    assert "decision D-S21-1 (OD-044;OD-050) node_placement=addressable_population+indication_landscape DEFAULT_ASSUMED" in lines
    assert "decision D-S21-3 (OD-017) class_c_source=False DEFAULT_ASSUMED" in lines
    assert "decision D-S21-6 (OD-089) strata_thresholds=discordance_ratio:5,pubs_min:5 DEFAULT_ASSUMED" in lines
    assert json.loads(dump_report(result))["decisions_applied_in_r12"] == result.report["decisions_applied_in_r12"]


def test_the_golden_summary_names_all_seven_decisions():
    text = (EXAMPLES / "golden" / "summary.golden.txt").read_text(encoding="utf-8")
    ids = [line.split()[1] for line in text.splitlines() if line.startswith("decision ")]
    assert ids == ["D-S21-2", "D-S21-4", "D-S21-5", "D-S21-7", "D-S21-1", "D-S21-3", "D-S21-6"]
    assert text.count("DEFAULT_ASSUMED") == 7
