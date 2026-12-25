"""SF4 task 11: signing, verification, replay window, ids-only payloads, endpoint rules, retries and the delivery log."""

import json

import pytest
from genoarch_interop_ext import Dispatcher, EndpointRegistry, WebhookRefused, build_event, sign, verify
from genoarch_interop_ext.webhooks import MAX_ATTEMPTS, REPLAY_WINDOW_SECONDS, body_bytes, check_endpoint_url, retry_delay, signature_headers

SECRET = bytes(range(32))
URL = "https://hooks.example.invalid/receive"


def event(**data):
    return build_event("evt_0001", "run.completed", "2026-12-25T10:00:00Z", data or {"run_id": "run_abc123"})


def test_a_signed_message_verifies_and_every_change_breaks_it():
    body = body_bytes(event())
    headers = signature_headers(SECRET, "msg_1", 1000, body)
    assert verify(SECRET, headers, body, now=1000).ok
    assert verify(SECRET, {k.upper(): v for k, v in headers.items()}, body, now=1000).ok
    assert verify(SECRET, headers, body + b" ", now=1000).code == "E_SIGNATURE"
    assert verify(b"x" * 32, headers, body, now=1000).code == "E_SIGNATURE"
    assert verify(SECRET, {**headers, "webhook-id": "msg_2"}, body, now=1000).code == "E_SIGNATURE"
    assert verify(SECRET, {**headers, "webhook-timestamp": "1001"}, body, now=1000).code == "E_SIGNATURE"
    assert verify(SECRET, {**headers, "webhook-timestamp": "x"}, body, now=1000).code == "E_TIMESTAMP"
    assert verify(SECRET, {"webhook-id": "m"}, body, now=1000).code == "E_HEADERS"


def test_the_signature_has_the_stated_form_and_a_list_of_signatures_is_accepted():
    body = b"{}"
    value = sign(SECRET, "m", 5, body)
    assert value.startswith("v1,") and sign(SECRET, "m", 5, body) == value and sign(SECRET, "m", 6, body) != value
    headers = signature_headers(SECRET, "m", 5, body)
    headers["webhook-signature"] = "v1,AAAA " + value
    assert verify(SECRET, headers, body, now=5).ok


def test_the_replay_window_is_two_sided_and_ids_are_not_reused():
    body = b"{}"
    headers = signature_headers(SECRET, "m", 1000, body)
    assert verify(SECRET, headers, body, now=1000 + REPLAY_WINDOW_SECONDS).ok
    assert verify(SECRET, headers, body, now=1000 + REPLAY_WINDOW_SECONDS + 1).code == "E_WINDOW"
    assert verify(SECRET, headers, body, now=1000 - REPLAY_WINDOW_SECONDS - 1).code == "E_WINDOW"
    assert verify(SECRET, headers, body, now=1000, tolerance=0).ok
    seen: set[str] = set()
    assert verify(SECRET, headers, body, now=1000, seen=seen).ok
    assert verify(SECRET, headers, body, now=1001, seen=seen).code == "E_REPLAY"


def test_a_payload_holds_ids_and_one_link_only():
    ok = event(run_id="run_abc123", link="https://app.example.invalid/runs/run_abc123")
    assert set(ok) == {"id", "type", "timestamp", "data"} and list(ok["data"]) == ["link", "run_id"]
    bad = [
        {"hpo_ids": "HP:0001250"},
        {"run_id": "has space"},
        {"run_id": 5},
        {"link": "http://x.example.invalid/a"},
        {"link": "https://x.example.invalid/a?token=1"},
        {"link": "https://user:pw" + "@x.example.invalid/a"},
        {"link": "https://x.example.invalid/a#frag"},
        {"note": "free text"},
    ]
    for data in bad:
        with pytest.raises(WebhookRefused) as info:
            build_event("evt_1", "run.completed", "2026-12-25T10:00:00Z", data)
        assert info.value.code == "E_PAYLOAD_NOT_IDS_ONLY"
    for args in (
        ("bad id!", "run.completed", "2026-12-25T10:00:00Z"),
        ("evt_1", "run.exploded", "2026-12-25T10:00:00Z"),
        ("evt_1", "run.completed", "yesterday"),
    ):
        with pytest.raises(WebhookRefused) as info:
            build_event(*args, {"run_id": "run_1"})
        assert info.value.code == "E_WEBHOOK_EVENT"


@pytest.mark.parametrize(
    ("url", "code"),
    [
        (URL, None),
        ("http://hooks.example.invalid/x", "E_URL_SCHEME"),
        ("https://user:pw" + "@hooks.example.invalid/x", "E_URL_PARTS"),
        ("https://hooks.example.invalid/x?a=1", "E_URL_PARTS"),
        ("https://localhost/x", "E_URL_LOCAL"),
        ("https://127.0.0.1/x", "E_URL_LOCAL"),
        ("https://10.0.0.5/x", "E_URL_LOCAL"),
        ("https://[::1]/x", "E_URL_LOCAL"),
        ("https://169.254.169.254/x", "E_URL_LOCAL"),
        ("https://printer.local/x", "E_URL_LOCAL"),
        ("https://intranet/x", "E_URL_LOCAL"),
        (5, "E_URL_TYPE"),
        ("https://93.184.216.34/x", None),
    ],
)
def test_endpoint_urls_are_checked(url, code):
    assert check_endpoint_url(url) == code


def test_the_registry_shows_the_secret_once_and_never_lists_it():
    registry = EndpointRegistry(lambda n: SECRET[:n])
    created = registry.create(URL, ["run.completed", "run.completed", "run.failed"])
    assert created["secret"].startswith("whsec_") and created["event_types"] == ["run.completed", "run.failed"] and created["status"] == "active"
    listed = registry.list()
    assert "secret" not in json.dumps(listed) and listed[0]["id"] == created["id"]
    assert registry.delete(created["id"]) and not registry.delete(created["id"]) and registry.list() == []
    for url, types in ((URL, []), (URL, ["bogus"]), ("http://x.example.invalid/", ["run.failed"])):
        with pytest.raises(WebhookRefused):
            registry.create(url, types)


def make_dispatcher(statuses, **kw):
    registry = EndpointRegistry(lambda n: SECRET[:n])
    registry.create(URL, ["run.completed"])
    calls, sleeps = [], []
    queue = list(statuses)

    def post(url, headers, body):
        calls.append((url, dict(headers), body))
        status = queue.pop(0)
        if status == "error":
            raise OSError("down")
        return status

    clock = iter(range(1000, 2000))
    return registry, Dispatcher(registry, post, clock=lambda: next(clock), sleep=sleeps.append, **kw), calls, sleeps


def test_delivery_signs_each_attempt_keeps_the_message_id_and_logs_without_secrets():
    registry, dispatcher, calls, sleeps = make_dispatcher([503, "error", 200])
    assert dispatcher.deliver(event()) == ["delivered"]
    assert [c[1]["webhook-id"] for c in calls] == ["msg_evt_0001_ep_0001"] * 3 and len({c[1]["webhook-timestamp"] for c in calls}) == 3
    assert all(verify(SECRET, c[1], c[2], now=int(c[1]["webhook-timestamp"])).ok for c in calls)
    assert sleeps == [10.0, 20.0] and [row["outcome"] for row in dispatcher.log] == ["retry", "retry", "delivered"]
    text = json.dumps(dispatcher.log)
    assert (
        URL not in text
        and "whsec_" not in text
        and "run_abc123" not in text
        and set(dispatcher.log[0]) == {"delivery_id", "endpoint_id", "event_id", "event_type", "attempt", "status", "outcome", "timestamp"}
    )


def test_a_410_disables_the_endpoint_and_later_events_skip_it():
    registry, dispatcher, calls, _ = make_dispatcher([410])
    assert dispatcher.deliver(event()) == ["disabled"] and registry.list()[0]["status"] == "disabled"
    assert dispatcher.deliver(event()) == [] and len(calls) == 1


def test_other_client_errors_end_the_delivery_and_server_errors_run_out_the_attempts():
    _, dispatcher, calls, sleeps = make_dispatcher([400])
    assert dispatcher.deliver(event()) == ["failed_permanent"] and len(calls) == 1 and sleeps == []
    _, dispatcher, calls, sleeps = make_dispatcher([500] * MAX_ATTEMPTS)
    assert dispatcher.deliver(event()) == ["exhausted"] and len(calls) == MAX_ATTEMPTS and len(sleeps) == MAX_ATTEMPTS - 1
    _, dispatcher, calls, _ = make_dispatcher([429, 200], max_attempts=2)
    assert dispatcher.deliver(event()) == ["delivered"]


def test_an_event_type_nobody_subscribed_to_goes_nowhere():
    _, dispatcher, calls, _ = make_dispatcher([])
    assert dispatcher.deliver(build_event("evt_9", "run.failed", "2026-12-25T10:00:00Z", {"run_id": "run_1"})) == [] and calls == []


def test_the_back_off_is_the_a10_formula_with_a_cap_and_a_jitter_factor():
    assert [retry_delay(a) for a in (1, 2, 3, 4, 5, 6, 7)] == [10, 20, 40, 80, 160, 300, 300]
    assert retry_delay(2, 0.5) == 10
    _, dispatcher, _, sleeps = make_dispatcher([500, 200], jitter=lambda attempt: 1.5)
    dispatcher.deliver(event())
    assert sleeps == [15.0]
