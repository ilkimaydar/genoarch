"""F1b: the governance record of kind question, cgr/1.1 (acceptance F1B-3: invariants INV-Q1 to INV-Q5, seven mutated records, the conflict with cgr/1.0)."""

from __future__ import annotations

import copy

import genoarch_gov as gov
import pytest
from genoarch_entry import QuestionRecord, check_question, check_question_invariants, question_record
from genoarch_entry.qrecord import CONTAINS_FLAGS, INVARIANTS, SCHEMA_VERSION
from genoarch_schema import GovernanceRecord
from pydantic import ValidationError

from ._helpers import NOW_GATES, allowlist, valid_question


def _record(**kwargs):
    question = check_question(valid_question(), allowlist(), NOW_GATES, "owner").question
    assert question is not None
    return question_record(question, **kwargs)


def _data(record: QuestionRecord) -> dict:
    return record.model_dump(mode="json", by_alias=True)


def test_the_question_record_holds_every_invariant():
    assert check_question_invariants(_data(_record())) == []
    assert set(INVARIANTS) == {"INV-Q1", "INV-Q2", "INV-Q3", "INV-Q4", "INV-Q5"}


def test_the_record_asks_for_cgr_1_1_kind_question_and_the_no_patient_data_scope():
    data = _data(_record())
    assert data["schema_version"] == SCHEMA_VERSION == "cgr/1.1"
    assert data["kind"] == "question" and "case_id" not in data
    assert data["question_id"] == "q_synth00001" and data["governance_id"] == "gov_synth00001"
    assert data["attestations"][0] == {"scope": "no_patient_data", "wording_version": 1, "session_kind": "interactive_human"}
    assert data["data_class"] == "C0" and data["egress_ceiling"] == "E1"
    assert data["platform_uses"]["sharing_level"] == 0


MUTATIONS = [
    ("INV-Q1", lambda r: r.__setitem__("case_id", "case_synth00009")),
    ("INV-Q1", lambda r: r.__setitem__("kind", "case")),
    ("INV-Q1", lambda r: r.__setitem__("question_id", "")),
    ("INV-Q2", lambda r: r.__setitem__("egress_ceiling", "E2")),
    ("INV-Q2", lambda r: r.__setitem__("data_class", "C1")),
    ("INV-Q3", lambda r: r["contains"].__setitem__("genotype_data", True)),
    ("INV-Q3", lambda r: r["contains"].__setitem__("free_text", True)),
    ("INV-Q4", lambda r: r["platform_uses"].__setitem__("sharing_level", 1)),
    ("INV-Q4", lambda r: r["platform_uses"].__setitem__("reanalysis_watch", True)),
    ("INV-Q4", lambda r: r["platform_uses"].__setitem__("method_development", True)),
    ("INV-Q4", lambda r: r["platform_uses"].__setitem__("ancestry_stratification", True)),
    ("INV-Q5", lambda r: r.__setitem__("attestations", [])),
    ("INV-Q5", lambda r: r["attestations"][0].__setitem__("scope", "intake")),
    ("INV-Q5", lambda r: r["attestations"][0].__setitem__("session_kind", "service")),
]


@pytest.mark.parametrize("inv_id, mutate", MUTATIONS)
def test_a_record_broken_for_one_invariant_is_caught_by_the_checker_and_the_model(inv_id, mutate):
    data = _data(_record())
    mutate(data)
    assert inv_id in check_question_invariants(data)
    with pytest.raises(ValidationError):  # the strict model also refuses to be built from the broken data
        QuestionRecord.model_validate(data)


def test_every_contains_flag_is_false_and_the_seven_names_are_the_shipped_ones():
    data = _data(_record())
    assert set(CONTAINS_FLAGS) == set(data["contains"]) and not any(data["contains"].values())


def test_a_contains_flag_that_is_missing_or_not_a_real_false_breaks_inv_q3():
    # VER15 edge test: INV-Q3 asks for an explicit false on every flag, so a missing flag, None, 0 or "" is not enough.
    for flag in CONTAINS_FLAGS:
        for value in ("<missing>", None, 0, ""):
            data = _data(_record())
            if value == "<missing>":
                del data["contains"][flag]
            else:
                data["contains"][flag] = value
            assert check_question_invariants(data) == ["INV-Q3"], (flag, value)


def test_the_shipped_cgr_1_0_model_rejects_a_question_record_which_is_the_conflict_of_the_spec():
    """SX1 conflicts table, row 1: cgr/1.0 has a constant version and requires a case id, so a question cannot be a GovernanceRecord until cgr/1.1 is frozen."""
    with pytest.raises(ValidationError):
        GovernanceRecord.model_validate(_data(_record()))


def test_the_shipped_gate_cannot_load_a_question_record_and_so_fails_closed():
    decision = gov.check(_data(_record()), "purpose", {"purpose": "research"})
    assert decision.verdict.value == "deny" and decision.code.value == "GOV_NO_RECORD"


def test_step_11_needs_the_purpose_flag_and_it_defaults_to_off():
    assert _record().platform_uses.drug_development_research is False
    assert _record(drug_development_research=True).platform_uses.drug_development_research is True
    assert _record(drug_development_research=True).platform_uses.sharing_level == 0


def test_the_record_is_frozen_and_closed():
    record = _record()
    with pytest.raises(Exception):
        record.status = "revoked"  # type: ignore[misc]
    data = _data(record)
    data["notes"] = "free text"
    with pytest.raises(ValidationError):
        QuestionRecord.model_validate(copy.deepcopy(data))
