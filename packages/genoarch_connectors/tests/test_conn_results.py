"""The result envelope, timestamps, content hashes, the licence-text mapping and the adapter policy record."""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, timezone

import pytest
from conn_helpers import GOLDEN_DIR, RETRIEVED_AT
from genoarch_connectors.policy import EGRESS_LEVELS, LICENCE_CLASSES, AdapterPolicy
from genoarch_connectors.results import ConnectorResult, content_hash, format_timestamp, licence_class_for_text
from genoarch_connectors.wire import sha256_hex

ENVELOPE_FIELDS = {
    "source",
    "endpoint",
    "retrieved_at",
    "query",
    "terms_note",
    "licence_note",
    "licence_class",
    "content_hash",
    "request_key",
    "origin",
    "returned_count",
    "total_count",
    "truncated",
    "release",
    "licence_taint",
}


def test_timestamps_are_utc_with_whole_seconds_and_a_z_suffix() -> None:
    assert format_timestamp(datetime(2026, 12, 23, 12, 0, 0, 999999, tzinfo=timezone.utc)) == "2026-12-23T12:00:00Z"


def test_timestamps_from_other_offsets_are_converted_to_utc() -> None:
    eastern = timezone(timedelta(hours=-5))
    assert format_timestamp(datetime(2026, 12, 23, 7, 30, 15, tzinfo=eastern)) == "2026-12-23T12:30:15Z"


def test_a_clock_without_a_timezone_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone"):
        format_timestamp(datetime(2026, 12, 23, 12, 0, 0))


def test_content_hash_is_sha256_of_the_exact_bytes() -> None:
    assert content_hash(b"abc") == "sha256:" + sha256_hex(b"abc")
    assert content_hash(b"abc") != content_hash(b"abc ")
    assert content_hash(b"") == "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("CC0 1.0", "A"),
        ("cc0", "A"),
        ("Public Domain", "A"),
        ("cc by", "B"),
        ("CC-BY 4.0", "B"),
        ("cc by 4.0", "B"),
        ("cc by-sa", "C"),
        ("CC BY-SA 3.0", "C"),
        ("cc by-nc", "D"),
        ("cc by-nd", "D"),
        ("cc by-nc-sa", "D"),
        ("CC BY-NC-ND 4.0", "D"),
        ("all rights reserved", "D"),
        ("some other licence", "D"),
        ("", "D"),
        ("   ", "D"),
        (None, "D"),
    ],
)
def test_licence_text_maps_to_an_a10_class_and_fails_closed_to_d(text: str | None, expected: str) -> None:
    assert licence_class_for_text(text) == expected


def test_connector_results_are_frozen_and_keyword_only() -> None:
    values = {name: None for name in ENVELOPE_FIELDS}
    result = ConnectorResult(**{**values, "returned_count": 0})
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.source = "x"  # type: ignore[misc]
    with pytest.raises(TypeError):
        ConnectorResult("positional")  # type: ignore[misc]


def test_the_envelope_has_exactly_the_documented_fields() -> None:
    assert {f.name for f in dataclasses.fields(ConnectorResult)} == ENVELOPE_FIELDS


def test_every_golden_result_carries_the_full_envelope_with_a_fixed_timestamp() -> None:
    checked = 0
    for path in sorted(GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "raises" in data:
            continue
        assert ENVELOPE_FIELDS <= set(data), path.name
        assert data["retrieved_at"] == RETRIEVED_AT
        assert data["terms_note"] and data["licence_note"] and data["query"] is not None
        assert data["licence_class"] in LICENCE_CLASSES
        assert data["origin"].startswith("replay:")
        assert data["request_key"].startswith("rk1:") and data["content_hash"].startswith("sha256:")
        checked += 1
    assert checked >= 19


def test_only_share_alike_sources_carry_a_licence_taint() -> None:
    tainted = {}
    for path in sorted(GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "raises" not in data:
            tainted[path.stem] = data["licence_taint"]
    assert {name for name, taint in tainted.items() if taint} == {name for name in tainted if name.startswith("chembl_")}
    assert {t for t in tainted.values() if t} == {"CC-BY-SA-3.0"}


def policy_args(**overrides):
    args = {
        "source": "S",
        "host": "h.example.test",
        "base_url": "https://h.example.test/",
        "min_interval_s": 1.0,
        "rate_limit_note": "r",
        "terms_note": "t",
        "licence_note": "l",
        "licence_class": "B",
        "egress_level": "E1",
        "egress_note": "e",
        "auth_note": "a",
        "plan_sections": ("A4 2.9",),
        "unverified": (),
    }
    args.update(overrides)
    return args


def test_a_policy_accepts_valid_values_and_is_frozen() -> None:
    policy = AdapterPolicy(**policy_args())
    assert policy.licence_taint is None
    with pytest.raises(dataclasses.FrozenInstanceError):
        policy.source = "x"  # type: ignore[misc]


@pytest.mark.parametrize(
    "overrides",
    [{"licence_class": "E"}, {"licence_class": "b"}, {"egress_level": "E4"}, {"egress_level": "e1"}, {"plan_sections": ()}],
    ids=["class E", "class lower case", "level E4", "level lower case", "no plan sections"],
)
def test_a_policy_with_a_bad_class_level_or_no_source_is_refused(overrides: dict) -> None:
    with pytest.raises(ValueError):
        AdapterPolicy(**policy_args(**overrides))


def test_the_class_and_level_vocabularies() -> None:
    assert LICENCE_CLASSES == ("A", "B", "C", "D")
    assert EGRESS_LEVELS == ("E0", "E1", "E2", "E3")
