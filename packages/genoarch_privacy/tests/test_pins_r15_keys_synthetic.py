"""R15 pins (IMP103) for the account-key context bytes and the distractor tables of the seeded synthetic notes of genoarch_privacy.

Every key, account id and note here is SYNTHETIC, not a real person; the key is a throwaway value built at run time. The keys.py docstring says the account
key is HMAC-SHA-256 of the deployment key over the context and the account id, but not what the context bytes are; the README does not list the distractor
tables. Each test therefore pins the current value, and a change is an owner or specification decision, not a bug (PLAN15 tranche A, rule 6d).
"""
import hashlib
import hmac

from genoarch_privacy import derive_account_key
from genoarch_privacy.synthetic import generate_notes


def test_the_account_key_is_the_hmac_of_the_account_context_and_the_account_id():
    """ACCOUNT_KEY_CONTEXT (PIN15-privacy-019): the bytes mixed into the account key, checked against an independent HMAC-SHA-256 computed here."""
    deployment = bytes(range(16, 48))  # a throwaway test value, never a real one
    expected = hmac.new(deployment, b"genoarch-privacy/v1/account\x00" + b"account-one", hashlib.sha256).digest()
    assert derive_account_key(deployment, "account-one") == expected


def _distractor_texts(kind: str) -> set:
    notes = generate_notes(n_standard=300, n_hard=0)
    return {note.text[d.start:d.end] for note in notes for d in note.distractors if d.kind == kind}


def test_the_standard_notes_draw_ten_different_eponyms_and_down_syndrome_is_one():
    """EPONYMS (PIN15-privacy-067): the eponym table that the seeded standard notes draw from holds ten entries; Down syndrome is one of them."""
    seen = _distractor_texts("eponym")
    assert len(seen) == 10
    assert "Down syndrome" in seen


def test_the_standard_notes_draw_ten_different_measurement_strings_and_the_iq_one_is_among_them():
    """MEASUREMENTS (PIN15-privacy-068): the measurement table of the seeded standard notes holds ten entries; the IQ line is one of them."""
    seen = _distractor_texts("measurement")
    assert len(seen) == 10
    assert "IQ 65 on testing." in seen
