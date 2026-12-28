"""R15-01 pins for `genoarch_schema.governance` (task IMP101, row PIN15-schema-005). SYNTHETIC, not a real person.

The records are the synthetic SF1 fixture `c1_deidentified` of the package with one or two fields changed; no value is a person's data.
"""
import typing

import pytest
from genoarch_schema.governance import ETHICS_BASES, GovernanceRecord, LegalBasis, check_invariants
from pydantic import ValidationError

from ._fixtures import load_cgr, mutate

C1 = load_cgr("c1_deidentified")
ETHICS = ("non_human_subjects_determination", "irb_exempt_determination", "irb_approved", "other_ethics_approval")
PUBLIC = ("synthetic", "public_data_no_review")


def broken_rules(raw: dict) -> list:
    """The rule ids of the single `cgr_invariant` error that a record raises."""
    with pytest.raises(ValidationError) as caught:
        GovernanceRecord.model_validate(raw)
    errors = caught.value.errors(include_input=False)
    assert [e["type"] for e in errors] == ["cgr_invariant"]
    return errors[0]["ctx"]["rules"].split(",")


def test_ethics_bases_are_the_four_ethics_bases_and_the_record_accepts_only_those_and_the_two_public_bases():
    """Direct pin of the value, plus one consistency check. `ETHICS_BASES` (built from the `EthicsBasis` literal) decides which legal bases count as
    an ethics basis in INV-02 to INV-05. `INVARIANTS` states those clauses (SF1 sections 3 to 5, as the module docstring says) but not the list of
    bases, so this pins the current value: a change is a spec or owner decision, not a bug. A basis that `LegalBasis` accepts but that sits in neither
    group would count as no ethics basis, and every C1 to C3 record that uses it would fail INV-02 to INV-04."""
    accepted = set(typing.get_args(LegalBasis.model_fields["basis"].annotation))
    assert ETHICS_BASES == frozenset(ETHICS)
    assert accepted == set(ETHICS) | set(PUBLIC)


@pytest.mark.parametrize("basis", ETHICS)
def test_each_ethics_basis_meets_the_ethics_clause_of_a_deidentified_record(basis):
    """INV-02 asks a C1 record for an ethics basis. Each of the four bases in `ETHICS_BASES` must satisfy it, so the C1 fixture with that basis
    breaks no invariant. Under a table that lacks the basis, INV-02 would fire. Source: the `INVARIANTS` wording of INV-02 and INV-05."""
    record = GovernanceRecord.model_validate(mutate(C1, **{"legal_basis.basis": basis}))
    assert check_invariants(record) == []


@pytest.mark.parametrize("basis", ETHICS)
def test_an_ethics_basis_without_a_determination_reference_breaks_inv_05_and_nothing_else(basis):
    """INV-05 says any ethics basis needs a determination reference and a named kind of determiner. With the reference removed, each of the four
    ethics bases must break INV-05 only. Under a table that lacks the basis the record would break INV-02 instead and INV-05 would stay silent.
    Source: the `INVARIANTS` wording of INV-02 and INV-05."""
    assert broken_rules(mutate(C1, **{"legal_basis.basis": basis, "legal_basis.determination_ref": None})) == ["INV-05"]


@pytest.mark.parametrize("basis", PUBLIC)
def test_a_public_data_basis_is_not_an_ethics_basis_for_a_deidentified_record(basis):
    """The two public-data bases are the other half of the split: a C1 record that uses one has no ethics basis, so it breaks INV-02 and INV-05
    stays silent even though the reference and the determiner are present. A table that wrongly held either basis would let such a record through.
    Source: the `INVARIANTS` wording of INV-01 (public data) against INV-02 (ethics basis)."""
    assert broken_rules(mutate(C1, **{"legal_basis.basis": basis})) == ["INV-02"]
