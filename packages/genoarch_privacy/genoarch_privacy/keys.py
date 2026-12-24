"""Keyed hashes of case-derived values, random case ids and the log view of a report (SF3 tasks F3-06 and F3-11, decision D-SF3-6).

An unkeyed hash of a rare phenotype profile can be recomputed by anyone who guesses the profile, and HHS counts an unkeyed hash as an identifying
code. So a stored token for a case-derived value (`spec_hash`, `params_hash`) is a keyed HMAC-SHA-256 over the canonical JSON of the value. The key
is injected by the caller and never stored or logged here. Under the default option (c) the key is derived per account, so equal profiles in two
accounts give different tokens (no cross-account deduplication); option (b) uses the deployment key as it is.
"""
from __future__ import annotations

import hmac
import secrets
from typing import Any, Callable

from genoarch_schema.canonical import MIN_HMAC_KEY_BYTES, hmac_sha256_hex

from .constants import HASH_SCOPE, HASH_SCOPE_ACCOUNT, HASH_SCOPE_DEPLOYMENT
from .models import PrivacyReport

ACCOUNT_KEY_CONTEXT = b"genoarch-privacy/v1/account\x00"
PURPOSE_CONTEXT = b"genoarch-privacy/v1/purpose\x00"
PURPOSES = ("spec_hash", "params_hash")
TOKEN_PREFIX = "hmac-sha256:"
CASE_ID_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
CASE_ID_LENGTH = 16


def _check_key(key: bytes) -> None:
    if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_HMAC_KEY_BYTES:
        raise ValueError(f"a key must be at least {MIN_HMAC_KEY_BYTES} bytes")


def derive_account_key(deployment_key: bytes, account_id: str) -> bytes:
    """HMAC-SHA-256(deployment key, context + account id): a 32-byte key for one account. The same inputs always give the same key."""
    _check_key(deployment_key)
    if not isinstance(account_id, str) or not account_id:
        raise ValueError("an account id is a non-empty string")
    return hmac.new(bytes(deployment_key), ACCOUNT_KEY_CONTEXT + account_id.encode("utf-8"), "sha256").digest()


def scoped_hmac(obj: Any, key: bytes, purpose: str, *, scope: str = HASH_SCOPE) -> str:
    """`hmac-sha256:<64 hex>` of `obj` for one purpose.

    `key` is the account key under scope `account` (derive it with `derive_account_key`) or the deployment key under scope `deployment`. The purpose
    string is mixed into the hashed value, so a spec hash and a params hash of the same object differ.
    """
    if scope not in (HASH_SCOPE_ACCOUNT, HASH_SCOPE_DEPLOYMENT):
        raise ValueError("scope is `account` or `deployment`")
    if purpose not in PURPOSES:
        raise ValueError("purpose is one of " + ", ".join(PURPOSES))
    _check_key(key)
    return TOKEN_PREFIX + hmac_sha256_hex({"purpose": purpose, "value": obj}, bytes(key))


def spec_hash_token(question_view: Any, key: bytes) -> str:
    return scoped_hmac(question_view, key, "spec_hash")


def params_hash_token(params: Any, key: bytes) -> str:
    return scoped_hmac(params, key, "params_hash")


def new_case_id(random_bytes: Callable[[int], bytes] = secrets.token_bytes) -> str:
    """A random case id of the F1 form `case_` plus 16 characters of [0-9a-z]. The id source is injected so that tests can fix it."""
    raw = random_bytes(CASE_ID_LENGTH)
    if len(raw) != CASE_ID_LENGTH:
        raise ValueError("the random source returned the wrong number of bytes")
    return "case_" + "".join(CASE_ID_ALPHABET[b % len(CASE_ID_ALPHABET)] for b in raw)


def log_view(report: PrivacyReport, key: bytes) -> dict[str, Any]:
    """What a log line may hold about a report: span classes with counts, the verdict and a keyed token of the whole report. No text, no offsets."""
    counts: dict[str, int] = {}
    for span in report.spans:
        counts[span.cls] = counts.get(span.cls, 0) + 1
    return {
        "span_classes": dict(sorted(counts.items())),
        "verdict": report.verdict,
        "label": report.label,
        "abstain_code": report.abstain.code if report.abstain else None,
        "effective_class": report.effective_class,
        "report_token": scoped_hmac(report.model_dump(mode="json", exclude={"redacted"}), key, "params_hash"),
    }
