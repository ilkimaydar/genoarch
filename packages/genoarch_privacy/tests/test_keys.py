"""Keyed hashes (D-SF3-6), random case ids and the log view of a report. Every key here is a named throwaway test key, never a real one."""
import json
import re

import pytest
from genoarch_privacy import assess, derive_account_key, keys, log_view, new_case_id, scoped_hmac
from genoarch_privacy.keys import CASE_ID_ALPHABET, CASE_ID_LENGTH, PURPOSES, TOKEN_PREFIX, params_hash_token, spec_hash_token

from ._helpers import AT, request

TEST_DEPLOYMENT_KEY = b"THROWAWAY-TEST-KEY-deployment-0123456789"
OTHER_TEST_KEY = b"THROWAWAY-TEST-KEY-another-0123456789abc"
PROFILE = {"terms": ["HP:0001250", "HP:0001263"], "sex": "F"}


def test_an_account_key_is_deterministic_and_32_bytes():
    key = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    assert key == derive_account_key(TEST_DEPLOYMENT_KEY, "account-one") and len(key) == 32


def test_two_accounts_get_two_keys_and_two_deployments_get_two_keys():
    assert derive_account_key(TEST_DEPLOYMENT_KEY, "account-one") != derive_account_key(TEST_DEPLOYMENT_KEY, "account-two")
    assert derive_account_key(TEST_DEPLOYMENT_KEY, "account-one") != derive_account_key(OTHER_TEST_KEY, "account-one")


@pytest.mark.parametrize("bad", [b"", b"short", b"x" * 15])
def test_a_short_key_is_refused(bad):
    with pytest.raises(ValueError, match="at least"):
        derive_account_key(bad, "account-one")
    with pytest.raises(ValueError, match="at least"):
        scoped_hmac(PROFILE, bad, "spec_hash")


@pytest.mark.parametrize("bad", ["", None, 5])
def test_an_account_id_must_be_a_non_empty_string(bad):
    with pytest.raises(ValueError, match="account id"):
        derive_account_key(TEST_DEPLOYMENT_KEY, bad)


def test_a_key_that_is_not_bytes_is_refused():
    with pytest.raises(ValueError):
        scoped_hmac(PROFILE, "a string key that is long enough", "spec_hash")  # type: ignore[arg-type]


def test_the_same_profile_gives_the_same_token_under_one_account_key():
    key = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    assert scoped_hmac(PROFILE, key, "spec_hash") == scoped_hmac(dict(reversed(list(PROFILE.items()))), key, "spec_hash")


def test_equal_profiles_in_two_accounts_give_different_tokens():
    one = scoped_hmac(PROFILE, derive_account_key(TEST_DEPLOYMENT_KEY, "account-one"), "spec_hash")
    two = scoped_hmac(PROFILE, derive_account_key(TEST_DEPLOYMENT_KEY, "account-two"), "spec_hash")
    assert one != two


def test_under_deployment_scope_equal_profiles_match_across_accounts():
    first = scoped_hmac(PROFILE, TEST_DEPLOYMENT_KEY, "spec_hash", scope="deployment")
    assert first == scoped_hmac(PROFILE, TEST_DEPLOYMENT_KEY, "spec_hash", scope="deployment")


def test_purposes_are_mixed_into_the_hash():
    key = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    assert scoped_hmac(PROFILE, key, "spec_hash") != scoped_hmac(PROFILE, key, "params_hash")
    assert spec_hash_token(PROFILE, key) == scoped_hmac(PROFILE, key, "spec_hash")
    assert params_hash_token(PROFILE, key) == scoped_hmac(PROFILE, key, "params_hash")
    assert PURPOSES == ("spec_hash", "params_hash")


@pytest.mark.parametrize("kwargs", [{"purpose": "other"}, {"purpose": ""}])
def test_an_unknown_purpose_is_refused(kwargs):
    with pytest.raises(ValueError, match="purpose"):
        scoped_hmac(PROFILE, TEST_DEPLOYMENT_KEY, **kwargs)


def test_an_unknown_scope_is_refused():
    with pytest.raises(ValueError, match="scope"):
        scoped_hmac(PROFILE, TEST_DEPLOYMENT_KEY, "spec_hash", scope="global")


def test_a_token_has_a_fixed_shape_and_a_different_profile_gives_a_different_token():
    key = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    token = scoped_hmac(PROFILE, key, "spec_hash")
    assert token.startswith(TOKEN_PREFIX) and len(token) == len(TOKEN_PREFIX) + 64 and set(token[len(TOKEN_PREFIX):]) <= set("0123456789abcdef")
    assert scoped_hmac({**PROFILE, "sex": "M"}, key, "spec_hash") != token


def test_the_token_is_not_the_plain_digest_of_the_profile():
    from genoarch_schema.canonical import sha256_hex

    key = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    token = scoped_hmac(PROFILE, key, "spec_hash")
    assert sha256_hex(PROFILE) not in token and sha256_hex({"purpose": "spec_hash", "value": PROFILE}) not in token


def test_a_case_id_has_the_f1_form():
    ident = new_case_id()
    assert ident.startswith("case_") and len(ident) == 5 + CASE_ID_LENGTH and set(ident[5:]) <= set(CASE_ID_ALPHABET)
    assert re.fullmatch(r"case_[0-9a-z]{8,26}", ident)


def test_the_random_source_is_injected():
    assert new_case_id(lambda n: bytes(range(n))) == "case_012d456h89alcdep"
    assert new_case_id(lambda n: bytes([0] * n)) == "case_000a000a000a000a"


def test_a_source_that_returns_the_wrong_length_is_refused():
    with pytest.raises(ValueError, match="wrong number"):
        new_case_id(lambda n: b"x")


def test_case_ids_from_the_system_source_differ():
    assert len({new_case_id() for _ in range(200)}) == 200


def test_a_case_id_never_looks_like_an_identifier_to_the_f1_check():
    from genoarch_schema.case import identifier_shape

    assert identifier_shape("case_1234567890abcdef") == "government_id"  # a plain random draw could do this; the letter positions prevent it
    assert identifier_shape("case_231g9ssn1zmhc0ke") == "government_id"  # random letters can spell a label; a draw like this is made again
    for value in range(256):
        assert identifier_shape(new_case_id(lambda n, v=value: bytes([v] * n))) is None
    assert all(identifier_shape(new_case_id()) is None for _ in range(3000))


def test_a_draw_that_looks_like_an_identifier_is_drawn_again():
    positions = keys.CASE_ID_LETTER_POSITIONS
    bad = "231g9ssn1zmhc0ke"
    first = bytes((keys.CASE_ID_LETTERS if i in positions else keys.CASE_ID_ALPHABET).index(c) for i, c in enumerate(bad))
    draws = iter([first, bytes([1] * 16)])
    assert new_case_id(lambda n: next(draws)) == "case_111b111b111b111b"


def test_a_source_that_only_gives_identifier_like_ids_is_refused_after_a_few_draws():
    positions = keys.CASE_ID_LETTER_POSITIONS
    bad = "231g9ssn1zmhc0ke"
    first = bytes((keys.CASE_ID_LETTERS if i in positions else keys.CASE_ID_ALPHABET).index(c) for i, c in enumerate(bad))
    calls = []

    def stuck(n):
        calls.append(n)
        return first

    with pytest.raises(ValueError, match="look like identifiers"):
        new_case_id(stuck)
    assert len(calls) == keys.MAX_ID_DRAWS


def test_the_longest_digit_run_of_a_case_id_is_three():
    for _ in range(500):
        runs = re.findall(r"[0-9]+", new_case_id()[5:])
        assert all(len(run) <= 3 for run in runs)
    assert re.findall(r"[0-9]+", new_case_id(lambda n: bytes([9] * n))[5:]) == ["999"] * 4


def test_the_log_view_holds_counts_and_a_token_but_no_text_or_offsets(syn_ctx, corpus):
    text = "Pat Testcase seen 2026-03-14, MRN 1234567, a" + AT + "example.org."
    report = assess(request(text, step="E0"), corpus=corpus, context=syn_ctx)
    view = log_view(report, derive_account_key(TEST_DEPLOYMENT_KEY, "account-one"))
    assert set(view) == {"span_classes", "verdict", "label", "abstain_code", "effective_class", "report_token"}
    assert view["span_classes"] == {"CONTACT": 1, "DATE": 1, "ID": 1, "NAME": 1}
    payload = json.dumps(view)
    for secret in ("Pat", "Testcase", "2026-03-14", "1234567", "example.org", "[NAME_1]", "start", "end"):
        assert secret not in payload


def test_the_log_token_depends_on_the_key_and_on_the_report(syn_ctx):
    report = assess(request("Seizures began early.", step="E0"), context=syn_ctx)
    other = assess(request("Seizures began early. Pat Testcase.", step="E0"), context=syn_ctx)
    key_one = derive_account_key(TEST_DEPLOYMENT_KEY, "account-one")
    key_two = derive_account_key(TEST_DEPLOYMENT_KEY, "account-two")
    assert log_view(report, key_one)["report_token"] == log_view(report, key_one)["report_token"]
    assert log_view(report, key_one)["report_token"] != log_view(report, key_two)["report_token"]
    assert log_view(report, key_one)["report_token"] != log_view(other, key_one)["report_token"]


def test_the_log_view_names_the_abstention_code_when_there_is_one(syn_ctx, corpus):
    report = assess(request("Zorgbert was seen.", step="E3"), corpus=corpus, context=syn_ctx)
    view = log_view(report, derive_account_key(TEST_DEPLOYMENT_KEY, "account-one"))
    assert view["abstain_code"] == "PRIV_IDENTIFIERS_REMAIN" and view["verdict"] == "abstain" and view["label"] == "identifiable"
