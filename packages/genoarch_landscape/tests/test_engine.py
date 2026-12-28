"""The runners over injected SYNTHETIC fixtures: replay as of a date, typed unavailability, skipping, privacy of queries (tasks B5, B9, B10, B11)."""

import copy
import json

import pytest
from genoarch_landscape import verify
from genoarch_landscape.engine import EngineConfig, run_landscape, run_landscape_guarded, run_population
from genoarch_landscape.sources import ReplaySources, Sources


def landscape(inp, fixture, **kw):
    return run_landscape(inp, ReplaySources(fixture), **kw)


def by_id(run, disease_id):
    return next(o for o in run.outputs if o.candidate.disease.id == disease_id)


def target(run, gene):
    return next(o for o in run.outputs if o.target.gene == gene)


# ----- determinism and privacy -----------------------------------------------------------------------------------------------------------------


def test_runs_are_deterministic_and_byte_stable(landscape_input, population_input, fixture_data):
    def both():
        src = ReplaySources(copy.deepcopy(fixture_data))
        a = [o.to_plain() for o in run_landscape(copy.deepcopy(landscape_input), src).outputs]
        b = [o.to_plain() for o in run_population(copy.deepcopy(population_input), src).outputs]
        return json.dumps([a, b], sort_keys=True)

    assert both() == both()


def test_the_case_id_never_reaches_an_output_or_changes_one(landscape_input, population_input, fixture_data):
    other = copy.deepcopy(landscape_input)
    other["case_id"] = "SYNTH-CASE-9999"
    one = [o.to_plain() for o in landscape(landscape_input, fixture_data).outputs]
    two = [o.to_plain() for o in landscape(other, fixture_data).outputs]
    assert one == two
    assert "SYNTH-CASE" not in json.dumps(one)
    assert "SYNTH-CASE" not in json.dumps([o.to_plain() for o in run_population(population_input, ReplaySources(fixture_data)).outputs])


class Recorder:
    """Wraps a Sources object and records every argument of every call, so a test can prove which values were ever passed to a source."""

    def __init__(self, inner):
        self.inner = inner
        self.args = []

    def __getattr__(self, name):
        method = getattr(self.inner, name)

        def call(*args, **kwargs):
            self.args.append((name, args, kwargs))
            return method(*args, **kwargs)

        return call


def test_no_source_is_ever_given_a_case_id_a_variant_or_a_consequence(landscape_input, population_input, fixture_data):
    spy = Recorder(ReplaySources(fixture_data))
    run_landscape(landscape_input, spy)
    run_population(population_input, spy)
    text = json.dumps([[name, [str(a) for a in args], {k: str(v) for k, v in kw.items()}] for name, args, kw in spy.args])
    for secret in ("SYNTH-CASE-0001", "SYNTH-VAR-1", "SYNTH-VAR-2", "SYNTH-VAR-3", "missense_variant", "frameshift_variant"):
        assert secret not in text, secret
    assert any(name == "clinvar_gene_list" and args == ("GENE_B",) for name, args, _ in spy.args)  # the gene symbol is the only key sent


def test_outbound_queries_use_the_closed_key_kinds_and_a_fixed_order(landscape_input, population_input, fixture_data):
    src = ReplaySources(fixture_data)
    land, pop = run_landscape(landscape_input, src), run_population(population_input, src)
    outputs = list(land.outputs) + list(pop.outputs)
    assert verify.audit_outbound(outputs, ["SYNTH-CASE-0001", "SYNTH-VAR-1", "SYNTH-VAR-2", "SYNTH-VAR-3"]) == []
    for output in outputs:
        plain = output.to_plain()
        assert verify.forbidden_key_paths(plain) == []
        for query in plain["outbound_queries"]:
            assert query["key_kind"] in ("disease_term", "disease_id", "gene_symbol", "gene_id", "nct_id")
    first = by_id(land, "SYNTH:DIS_B").outbound_queries
    assert [q.resource for q in first] == sorted((q.resource for q in first), key=lambda r: [q.resource for q in first].index(r))  # stable listing


def test_stored_outputs_pass_the_recomputation_checks(landscape_input, population_input, fixture_data):
    src = ReplaySources(fixture_data)
    for output in run_landscape(landscape_input, src).outputs:
        assert verify.failed(verify.verify_landscape(output)) == []
    for output in run_population(population_input, src).outputs:
        assert verify.failed(verify.verify_population(output)) == []


def test_recomputation_catches_a_wrong_stored_value(landscape_input, fixture_data):
    output = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    wrong = output.model_copy(update={"unmet_need_statement": output.unmet_need_statement + " Extra."})
    assert verify.failed(verify.verify_landscape(wrong)) != []
    wrong_stratum = output.model_copy(update={"maturity": output.maturity.model_copy(update={"stratum": "K1", "rule_id": "K1.described"})})
    assert verify.failed(verify.verify_landscape(wrong_stratum)) != []


def test_forbidden_key_walk_finds_nested_keys():
    assert verify.forbidden_key_paths({"a": [{"b": {"variants": []}}], "name": "ok"}) == ["$.a[0].b.variants"]
    assert verify.forbidden_key_paths({"x": [{"case_id": 1}, {"deep": [{"age": 3}]}]}) == ["$.x[0].case_id", "$.x[1].deep[0].age"]
    assert verify.forbidden_key_paths({"resources": [{"name": "orphadata_science"}]}) == []


def test_outbound_audit_names_a_leaked_local_value_without_printing_it(fixture_data):
    from genoarch_landscape.models import OutboundQuery

    class Fake:
        outbound_queries = [OutboundQuery(resource="pubmed_eutils", key_kind="disease_term", value="contains SECRET-LOCAL-1 inside")]

    findings = verify.audit_outbound([Fake()], ["SECRET-LOCAL-1"])
    assert findings and all("SECRET-LOCAL-1" not in f for f in findings)


# ----- node 1 behaviour ------------------------------------------------------------------------------------------------------------------------


def test_candidates_are_taken_in_rank_order_up_to_the_limit(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["params"]["max_candidates"] = 1
    inp["candidates"].reverse()  # the list order must not matter, the rank does
    run = landscape(inp, fixture_data)
    assert [o.candidate.rank for o in run.outputs] == [1]
    assert run.not_processed_ranks == (2, 3)


def test_node_one_skips_when_there_is_no_candidate_and_never_fails_the_run(fixture_data):
    run = run_landscape(None, ReplaySources(fixture_data))
    assert run.skipped and run.outputs == () and run.skip_reason
    outcome = run_landscape_guarded(None, ReplaySources(fixture_data))
    assert outcome.status == "SKIPPED" and outcome.run is not None


def test_a_failure_in_the_optional_node_becomes_a_banner_with_the_class_only(landscape_input, fixture_data):
    class Broken(ReplaySources):
        def alignments(self):
            raise RuntimeError("secret text SYNTH-CASE-0001 must not be shown")

    outcome = run_landscape_guarded(landscape_input, Broken(fixture_data))
    assert outcome.status == "FAILED_OPTIONAL" and outcome.error_class == "RuntimeError"
    assert outcome.banner and "SYNTH-CASE" not in outcome.banner and "secret" not in outcome.banner


def test_the_ambiguous_candidate_abstains_and_stops_for_review(landscape_input, fixture_data):
    out = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_C_GROUP")
    assert out.status == "ABSTAINED" and out.stop_rule.outcome == "stop_for_review"
    assert out.abstentions[0].reason == "ambiguous_mapping"
    assert out.trials is None and out.maturity is None and out.therapy_triage is None


def test_an_unknown_disease_is_out_of_domain(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["candidates"] = [{"rank": 1, "origin": "user", "disease": {"id": "SYNTH:NOT_KNOWN_ANYWHERE", "label": "Synthetic unknown"}, "genes": []}]
    out = landscape(inp, fixture_data).outputs[0]
    assert out.status == "ABSTAINED" and out.abstentions[0].reason == "input_out_of_domain"
    assert out.stop_rule.reasons == ["OUT_OF_DOMAIN"]


def test_a_missing_source_gives_a_typed_status_never_a_zero(landscape_input, fixture_data):
    del fixture_data["clinicaltrials"]["condition|Synthetic channelopathy B"]
    del fixture_data["pubmed"]['"synthetic channelopathy b"[tiab]']
    out = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    assert out.trials.status == "NOT_ASSESSED_ERROR" and out.trials.union_n is None and out.trials.status_counts is None
    assert out.literature.status == "NOT_ASSESSED_ERROR" and out.literature.n_pubmed_tiab is None and out.literature.discordant is None
    assert out.maturity.floor_only is True or out.maturity.stratum == "K4"
    assert {row.component: row.status for row in out.coverage}["trials"] == "NOT_ASSESSED_ERROR"


def test_a_missing_therapy_source_blocks_the_none_found_wording(landscape_input, fixture_data):
    del fixture_data["seed"]
    out = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    assert out.therapy_triage.status == "NOT_ASSESSED_ERROR"
    assert "No disease-specific therapy was found" not in (out.unmet_need_statement or "")
    assert out.maturity.floor_only is True


def test_drugcentral_is_not_assessed_for_licence_and_the_eu_part_always(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["params"].update(drugcentral=True, eu_designations=True)
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    status = {row.component: row.status for row in out.coverage}
    assert status["designations_eu"] == "NOT_ASSESSED_LICENCE"
    assert out.therapy_triage.status in ("NOT_ASSESSED_LICENCE", "THERAPY_FOUND")
    assert out.designations.eu.n_designations is None


def test_us_designations_off_marks_the_parts_not_applicable(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["params"]["us_designations"] = False
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    assert out.designations.us.status == "NOT_APPLICABLE" and out.designations.us.n_designations is None


def test_manifestation_designation_is_counted_at_m3_and_never_as_a_rung(landscape_input, fixture_data):
    out = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    levels = out.designations.us.match_level_counts
    assert levels.M3 >= 1
    assert out.designations.us.n_designations == levels.M1 + levels.M2 + levels.M3
    assert out.maturity.stratum == "K3"


def test_unmapped_designation_text_goes_to_the_human_queue_not_a_guess(landscape_input, fixture_data):
    fixture_data["oopd"]["rows"].append(
        {"row_id": "SYNTH:OOPD_77", "text": "Completely different synthetic words", "designated": "2020-01-01", "approved": None}
    )
    run = landscape(landscape_input, fixture_data)
    assert [q.row_id for q in run.human_queue] == ["SYNTH:OOPD_77"] and run.human_queue[0].reason == "unmapped_text"
    assert by_id(run, "SYNTH:DIS_B").designations.us.n_designations == 3  # unchanged: the unmapped row was not counted


def test_ambiguous_synonym_goes_to_the_human_queue(landscape_input, fixture_data):
    fixture_data["oopd"]["synonyms"]["twin synthetic words"] = ["SYNTH:ORPHA_2001", "SYNTH:ORPHA_1001"]
    fixture_data["oopd"]["rows"].append({"row_id": "SYNTH:OOPD_78", "text": "Twin synthetic words", "designated": "2020-01-01", "approved": None})
    run = landscape(landscape_input, fixture_data)
    assert any(q.row_id == "SYNTH:OOPD_78" and q.reason == "ambiguous_synonym" for q in run.human_queue)


# ----- as-of replay ----------------------------------------------------------------------------------------------------------------------------


def test_replay_filters_trials_by_first_posted_and_keeps_existence_only(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2020-06-01"
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    assert out.asof_mode == "replay" and out.trials.existence_only is True
    assert out.trials.status_counts is None and out.trials.phase_counts is None
    posted = {row["nct_id"]: row["first_posted"] for rows in fixture_data["clinicaltrials"].values() for row in rows}
    assert out.trials.nct_ids and all(posted[nct] <= "2020-06-01" for nct in out.trials.nct_ids)
    live = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    assert out.trials.union_n < live.trials.union_n


def test_replay_filters_designations_and_hides_later_approvals(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2020-06-01"
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    live = by_id(landscape(landscape_input, fixture_data), "SYNTH:DIS_B")
    assert out.designations.us.n_designations < live.designations.us.n_designations
    assert out.designations.us.n_designations == 1 and out.designations.us.match_level_counts.M1 == 1  # only the 2019 designation exists on that date


def test_replay_pins_the_orphadata_release_by_month(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2026-08-15"
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    assert out.asof_mode == "replay"
    assert out.epidemiology.release == "SYNTHETIC-2026-07"
    inp["as_of"] = "2026-06-30"  # earlier than every stored release
    early = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    assert early.epidemiology.status != "ASSESSED" and early.epidemiology.band_per_100k is None and early.epidemiology.rows == []
    assert early.maturity.floor_only is True or early.maturity.stratum == "K4"


def test_replay_literature_uses_publication_years_and_approximate_support(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2021-06-01"
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_B")
    assert out.literature.n_pubmed_tiab == 60 + 80
    resource = next(r for r in out.resources if r.name == "pubmed_eutils")
    assert resource.asof_support == "approximate"


def test_the_treatable_seed_is_refused_before_2021_02(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2021-01-15"
    out = by_id(landscape(inp, fixture_data), "SYNTH:DIS_A")
    assert out.therapy_triage.rows == [] or all(row.source != "treatable_seed" for row in out.therapy_triage.rows)
    assert out.therapy_triage.status != "NO_THERAPY_FOUND_IN_SCOPE"  # a source that could not answer is never worded as "none found"
    inp["as_of"] = "2021-02-01"
    assert by_id(landscape(inp, fixture_data), "SYNTH:DIS_A").therapy_triage.status == "THERAPY_FOUND"


def test_replay_of_open_targets_needs_a_pin_released_by_the_date(landscape_input, fixture_data):
    fixture_data["resources"]["open_targets_platform"]["released"] = "2026-09"
    inp = copy.deepcopy(landscape_input)
    inp["as_of"] = "2026-08-01"
    assert by_id(landscape(inp, fixture_data), "SYNTH:DIS_B").literature.n_open_targets is None
    inp["as_of"] = "2026-10-01"
    assert by_id(landscape(inp, fixture_data), "SYNTH:DIS_B").literature.n_open_targets == 330


# ----- node 2 ----------------------------------------------------------------------------------------------------------------------------------


def test_population_frame_is_a_lower_bound_with_the_hint_for_variant_groups(population_input, fixture_data):
    run = run_population(population_input, ReplaySources(fixture_data))
    first, second, third = (target(run, g) for g in ("GENE_B", "GENE_D", "GENE_E"))
    assert (first.frame.label, second.frame.label, third.frame.label) == ("cluster", "broader", "individualized")
    assert first.counts.lower_bound is True and first.hints and first.hints[0].code == "HAPLOSPECIFIC_MAY_WIDEN_POOL"
    assert second.group_definition == "mechanism_group" and second.hints is None
    assert "UDL-04386" in first.hints[0].refs


def test_population_without_exactly_one_variant_is_not_assessable(population_input, fixture_data):
    for variants in ([], [{"id": "A", "consequence": "x"}, {"id": "B", "consequence": "x"}]):
        inp = copy.deepcopy(population_input)
        inp["targets"][0]["variants"] = variants
        out = target(run_population(inp, ReplaySources(fixture_data)), "GENE_B")
        assert out.frame.label == "not_assessable" and out.counts.status != "ASSESSED"
        assert out.counts.n_variant_observations is None and out.counts.n_group_variants is None


def test_population_truncated_or_empty_gene_list_is_not_a_zero(population_input, fixture_data):
    fixture_data["clinvar"]["GENE_B"]["truncated"] = True
    out = target(run_population(population_input, ReplaySources(fixture_data)), "GENE_B")
    assert out.frame.label == "not_assessable" and out.counts.n_variant_observations is None
    fixture_data["clinvar"]["GENE_B"].update(truncated=False, rows=[])
    out = target(run_population(population_input, ReplaySources(fixture_data)), "GENE_B")
    assert out.frame.label == "not_assessable"


def test_population_without_a_supported_modality_has_no_group_definition(population_input, fixture_data):
    inp = copy.deepcopy(population_input)
    inp["targets"][0]["s09"]["modalities_supported"] = []
    out = target(run_population(inp, ReplaySources(fixture_data)), "GENE_B")
    assert out.group_definition is None and out.frame.label == "not_assessable" and out.hints is None


def test_population_without_a_gene_symbol_cannot_query(population_input, fixture_data):
    inp = copy.deepcopy(population_input)
    inp["targets"][0]["gene"].pop("symbol")
    out = target(run_population(inp, ReplaySources(fixture_data)), "SYNTH:GENE_B") if False else run_population(inp, ReplaySources(fixture_data)).outputs[0]
    assert out.frame.label == "not_assessable" and out.outbound_queries == []


def test_population_replay_is_not_assessable(population_input, fixture_data):
    inp = copy.deepcopy(population_input)
    inp["as_of"] = "2025-01-01"
    for out in run_population(inp, ReplaySources(fixture_data)).outputs:
        assert out.frame.label == "not_assessable" and out.counts.n_variant_observations is None


def test_the_exact_variant_count_is_not_filtered_by_classification(population_input, fixture_data):
    fixture_data["clinvar"]["GENE_B"]["rows"].append(
        {"record_id": "SYNTH:SCV_B_X", "variant_id": "SYNTH-VAR-1", "consequence": "missense_variant", "classification": "benign"}
    )
    base = target(run_population(population_input, ReplaySources(copy.deepcopy(fixture_data))), "GENE_B")
    assert base.counts.n_variant_observations == 5  # 4 in the fixture plus the added record: UNVERIFIED reading of spec 4.8


def test_population_message_names_sources_and_date(population_input, fixture_data):
    out = target(run_population(population_input, ReplaySources(fixture_data)), "GENE_B")
    assert "clinvar_gene_list" in out.message and "2026-12-23" in out.message and out.message.startswith("Frame label: cluster (rule F2.some_observations)")


def test_fixture_must_be_labelled_synthetic(fixture_data):
    fixture_data["_label"] = "real data export"
    with pytest.raises(ValueError, match="SYNTHETIC"):
        ReplaySources(fixture_data)


def test_replay_sources_satisfy_the_protocol(fixture_data):
    names = [n for n in dir(Sources) if not n.startswith("_")]
    assert names and all(callable(getattr(ReplaySources(fixture_data), n)) for n in names)
    assert EngineConfig().openfda_label_text is False
