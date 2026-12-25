"""R15 pins (IMP103) for the payload notes of the field plan and the hash-scope names of genoarch_privacy. Every record here is SYNTHETIC, not a real person.

The README does not state these texts and the specification text was not read for this wave: each test pins the current value, so a change is an owner
or specification decision, not a bug (PLAN15 tranche A, rule 6d).
"""
import pytest
from genoarch_privacy.constants import HASH_SCOPE_CHOICES
from genoarch_privacy.fields import plan_fields

FIELDS = {"phenopacket": {"phenotypicFeatures": [], "interpretations": []}, "variants": [{"gene": "ABC1", "hgvs": "c.100del"}]}
NOTES = {
    "text": ("/phenopacket/phenotypicFeatures", "payload text carries the redacted text only (section 4.6)"),
    "hpo": ("/phenopacket/interpretations", "payload hpo carries HPO terms, not genes or variants (section 4.6)"),
    "hpo+gene": ("/variants/0/hgvs", "payload hpo+gene carries the gene symbol only (section 4.6)"),
    "variants": ("/phenopacket/phenotypicFeatures", "payload variants carries variant strings only (section 4.6)"),
    "export": ("/variants/0/hgvs", "payload export carries the scored view and gene symbols, not variant strings (section 4.6)"),
}


@pytest.mark.parametrize("payload", list(NOTES))
def test_a_field_the_payload_does_not_carry_is_dropped_with_the_note_of_that_payload(payload):
    """PAYLOAD_NOTE (PIN15-privacy-045): the reason written into a drop row for a field that the payload does not carry, one text per payload."""
    path, note = NOTES[payload]
    rules = {row.path: row.rule for row in plan_fields(FIELDS, payload).rows if row.action == "drop"}
    assert rules[path] == note


def test_the_two_hash_scopes_are_account_and_deployment():
    """HASH_SCOPE_CHOICES (PIN15-privacy-032): the choices of the stored-token key scope. No seam in this package (genoarch_privacy_ext reads the tuple), so the
    test only copies the value."""
    assert HASH_SCOPE_CHOICES == ("account", "deployment")
