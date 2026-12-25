"""Stored tokens for case-derived values (SF3 task F3-11, decision D-SF3-6).

`genoarch_privacy.keys` holds the keyed HMAC, the per-account key derivation and the random case id. This module is the one call a platform component
makes to get the two tokens SF3 names (`spec_hash` and `params_hash`), with the owner decision visible: the scope is `HASH_SCOPE_ASSUMED`, which is the
specification's recommended option (c), keyed HMAC per account, and every result carries the DEFAULT_ASSUMED label with the decision id. The notes for the
three neighbours that store such values (A10, F2, F6) are in docs/impl/IMP56/NOTES_A10_F2_F6.md.

The keys are injected by the caller. Nothing here stores, logs or derives a key from anything but its arguments.
"""

from __future__ import annotations

from typing import Any

from genoarch_privacy import derive_account_key, scoped_hmac
from genoarch_privacy.constants import HASH_SCOPE_ACCOUNT, HASH_SCOPE_CHOICES

from ._common import HASH_SCOPE_ASSUMED, assumption_stamp


def case_tokens(spec_view: Any, params: Any, *, deployment_key: bytes, account_id: str, scope: str = HASH_SCOPE_ASSUMED) -> dict[str, Any]:
    """`spec_hash`, `params_hash`, the scope used and the DEFAULT_ASSUMED stamp for D-SF3-6.

    Under scope `account` the key is derived from the deployment key and the account id, so the same profile in two accounts gives different tokens (no
    cross-account deduplication). Under scope `deployment` the deployment key is used as it is and `account_id` does not change the result.
    """
    if scope not in HASH_SCOPE_CHOICES:
        raise ValueError("scope is one of " + ", ".join(HASH_SCOPE_CHOICES))
    key = derive_account_key(deployment_key, account_id) if scope == HASH_SCOPE_ACCOUNT else bytes(deployment_key)
    return {
        "spec_hash": scoped_hmac(spec_view, key, "spec_hash", scope=scope),
        "params_hash": scoped_hmac(params, key, "params_hash", scope=scope),
        "scope": scope,
        "assumed": assumption_stamp("D-SF3-6"),
    }
