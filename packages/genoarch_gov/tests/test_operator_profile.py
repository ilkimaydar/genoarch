"""The operator profile object: canonical JSON, profile hash, HMAC signature with an injected key, and tamper tests.

The key below is a named placeholder written in this file. It protects nothing and is not a secret; no key ships with the package.
"""
from __future__ import annotations

import copy
import json

import genoarch_gov as gov
import pytest
from genoarch_gov import operator_profile as op
from genoarch_schema.canonical import canonical_json, sha256_hex
from genoarch_schema.governance import GovCode

from ._helpers import T0, TEST_KEY_PLACEHOLDER, decide, load_example, mutate

OTHER_KEY_PLACEHOLDER = b"YOUR_OTHER_TEST_KEY_NOT_A_SECRET"


def profile(**changes):
    values = dict(operator_profile="non_commercial_org", charged=False, profile_version=1, signed_by="usr_synth00001", signed_at=T0)
    values.update(changes)
    return gov.OperatorProfile(**values)


def signed(**changes):
    return gov.sign_operator_profile(profile(**changes), TEST_KEY_PLACEHOLDER)


# ---- canonical JSON and the hash ----------------------------------------------------------------------------------------------------------


def test_the_profile_hash_is_the_sha256_of_its_canonical_json():
    p = profile()
    assert p.body() == {"charged": False, "operator_profile": "non_commercial_org", "profile_version": 1, "signed_at": T0, "signed_by": "usr_synth00001"}
    assert p.profile_hash() == sha256_hex(p.body()) and len(p.profile_hash()) == 64
    expected = '{"charged":false,"operator_profile":"non_commercial_org","profile_version":1,"signed_at":"%s","signed_by":"usr_synth00001"}' % T0
    assert canonical_json(p.body()) == expected


def test_the_hash_does_not_depend_on_the_order_the_fields_were_given():
    a = gov.OperatorProfile(operator_profile="commercial", charged=True, profile_version=2, signed_by="usr_synth00001", signed_at=T0)
    b = gov.OperatorProfile(signed_at=T0, signed_by="usr_synth00001", profile_version=2, charged=True, operator_profile="commercial")
    assert a.profile_hash() == b.profile_hash()


@pytest.mark.parametrize(
    "change",
    [
        dict(operator_profile="commercial"), dict(charged=True), dict(profile_version=2), dict(signed_by="usr_synth00002"),
        dict(signed_at="2026-12-02T09:00:00Z"),
    ],
)
def test_each_field_is_part_of_the_hash(change):
    assert profile(**change).profile_hash() != profile().profile_hash()


def test_the_record_block_carries_the_status_the_flag_and_the_hash():
    p = profile(operator_profile="commercial", charged=True)
    assert p.record_block() == {"operator_profile": "commercial", "charged": True, "profile_hash": p.profile_hash()}
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(operator=p.record_block()) or x["licence"].update(licence_mode="open_only"))
    assert gov.operator_matches_record(p, rec["operator"]["profile_hash"])
    assert not gov.operator_matches_record(profile(), rec["operator"]["profile_hash"])
    assert not gov.operator_matches_record(p, "not a hash") and not gov.operator_matches_record(p, None)


def test_a_commercial_or_charging_operator_counts_as_commercial():
    assert not profile().commercial_or_charging
    assert profile(operator_profile="commercial").commercial_or_charging and profile(charged=True).commercial_or_charging


def test_the_default_profile_is_the_recommended_default_of_decision_1():
    p = gov.default_operator_profile("usr_synth00001", T0)
    assert (p.operator_profile, p.charged) == ("non_commercial_org", False)
    assert gov.D_SF1_1.value.operator_profile == "non_commercial_org"


@pytest.mark.parametrize(
    "bad",
    [
        dict(operator_profile="nonprofit"), dict(charged="no"), dict(charged=None), dict(profile_version=0), dict(profile_version=True),
        dict(signed_by="Jane Doe"), dict(signed_at="2026-12-01"), dict(signed_at="2026-13-01T09:00:00Z"), dict(extra_field=1),
    ],
)
def test_a_profile_outside_the_vocabulary_is_refused(bad):
    with pytest.raises(Exception):
        profile(**bad)


def test_the_profile_is_frozen():
    p = profile()
    with pytest.raises(Exception):
        p.charged = True  # type: ignore[misc]


# ---- signing ------------------------------------------------------------------------------------------------------------------------------


def test_a_signed_profile_verifies_under_its_key():
    s = signed()
    assert gov.verify_operator_profile(s, TEST_KEY_PLACEHOLDER)
    assert s.signature.startswith("hmac-sha256:") and len(s.signature) == len("hmac-sha256:") + 64
    assert s.profile_hash == s.profile.profile_hash()


def test_the_signature_is_deterministic_and_depends_on_the_key():
    assert signed().signature == signed().signature
    other = gov.sign_operator_profile(profile(), OTHER_KEY_PLACEHOLDER)
    assert other.signature != signed().signature and other.profile_hash == signed().profile_hash


def test_the_wrong_key_does_not_verify():
    assert not gov.verify_operator_profile(signed(), OTHER_KEY_PLACEHOLDER)


def test_the_signed_object_round_trips_through_canonical_json():
    s = signed(operator_profile="commercial", charged=True)
    text = s.to_json()
    assert text == signed(operator_profile="commercial", charged=True).to_json() and json.loads(text)["profile"]["charged"] is True
    assert gov.verify_operator_profile(json.loads(text), TEST_KEY_PLACEHOLDER)


@pytest.mark.parametrize("key", [b"", b"short", b"x" * 15])
def test_a_key_shorter_than_16_bytes_is_refused(key):
    with pytest.raises(ValueError):
        gov.sign_operator_profile(profile(), key)
    with pytest.raises(ValueError):
        gov.verify_operator_profile(signed(), key)


@pytest.mark.parametrize("key", ["a string key that is long enough", None, 12345, ["list"]])
def test_a_key_that_is_not_bytes_is_refused(key):
    with pytest.raises(TypeError):
        gov.sign_operator_profile(profile(), key)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        gov.verify_operator_profile(signed(), key)  # type: ignore[arg-type]


def test_a_bad_key_is_refused_even_for_a_malformed_profile():
    with pytest.raises(ValueError):
        gov.verify_operator_profile({"nonsense": True}, b"short")


def test_the_key_is_not_kept_in_the_signed_object_or_its_representation():
    s = signed()
    assert TEST_KEY_PLACEHOLDER.decode() not in s.to_json() and TEST_KEY_PLACEHOLDER.decode() not in repr(s)
    assert b"YOUR_TEST_KEY" not in s.to_json().encode()


# ---- tamper tests --------------------------------------------------------------------------------------------------------------------------


TAMPERS = [
    ("operator_profile", "commercial"), ("charged", True), ("profile_version", 2), ("signed_by", "usr_synth00002"), ("signed_at", "2027-01-01T00:00:00Z"),
]


@pytest.mark.parametrize("field,value", TAMPERS)
def test_changing_any_field_of_the_profile_breaks_verification(field, value):
    data = json.loads(signed().to_json())
    data["profile"][field] = value
    assert not gov.verify_operator_profile(data, TEST_KEY_PLACEHOLDER)


@pytest.mark.parametrize("field,value", TAMPERS)
def test_changing_a_field_and_the_hash_together_still_breaks_the_signature(field, value):
    data = json.loads(signed().to_json())
    data["profile"][field] = value
    data["profile_hash"] = sha256_hex(data["profile"])
    assert not gov.verify_operator_profile(data, TEST_KEY_PLACEHOLDER)


def test_changing_the_hash_or_the_signature_breaks_verification():
    data = json.loads(signed().to_json())
    for field in ("profile_hash", "signature"):
        broken = copy.deepcopy(data)
        value = broken[field]
        broken[field] = value[:-1] + ("0" if value[-1] != "0" else "1")
        assert not gov.verify_operator_profile(broken, TEST_KEY_PLACEHOLDER)


@pytest.mark.parametrize("mutation", ["drop_signature", "extra_key", "bad_prefix", "uppercase", "list", "none"])
def test_a_malformed_signed_object_is_false_and_never_an_exception(mutation):
    data = json.loads(signed().to_json())
    if mutation == "drop_signature":
        del data["signature"]
    elif mutation == "extra_key":
        data["extra"] = 1
    elif mutation == "bad_prefix":
        data["signature"] = data["signature"].replace("hmac-sha256:", "sha256:")
    elif mutation == "uppercase":
        data["signature"] = data["signature"].upper()
    elif mutation == "list":
        data = [data]
    else:
        data = None
    assert gov.verify_operator_profile(data, TEST_KEY_PLACEHOLDER) is False


def test_load_verified_operator_returns_the_profile_or_raises():
    s = signed()
    assert gov.load_verified_operator(s, TEST_KEY_PLACEHOLDER) == s.profile
    assert gov.load_verified_operator(json.loads(s.to_json()), TEST_KEY_PLACEHOLDER) == s.profile
    with pytest.raises(gov.OperatorProfileError):
        gov.load_verified_operator(s, OTHER_KEY_PLACEHOLDER)
    forged = json.loads(s.to_json())
    forged["profile"]["charged"] = True
    with pytest.raises(gov.OperatorProfileError):
        gov.load_verified_operator(forged, TEST_KEY_PLACEHOLDER)


def test_the_signature_covers_a_purpose_label_so_it_is_not_a_plain_hmac_of_the_body():
    from genoarch_schema.canonical import hmac_sha256_hex

    s = signed()
    assert s.signature != "hmac-sha256:" + hmac_sha256_hex(s.profile.body(), TEST_KEY_PLACEHOLDER)
    assert op.SIGNATURE_PURPOSE in canonical_json(op._signed_payload(s.profile, s.profile_hash))


# ---- use by the gate -----------------------------------------------------------------------------------------------------------------------


def test_the_gate_reads_the_stricter_of_the_record_and_a_verified_deployment_operator():
    commercial = gov.load_verified_operator(signed(operator_profile="commercial", charged=True), TEST_KEY_PLACEHOLDER)
    c1 = load_example("cgr_c1_deidentified")
    assert decide(c1, "purpose", {"purpose": "research"}).allowed
    d = decide(c1, "purpose", {"purpose": "research"}, profile=gov.PUBLIC_PROFILE.with_changes(operator=commercial))
    assert d.denied and d.code is GovCode.GOV_DUO_NONCOMMERCIAL


def test_the_profile_object_does_not_sign_or_attest_for_anyone():
    # No function here creates a signed profile without a key argument, and there is no default key.
    import inspect

    for fn in (gov.sign_operator_profile, gov.verify_operator_profile, gov.load_verified_operator):
        assert "key" in inspect.signature(fn).parameters
        assert inspect.signature(fn).parameters["key"].default is inspect.Parameter.empty
