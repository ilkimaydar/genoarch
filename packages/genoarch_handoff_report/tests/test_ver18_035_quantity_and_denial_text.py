"""VER18-035: two operator flips on executed lines of abstentions.py survived.

* `convert_s06_abstention` carries the quantity of a resolving step only when there is one (`is not None`): no test gave a step a quantity.
* `fix_denied` keeps the old detail only when it is a non-empty text (`isinstance(text, str) and text`): no test gave an empty or non-text detail.
"""

import pytest
from genoarch_handoff_report import convert_s06_abstention, fix_denied
from genoarch_mechanism import abstain as s06_abstain


def s06_item():
    return s06_abstain.family_coverage_low("GENE_B", ["splice"], {"expression": None}, 2).model_dump(mode="json")


def test_a_quantity_on_an_s06_step_reaches_the_abstention_and_an_absent_one_stays_absent():
    item = s06_item()
    assert convert_s06_abstention(item).abstention.resolves_with[0].quantity is None  # none given, none invented
    item["resolves_with"][0]["quantity"] = 3
    step = convert_s06_abstention(item).abstention.resolves_with[0]
    assert (step.action, step.quantity) == ("rna_seq_accessible_tissue", 3)


def test_a_quantity_of_zero_is_a_quantity_and_is_kept():
    item = s06_item()
    item["resolves_with"][0]["quantity"] = 0
    assert convert_s06_abstention(item).abstention.resolves_with[0].quantity == 0


@pytest.mark.parametrize("detail", ["", None, 5])
def test_a_denied_envelope_whose_old_detail_is_empty_or_not_text_gets_a_denial_without_detail(detail):
    old = {
        "status": "DENIED", "stage": "S08", "abstention": {"code": "consent_missing", "detail": detail}, "output_hash": "sha256:" + "1" * 64,
        "cascade_status": "ABSTAINED",
    }
    denial = fix_denied(old)["denial"]
    assert "detail" not in denial and denial["code"] == "GOV_ATTESTATION_REQUIRED"


def test_a_denied_envelope_with_a_text_detail_keeps_it():
    old = {"status": "DENIED", "stage": "S08", "abstention": {"code": "consent_missing", "detail": "Consent is not on record."}}
    assert fix_denied(old)["denial"]["detail"] == "Consent is not on record."
