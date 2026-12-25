"""The spec's SYNTHETIC worked example: the reference validator, schema acceptance, model round trip, engine parity and the broken copies (spec
section 5, B1)."""

import copy
import json
import subprocess
import sys

import pytest
from conftest import SPEC_DIR
from genoarch_landscape.engine import run_landscape, run_population
from genoarch_landscape.models import LandscapeInput, LandscapeOutput, PopulationInput, PopulationOutput
from pydantic import ValidationError

jsonschema = pytest.importorskip("jsonschema")


def test_reference_validator_passes_in_isolated_mode():
    done = subprocess.run([sys.executable, "-I", str(SPEC_DIR / "validate_examples.py")], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stdout[-600:] + done.stderr[-600:]
    assert "ALL CHECKS PASS" in done.stdout
    assert "FAIL:" not in done.stdout


def test_copied_spec_files_keep_their_synthetic_header(spec):
    assert spec["_label"].startswith("SYNTHETIC EXAMPLE")
    for name in ("s21_rules.py", "validate_examples.py"):
        assert "SYNTHETIC" in (SPEC_DIR / name).read_text(encoding="utf-8")[:400]


def test_models_accept_the_inputs_and_round_trip_every_output(spec):
    assert LandscapeInput.model_validate(spec["landscape"]["input"]).to_plain() == spec["landscape"]["input"]
    assert PopulationInput.model_validate(spec["population"]["input"]).to_plain() == spec["population"]["input"]
    for raw in spec["landscape"]["outputs"]:
        assert LandscapeOutput.model_validate(raw).to_plain() == raw
    for raw in spec["population"]["outputs"]:
        assert PopulationOutput.model_validate(raw).to_plain() == raw


def test_engine_reproduces_every_output_of_the_spec_example(spec, sources, landscape_input, population_input):
    land = run_landscape(landscape_input, sources)
    assert [o.to_plain() for o in land.outputs] == spec["landscape"]["outputs"]
    assert land.banners == ("US designations only",)
    assert land.human_queue == ()
    pop = run_population(population_input, sources)
    assert [o.to_plain() for o in pop.outputs] == spec["population"]["outputs"]


def test_generated_inputs_equal_the_spec_inputs(spec, landscape_input, population_input):
    assert landscape_input == spec["landscape"]["input"]
    assert population_input == spec["population"]["input"]


def _cases(spec):
    land, pop = spec["landscape"]["outputs"], spec["population"]["outputs"]
    return [
        (
            "K4 stratum while therapy status is NO_THERAPY_FOUND_IN_SCOPE",
            land[0],
            lambda o: o["therapy_triage"].update(status="NO_THERAPY_FOUND_IN_SCOPE", rows=[]),
        ),
        ("THERAPY_FOUND with no rows", land[0], lambda o: o["therapy_triage"].update(rows=[])),
        ("NO_THERAPY_FOUND_IN_SCOPE without a search date", land[1], lambda o: o["therapy_triage"]["scope"].pop("searched_on")),
        ("NO_THERAPY_FOUND_IN_SCOPE with an empty source list", land[1], lambda o: o["therapy_triage"]["scope"].update(sources=[])),
        ("therapy found but outcome is plain proceed", land[0], lambda o: o["stop_rule"].update(outcome="proceed", reasons=[])),
        ("trial counts not marked as a lower bound", land[1], lambda o: o["trials"].update(lower_bound=False)),
        ("replay output that still carries status counts", land[1], lambda o: o["trials"].update(existence_only=True)),
        ("EU designations not assessed but counts present", land[1], lambda o: o["designations"]["eu"].update(n_designations=2)),
        ("manifestation-only therapy row (M3) accepted", land[0], lambda o: o["therapy_triage"]["rows"][0].update(match_level="M3")),
        ("manifestation-directed therapies claimed as assessed", land[0], lambda o: o["therapy_triage"].update(manifestation_directed="ASSESSED")),
        (
            "outbound query keyed by a variant",
            land[1],
            lambda o: o["outbound_queries"].append({"resource": "clinvar_eutils", "key_kind": "variant", "value": "X"}),
        ),
        (
            "outbound query keyed by a case id",
            land[1],
            lambda o: o["outbound_queries"].append({"resource": "pubmed_eutils", "key_kind": "case_id", "value": "X"}),
        ),
        ("calibration claim: guarantee stratum", land[1], lambda o: o["risk_ledger"].update(guarantee="stratum")),
        ("calibration claim: alpha spent", land[1], lambda o: o["risk_ledger"].update(alpha_spent=0.1)),
        ("abstained output that still shows counts", land[2], lambda o: o.update(trials=copy.deepcopy(land[1]["trials"]))),
        ("abstained output with outcome proceed", land[2], lambda o: o["stop_rule"].update(outcome="proceed", reasons=[])),
        ("abstained output with no abstention record", land[2], lambda o: o.update(abstentions=[])),
        ("missing research-use-only line", land[1], lambda o: o.pop("ruo")),
    ], [
        ("individualized label with three variant-level observations", pop[2], lambda o: o["counts"].update(n_variant_observations=3)),
        ("count not marked as a lower bound", pop[0], lambda o: o["counts"].update(lower_bound=False)),
        ("no group definition but a frame label other than not_assessable", pop[0], lambda o: o.update(group_definition=None)),
    ]


def test_every_broken_copy_of_the_spec_validator_is_rejected_by_the_models_and_the_schema(spec):
    schema = json.loads((SPEC_DIR / "s21_output.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    land_cases, pop_cases = _cases(spec)
    assert len(land_cases) + len(pop_cases) == 21
    for model, cases in ((LandscapeOutput, land_cases), (PopulationOutput, pop_cases)):
        for name, base, change in cases:
            broken = copy.deepcopy(base)
            change(broken)
            assert not validator.is_valid(broken), "the spec schema accepted: " + name
            with pytest.raises(ValidationError):
                model.model_validate(broken)


def test_our_schema_agreement_for_the_good_outputs(spec):
    schema = json.loads((SPEC_DIR / "s21_output.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    for raw in spec["landscape"]["outputs"] + spec["population"]["outputs"]:
        assert validator.is_valid(raw)
