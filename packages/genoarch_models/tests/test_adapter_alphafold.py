"""AlphaFold Server: hand-off only. The adapter builds the input file and the steps and never runs a job, caches a result or touches a transport (OD-022)."""
import copy
import json

import pytest
from genoarch_models import (
    AdapterInputError,
    CallMode,
    EndUserContext,
    OperatorKind,
    OrgType,
    ResponseParseError,
    ResponseStatus,
    get_adapter,
)
from genoarch_models.adapters.alphafold_server import (
    BANNER,
    DIALECT,
    FORMAT_VERSION,
    HAND_OFF_REVISION,
    ION_NAMES,
    LIGAND_CODES,
    SOFT_TOKEN_LIMIT,
    STEPS,
    TEMPLATE_DATE_MAX,
    TEMPLATE_DATE_MIN,
    token_lower_bound,
)
from genoarch_schema.canonical import sha256_hex

from ._golden import check_golden
from ._helpers import FIXTURE_REVISION, TODAY, example, full_operator, operator, run_ready

HAND_OFF = EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, patient_derived_input=False, eea_ch_uk=False)


def af(**changes):
    raw = copy.deepcopy(example("alphafold_server"))
    raw.update(changes)
    return raw


def bad(raw, fragment):
    with pytest.raises(AdapterInputError) as raised:
        get_adapter("alphafold_server").validate_input(raw)
    assert fragment in str(raised.value)


def package(raw=None):
    response = run_ready("alphafold_server", raw_input=raw if raw is not None else example("alphafold_server"))
    assert response.status == ResponseStatus.OK
    return response, response.result["handoff"]


# ---- the job file --------------------------------------------------------------------------------------------------------------
def test_the_job_file_is_byte_stable_and_matches_the_stored_example():
    _, handoff = package()
    check_golden("alphafold_job_example.json", handoff["job_file_text"])


def test_the_job_file_has_the_two_documented_markers_and_sorted_keys():
    _, handoff = package()
    record = json.loads(handoff["job_file_text"])
    assert record["dialect"] == DIALECT == "alphafoldserver" and record["version"] == FORMAT_VERSION == 1
    assert handoff["job_file_text"] == json.dumps(record, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def test_the_job_file_hash_is_the_canonical_hash_of_the_record():
    _, handoff = package()
    assert handoff["job_file_sha256"] == "sha256:" + sha256_hex(json.loads(handoff["job_file_text"]))


def test_the_job_file_is_the_same_every_time():
    assert package()[1]["job_file_text"] == package()[1]["job_file_text"]


def test_the_job_file_name_is_a_slug_of_the_job_name():
    assert package()[1]["job_file_name"] == "synthetic_example_job.job.json"
    assert package(af(name="A.b c"))[1]["job_file_name"] == "a_b_c.job.json"


def test_seeds_default_to_an_empty_list_as_the_readme_recommends():
    record = json.loads(package()[1]["job_file_text"])
    assert record["jobs"][0]["seeds"] == []
    assert json.loads(package(af(seeds=[3, 1]))[1]["job_file_text"])["jobs"][0]["seeds"] == [3, 1]


# ---- the entities --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("letter", list("BJOUXZ") + list("acdef") + ["1", " ", "*", "-"])
def test_a_protein_sequence_may_hold_only_the_twenty_standard_amino_acids_in_capitals(letter):
    bad(af(entities=[{"type": "protein", "sequence": "ACD" + letter}]), "sequence")


@pytest.mark.parametrize("sequence", ["ACGU", "ACGTU", "acgt", "N"])
def test_a_dna_strand_may_hold_only_a_t_g_and_c(sequence):
    bad(af(entities=[{"type": "dna", "sequence": sequence}]), "A, T, G and C")


@pytest.mark.parametrize("sequence", ["ACGT", "ACGUT", "acgu", "N"])
def test_an_rna_strand_may_hold_only_a_u_g_and_c(sequence):
    bad(af(entities=[{"type": "rna", "sequence": sequence}]), "A, U, G and C")


def test_valid_dna_and_rna_strands_are_accepted():
    _, handoff = package(af(entities=[{"type": "dna", "sequence": "ATGC"}, {"type": "rna", "sequence": "AUGC", "copies": 3}]))
    entities = json.loads(handoff["job_file_text"])["jobs"][0]["entities"]
    assert [item["type"] for item in entities] == ["dna", "rna"] and entities[1]["copies"] == 3


@pytest.mark.parametrize("code", LIGAND_CODES)
def test_each_of_the_nineteen_listed_ligand_codes_is_accepted(code):
    assert package(af(entities=[{"type": "protein", "sequence": "ACD"}, {"type": "ligand", "code": code}]))[0].status == ResponseStatus.OK


def test_there_are_nineteen_ligand_codes_and_ten_ions():
    assert len(LIGAND_CODES) == 19 and len(set(LIGAND_CODES)) == 19 and len(ION_NAMES) == 10 and len(set(ION_NAMES)) == 10


@pytest.mark.parametrize("name", ION_NAMES)
def test_each_of_the_ten_listed_ions_is_accepted(name):
    assert package(af(entities=[{"type": "protein", "sequence": "ACD"}, {"type": "ion", "name": name}]))[0].status == ResponseStatus.OK


@pytest.mark.parametrize(
    "entity",
    [{"type": "ligand", "code": "XYZ"}, {"type": "ion", "name": "lead"}, {"type": "ion", "name": "Zn"}, {"type": "drug", "code": "ATP"},
     {"type": "protein", "sequence": ""}, {"type": "protein"}],
)
def test_an_entity_outside_the_documented_lists_is_refused(entity):
    bad(af(entities=[entity]), "entities")


def test_modified_residues_are_not_supported_because_their_codes_were_not_read():
    bad(af(entities=[{"type": "protein", "sequence": "ACD", "modifications": [{"code": "X"}]}]), "modifications")


@pytest.mark.parametrize("copies", [0, -1, 101])
def test_the_number_of_copies_is_bounded(copies):
    bad(af(entities=[{"type": "protein", "sequence": "ACD", "copies": copies}]), "copies")


def test_there_must_be_at_least_one_entity_and_at_most_forty():
    bad(af(entities=[]), "entities")
    bad(af(entities=[{"type": "protein", "sequence": "A"}] * 41), "entities")
    assert package(af(entities=[{"type": "protein", "sequence": "A"}] * 40))[0].status == ResponseStatus.OK


def test_a_protein_sequence_is_capped_at_five_thousand_residues_by_the_input_model():
    bad(af(entities=[{"type": "protein", "sequence": "A" * 5001}]), "sequence")


# ---- seeds, templates and the name ---------------------------------------------------------------------------------------------
def test_seeds_must_not_be_negative_and_are_limited_to_ten():
    bad(af(seeds=[-1]), "seed")
    bad(af(seeds=list(range(11))), "seeds")
    assert package(af(seeds=list(range(10))))[0].status == ResponseStatus.OK


def test_template_modes_and_the_date_cap_follow_the_readme_limits():
    assert TEMPLATE_DATE_MIN == "1976-01-01" and TEMPLATE_DATE_MAX == "2025-02-03"
    ok = af(template_mode="date_cap", template_date_cap="2020-05-05")
    record = json.loads(package(ok)[1]["job_file_text"])["jobs"][0]["template_control"]
    assert record == {"mode": "date_cap", "date_cap": "2020-05-05"}
    for edge in (TEMPLATE_DATE_MIN, TEMPLATE_DATE_MAX):
        assert package(af(template_mode="date_cap", template_date_cap=edge))[0].status == ResponseStatus.OK


@pytest.mark.parametrize("cap", ["1975-12-31", "2025-02-04", "2030-01-01"])
def test_a_date_cap_outside_the_stated_limits_is_refused(cap):
    bad(af(template_mode="date_cap", template_date_cap=cap), "template_date_cap must lie within")


def test_a_date_cap_needs_its_mode_and_the_mode_needs_its_date():
    bad(af(template_mode="date_cap"), "needs template_date_cap")
    bad(af(template_mode="off", template_date_cap="2020-05-05"), "only with template_mode date_cap")
    bad(af(template_mode="date_cap", template_date_cap="not-a-date"), "template_date_cap")


@pytest.mark.parametrize("name", ["", " lead", "-x", "a" * 65, "x;y", "x/y"])
def test_the_job_name_is_a_short_plain_label(name):
    bad(af(name=name), "name")


def test_a_job_name_that_looks_like_an_address_is_refused_without_quoting_it():
    from ._helpers import secret_like

    mail = secret_like()["email_address"]
    with pytest.raises(AdapterInputError) as raised:
        get_adapter("alphafold_server").validate_input(af(name="job " + mail))
    assert "name" in str(raised.value) and mail not in str(raised.value) and "someone" not in str(raised.value)


def test_a_forty_entity_job_of_the_largest_polymers_builds_a_package():
    big = af(entities=[{"type": "protein", "sequence": "A" * 5000}] * 40)
    assert len(package(big)[1]["job_file_text"]) > 200_000


# ---- the hand-off package ------------------------------------------------------------------------------------------------------
def test_the_hand_off_says_nothing_was_executed_and_carries_the_six_steps_and_the_banner():
    response, handoff = package()
    assert response.result["executed"] is False and handoff["executed"] is False
    assert tuple(handoff["instructions"]) == STEPS and len(STEPS) == 6 and handoff["banner"] == BANNER
    assert "Submit the job yourself" in STEPS[3] and "never signs in" in STEPS[3]


def test_the_banner_states_the_non_commercial_rules_and_that_the_terms_were_not_read():
    assert "Non-commercial use only" in BANNER and "no training or distillation" in BANNER and "not read by this platform" in BANNER
    assert "no decisions that affect health" in BANNER


def test_the_hand_off_instructions_never_ask_the_platform_to_accept_terms_or_run_the_job():
    text = " ".join(STEPS).lower()
    assert "never accepts a terms or consent screen" in text and "does not accept, cache or re-serve" in text
    assert "docking or screening" in text


def test_the_hand_off_has_no_link_to_the_provider_and_no_result_field():
    _, handoff = package()
    assert "://" not in json.dumps(handoff) and "result" not in handoff and "results" not in handoff
    assert "address is not recorded" in handoff["link_out"]


def test_the_token_lower_bound_counts_polymers_times_copies_only():
    _, handoff = package()
    adapter = get_adapter("alphafold_server")
    assert handoff["token_estimate_lower_bound"] == 40 == token_lower_bound(adapter.validate_input(example("alphafold_server")).entities)
    assert token_lower_bound(adapter.validate_input(af(entities=[{"type": "ion", "name": "zinc", "copies": 9}])).entities) == 0


def test_a_job_over_the_soft_token_limit_carries_a_warning_marked_unverified():
    assert SOFT_TOKEN_LIMIT == 5000
    big = af(entities=[{"type": "protein", "sequence": "A" * 3000, "copies": 2}])
    warnings = package(big)[1]["warnings"]
    assert any("UNVERIFIED" in item and "6000" in item for item in warnings)
    assert not any("6000" in item for item in package()[1]["warnings"])


def test_default_templates_carry_a_warning_and_switching_them_off_does_not():
    assert any("Templates are on" in item for item in package(af(template_mode="default"))[1]["warnings"])
    assert not any("Templates are on" in item for item in package(af(template_mode="off"))[1]["warnings"])


# ---- never a call, never a parse -----------------------------------------------------------------------------------------------
def test_parse_response_always_refuses_because_there_is_no_response():
    adapter = get_adapter("alphafold_server")
    request = adapter.prepare_request(
        adapter.validate_input(example("alphafold_server")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True
    )
    for body in ({}, {"result": "x"}, {"structure": [1, 2]}):
        with pytest.raises(ResponseParseError) as raised:
            adapter.parse_response(body, request)
        assert "no response to parse" in str(raised.value)


def test_prepare_request_refuses_any_mode_but_hand_off():
    adapter = get_adapter("alphafold_server")
    validated = adapter.validate_input(example("alphafold_server"))
    with pytest.raises(AdapterInputError) as raised:
        adapter.prepare_request(validated, retrieval_date=TODAY, model_revision=FIXTURE_REVISION, call_mode=CallMode.PLATFORM_CALL)
    assert "hand-off only" in str(raised.value)
    assert adapter.prepare_request(validated, retrieval_date=TODAY, model_revision=FIXTURE_REVISION).call_mode == CallMode.HAND_OFF


def test_the_call_never_uses_a_transport_even_when_one_is_handed_in_and_the_network_switch_is_on(monkeypatch):
    class Boom:
        in_process = False
        synthetic = False

        def send(self, request):
            raise AssertionError("the transport must not be used")

    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    response = run_ready("alphafold_server", transport=Boom())
    assert response.status == ResponseStatus.OK and response.call_mode == CallMode.HAND_OFF


def test_a_platform_call_is_blocked_and_the_only_way_out_is_the_hand_off():
    response = run_ready("alphafold_server", context=EndUserContext(org_type_attested=OrgType.ACADEMIC))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and response.reason_code.value == "hand_off_only"
    assert [item.action.value for item in response.resolves_with] == ["use_hand_off"] and response.result is None


def test_the_hand_off_revision_label_says_nothing_was_pinned_because_nothing_runs():
    response = run_ready("alphafold_server", model_revision=None)
    assert response.model_revision == HAND_OFF_REVISION == "hand_off_not_executed"


def test_a_caller_supplied_revision_is_still_checked():
    adapter = get_adapter("alphafold_server")
    with pytest.raises(AdapterInputError):
        adapter.resolve_revision("main")
    assert adapter.resolve_revision(None) == HAND_OFF_REVISION


@pytest.mark.parametrize(
    "context",
    [
        EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, cache_output=True),
        EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, downstream_steps=("12",)),
        EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, train_ml_on_output=True),
        EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, clinical_framing=True),
        EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.COMMERCIAL),
    ],
)
def test_the_hand_off_is_still_blocked_for_a_cached_docking_training_clinical_or_commercial_use(context):
    response = run_ready("alphafold_server", context=context)
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and response.result is None


def test_a_commercial_operator_may_not_hand_off_either():
    response = run_ready("alphafold_server", operator=operator(kind=OperatorKind.COMMERCIAL))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE


def test_an_owner_who_recorded_everything_still_cannot_make_the_platform_call_it():
    response = run_ready("alphafold_server", operator=full_operator(), context=EndUserContext(org_type_attested=OrgType.ACADEMIC))
    assert response.status == ResponseStatus.BLOCKED_BY_LICENCE and response.reason_code.value == "hand_off_only"


def test_the_response_labels_say_hand_off_only_not_executed_and_no_docking():
    response, _ = package()
    assert {"hand_off_only", "not_executed", "no_docking_screening", "non_commercial_only"} <= set(response.labels)
    assert any("Abramson" in item for item in response.obligations)


def test_the_unverified_keys_say_that_only_the_dialect_and_version_are_documented():
    response, _ = package()
    assert any("only the dialect label alphafoldserver and format version 1 are documented" in key for key in response.unverified_keys)
