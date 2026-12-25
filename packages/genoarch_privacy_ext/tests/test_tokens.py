"""F3-11: the stored tokens, with the D-SF3-6 default labelled and another scope changing the output."""

import pytest
from genoarch_privacy_ext.tokens import case_tokens

from ._helpers import KEY

PROFILE = {"terms": ["HP:0001263", "HP:0001250"], "sex": None}
PARAMS = {"step": "E3", "payload": "hpo"}


def test_default_scope_is_per_account_and_labelled():
    a = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1")
    assert a["scope"] == "account" and a["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-6"]}
    assert a["spec_hash"].startswith("hmac-sha256:") and a["params_hash"].startswith("hmac-sha256:") and a["spec_hash"] != a["params_hash"]
    assert a == case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1")


def test_equal_profiles_in_two_accounts_differ_under_the_default_and_match_under_the_other_scope():
    one = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1")
    two = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_2")
    assert one["spec_hash"] != two["spec_hash"]
    d1 = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1", scope="deployment")
    d2 = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_2", scope="deployment")
    assert d1["spec_hash"] == d2["spec_hash"] and d1["spec_hash"] != one["spec_hash"]


def test_a_different_profile_or_key_gives_a_different_token():
    base = case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1")
    assert case_tokens({**PROFILE, "sex": "F"}, PARAMS, deployment_key=KEY, account_id="acct_synth_1")["spec_hash"] != base["spec_hash"]
    assert case_tokens(PROFILE, PARAMS, deployment_key=bytes(range(1, 33)), account_id="acct_synth_1")["spec_hash"] != base["spec_hash"]


def test_bad_inputs_are_refused():
    with pytest.raises(ValueError):
        case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1", scope="global")
    with pytest.raises(ValueError):
        case_tokens(PROFILE, PARAMS, deployment_key=b"short", account_id="acct_synth_1")
    with pytest.raises(ValueError):
        case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="")


def test_a_token_is_not_the_plain_hash_of_the_profile():
    import hashlib
    import json

    plain = hashlib.sha256(json.dumps(PROFILE, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert plain not in case_tokens(PROFILE, PARAMS, deployment_key=KEY, account_id="acct_synth_1")["spec_hash"]
