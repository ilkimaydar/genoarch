import copy
import json
import os
from pathlib import Path

import pytest
from genoarch_schema.canonical import sha256_hex
from genoarch_schema.governance import (
    GOV_CODE_INFO,
    INVARIANTS,
    GovCode,
    GovDecision,
    GovernanceRecord,
    GovGroup,
    check_invariants,
    gov_code_info,
)
from pydantic import ValidationError

from ._fixtures import AT, FIXTURES, load_cgr, mutate

NEEDS_HUMAN = {
    "GOV_DUO_DISEASE", "GOV_DUO_AMBIGUOUS", "GOV_DUO_SECTOR", "GOV_DUO_TIME_LIMIT", "GOV_DUO_RESEARCH_TYPE", "GOV_DUO_UNMAPPED", "GOV_AI_USE",
    "GOV_LICENCE_ACCEPTANCE",
}
FIXTURE_NAMES = ["c0_public_case", "c1_deidentified", "c1_institution_hosted", "c2_limited_dataset", "c3_identifiable_local", "controlled_access"]


# ---- GOV codes --------------------------------------------------------------------------------------------------------------


def test_there_are_39_codes_38_from_the_sf1_table_and_one_reference_gate_only():
    assert len(GovCode) == 39
    assert len(GOV_CODE_INFO) == 39
    assert [c.value for c in GovCode if not GOV_CODE_INFO[c].in_sf1_table] == ["GOV_UNKNOWN_ACTION"]


def test_every_code_value_equals_its_name():
    assert all(code.value == code.name for code in GovCode)


def test_needs_human_group_is_exactly_the_eight_codes_of_the_sf1_table():
    found = {c.value for c, info in GOV_CODE_INFO.items() if info.decision is GovDecision.NEEDS_HUMAN}
    assert found == NEEDS_HUMAN
    assert all(GOV_CODE_INFO[GovCode(c)].group is GovGroup.NEEDS_HUMAN for c in NEEDS_HUMAN)


def test_message_stems_are_the_sf1_section_5_texts():
    assert gov_code_info("GOV_NO_RECORD").message_stem == "No valid governance record. Nothing was run."
    assert gov_code_info(GovCode.GOV_EGRESS_CEILING).message_stem == "This would send data beyond what you allowed. Nothing was sent."
    assert gov_code_info("GOV_RETENTION").message_stem == "Not allowed for this case. A local bundle is available."
    assert gov_code_info("GOV_DUO_REGION").message_stem == "Your use limits do not permit this."
    assert gov_code_info("GOV_LICENCE_MODE").message_stem == "This source is off under your settings."
    assert gov_code_info("GOV_CONSENT").message_stem == "This needs your attestation in this session."
    assert gov_code_info("GOV_AI_USE").message_stem == "A person must decide this. Paused."
    assert gov_code_info("GOV_UNKNOWN_ACTION").message_stem is None


def test_resolves_with_text_exists_only_for_the_four_codes_where_a_spec_gives_it():
    given = {c.value for c, info in GOV_CODE_INFO.items() if info.resolves_with}
    assert given == {"GOV_EGRESS_CEILING", "GOV_PROCESSOR_NOT_LISTED", "GOV_DEPLOYMENT_OFF", "GOV_RETENTION"}
    assert all("placement_examples" in GOV_CODE_INFO[GovCode(c)].resolves_with_source for c in given)
    assert all(info.resolves_with_source is None for info in GOV_CODE_INFO.values() if not info.resolves_with)


def test_codes_the_reference_gate_can_also_return_as_needs_human_are_flagged():
    assert {c.value for c, i in GOV_CODE_INFO.items() if i.also_needs_human} == {"GOV_DUO_IRB", "GOV_DUO_PARTY", "GOV_DUO_REGION"}


def test_gov_code_info_rejects_a_string_that_is_not_a_code():
    with pytest.raises(ValueError):
        gov_code_info("GOV_NOT_A_CODE")


# ---- the six SF1 synthetic records ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_sf1_valid_records_validate_and_reproduce_their_stored_entry_hash(name):
    raw = load_cgr(name)
    rec = GovernanceRecord.model_validate(raw)
    assert rec.verify_entry_hash()
    assert rec.compute_entry_hash() == raw["audit"]["entry_hash"]
    assert check_invariants(rec) == []


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_model_dump_by_alias_round_trips_to_the_input(name):
    raw = load_cgr(name)
    assert GovernanceRecord.model_validate(raw).model_dump(mode="json", by_alias=True) == raw


def test_a_changed_field_breaks_the_entry_hash():
    rec = GovernanceRecord.model_validate(mutate(load_cgr("c1_deidentified"), **{"egress_ceiling": "E1"}))
    assert not rec.verify_entry_hash()


def test_hash_body_excludes_entry_hash_and_an_unset_marker():
    raw = load_cgr("c1_deidentified")
    del raw["example_marker"]
    body = GovernanceRecord.model_validate(raw).hash_body()
    assert "entry_hash" not in body["audit"] and "example_marker" not in body
    assert sha256_hex(body) == GovernanceRecord.model_validate(raw).compute_entry_hash()


# ---- invariants: one negative case per rule ---------------------------------------------------------------------------------

C1 = load_cgr("c1_deidentified")
C0 = load_cgr("c0_public_case")
C3 = load_cgr("c3_identifiable_local")
CONTROLLED = load_cgr("controlled_access")
EXTRA_ATTESTATION = mutate(C1["attestations"][0], attestation_id="att_synth00099", scope="level1_terms")
RETAIN_REF = "SYNTH-RET-0001"

CASES = {
    "INV-01": mutate(C1, data_class="C0"),
    "INV-02": mutate(C1, deid_method="none"),
    "INV-03": mutate(C1, data_class="C2", deployment_kind="institution_hosted", deid_method="safe_harbor"),
    "INV-04": mutate(C1, data_class="C3", deployment_kind="institution_hosted", deid_method="safe_harbor"),
    "INV-05": mutate(C1, **{"legal_basis.determination_ref": None}),
    "INV-06": mutate(C1, data_class="C2", deid_method="limited_data_set", egress_ceiling="E2"),
    "INV-07": mutate(C1, egress_ceiling="E3"),
    "INV-08a": mutate(C1, **{"retention.class": "R0", "retention.purge_after_days": 5}),
    "INV-08b": mutate(C1, **{"retention.purge_after_days": 90}),
    "INV-08c": mutate(C1, **{"retention.class": "R2", "retention.purge_after_days": 400, "retention.determination_ref": RETAIN_REF}),
    "INV-08d": mutate(C0, **{"retention.class": "R3", "retention.purge_after_days": 0}),
    "INV-09a": mutate(C3, **{"retention.class": "R2", "retention.purge_after_days": 30}),
    "INV-09b": mutate(C1, **{"retention.class": "R3", "retention.purge_after_days": 100}),
    "INV-09c": mutate(C1, **{"retention.class": "R2", "retention.purge_after_days": 100}),
    "INV-10": mutate(CONTROLLED, egress_ceiling="E1"),
    "INV-11": mutate(CONTROLLED, controlled_access=False),
    "INV-12a": mutate(C1, **{"platform_uses.sharing_level": 1, "attestations": [C1["attestations"][0], EXTRA_ATTESTATION]}),
    "INV-12b": mutate(C1, **{"platform_uses.sharing_level": 1, "legal_basis.consent_elements.data_sharing": "yes"}),
    "INV-12c": mutate(
        C1, **{"platform_uses.sharing_level": 2, "legal_basis.consent_elements.data_sharing": "yes", "attestations": [C1["attestations"][0], EXTRA_ATTESTATION]}
    ),
    "INV-13": mutate(C1, attestations=[]),
    "INV-14": mutate(C1, **{"operator.operator_profile": "commercial"}),
    "INV-15": mutate(C1, **{"platform_uses.method_development": True}),
    "INV-16": mutate(C1, generative_model_use="third_party_hosted"),
    "INV-17": mutate(C1, record_version=2),
}


def test_every_invariant_has_a_negative_case_and_the_ids_are_the_24_sf1_clauses():
    assert set(CASES) == set(INVARIANTS)
    assert len(INVARIANTS) == 24


@pytest.mark.parametrize("rule", sorted(CASES))
def test_each_invariant_is_enforced(rule):
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(CASES[rule])
    errors = caught.value.errors(include_input=False)
    assert [e["type"] for e in errors] == ["cgr_invariant"]
    assert rule in errors[0]["ctx"]["rules"].split(",")


def test_a_charging_operator_also_breaks_inv_14():
    with pytest.raises(ValidationError, match="INV-14"):
        GovernanceRecord.model_validate(mutate(C1, **{"operator.charged": True}))


def test_a_first_version_with_a_predecessor_hash_breaks_inv_17():
    with pytest.raises(ValidationError, match="INV-17"):
        GovernanceRecord.model_validate(mutate(C1, **{"audit.prev_hash": "0" * 64}))


def test_several_broken_invariants_are_all_listed():
    bad = mutate(C1, **{"retention.class": "R0", "retention.purge_after_days": 5, "operator.operator_profile": "commercial"})
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(bad)
    assert set(caught.value.errors(include_input=False)[0]["ctx"]["rules"].split(",")) == {"INV-08a", "INV-14"}


# ---- shape rules ------------------------------------------------------------------------------------------------------------

SHAPE_CASES = {
    "extra_top_level_field": mutate(C1, notes="free text"),
    "bad_governance_id": mutate(C1, governance_id="gov_UPPER"),
    "bad_case_id": mutate(C1, case_id="patient-name"),
    "bad_schema_version": mutate(C1, schema_version="cgr/2.0"),
    "bad_duo_id": mutate(C1, **{"use_limits.duo.0.id": "DUO:12"}),
    "bad_data_class": mutate(C1, data_class="C9"),
    "bad_status": mutate(C1, status="open"),
    "bad_hash": mutate(C1, **{"audit.entry_hash": "XYZ"}),
    "bad_retention_days": mutate(C1, **{"retention.purge_after_days": 5000}),
    "bad_sharing_level": mutate(C1, **{"platform_uses.sharing_level": 3}),
    "bad_jurisdiction": mutate(C1, jurisdiction="usa"),
    "datetime_without_z": mutate(C1, created_at="2026-12-01T09:00:00"),
    "calendar_impossible_date": mutate(C1, **{"legal_basis.valid_from": "2026-02-30"}),
    "calendar_impossible_datetime": mutate(C1, created_at="2026-13-01T09:00:00Z"),
    "duplicate_processor": mutate(C1, processors_allowed=["gnomad", "gnomad"]),
    "too_many_modifiers": mutate(C1, **{"use_limits.duo.0.modifiers": [{"id": "DUO:0000018"}] * 13}),
    "missing_required_block": {k: v for k, v in C1.items() if k != "licence"},
    "nested_extra_field": mutate(C1, **{"operator.contact": "x"}),
    "session_kind_not_interactive": mutate(C1, **{"attestations.0.session_kind": "api_key"}),
}


@pytest.mark.parametrize("name", sorted(SHAPE_CASES))
def test_shape_violations_are_rejected(name):
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(SHAPE_CASES[name])
    assert all(e["type"] != "cgr_invariant" for e in caught.value.errors(include_input=False))


def test_validation_errors_never_echo_the_offending_value():
    secret = "jane.q.public" + AT + "example.org"
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(mutate(C1, case_id=secret))
    assert secret not in str(caught.value)
    assert secret not in json.dumps(caught.value.errors(include_input=False), default=str)


def test_frozen_model_cannot_be_changed():
    rec = GovernanceRecord.model_validate(copy.deepcopy(C1))
    with pytest.raises(ValidationError):
        rec.status = "revoked"


# ---- optional conformance against the SF1 oracle file (not copied into the repository) ---------------------------------------


@pytest.mark.skipif(not os.environ.get("GENOARCH_SPEC_DIR"), reason="set GENOARCH_SPEC_DIR to the plan/stages folder to run this")
def test_all_thirty_sf1_invalid_cases_are_rejected_with_the_expected_rule():
    path = Path(os.environ["GENOARCH_SPEC_DIR"]) / "SF1_examples" / "cgr_invalid_cases.synthetic.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len(cases) == 30
    for case in cases:
        with pytest.raises(ValidationError) as caught:
            GovernanceRecord.model_validate(case["record"])
        if case["expect"].startswith("INV-"):
            rules = {r for e in caught.value.errors(include_input=False) if e["type"] == "cgr_invariant" for r in e["ctx"]["rules"].split(",")}
            assert case["expect"] in rules, case["name"]


def test_fixture_folder_holds_only_synthetic_marked_records():
    for name in FIXTURE_NAMES:
        assert load_cgr(name)["example_marker"] == "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"
    assert len(list((FIXTURES / "sf1_cgr").glob("*.json"))) == 6
