"""VER19-006: the three numbers an operator can see are asserted by value, not through the constants (the README lists the first two as UNVERIFIED picks).

The replay window is 300 s, a delivery is tried at most 5 times, and an idempotency key lives 24 hours (86,400 s).
"""

from genoarch_interop_ext import IdempotencyStore, api_rules, webhooks
from genoarch_interop_ext.webhooks import signature_headers, verify

from .test_webhooks import SECRET, event, make_dispatcher


def test_the_replay_window_is_300_seconds_on_both_sides():
    assert webhooks.REPLAY_WINDOW_SECONDS == 300
    body = b"{}"
    headers = signature_headers(SECRET, "m", 1000, body)
    assert verify(SECRET, headers, body, now=1300).ok and verify(SECRET, headers, body, now=700).ok
    assert verify(SECRET, headers, body, now=1301).code == "E_WINDOW" and verify(SECRET, headers, body, now=699).code == "E_WINDOW"


def test_a_delivery_is_tried_five_times_and_no_more():
    assert webhooks.MAX_ATTEMPTS == 5
    _, dispatcher, calls, sleeps = make_dispatcher([500, 500, 500, 500, 200])
    assert dispatcher.deliver(event()) == ["delivered"] and len(calls) == 5 and len(sleeps) == 4
    _, dispatcher, calls, _ = make_dispatcher([500] * 6)
    assert dispatcher.deliver(event()) == ["exhausted"] and len(calls) == 5


def test_an_idempotency_key_lives_for_24_hours():
    assert api_rules.TTL_SECONDS == 24 * 60 * 60 == 86400
    store = IdempotencyStore()
    store.begin("k", {"a": 1}, now=0)
    store.finish("k", {"ok": True})
    assert store.begin("k", {"a": 2}, now=86399).kind == "changed"
    assert store.begin("k", {"a": 2}, now=86401).kind == "proceed"
