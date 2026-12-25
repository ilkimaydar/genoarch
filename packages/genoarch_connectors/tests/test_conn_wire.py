"""Request and response value types, request keys and canonical serialisation."""

from __future__ import annotations

import dataclasses
import re

import pytest
from genoarch_connectors.wire import (
    KEY_PREFIX,
    Request,
    Response,
    build_url,
    canonical_json_bytes,
    compact_json_bytes,
    make_request,
    normalise_url,
    public_url,
    query_descriptor,
    request_key,
    sha256_hex,
)

URL = "https://rest.example.test/path"


@pytest.mark.parametrize("url", ["http://rest.example.test/a", "/relative/path", "ftp://rest.example.test/a", "https:///no-host"])
def test_request_needs_an_absolute_https_url(url: str) -> None:
    with pytest.raises(ValueError, match="https"):
        make_request("GET", url)


@pytest.mark.parametrize("url", [URL + "?a=1", URL + "#frag", URL + "?"])
def test_request_url_may_not_hold_a_query_or_fragment(url: str) -> None:
    with pytest.raises(ValueError, match="params"):
        make_request("GET", url)


@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH", ""])
def test_request_method_is_get_or_post_only(method: str) -> None:
    with pytest.raises(ValueError, match="GET or POST"):
        make_request(method, URL)


def test_request_method_is_normalised_to_upper_case() -> None:
    assert make_request("get", URL).method == "GET"


@pytest.mark.parametrize("name", ["User-Agent", "Authorization", "Cookie", "From", "X-Api-Key", "Referer"])
def test_request_headers_are_limited_to_accept_and_content_type(name: str) -> None:
    with pytest.raises(ValueError, match="header not allowed"):
        make_request("GET", URL, headers={name: "value"})


def test_allowed_headers_are_stored_lower_case_and_found_case_insensitively() -> None:
    request = make_request("POST", URL, headers={"Accept": "application/json", "Content-Type": "application/json"}, body=b"{}")
    assert request.headers == (("accept", "application/json"), ("content-type", "application/json"))
    assert request.header("ACCEPT") == "application/json"
    assert request.header("x-missing") is None


def test_a_get_request_has_no_body() -> None:
    with pytest.raises(ValueError, match="no body"):
        make_request("GET", URL, body=b"{}")


def test_make_request_turns_values_into_text() -> None:
    request = make_request("GET", URL, params={"n": 3, "flag": True})
    assert request.params == (("n", "3"), ("flag", "True"))


def test_host_is_lower_case() -> None:
    assert make_request("GET", "https://REST.Example.TEST/x").host == "rest.example.test"


def test_request_is_frozen() -> None:
    request = make_request("GET", URL)
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.url = "https://elsewhere.example.test/"  # type: ignore[misc]


def test_request_key_has_a_version_prefix_and_a_sha256_digest() -> None:
    key = request_key(make_request("GET", URL, params={"a": "1"}))
    assert key.startswith(KEY_PREFIX)
    assert re.fullmatch(r"rk1:[0-9a-f]{64}", key)


def test_request_key_does_not_depend_on_parameter_order() -> None:
    first = make_request("GET", URL, params=[("a", "1"), ("b", "2"), ("c", "3")])
    second = make_request("GET", URL, params=[("c", "3"), ("a", "1"), ("b", "2")])
    assert request_key(first) == request_key(second)


@pytest.mark.parametrize(
    "other",
    [
        make_request("POST", URL, params={"a": "1"}, body=b"{}"),
        make_request("GET", "https://rest.example.test/other", params={"a": "1"}),
        make_request("GET", URL, params={"a": "2"}),
        make_request("GET", URL, params={"a": "1", "b": "1"}),
        make_request("GET", URL, params={"a": "1"}, headers={"accept": "application/xml"}),
    ],
    ids=["method+body", "path", "value", "extra-param", "accept"],
)
def test_request_key_changes_with_each_part_of_the_request(other: Request) -> None:
    base = make_request("GET", URL, params={"a": "1"})
    assert request_key(base) != request_key(other)


def test_request_key_depends_on_the_body_and_the_content_type() -> None:
    plain = make_request("POST", URL, body=b'{"a":1}')
    other_body = make_request("POST", URL, body=b'{"a":2}')
    typed = make_request("POST", URL, body=b'{"a":1}', headers={"content-type": "application/json"})
    assert len({request_key(plain), request_key(other_body), request_key(typed)}) == 3


def test_request_key_ignores_host_case_and_the_default_port() -> None:
    assert request_key(make_request("GET", "https://REST.example.test:443/path")) == request_key(make_request("GET", URL))


def test_secret_params_are_in_neither_key_nor_equality_nor_repr() -> None:
    plain = make_request("GET", URL, params={"a": "1"})
    keyed = make_request("GET", URL, params={"a": "1"}, secret_params={"api_key": "SECRETVALUE123"})
    assert request_key(plain) == request_key(keyed)
    assert plain == keyed
    assert "SECRETVALUE123" not in repr(keyed)
    assert "api_key" not in repr(keyed)


def test_build_url_adds_secrets_last_and_only_when_asked() -> None:
    keyed = make_request("GET", URL, params={"a": "1"}, secret_params={"api_key": "SECRETVALUE123"})
    assert build_url(keyed) == URL + "?a=1&api_key=SECRETVALUE123"
    assert build_url(keyed, include_secrets=False) == URL + "?a=1"
    assert build_url(make_request("GET", URL)) == URL


def test_public_url_never_carries_a_secret_parameter() -> None:
    keyed = make_request("GET", URL, params={"a": "1"}, secret_params={"api_key": "SECRETVALUE123"})
    assert public_url(keyed) == URL + "?a=1" == build_url(keyed, include_secrets=False)
    assert "SECRETVALUE123" not in public_url(keyed) and "api_key" not in public_url(keyed)
    assert public_url(make_request("GET", URL, secret_params={"api_key": "SECRETVALUE123"})) == URL


def test_build_url_percent_encodes_values_in_the_given_order() -> None:
    request = make_request("GET", URL, params=[("q", '"FBN1" AND SRC:MED'), ("a", "x y")])
    assert build_url(request) == URL + "?q=%22FBN1%22%20AND%20SRC%3AMED&a=x%20y"


def test_query_descriptor_is_sorted_and_secret_free() -> None:
    request = make_request("GET", URL, params=[("b", "2"), ("a", "1")], secret_params={"api_key": "SECRETVALUE123"})
    assert query_descriptor(request) == "a=1&b=2"


def test_query_descriptor_of_a_post_holds_the_body_hash_not_the_body() -> None:
    body = b'{"variants":["1 100001 . A G . . ."]}'
    descriptor = query_descriptor(make_request("POST", URL, body=body))
    assert descriptor == "body_sha256=" + sha256_hex(body)
    assert "variants" not in descriptor
    with_params = query_descriptor(make_request("POST", URL, params={"x": "1"}, body=body))
    assert with_params == "x=1&body_sha256=" + sha256_hex(body)


def test_normalise_url_lower_cases_scheme_and_host_and_drops_port_443() -> None:
    assert normalise_url("HTTPS://Example.TEST:443/Path/X") == "https://example.test/Path/X"
    assert normalise_url("https://example.test:8443/p") == "https://example.test:8443/p"


def test_canonical_json_is_sorted_compact_utf8() -> None:
    assert canonical_json_bytes({"b": 1, "a": [1, 2], "z": "é"}) == '{"a":[1,2],"b":1,"z":"é"}'.encode()
    assert compact_json_bytes({"b": 1, "a": 2}) == b'{"b":1,"a":2}'


def test_response_headers_are_lower_cased_and_looked_up_ignoring_case() -> None:
    response = Response(200, (("Content-Type", "application/json"), ("Retry-After", "3")), b"{}")
    assert response.headers == (("content-type", "application/json"), ("retry-after", "3"))
    assert response.header("RETRY-AFTER") == "3"
    assert response.header("x-missing") is None
    assert response.origin == "live"
