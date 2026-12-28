"""Store classes C0 to C5 (SF2 section 4.3), the S02 mapping, and the policy text golden."""

from __future__ import annotations

import pytest
from genoarch_governance_ext import (
    DEFAULT_SETTINGS,
    S02_MAPPING,
    SYNTHETIC_NOTICE,
    all_store_classes,
    check_store,
    classify,
    policy_markdown,
    store_class_for_s02,
    store_class_policy,
)

from tests._helpers import FIXTURES, read


def test_six_classes_in_order():
    assert [p.store_class for p in all_store_classes()] == ["C0", "C1", "C2", "C3", "C4", "C5"]
    assert store_class_policy("C2").keep_days == 30 and store_class_policy("C4").keep_days == 1095


def test_unknown_class_is_a_key_error():
    with pytest.raises(KeyError):
        store_class_policy("C9")


def test_s02_mapping_marks_what_the_spec_names_and_what_is_a_reading():
    status = {m.s02_class: m.status for m in S02_MAPPING}
    assert status == {"D0": "SPEC_NAMED", "D1": "SPEC_NAMED", "D2": "READING_UNVERIFIED", "D3": "READING_UNVERIFIED"}
    assert [store_class_for_s02(d) for d in ("D0", "D1", "D2", "D3")] == ["C0", "C1", "C2", "C3"]
    with pytest.raises(KeyError):
        store_class_for_s02("D4")


def test_unclassified_kind_is_never_stored():
    with pytest.raises(KeyError):
        classify("mystery")
    decision = check_store("mystery", "server")
    assert not decision.allowed and decision.code == "not_permitted"


@pytest.mark.parametrize(
    ("kind", "where", "allowed"),
    [
        ("raw_upload", "server", False),
        ("raw_upload", "sandbox_memory", True),
        ("filename", "server", False),
        ("variant", "server", False),
        ("variant", "browser_memory", True),
        ("variant", "local_bundle", True),
        ("casespec", "server", True),
        ("api_cache_entry", "server", True),
        ("audit_event", "server", True),
        ("application_log", "server", True),
        ("casespec", "somewhere", False),
    ],
)
def test_check_store_matrix(kind, where, allowed):
    assert check_store(kind, where).allowed is allowed


def test_a_longer_ttl_than_the_class_keeps_is_refused():
    assert check_store("casespec", "server", ttl_days=30).allowed
    assert not check_store("casespec", "server", ttl_days=31).allowed
    assert not check_store("casespec", "server", ttl_days=-1).allowed
    assert not check_store("casespec", "server", ttl_days=True).allowed  # type: ignore[arg-type]


def test_controlled_access_keeps_nothing_on_the_server_by_default():
    assert not check_store("casespec", "server", controlled_access=True).allowed
    assert check_store("casespec", "server", controlled_access=True, settings=DEFAULT_SETTINGS.with_changes(controlled_access="host_with_attestation")).allowed
    assert not check_store("casespec", "server", controlled_access="yes").allowed  # type: ignore[arg-type]


def test_policy_text_matches_golden_byte_for_byte():
    expected = read(FIXTURES / "policy_default.expected.md")
    assert expected.startswith(SYNTHETIC_NOTICE + "\n")
    assert expected == SYNTHETIC_NOTICE + "\n\n" + policy_markdown()
