"""Record models: every cross-field rule has a negative test (S21-O-01 to S21-O-13, S21-P-01 to S21-P-05), and the inputs refuse what spec section 2
keeps out."""

import copy
import json
import typing

import pytest
from conftest import SPEC_DIR
from genoarch_landscape import dated, models, vocab
from genoarch_landscape.dated import UndatedKnowledgeError, dated_numbers, parse_iso_utc
from genoarch_landscape.models import LandscapeInput, LandscapeOutput, PopulationInput, PopulationOutput
from pydantic import ValidationError


def land(spec, index):
    return copy.deepcopy(spec["landscape"]["outputs"][index])


def pop(spec, index):
    return copy.deepcopy(spec["population"]["outputs"][index])


def rejects(model, raw, rule):
    with pytest.raises(ValidationError) as caught:
        model.model_validate(raw)
    assert rule in str(caught.value), str(caught.value)[:400]


# ----- landscape output rules ------------------------------------------------------------------------------------------------------------------


def test_o01_abstained_output_needs_a_stop_and_an_abstention(spec):
    raw = land(spec, 2)
    raw["stop_rule"] = {"outcome": "proceed", "reasons": []}
    rejects(LandscapeOutput, raw, "S21-O-01")
    raw = land(spec, 2)
    raw["abstentions"] = []
    rejects(LandscapeOutput, raw, "S21-O-01")


def test_o02_abstained_output_shows_nothing_but_the_reason(spec):
    for key in ("trials", "maturity", "therapy_triage", "unmet_need_statement", "epidemiology", "literature"):
        raw = land(spec, 2)
        raw[key] = copy.deepcopy(land(spec, 1)[key])
        rejects(LandscapeOutput, raw, "S21-O-02")


def test_o03_succeeded_output_needs_every_block(spec):
    for key in ("epidemiology", "literature", "trials", "designations", "therapy_triage", "maturity", "unmet_need_statement"):
        raw = land(spec, 1)
        raw.pop(key)
        with pytest.raises(ValidationError):
            LandscapeOutput.model_validate(raw)


def test_o04_stratum_k4_needs_a_therapy_found(spec):
    raw = land(spec, 0)
    raw["therapy_triage"].update(status="NO_THERAPY_FOUND_IN_SCOPE", rows=[])
    rejects(LandscapeOutput, raw, "S21-O-04")


def test_o05_therapy_found_cannot_end_in_a_plain_proceed(spec):
    raw = land(spec, 0)
    raw["stop_rule"] = {"outcome": "proceed", "reasons": []}
    rejects(LandscapeOutput, raw, "S21-O-05")


def test_o06_therapy_found_needs_a_row(spec):
    raw = land(spec, 0)
    raw["therapy_triage"]["rows"] = []
    rejects(LandscapeOutput, raw, "S21-O-06")


def test_o07_no_therapy_found_has_no_rows_and_names_sources_and_date(spec):
    raw = land(spec, 1)
    raw["therapy_triage"]["rows"] = copy.deepcopy(land(spec, 0)["therapy_triage"]["rows"])
    rejects(LandscapeOutput, raw, "S21-O-07")
    for change in (lambda s: s.pop("searched_on"), lambda s: s.update(sources=[])):
        raw = land(spec, 1)
        change(raw["therapy_triage"]["scope"])
        with pytest.raises(ValidationError):
            LandscapeOutput.model_validate(raw)


def test_o08_existence_only_trials_have_no_status_counts(spec):
    raw = land(spec, 1)
    raw["trials"]["existence_only"] = True
    rejects(LandscapeOutput, raw, "S21-O-08")


def test_o09_a_designation_part_not_assessed_shows_no_counts(spec):
    raw = land(spec, 1)
    raw["designations"]["eu"]["n_designations"] = 2
    rejects(LandscapeOutput, raw, "S21-O-09")
    raw = land(spec, 1)
    raw["designations"]["us"].pop("match_level_counts")
    with pytest.raises(ValidationError):
        LandscapeOutput.model_validate(raw)


def test_o10_designation_total_is_the_sum_of_match_levels(spec):
    raw = land(spec, 1)
    raw["designations"]["us"]["n_designations"] += 1
    rejects(LandscapeOutput, raw, "S21-O-10")


def test_o11_trial_counts_are_consistent(spec):
    raw = land(spec, 1)
    raw["trials"]["union_n"] = 99  # above the sum of the keys
    rejects(LandscapeOutput, raw, "S21-O-11")
    raw = land(spec, 1)
    raw["trials"]["union_n"] = 0  # below the largest key
    rejects(LandscapeOutput, raw, "S21-O-11")
    raw = land(spec, 1)
    raw["trials"]["by_key"][0]["n_interventional"] = raw["trials"]["by_key"][0]["n_total"] + 1
    rejects(LandscapeOutput, raw, "S21-O-11")
    raw = land(spec, 1)
    raw["trials"]["status_counts"]["COMPLETED"] += 1  # status counts must sum to the union
    rejects(LandscapeOutput, raw, "S21-O-11")
    raw = land(spec, 1)
    raw["trials"]["lower_bound"] = False
    with pytest.raises(ValidationError):
        LandscapeOutput.model_validate(raw)


def test_o12_every_number_needs_source_version_and_date(spec):
    raw = land(spec, 1)
    raw["resources"] = [r for r in raw["resources"] if r["name"] != "orphadata_science"]
    rejects(LandscapeOutput, raw, "S21-O-12")
    raw = land(spec, 1)
    for resource in raw["resources"]:
        if resource["name"] == "pubmed_eutils":
            resource["version"] = "  "
    with pytest.raises(ValidationError):
        LandscapeOutput.model_validate(raw)
    raw = land(spec, 1)
    raw["as_of"] = "2026-12-23T00:00:00Z"
    with pytest.raises(ValidationError):
        LandscapeOutput.model_validate(raw)


def test_o13_a_component_not_assessed_leaves_its_counts_null(spec):
    raw = land(spec, 1)
    raw["literature"]["status"] = "NOT_ASSESSED_ERROR"
    rejects(LandscapeOutput, raw, "S21-O-13")
    raw = land(spec, 1)
    raw["epidemiology"]["status"] = "NOT_ASSESSABLE"
    rejects(LandscapeOutput, raw, "S21-O-13")
    raw = land(spec, 1)
    raw["trials"]["status"] = "NOT_ASSESSED_ERROR"
    rejects(LandscapeOutput, raw, "S21-O-13")
    # an Open Targets count may stand beside an unavailable PubMed count (a separate dated number)
    raw = land(spec, 1)
    raw["literature"].update(status="NOT_ASSESSED_ERROR", n_pubmed_tiab=None, discordant=None)
    assert LandscapeOutput.model_validate(raw).literature.n_open_targets == 330


def test_landscape_output_rejects_unknown_fields_and_forbidden_content(spec):
    for key, value in (
        ("variants", ["V1"]),
        ("phenotypes", ["HP:0000001"]),
        ("age", 4),
        ("case_id", "SYNTH-CASE-0001"),
        ("diagnosis", "x"),
        ("recommendation", "x"),
    ):
        raw = land(spec, 1)
        raw[key] = value
        with pytest.raises(ValidationError):
            LandscapeOutput.model_validate(raw)


def test_outputs_are_immutable_and_strict(spec):
    out = LandscapeOutput.model_validate(land(spec, 1))
    with pytest.raises(ValidationError):
        out.status = "ABSTAINED"  # type: ignore[misc]
    raw = land(spec, 1)
    raw["literature"]["n_pubmed_tiab"] = "310"  # a number given as text is refused, not coerced
    with pytest.raises(ValidationError):
        LandscapeOutput.model_validate(raw)


# ----- population output rules -----------------------------------------------------------------------------------------------------------------


def test_p01_individualized_has_at_most_two_observations(spec):
    raw = pop(spec, 2)
    raw["counts"]["n_variant_observations"] = 3
    rejects(PopulationOutput, raw, "S21-P-01")


def test_p02_no_group_definition_means_not_assessable(spec):
    raw = pop(spec, 0)
    raw["group_definition"] = None
    rejects(PopulationOutput, raw, "S21-P-02")


def test_p03_haplospecific_hint_exactly_when_variant_group(spec):
    raw = pop(spec, 0)
    raw.pop("hints")
    rejects(PopulationOutput, raw, "S21-P-03")
    raw = pop(spec, 1)  # a mechanism group
    raw["hints"] = copy.deepcopy(pop(spec, 0)["hints"])
    rejects(PopulationOutput, raw, "S21-P-03")


def test_p04_every_count_needs_a_dated_source(spec):
    raw = pop(spec, 0)
    raw["resources"] = []
    rejects(PopulationOutput, raw, "S21-P-04")
    raw = pop(spec, 0)
    raw["counts"]["sources"][0]["retrieved_utc"] = "yesterday"
    with pytest.raises(ValidationError):
        PopulationOutput.model_validate(raw)


def test_p05_a_count_block_not_assessed_leaves_counts_null_and_frame_not_assessable(spec):
    raw = pop(spec, 0)
    raw["counts"]["status"] = "NOT_ASSESSED_ERROR"
    rejects(PopulationOutput, raw, "S21-P-05")


def test_population_output_never_abstains_and_counts_are_a_lower_bound(spec):
    raw = pop(spec, 0)
    raw["status"] = "ABSTAINED"
    with pytest.raises(ValidationError):
        PopulationOutput.model_validate(raw)
    raw = pop(spec, 0)
    raw["counts"]["lower_bound"] = False
    with pytest.raises(ValidationError):
        PopulationOutput.model_validate(raw)
    raw = pop(spec, 0)
    raw["variants"] = ["V"]
    with pytest.raises(ValidationError):
        PopulationOutput.model_validate(raw)


# ----- inputs ----------------------------------------------------------------------------------------------------------------------------------


def test_inputs_refuse_variants_phenotypes_age_and_unknown_keys(spec):
    for key, value in (("variants", ["V1"]), ("phenotypes", ["HP:0000001"]), ("age_years", 4), ("sex", "F")):
        raw = copy.deepcopy(spec["landscape"]["input"])
        raw[key] = value
        with pytest.raises(ValidationError):
            LandscapeInput.model_validate(raw)
        raw = copy.deepcopy(spec["landscape"]["input"])
        raw["candidates"][0][key] = value
        with pytest.raises(ValidationError):
            LandscapeInput.model_validate(raw)


def test_input_bounds_and_shapes(spec):
    base = spec["landscape"]["input"]
    for change in (
        lambda r: r["candidates"].clear(),
        lambda r: r["params"].update(max_candidates=6),
        lambda r: r["params"].update(max_candidates=0),
        lambda r: r.update(as_of="25-12-2026"),
        lambda r: r.update(mode="batch"),
        lambda r: r["candidates"][0]["disease"].update(id="not an id"),
        lambda r: r["candidates"][0]["genes"][0].update(ensembl="GENE_A"),
        lambda r: r["candidates"][0].update(origin="S99"),
        lambda r: r["candidates"][0].update(rank=0),
        lambda r: r["params"].update(us_designations="yes"),
        lambda r: r.update(node="addressable_population"),
    ):
        raw = copy.deepcopy(base)
        change(raw)
        with pytest.raises(ValidationError):
            LandscapeInput.model_validate(raw)
    assert LandscapeInput.model_validate(base).params.max_candidates == 3


def test_text_that_looks_like_an_identifier_is_refused():
    base = {
        "node": "indication_landscape",
        "mode": "case",
        "candidates": [{"rank": 1, "origin": "user", "disease": {"id": "SYNTH:DIS_A", "label": "Synthetic A"}}],
    }
    assert LandscapeInput.model_validate(base).case_id is None
    shaped = {"email": "person" + chr(64) + "example.invalid", "record_number": "MRN: " + "4" * 8, "government_id": "-".join(("123", "45", "6789"))}
    for kind, text in shaped.items():
        raw = copy.deepcopy(base)
        raw["candidates"][0]["disease"]["label"] = text
        with pytest.raises(ValidationError, match="identifier|email"):
            LandscapeInput.model_validate(raw)
        raw = copy.deepcopy(base)
        raw["case_id"] = text
        with pytest.raises(ValidationError):
            LandscapeInput.model_validate(raw)
    raw = copy.deepcopy(base)
    raw["as_of"] = "2026-12-25"
    assert LandscapeInput.model_validate(raw).as_of == "2026-12-25"


def test_population_input_needs_the_date_and_hides_variants_from_repr(spec):
    raw = copy.deepcopy(spec["population"]["input"])
    raw.pop("as_of")
    with pytest.raises(ValidationError):
        PopulationInput.model_validate(raw)
    parsed = PopulationInput.model_validate(spec["population"]["input"])
    assert "SYNTH-VAR-1" not in repr(parsed)  # a variant id never appears in a log line made from the object
    for bad in (
        {"decision": "go", "mechanism_set": [], "modalities_supported": []},
        {"decision": "proceed", "mechanism_set": ["XX"], "modalities_supported": []},
    ):
        raw = copy.deepcopy(spec["population"]["input"])
        raw["targets"][0]["s09"] = bad
        with pytest.raises(ValidationError):
            PopulationInput.model_validate(raw)


# ----- dated knowledge -------------------------------------------------------------------------------------------------------------------------


def test_every_number_in_a_succeeded_output_is_dated(spec):
    out = LandscapeOutput.model_validate(land(spec, 0))
    numbers = dated_numbers(out)
    assert len(numbers) >= 10
    for number in numbers:
        assert number.resource and number.version and number.retrieved_utc and number.as_of
        parse_iso_utc(number.retrieved_utc)
    assert any(n.label.startswith("prevalence band") for n in numbers)
    assert all(n.as_of == "2026-12-23" for n in numbers)


def test_dated_numbers_raise_for_a_missing_pin_blank_version_blank_time(spec):
    out = LandscapeOutput.model_validate(land(spec, 1))
    class_missing = out.model_copy(update={"resources": [r for r in out.resources if r.name != "pubmed_eutils"]})
    with pytest.raises(UndatedKnowledgeError):
        dated_numbers(class_missing)
    blank_version = out.model_copy(update={"resources": [r.model_copy(update={"version": " "}) if r.name == "pubmed_eutils" else r for r in out.resources]})
    with pytest.raises(UndatedKnowledgeError):
        dated_numbers(blank_version)
    blank_time = out.model_copy(update={"resources": [r.model_copy(update={"retrieved_utc": ""}) if r.name == "pubmed_eutils" else r for r in out.resources]})
    with pytest.raises(UndatedKnowledgeError):
        dated_numbers(blank_time)
    with pytest.raises(UndatedKnowledgeError):
        dated_numbers(out.model_copy(update={"as_of": None}))


def test_dated_numbers_for_population_outputs(spec):
    out = PopulationOutput.model_validate(pop(spec, 0))
    labels = [n.label for n in dated_numbers(out)]
    assert any("variant observations" in label for label in labels)
    assert all(n.resource for n in dated_numbers(out))


# ----- vocabulary sync (replaces import-time asserts) -----------------------------------------------------------------------------------------


def _literal_values(model, field):
    annotation = model.model_fields[field].annotation
    args = typing.get_args(annotation)
    if typing.get_origin(annotation) is typing.Union:
        args = typing.get_args([a for a in args if a is not type(None)][0])
    return set(args)


def test_vocabularies_match_the_models_and_the_spec_schema():
    schema = json.loads((SPEC_DIR / "s21_output.schema.json").read_text(encoding="utf-8"))
    defs = schema["$defs"]
    assert _literal_values(models.Mapping, "status") == set(vocab.MAPPING_STATUSES)
    assert set(defs["landscape"]["properties"]["stop_rule"]["properties"]["outcome"]["enum"]) == set(vocab.STOP_OUTCOMES)
    assert set(defs["landscape"]["properties"]["maturity"]["properties"]["stratum"]["enum"]) == set(vocab.STRATA)
    assert set(defs["population"]["properties"]["frame"]["properties"]["label"]["enum"]) == set(vocab.FRAME_LABELS)
    assert set(defs["outbound"]["properties"]["key_kind"]["enum"]) == set(vocab.OUTBOUND_KEY_KINDS)
    assert set(defs["abstention"]["properties"]["reason"]["enum"]) == set(vocab.ABSTENTION_REASONS)
    assert _literal_values(models.EpiRow, "type") == set(vocab.EPI_TYPES)
    assert _literal_values(models.EpiRow, "klass") == set(vocab.EPI_CLASSES)
    assert set(typing.get_args(models.ComponentStatus)) == {
        "ASSESSED",
        "NOT_ASSESSABLE",
        "NOT_ASSESSED_LICENCE",
        "NOT_ASSESSED_ERROR",
        "CONFLICT",
        "NOT_APPLICABLE",
    }
    assert set(defs["landscape"]["properties"]["therapy_triage"]["properties"]["status"]["enum"]) == set(vocab.THERAPY_STATUSES)


def test_rule_table_lists_every_rule_id():
    assert sorted(models.RULES) == [f"S21-O-{n:02d}" for n in range(1, 14)] + [f"S21-P-{n:02d}" for n in range(1, 6)]
    assert dated.UndatedKnowledgeError.__mro__[1] is ValueError
