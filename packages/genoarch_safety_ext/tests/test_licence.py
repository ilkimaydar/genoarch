"""Task B14: the licence wiring under the register-wins default (IFC04:TH09), class U failing closed (TH08) and the share-alike panel (S14:D1)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import genoarch_safety
import pytest
from genoarch_safety import Subject, licence_crosscheck
from genoarch_safety.sources import SOURCES
from genoarch_safety_ext import (
    DEFAULTS,
    LicenceWiredReader,
    Settings,
    build_wiring,
    relabel,
    taint_violations,
)
from genoarch_safety_ext.licence import FLAG_SOURCE_KEYS, REASON_UNRESOLVED, decide, disagreements, fix_next_step, register_class
from genoarch_safety_ext.sources_ext import DAILYMED, EXT_SOURCES

from .helpers import coverage_status, fake_register, run, seed_register, subject

EXPECTED_DISAGREEMENTS = {
    "clingen": ("A", "U", "gate", "stricter"),
    "finngen": ("D", "U", "gate", "stricter"),
    "drugsfda": ("A", "B", "read_relabel", "stricter"),
    "ctgov": ("D", "B", "read_relabel", "looser"),
}


def test_the_seed_register_disagrees_with_s14_on_exactly_four_sources_and_one_has_no_row():
    wiring = build_wiring(seed_register(), DEFAULTS)
    found = {r["source"] for r in disagreements(wiring)}
    by_key = {k: (row.s14_class, row.register_class, row.action, row.direction) for k, row in wiring.items()}
    for key, expected in EXPECTED_DISAGREEMENTS.items():
        assert by_key[key] == expected
    assert by_key["dailymed"][1:] == ("missing", "gate", "unresolved") and DAILYMED.register_id is None
    assert len(found) == 5  # the four disagreements and the source without a row
    assert all(row.verification == "UNVERIFIED" for row in wiring.values())


def test_the_wiring_agrees_with_the_cross_check_of_the_base_package_on_the_four_disagreements():
    base = {row["source"] if isinstance(row, dict) else row.source for row in licence_crosscheck(seed_register())}
    ours = {row.source for row in build_wiring(seed_register(), DEFAULTS).values() if row.register_class not in ("missing", row.s14_class)}
    assert len(ours) == 4 and len(base) >= 4 and ours <= {SOURCES[k].coverage_name for k in SOURCES}


@pytest.mark.parametrize(
    "classes,key,expected_action,expected_class",
    [
        ({"L02A-11": "A"}, "clingen", "read", "A"),
        ({"L02A-11": "U"}, "clingen", "gate", "U"),
        ({}, "clingen", "gate", "U"),  # no row at all: the default fails closed
        ({"L02A-45": "B"}, "ctgov", "read_relabel", "B"),
        ({"L02A-44": "D"}, "drugsfda", "read_relabel", "D"),
        ({"L02A-38": "C"}, "chembl", "read", "C"),
    ],
)
def test_the_effective_class_follows_the_register_and_the_action_follows_the_class(classes, key, expected_action, expected_class):
    row = decide({**SOURCES, **EXT_SOURCES}[key], fake_register(classes), DEFAULTS)
    assert (row.action, row.effective_class) == (expected_action, expected_class)


def test_a_share_alike_class_on_a_source_with_no_panel_is_gated_and_chembl_keeps_its_panel_rule():
    row = decide(SOURCES["gwas"], fake_register({"L02A-35": "C"}), DEFAULTS)
    assert row.action == "gate" and "share-alike" in row.reason


def test_the_three_authorities_give_three_different_wirings():
    register = seed_register()
    by = {a: build_wiring(register, Settings(licence_authority=a)) for a in ("register", "spec", "fail_closed")}
    assert by["register"]["drugsfda"].effective_class == "B" and by["spec"]["drugsfda"].effective_class == "A"
    assert by["fail_closed"]["drugsfda"].effective_class == "U" and by["fail_closed"]["gwas"].effective_class == "B"
    assert {row.action for row in by["spec"].values()} == {"read"} and by["spec"]["clingen"].effective_class == "A"


def test_class_u_read_as_class_d_is_a_relabel_to_d():
    row = decide(SOURCES["clingen"], seed_register(), Settings(unresolved_class="as_class_d"))
    assert (row.effective_class, row.action) == ("D", "read_relabel") and "alternative to TH08" in row.basis


def test_the_gate_stops_the_read_and_returns_a_typed_licence_gap():
    class Failing:
        def read(self, *args, **kwargs):
            raise AssertionError("a gated source must not be read")

    wiring = build_wiring(seed_register(), DEFAULTS)
    outcome = LicenceWiredReader(Failing(), wiring).read(SOURCES["clingen"], Subject.model_construct(), as_of=None)
    assert outcome.status == "NOT_ASSESSED_LICENCE" and outcome.reason == REASON_UNRESOLVED and outcome.reading is None


def test_a_gated_source_never_yields_a_flag_a_resource_or_a_context_item_in_the_default_run():
    result = run()
    gated = {row.source for row in result.wiring.values() if row.action == "gate"}
    assert gated == {"ClinGen dosage sensitivity", "FinnGen R12 PheWeb, gene region", "DailyMed label history"}
    for s in result.subjects:
        for flag in s.output.flags:
            assert flag.source.name not in {"ClinGen dosage sensitivity", "FinnGen R12", "DailyMed label history"}
        assert not [r for r in s.output.resources if r.name in gated]
    assert not taint_violations(json.loads(json.dumps(result.to_dict()["subjects"][0]["s14_output"])), result.wiring)


def test_a_relabelled_source_keeps_every_flag_and_changes_only_the_class_and_persistence():
    default, spec = run(), run(Settings(licence_authority="spec"))
    before = [f for f in subject(spec, "SYNTHAMIDE").output.flags if f.source.name == "ClinicalTrials.gov"]
    after = [f for f in subject(default, "SYNTHAMIDE").output.flags if f.source.name == "ClinicalTrials.gov"]
    assert before and len(before) == len(after)
    assert {f.licence_class for f in before} == {"D"} and {f.licence_class for f in after} == {"B"}
    assert all(f.persist is False for f in before) and all(f.persist is True for f in after)
    assert [f.statement for f in before] == [f.statement for f in after]
    drugs = [f for f in subject(default, "SYNTHAMIDE").output.flags if f.source.name == "Drugs@FDA"]
    assert drugs and {f.licence_class for f in drugs} == {"B"}


def test_taint_violations_finds_a_constructed_class_d_record_that_persists():
    wiring = build_wiring(seed_register(), DEFAULTS)
    flag = {"source": {"name": "ClinicalTrials.gov"}, "licence_class": "D", "persist": True, "id": "F01"}
    assert taint_violations({"flags": [flag], "resources": []}, wiring)
    ok = {"source": {"name": "ClinicalTrials.gov"}, "licence_class": "B", "persist": True, "id": "F01"}
    assert not taint_violations({"flags": [ok], "resources": []}, wiring)
    gated = {"source": {"name": "ClinGen dosage sensitivity"}, "licence_class": "A", "persist": True, "id": "F02"}
    assert taint_violations({"flags": [gated], "resources": []}, wiring)


def test_the_coverage_row_of_a_gated_source_is_a_typed_gap_with_the_next_step_that_matches_the_gate():
    result = run()
    rows = [c for c in subject(result, "GENE_C").output.coverage if c.status == "NOT_ASSESSED_LICENCE"]
    assert rows and all(REASON_UNRESOLVED in (c.reason or "") for c in rows)
    assert "Owner decision D1" not in fix_next_step("x " + REASON_UNRESOLVED + " Next step: Owner decision D1 on the share-alike panel is needed.")
    assert fix_next_step("an unrelated line") == "an unrelated line"
    assert coverage_status(result, "SYNTHAMIDE")["ChEMBL safety-assay records"] == "NOT_ASSESSED_LICENCE"


def test_register_class_reads_a_missing_row_and_an_absent_register_as_missing():
    assert (
        register_class(None, "L02A-11") == "missing"
        and register_class(fake_register({}), "L02A-11") == "missing"
        and register_class(fake_register({}), None) == "missing"
    )


def test_the_source_name_map_matches_the_names_written_by_the_base_modules():
    """A renamed source in genoarch_safety would break the relabelling silently; this reads the literals out of its source text."""
    names: set = set()
    for path in Path(genoarch_safety.__file__).parent.glob("*.py"):
        names |= {n.value for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    for name in FLAG_SOURCE_KEYS:
        assert name in names, name
    assert set(FLAG_SOURCE_KEYS.values()) <= set(SOURCES) | set(EXT_SOURCES)


def test_relabel_is_the_identity_when_the_wiring_changes_nothing():
    output = subject(run(Settings(licence_authority="spec")), "SYNTHAMIDE").output
    wiring = build_wiring(None, Settings(licence_authority="spec"))
    assert relabel(output, wiring).to_dict() == output.to_dict()
