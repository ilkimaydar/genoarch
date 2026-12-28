"""Property tests (hypothesis) for the models: order invariance, round trips and hash verification."""
import random

from genoarch_schema.canonical import canonical_json
from genoarch_schema.case import CaseSpec
from genoarch_schema.intake import CaseIntake, completeness_triage
from genoarch_schema.phenopacket import from_phenopacket, to_phenopacket
from genoarch_schema.stage import DeterminismClass, StageResult, make_stage_result
from hypothesis import given
from hypothesis import strategies as st

from ._strategies import FAST, HPO, JSON_VALUES, TERM_SETS
from ._triage_cases import BASE_CASE, BASE_INTAKE

KEY = b"0123456789abcdef-test-key-not-secret"


def case_with(present, absent, **extra) -> CaseSpec:
    terms = [{"hpo_id": t, "status": "present"} for t in present] + [{"hpo_id": t, "status": "excluded"} for t in absent]
    base = {"case_id": "case_synth00001", "created_year": 2026, "requested_stages": ["phenotype_rank"]}
    return CaseSpec.model_validate({**base, "phenotype_terms": terms, **extra})


@FAST
@given(TERM_SETS, st.sampled_from(["F", "M", "unknown"]))
def test_a_case_survives_phenopacket_export_and_import_unchanged(term_sets, sex):
    present, absent = term_sets
    case = case_with(present, absent, sex=sex)
    result = from_phenopacket(to_phenopacket(case, hpo_version="2024-02-27"), case_id=case.case_id, created_year=case.created_year)
    assert result.case == case and result.case.spec_hash() == case.spec_hash()


@FAST
@given(TERM_SETS, st.integers(min_value=0, max_value=10_000))
def test_the_spec_hash_does_not_depend_on_the_order_terms_are_given(term_sets, seed):
    present, absent = term_sets
    terms = [{"hpo_id": t, "status": "present"} for t in present] + [{"hpo_id": t, "status": "excluded"} for t in absent]
    shuffled = list(terms)
    random.Random(seed).shuffle(shuffled)
    base = {"case_id": "case_synth00001", "created_year": 2026, "requested_stages": ["phenotype_rank"]}
    assert CaseSpec.model_validate({**base, "phenotype_terms": shuffled}).spec_hash() == CaseSpec.model_validate({**base, "phenotype_terms": terms}).spec_hash()


@FAST
@given(TERM_SETS, st.integers(min_value=1900, max_value=2100))
def test_the_spec_hash_ignores_the_administrative_fields(term_sets, year):
    present, absent = term_sets
    one = case_with(present, absent)
    changed = {"case_id": "case_other00002", "created_year": max(2000, year), "f1_case_ref": "SYNTH-REF-0002"}
    other = CaseSpec.model_validate({**one.model_dump(mode="json"), **changed})
    assert one.spec_hash() == other.spec_hash() and one.spec_hmac(KEY) == other.spec_hmac(KEY)


@FAST
@given(st.sets(HPO, min_size=3, max_size=20), st.integers(min_value=0, max_value=10_000))
def test_triage_is_pure_and_does_not_depend_on_term_order(present, seed):
    case = case_with(present, set())
    reordered = list(case.model_dump(mode="json")["phenotype_terms"])
    random.Random(seed).shuffle(reordered)
    other = CaseSpec.model_validate({**case.model_dump(mode="json"), "phenotype_terms": reordered})
    intake = CaseIntake.model_validate(BASE_INTAKE)
    first, second = completeness_triage(case, intake), completeness_triage(other, intake)
    assert first == second == completeness_triage(case, intake)
    assert canonical_json(first) == canonical_json(second)


@FAST
@given(st.integers(min_value=0, max_value=60))
def test_triage_of_the_base_case_is_ready_exactly_when_it_has_three_present_terms(count):
    terms = [{"hpo_id": f"HP:{n:07d}", "status": "present"} for n in range(1, count + 1)]
    case = CaseSpec.model_validate({**BASE_CASE, "phenotype_terms": terms})
    result = completeness_triage(case, CaseIntake.model_validate(BASE_INTAKE))
    assert result.verdict == ("READY" if count >= 3 else "READY_WITH_LIMITS")


@FAST
@given(JSON_VALUES)
def test_a_stage_result_verifies_its_own_output_hash_and_detects_a_change(value):
    payload = {"value": value}
    result = make_stage_result("phenotype_rank", "1.0.0", {"in": 1}, DeterminismClass.EXACT, payload=payload)
    assert result.verify_output_hash()
    changed = StageResult.model_validate({**result.model_dump(mode="json"), "payload": {"value": [value]}})
    assert not changed.verify_output_hash()


@FAST
@given(JSON_VALUES)
def test_keyed_and_plain_stage_hashes_never_collide_and_both_verify(value):
    plain = make_stage_result("phenotype_rank", "1.0.0", value, DeterminismClass.EXACT, payload={"v": value})
    keyed = make_stage_result("phenotype_rank", "1.0.0", value, DeterminismClass.EXACT, payload={"v": value}, key=KEY)
    assert plain.input_hash != keyed.input_hash and plain.output_hash != keyed.output_hash
    assert plain.verify_output_hash() and keyed.verify_output_hash(KEY) and not keyed.verify_output_hash()
