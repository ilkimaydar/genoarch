"""The four model adapters (CellGemma, AlphaGenome 2, MedGemma 2, AlphaMissense): inputs, requests, response parsing, labels. All fixtures are SYNTHETIC."""
import copy

import pytest
from genoarch_models import (
    AdapterInputError,
    CredentialKind,
    EndUserContext,
    LocalTableTransport,
    NoCredential,
    OperatorKind,
    OrgType,
    ReplayTransport,
    ResponseParseError,
    ResponseStatus,
    SessionUserKey,
    TransportError,
    get_adapter,
    load_fixture,
)
from genoarch_models.adapters.cellgemma import DECODERS, MAX_CONTROL_GENES, SAMPLING

from ._golden import check_golden
from ._helpers import (
    CANARY,
    FIXTURE_REVISION,
    TODAY,
    clean_context,
    example,
    full_operator,
    operator,
    resolved_context,
    run_ready,
    secret_like,
)


def request_for(name, raw):
    adapter = get_adapter(name)
    return adapter, adapter.prepare_request(adapter.validate_input(raw), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)


def bad(name, raw, fragment):
    with pytest.raises(AdapterInputError) as raised:
        get_adapter(name).validate_input(raw)
    assert fragment in str(raised.value)


# ================================ CellGemma ==================================================================================
def cg(**changes):
    raw = copy.deepcopy(example("cellgemma"))
    raw.update(changes)
    return raw


def test_cellgemma_example_is_valid_and_has_eight_synthetic_genes():
    validated = get_adapter("cellgemma").validate_input(example("cellgemma"))
    assert len(validated.control_genes) == 8 and validated.perturbation.kind == "gene_knockdown"
    assert all(gene.symbol.startswith("GENE") for gene in validated.control_genes)


@pytest.mark.parametrize("flag", ["pseudobulk", "library_size_normalised", "log1p"])
def test_cellgemma_refuses_a_control_state_that_was_not_normalised_as_the_card_asks(flag):
    bad("cellgemma", cg(**{flag: False}), "pseudobulked, library-size normalised and log1p")


def test_cellgemma_needs_the_callers_confirmation_before_a_decoder_is_named():
    raw = cg()
    del raw["decoder_assay_normalisation_matches"]
    bad("cellgemma", raw, "assay normalisation matches")
    bad("cellgemma", cg(decoder_assay_normalisation_matches=False), "assay normalisation matches")


@pytest.mark.parametrize("decoder", DECODERS)
def test_cellgemma_accepts_each_documented_decoder(decoder):
    assert get_adapter("cellgemma").validate_input(cg(decoder=decoder)).decoder == decoder


def test_cellgemma_refuses_a_decoder_that_is_not_documented():
    bad("cellgemma", cg(decoder="made_up_decoder"), "decoder")


def test_cellgemma_without_a_decoder_needs_no_confirmation():
    raw = cg(decoder=None)
    del raw["decoder_assay_normalisation_matches"]
    assert get_adapter("cellgemma").validate_input(raw).decoder is None


def test_cellgemma_accepts_exactly_one_thousand_control_genes_and_refuses_more():
    genes = [{"symbol": f"G{index}", "value": 1.0} for index in range(MAX_CONTROL_GENES)]
    assert len(get_adapter("cellgemma").validate_input(cg(control_genes=genes)).control_genes) == 1000
    bad("cellgemma", cg(control_genes=genes + [{"symbol": "GEXTRA", "value": 1.0}]), "control_genes")
    bad("cellgemma", cg(control_genes=[]), "control_genes")


@pytest.mark.parametrize("gene", [{"symbol": "lower", "value": 1.0}, {"symbol": "A B", "value": 1.0}, {"symbol": "", "value": 1.0},
                                  {"symbol": "GENEX", "value": -0.1}, {"symbol": "GENEX", "value": float("nan")}, {"symbol": "GENEX", "value": float("inf")}])
def test_cellgemma_refuses_a_gene_with_a_bad_symbol_or_value(gene):
    bad("cellgemma", cg(control_genes=[gene]), "control_genes")


def test_cellgemma_refuses_a_symbol_that_appears_twice():
    bad("cellgemma", cg(control_genes=[{"symbol": "GENEX", "value": 1.0}, {"symbol": "GENEX", "value": 2.0}]), "appears twice")


@pytest.mark.parametrize("top_k", [0, -1, 201, 1.5])
def test_cellgemma_bounds_top_k(top_k):
    bad("cellgemma", cg(top_k=top_k), "top_k")


@pytest.mark.parametrize("top_k", [1, 20, 200])
def test_cellgemma_accepts_the_edges_of_top_k(top_k):
    assert get_adapter("cellgemma").validate_input(cg(top_k=top_k)).top_k == top_k


def test_cellgemma_perturbation_is_named_by_an_identifier_that_fits_the_kind():
    # SCOPE02-002: S12 and S13 admit identifiers only: a ChEMBL identifier for a drug, a gene symbol for a knockdown or a cytokine.
    adapter = get_adapter("cellgemma")
    assert adapter.validate_input(cg(perturbation={"kind": "drug", "name": "CHEMBL25"})).perturbation.name == "CHEMBL25"
    knockdown = cg(perturbation={"kind": "gene_knockdown", "name": "GENEA1", "kg_sentence": "SYNTHETIC sentence."})
    assert adapter.validate_input(knockdown).perturbation.kind == "gene_knockdown"
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "SYNTHETIC drug A"}), "ChEMBL identifier")
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "CCO"}), "ChEMBL identifier")
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "chembl25"}), "ChEMBL identifier")
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "CHEMBL0"}), "ChEMBL identifier")
    bad("cellgemma", cg(perturbation={"kind": "gene_knockdown", "name": "SYNTHETIC knockdown of GENEA1"}), "gene symbol")
    bad("cellgemma", cg(perturbation={"kind": "cytokine", "name": "CHEMBL25 at 10 mg"}), "gene symbol")
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "CHEMBL25", "kg_sentence": "s"}), "belongs to a gene knockdown")
    bad("cellgemma", cg(perturbation={"kind": "other", "name": "X"}), "kind")


def test_cellgemma_input_model_has_no_structure_string_no_dose_and_no_clinical_treatment():
    # SCOPE02-002: smiles, concentration and the clinical_treatment kind are gone from the input model; an unknown key is refused, not ignored.
    from genoarch_models.adapters import cellgemma

    assert set(cellgemma.Perturbation.model_fields) == {"kind", "name", "kg_sentence"}
    assert "clinical_treatment" not in cellgemma.PERTURBATION_TYPES
    assert set(cellgemma.PERTURBATION_TYPES) == {"drug", "gene_knockdown", "cytokine"}
    schema = cellgemma.CellGemmaInput.model_json_schema()
    flat = str(schema)
    assert "smiles" not in flat and "concentration" not in flat and "clinical_treatment" not in flat
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "CHEMBL25", "smiles": "C"}), "perturbation")
    bad("cellgemma", cg(perturbation={"kind": "drug", "name": "CHEMBL25", "concentration": "1 uM"}), "perturbation")
    bad("cellgemma", cg(perturbation={"kind": "clinical_treatment", "name": "CHEMBL25"}), "kind")


def test_cellgemma_stays_inert_it_prepares_and_parses_and_runs_no_model():
    assert "runs nothing" in get_adapter("cellgemma").execution
    _, request = request_for("cellgemma", example("cellgemma"))
    assert request.synthetic is True and set(request.payload["perturbation"]) <= {"kind", "name", "kg_sentence"}


@pytest.mark.parametrize("kind,name", [("drug", "CHEMBL25"), ("gene_knockdown", "GENEA1"), ("cytokine", "IFNG")])
def test_cellgemma_accepts_each_perturbation_kind(kind, name):
    assert get_adapter("cellgemma").validate_input(cg(perturbation={"kind": kind, "name": name})).perturbation.kind == kind


def test_cellgemma_refuses_an_address_in_a_free_text_field():
    mail = secret_like()["email_address"]
    bad("cellgemma", cg(global_prior_line="mean " + mail), "email_address")
    bad("cellgemma", cg(perturbation={"kind": "gene_knockdown", "name": "GENEA1", "kg_sentence": "x " + mail}), "email_address")
    bad("cellgemma", cg(perturbation={"kind": "cytokine", "name": "x " + mail}), "gene symbol")


def test_cellgemma_request_orders_genes_by_value_then_symbol_whatever_the_input_order():
    _, forward = request_for("cellgemma", example("cellgemma"))
    reverse = cg(control_genes=list(reversed(example("cellgemma")["control_genes"])))
    _, backward = request_for("cellgemma", reverse)
    assert forward.input_hash == backward.input_hash and forward.payload == backward.payload
    values = [item["value"] for item in forward.payload["control_state"]]
    assert values == sorted(values, reverse=True)


def test_cellgemma_request_breaks_value_ties_by_symbol():
    genes = [{"symbol": "GENEB", "value": 2.0}, {"symbol": "GENEA", "value": 2.0}, {"symbol": "GENEC", "value": 3.0}]
    _, request = request_for("cellgemma", cg(control_genes=genes))
    assert [item["gene"] for item in request.payload["control_state"]] == ["GENEC", "GENEA", "GENEB"]


def test_cellgemma_request_carries_the_sampling_settings_of_the_card_and_the_processing_flags():
    _, request = request_for("cellgemma", example("cellgemma"))
    assert request.payload["sampling"] == SAMPLING == {"temperature": 0.7, "max_new_tokens": 8192}
    assert request.payload["control_state_processing"] == {"pseudobulk": True, "library_size_normalised": True, "log1p": True}
    assert request.route == "rank_perturbation_effects" and request.payload["task"] == request.route


def test_cellgemma_request_drops_empty_perturbation_fields_and_keeps_the_decoder():
    _, request = request_for("cellgemma", example("cellgemma"))
    assert set(request.payload["perturbation"]) == {"kind", "name", "kg_sentence"} and request.payload["decoder"] == "tahoe"


def test_cellgemma_response_is_ranked_with_directions_and_the_documented_labels():
    response = run_ready("cellgemma")
    assert response.status == ResponseStatus.OK
    assert [item["gene"] for item in response.result["ranked"]] == ["GENEA1", "GENEB2", "GENEC3", "GENED4"]
    assert [item["direction"] for item in response.result["ranked"]] == ["up", "down", "up", "down"]
    assert [item["rank"] for item in response.result["ranked"]] == [1, 2, 3, 4]
    assert response.result["up"] == ["GENEA1", "GENEC3"] and response.result["down"] == ["GENEB2", "GENED4"] and response.result["decoder"] == "tahoe"
    assert response.result["decoded"] == {"tahoe": {"GENEA1": 0.5, "GENEB2": -0.25}}
    assert {"model_generated", "experimental_validation_required", "research_use_only"} <= set(response.labels)


@pytest.mark.parametrize(
    "body",
    [
        {"ranked_tokens": ["+GENEA1", "+GENEA1"]},
        {"ranked_tokens": [1, 2]},
        {"ranked_tokens": ["*GENEA1"]},
        {"ranked_tokens": ["+"]},
        {"ranked_tokens": ["+GENEA1"], "decoded": []},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"unknown_decoder": {"GENEA1": 1.0}}},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": []}},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": {"lower": 1.0}}},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": {"GENEA1": True}}},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": {"GENEA1": float("nan")}}},
        {"ranked_tokens": ["+GENEA1"], "decoded": {"tahoe": {"GENEA1": "1.0"}}},
    ],
)
def test_cellgemma_refuses_a_response_body_it_cannot_read(body):
    adapter, request = request_for("cellgemma", example("cellgemma"))
    with pytest.raises(ResponseParseError):
        adapter.parse_response(body, request)


def test_cellgemma_response_without_decoded_values_gives_none():
    adapter, request = request_for("cellgemma", example("cellgemma"))
    result = adapter.parse_response({"ranked_tokens": ["+GENEA1"]}, request).result
    assert result["decoded"] is None and result["up"] == ["GENEA1"] and result["down"] == []


def test_cellgemma_has_no_gate_obstacle_for_a_declared_non_clinical_research_use_and_refuses_clinical_framing():
    assert run_ready("cellgemma").status == ResponseStatus.OK
    assert run_ready("cellgemma", context=clean_context(clinical_framing=True)).status == ResponseStatus.BLOCKED_BY_LICENCE


def test_cellgemma_names_its_unverified_keys_on_every_envelope():
    response = run_ready("cellgemma")
    assert any("ranked_tokens" in key for key in response.unverified_keys) and any("request.payload" in key for key in response.unverified_keys)


# ================================ AlphaGenome 2 ==============================================================================
def ag(**changes):
    raw = dict(example("alphagenome"))
    raw.update(changes)
    return raw


@pytest.mark.parametrize("chromosome", ["chr1", "1", "chr22", "22", "X", "chrX", "Y", "MT", "chrM", "M"])
def test_alphagenome_accepts_a_documented_style_of_chromosome_name(chromosome):
    assert get_adapter("alphagenome").validate_input(ag(chromosome=chromosome)).chromosome == chromosome


@pytest.mark.parametrize("chromosome", ["chr0", "chr23", "23", "chr", "", "chrZ", "CHR1", "1 ", "chr1;", "contig_1"])
def test_alphagenome_refuses_an_odd_chromosome_name(chromosome):
    bad("alphagenome", ag(chromosome=chromosome), "chromosome")


@pytest.mark.parametrize("position", [0, -5, 300_000_001, 1.5, "ten"])
def test_alphagenome_bounds_the_position(position):
    bad("alphagenome", ag(position=position), "position")


@pytest.mark.parametrize("position", [1, 1000, 300_000_000])
def test_alphagenome_accepts_the_edges_of_the_position(position):
    assert get_adapter("alphagenome").validate_input(ag(position=position)).position == position


def test_alphagenome_never_defaults_the_assembly():
    raw = ag()
    del raw["assembly"]
    bad("alphagenome", raw, "assembly")


@pytest.mark.parametrize("field", ["ref", "alt"])
@pytest.mark.parametrize("value", ["", "a", "N", "ACGU", "AC GT", "A" * 1001])
def test_alphagenome_refuses_odd_bases(field, value):
    bad("alphagenome", ag(**{field: value}), field)


def test_alphagenome_refuses_a_variant_that_changes_nothing():
    bad("alphagenome", ag(ref="A", alt="A"), "same")


@pytest.mark.parametrize("field", ["tissue_term", "cell_type_term"])
@pytest.mark.parametrize("value", ["", "UBERON:1", "UBERON:00000011", "CL:0000001x", "uberon:0000001", "0000001"])
def test_alphagenome_checks_the_ontology_term_shapes(field, value):
    bad("alphagenome", ag(**{field: value}), field)


def test_alphagenome_the_term_prefixes_are_not_interchangeable():
    bad("alphagenome", ag(tissue_term="CL:0000001"), "tissue_term")
    bad("alphagenome", ag(cell_type_term="UBERON:0000001"), "cell_type_term")


def test_alphagenome_window_is_the_one_megabase_constant_only():
    assert get_adapter("alphagenome").validate_input(ag()).window == "SEQUENCE_LENGTH_1MB"
    bad("alphagenome", ag(window="SEQUENCE_LENGTH_2MB"), "window")


def test_alphagenome_request_shape():
    _, request = request_for("alphagenome", example("alphagenome"))
    assert request.route == "predict_variant_effect" and request.payload["interval"] == "SEQUENCE_LENGTH_1MB"
    assert request.payload["variant"] == {"chromosome": "chr1", "position": 1000, "reference_bases": "A", "alternate_bases": "C"}
    assert request.payload["condition"] == {"tissue_term": "UBERON:0000001", "cell_type_term": "CL:0000001"}
    assert request.payload["assembly"] == "example_assembly"


def test_alphagenome_response_has_a_delta_per_track_and_the_documented_labels():
    response = run_ready("alphagenome")
    assert response.status == ResponseStatus.OK
    assert [track["delta"] for track in response.result["tracks"]] == [0.5, -0.5] and response.result["variant_impact"] == 0.5
    assert {"non_commercial_only", "no_ml_training", "not_a_verdict", "research_use_only"} <= set(response.labels)


@pytest.mark.parametrize(
    "body",
    [
        {"tracks": []},
        {"tracks": "x"},
        {"tracks": [1]},
        {"tracks": [{"output_type": "t", "ref_value": 1}]},
        {"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": 2, "extra": 3}]},
        {"tracks": [{"output_type": "bad;label", "ref_value": 1, "alt_value": 2}]},
        {"tracks": [{"output_type": "t", "ref_value": True, "alt_value": 2}]},
        {"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": float("inf")}]},
        {"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": 2}], "variant_impact": "high"},
        {"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": 2}], "variant_impact": float("nan")},
        {"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": 2}], "unexpected": 1},
    ],
)
def test_alphagenome_refuses_a_response_body_it_cannot_read(body):
    adapter, request = request_for("alphagenome", example("alphagenome"))
    with pytest.raises(ResponseParseError):
        adapter.parse_response(body, request)


def test_alphagenome_the_variant_impact_is_optional():
    adapter, request = request_for("alphagenome", example("alphagenome"))
    result = adapter.parse_response({"tracks": [{"output_type": "t", "ref_value": 1, "alt_value": 3}]}, request).result
    assert result["variant_impact"] is None and result["tracks"][0]["delta"] == 2.0


def test_alphagenome_needs_the_end_users_own_session_key():
    assert run_ready("alphagenome", credential=NoCredential()).status == ResponseStatus.NEEDS_USER_KEY
    assert run_ready("alphagenome").status == ResponseStatus.OK


def test_alphagenome_is_for_non_commercial_organisations_only():
    commercial = run_ready("alphagenome", operator=full_operator(kind=OperatorKind.COMMERCIAL))
    assert commercial.status == ResponseStatus.BLOCKED_BY_LICENCE and "licence_forbids" in commercial.reason_code.value
    unattested = run_ready("alphagenome", context=resolved_context(org_type_attested=OrgType.NONE))
    assert unattested.status == ResponseStatus.BLOCKED_BY_LICENCE and unattested.reason_code.value == "nc_attestation_required"


def test_alphagenome_output_may_not_train_a_model_or_be_framed_as_clinical():
    for flag in ("train_ml_on_output", "clinical_framing"):
        assert run_ready("alphagenome", context=resolved_context(**{flag: True})).status == ResponseStatus.BLOCKED_BY_LICENCE


def test_alphagenome_a_platform_key_is_not_accepted_in_place_of_the_users_key():
    from genoarch_models import PlatformHeldKey

    response = run_ready("alphagenome", credential=PlatformHeldKey("example_provider", lambda: CANARY))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and CANARY not in response.model_dump_json()


def test_alphagenome_the_session_key_reaches_the_replay_as_an_authorised_call_without_the_key_being_recorded():
    transport = ReplayTransport.from_fixture("alphagenome.synthetic.json")
    source = SessionUserKey("example_provider", CANARY)
    response = run_ready("alphagenome", credential=source, transport=transport)
    assert response.status == ResponseStatus.OK and transport.calls[0].authorised is True
    assert transport.calls[0].credential_kind == CredentialKind.SESSION_USER_KEY.value
    assert CANARY not in repr(transport.calls)


# ================================ MedGemma 2 =================================================================================
def mg(**changes):
    raw = dict(example("medgemma_hpo"))
    raw.update(changes)
    return raw


@pytest.mark.parametrize("task", ["hpo_candidate_terms", "literature_summary", "report_draft"])
def test_medgemma_routes_are_its_three_tasks(task):
    _, request = request_for("medgemma", mg(task=task))
    assert request.route == task and get_adapter("medgemma").routes == ("hpo_candidate_terms", "literature_summary", "report_draft")


def test_medgemma_refuses_an_unknown_task_empty_text_and_over_long_text():
    bad("medgemma", mg(task="diagnose"), "task")
    bad("medgemma", mg(text=""), "text")
    bad("medgemma", mg(text="x" * 8001), "text")
    assert get_adapter("medgemma").validate_input(mg(text="x" * 8000)).text == "x" * 8000


@pytest.mark.parametrize("limit", [0, 51, -1])
def test_medgemma_bounds_the_number_of_candidates(limit):
    bad("medgemma", mg(max_candidates=limit), "max_candidates")


def test_medgemma_only_the_hpo_task_sends_a_candidate_limit():
    assert request_for("medgemma", mg(max_candidates=7))[1].payload == {"task": "hpo_candidate_terms", "text": mg()["text"], "max_candidates": 7}
    assert "max_candidates" not in request_for("medgemma", mg(task="literature_summary"))[1].payload


def test_medgemma_refuses_text_that_looks_like_an_identifier():
    for screen in ("email_address", "hub_token", "bearer_header"):
        bad("medgemma", mg(text="note " + secret_like()[screen]), screen)


def test_medgemma_hpo_candidates_are_flagged_unvalidated_and_duplicates_are_dropped():
    response = run_ready("medgemma")
    ids = [item["term_id"] for item in response.result["candidates"]]
    assert ids == ["HP:9990001", "HP:9990002", "HP:9990003"] and response.result["duplicates_dropped"] == 1
    assert all(item["validated"] is False for item in response.result["candidates"]) and response.result["truncated"] is False
    assert {"needs_ontology_validation", "needs_human_review", "not_clinical_grade"} <= set(response.labels)


def test_medgemma_the_candidate_limit_truncates_and_says_so():
    response = run_ready("medgemma", raw_input=mg(max_candidates=2))
    assert len(response.result["candidates"]) == 2 and response.result["truncated"] is True


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"candidates": "x"},
        {"candidates": [1]},
        {"candidates": [{"term_id": "HP:123", "label": "x"}]},
        {"candidates": [{"term_id": "hp:0000001", "label": "x"}]},
        {"candidates": [{"term_id": "HP:0000001", "label": ""}]},
        {"candidates": [{"term_id": "HP:0000001", "label": "x" * 241}]},
        {"candidates": [{"term_id": "HP:0000001", "label": "x", "span": 5}]},
        {"candidates": [{"term_id": "HP:0000001", "label": "x", "other": 1}]},
        {"candidates": [], "text": "x"},
    ],
)
def test_medgemma_refuses_a_candidate_body_it_cannot_read(body):
    adapter, request = request_for("medgemma", mg())
    with pytest.raises(ResponseParseError):
        adapter.parse_response(body, request)


@pytest.mark.parametrize("task", ["literature_summary", "report_draft"])
def test_medgemma_text_tasks_return_text_with_a_word_count(task):
    response = run_ready("medgemma", raw_input=example("medgemma_summary" if task == "literature_summary" else "medgemma_report"))
    assert response.result["task"] == task and response.result["word_count"] == len(response.result["text"].split())
    assert "needs_human_review" in response.labels and "not_clinical_grade" in response.labels


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}, {"text": 5}, {"text": "x" * 8001}, {"text": "ok", "extra": 1}])
def test_medgemma_refuses_a_text_body_it_cannot_read(body):
    adapter, request = request_for("medgemma", mg(task="report_draft"))
    with pytest.raises(ResponseParseError):
        adapter.parse_response(body, request)


def test_medgemma_generated_text_that_carries_an_identifier_is_refused():
    adapter, request = request_for("medgemma", mg(task="report_draft"))
    with pytest.raises(ResponseParseError) as raised:
        adapter.parse_response({"text": "write to " + secret_like()["email_address"]}, request)
    assert "someone" not in str(raised.value)


def test_medgemma_waits_for_the_owner_decision_and_the_passed_on_terms():
    assert run_ready("medgemma", operator=operator()).status == ResponseStatus.BLOCKED_BY_LICENCE
    assert run_ready("medgemma", context=clean_context()).status == ResponseStatus.BLOCKED_BY_LICENCE
    assert run_ready("medgemma").status == ResponseStatus.OK


def test_medgemma_bars_medical_device_framing():
    response = run_ready("medgemma", context=clean_context(accepted_terms=frozenset({"hai_def_flow_down"}), clinical_framing=True))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and response.reason_code.value == "medical_device_framing_barred"


# ================================ AlphaMissense lookups ======================================================================
def am(**changes):
    raw = dict(example("alphamissense"))
    raw.update(changes)
    return raw


def test_alphamissense_finds_a_synthetic_row_and_labels_the_result_as_a_precomputed_table():
    response = run_ready("alphamissense")
    assert response.result == {"found": True, "score": 0.25, "class_label": "synthetic_class_a"}
    assert {"precomputed_table", "not_clinically_validated", "attribution_required", "research_use_only"} <= set(response.labels)


def test_alphamissense_a_variant_not_in_the_table_is_found_false_and_labelled_no_record():
    response = run_ready("alphamissense", raw_input=am(position=999))
    assert response.result == {"found": False, "score": None, "class_label": None} and "no_record" in response.labels


def test_alphamissense_the_assembly_is_part_of_the_key():
    assert run_ready("alphamissense", raw_input=am(assembly="other_assembly")).result["found"] is False


@pytest.mark.parametrize("row", [("chr1", 1000, "A", "C", 0.25), ("chr1", 2000, "G", "T", 0.75), ("chr2", 3000, "C", "G", 0.5)])
def test_alphamissense_every_synthetic_row_is_found(row):
    chromosome, position, ref, alt, score = row
    result = run_ready("alphamissense", raw_input=am(chromosome=chromosome, position=position, ref=ref, alt=alt)).result
    assert result["found"] is True and result["score"] == score


def test_alphamissense_refuses_a_variant_that_changes_nothing_and_an_odd_chromosome():
    bad("alphamissense", am(ref="A", alt="A"), "same")
    bad("alphamissense", am(chromosome="chr99"), "chromosome")


def test_alphamissense_table_is_synthetic_and_in_memory():
    data = load_fixture("alphamissense_table.synthetic.json")
    assert data["synthetic"] is True and len(data["rows"]) == 3 and all(row["class_label"].startswith("synthetic_") for row in data["rows"])
    table = LocalTableTransport.from_fixture()
    assert table.in_process is True and table.synthetic is True and repr(table) == "LocalTableTransport(rows=3)"


def test_alphamissense_a_fixture_without_rows_cannot_make_a_table(tmp_path, monkeypatch):
    import genoarch_models.transport as transport_module

    (tmp_path / "empty.synthetic.json").write_text('{"synthetic": true, "rows": {}}', encoding="utf-8")
    monkeypatch.setattr(transport_module, "FIXTURE_DIR", tmp_path)
    with pytest.raises(TransportError):
        LocalTableTransport.from_fixture("empty.synthetic.json")


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"found": "yes"},
        {"found": True},
        {"found": True, "score": 0.5},
        {"found": True, "score": "high", "class_label": "x_y"},
        {"found": True, "score": float("nan"), "class_label": "x_y"},
        {"found": True, "score": True, "class_label": "x_y"},
        {"found": True, "score": 0.5, "class_label": "Upper"},
        {"found": True, "score": 0.5, "class_label": "x_y", "extra": 1},
        {"found": False, "score": 0.5},
    ],
)
def test_alphamissense_refuses_a_body_it_cannot_read(body):
    adapter, request = request_for("alphamissense", example("alphamissense"))
    with pytest.raises(ResponseParseError):
        adapter.parse_response(body, request)


def test_alphamissense_reads_no_key_and_is_open_with_attribution():
    adapter = get_adapter("alphamissense")
    assert adapter.required_credential == CredentialKind.NONE and adapter.entry.licence.klass.value == "OPEN_CC_BY"
    assert run_ready("alphamissense", credential=NoCredential()).status == ResponseStatus.OK


def test_alphamissense_default_transport_does_not_read_the_table_so_the_network_switch_still_applies():
    response = run_ready("alphamissense", transport=None)
    assert response.status == ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE


def test_the_adapters_golden_cellgemma_request_envelope_is_byte_stable():
    _, request = request_for("cellgemma", example("cellgemma"))
    check_golden("cellgemma_request_envelope.json", request.model_dump_json(indent=2) + "\n")


def test_the_adapters_golden_cellgemma_response_envelope_is_byte_stable():
    check_golden("cellgemma_response_envelope.json", run_ready("cellgemma").model_dump_json(indent=2) + "\n")


def test_the_adapters_golden_alphagenome_response_envelope_is_byte_stable():
    check_golden("alphagenome_response_envelope.json", run_ready("alphagenome").model_dump_json(indent=2) + "\n")


def test_the_adapters_golden_blocked_alphagenome_envelope_is_byte_stable():
    response = run_ready("alphagenome", operator=operator(kind=OperatorKind.COMMERCIAL), context=EndUserContext(org_type_attested=OrgType.ACADEMIC))
    check_golden("alphagenome_blocked_envelope.json", response.model_dump_json(indent=2) + "\n")
