"""Audit chain and wrapper rules (SF2 section 2 and 4.2): shape, chain, tamper findings, no row no action, deny by default."""

from __future__ import annotations

import copy
import hashlib

import pytest
from genoarch_governance_ext import (
    ACTION_CLASSES,
    ACTION_REGISTRY,
    CODES,
    GENESIS,
    MESSAGES,
    AuditChain,
    AuditRefused,
    AuditUnavailable,
    AuditWrapper,
    ObjectRef,
    Principal,
    RouteInventory,
    RouteSpec,
    UnknownRoute,
    canonical_row,
    counter_request_ids,
    message_for,
    reference_authorise,
    row_hash,
    verify_rows,
)

from tests._helpers import NOW


def make_chain() -> AuditChain:
    return AuditChain(lambda: NOW)


def put(chain: AuditChain, action: str = "case.view", **detail: str) -> int:
    return chain.append(actor_type="user", actor_id="usr_synth00001", action=action, object_type="case", object_id="case_synth00002", case_id="case_synth00002",
                        outcome="allowed", request_id="req-%d" % (len(chain) + 1), detail=detail)  # fmt: skip


def test_registry_has_28_actions_in_11_classes():
    assert len(ACTION_REGISTRY) == 28 and len(ACTION_CLASSES) == 11
    assert GENESIS == hashlib.sha256(b"udp-audit-genesis-v1").digest()


def test_messages_cover_every_code_and_say_no_more_than_the_code():
    assert set(MESSAGES) == set(CODES)
    assert message_for("no_export_right")
    assert message_for("not_a_code")  # the unknown code falls back to the generic text, never an empty string


def test_chain_appends_and_verifies():
    chain = make_chain()
    assert [put(chain), put(chain), put(chain)] == [1, 2, 3]
    assert chain.verify() == [] and chain.head[0] == 3


def test_row_hash_depends_on_previous_hash_and_content():
    rows = make_chain().rows() or [{"seq": 1}]
    row = {"seq": 1, "at": "x", "actor_type": "user", "actor_id": None, "action": "case.view", "object_type": "case", "object_id": None, "case_id": None,
           "outcome": "allowed", "request_id": "r", "detail": {}, "prev_hash": GENESIS.hex()}  # fmt: skip
    assert row_hash(GENESIS, row) != row_hash(b"\x01" * 32, row)
    assert row_hash(GENESIS, row) != row_hash(GENESIS, {**row, "outcome": "denied"})
    assert canonical_row(row) == canonical_row(dict(reversed(list(row.items()))))
    assert rows


@pytest.mark.parametrize(
    "change",
    [
        {"action": "no.such.action"},
        {"actor_type": "robot"},
        {"outcome": "maybe"},
        {"request_id": "has spaces and !"},
        {"object_type": "Has Capitals"},
        {"object_id": "x" * 200},
        {"actor_id": "a b"},
        {"detail": {"free_text": "x"}},
        {"detail": {"kind": "has spaces"}},
        {"detail": {"kind": 5}},
    ],
)
def test_malformed_rows_are_refused(change):
    chain = make_chain()
    base = dict(actor_type="user", actor_id="usr_synth00001", action="export.create", object_type="case", object_id="case_synth00002", case_id=None,
                outcome="allowed", request_id="req-1", detail={})  # fmt: skip
    with pytest.raises((AuditRefused, KeyError, ValueError)):
        chain.append(**{**base, **change})
    assert len(chain) == 0


def test_unavailable_chain_raises_and_writes_nothing():
    chain = make_chain()
    chain.available = False
    with pytest.raises(AuditUnavailable):
        put(chain)
    assert len(chain) == 0


@pytest.mark.parametrize(
    ("mutation", "check"),
    [
        ("edit", "content"),
        ("delete_middle", "sequence"),
        ("swap", "sequence"),
    ],
)
def test_tamper_is_found_where_it_happened(mutation, check):
    chain = make_chain()
    for _ in range(5):
        put(chain)
    rows = chain.rows()
    if mutation == "edit":
        rows[2] = {**rows[2], "outcome": "denied"}
    elif mutation == "delete_middle":
        del rows[2]
    else:
        rows[1], rows[2] = rows[2], rows[1]
    assert check in {f[1] for f in verify_rows(rows)}


def test_a_relinked_row_with_a_matching_row_hash_is_reported_as_a_link_finding():
    """SF2-5, VER19: row 3 is re-pointed at row 1 and its row_hash is recomputed over the new prev_hash, so the content check passes for it; only the
    link check can report it. Without this case, deleting the link comparison in `verify_rows` left every test green."""
    chain = make_chain()
    for _ in range(5):
        put(chain)
    rows = copy.deepcopy(chain.rows())
    rows[2]["prev_hash"] = rows[0]["row_hash"]
    rows[2]["row_hash"] = row_hash(bytes.fromhex(rows[2]["prev_hash"]), rows[2]).hex()
    found = {(f[0], f[1]) for f in verify_rows(rows)}
    assert (3, "link") in found
    assert (3, "content") not in found


def test_a_rewrite_with_recomputed_hashes_is_caught_only_by_an_anchor():
    chain = make_chain()
    for _ in range(6):
        put(chain)
    anchor = {"seq": chain.head[0], "head_hash": chain.head[1]}
    rows = copy.deepcopy(chain.rows())
    rows[1]["outcome"] = "denied"
    prev = bytes.fromhex(rows[0]["row_hash"])
    for index in range(1, len(rows)):
        rows[index]["prev_hash"] = prev.hex()
        rows[index]["row_hash"] = row_hash(prev, rows[index]).hex()
        prev = bytes.fromhex(rows[index]["row_hash"])
    assert verify_rows(rows) == []
    assert {f[1] for f in verify_rows(rows, [anchor])} == {"anchor"}
    assert {f[1] for f in verify_rows(rows[:3], [anchor])} == {"anchor"}  # a removed tail is caught by the anchor too


def route_set() -> RouteInventory:
    inventory = RouteInventory()
    inventory.register(RouteSpec("export_bundle", "export_bundle", "export.create", "export.denied", pass_audit_seq=True))
    inventory.register(RouteSpec("public_synthetic", "see_case_content", "case.view", "auth.denied", protected=False))
    return inventory


def test_wrapper_writes_one_row_before_the_action_and_passes_the_sequence():
    chain, seen = make_chain(), []
    wrapper = AuditWrapper(chain, reference_authorise("exporter"), route_set(), counter_request_ids())
    result = wrapper.call("export_bundle", Principal("usr_synth00001", aal=2), ObjectRef("case", "case_synth00002", "case_synth00002"),
                          lambda audit_seq: seen.append((audit_seq, len(chain))) or "manifest")  # fmt: skip
    assert result.allow and result.value == "manifest" and result.audit_seq == 1
    assert seen == [(1, 1)]  # the row already existed when the action ran
    assert chain.rows()[0]["action"] == "export.create"


def test_denied_call_writes_a_denial_row_and_does_not_run():
    chain, ran = make_chain(), []
    wrapper = AuditWrapper(chain, reference_authorise("viewer"), route_set(), counter_request_ids())
    result = wrapper.call(
        "export_bundle", Principal("usr_synth00001"), ObjectRef("case", "case_synth00002", "case_synth00002"), lambda audit_seq: ran.append(1)
    )
    assert not result.allow and result.code == "no_export_right" and not ran
    row = chain.rows()[0]
    assert row["action"] == "export.denied" and row["outcome"] == "denied" and row["detail"] == {"reason": "no_export_right"}


def test_protected_action_does_not_run_when_the_row_cannot_be_written():
    chain, ran = make_chain(), []
    chain.available = False
    wrapper = AuditWrapper(chain, reference_authorise("exporter"), route_set(), counter_request_ids())
    result = wrapper.call("export_bundle", Principal("usr_synth00001"), ObjectRef("case", "case_synth00002"), lambda audit_seq: ran.append(1))
    assert (result.allow, result.code, result.audit_seq) == (False, "audit_unavailable", None) and not ran


def test_public_route_continues_without_audit_but_says_so():
    chain = make_chain()
    chain.available = False
    wrapper = AuditWrapper(chain, reference_authorise("viewer"), route_set(), counter_request_ids())
    result = wrapper.call("public_synthetic", Principal("usr_synth00001"), ObjectRef("case", "case_synth00002"), lambda: "page")
    assert result.allow and result.audit_degraded and result.audit_seq is None


def test_an_authorise_error_is_a_denial_never_an_allow():
    chain, ran = make_chain(), []

    def broken(_principal, _action, _obj):
        raise RuntimeError("down")

    result = AuditWrapper(chain, broken, route_set(), counter_request_ids()).call(
        "export_bundle", Principal("usr_synth00001"), ObjectRef("case", "case_synth00002"), lambda audit_seq: ran.append(1))  # fmt: skip
    assert not result.allow and not ran and chain.rows()[0]["outcome"] == "error"


def test_an_unknown_authorise_code_is_a_denial():
    result = AuditWrapper(make_chain(), lambda *_: (True, "yes please"), route_set(), counter_request_ids()).call(
        "export_bundle", Principal("usr_synth00001"), ObjectRef("case", "case_synth00002"), lambda audit_seq: 1)  # fmt: skip
    assert not result.allow and result.code == "not_permitted"


def test_unknown_route_raises_and_the_inventory_lists_gaps():
    wrapper = AuditWrapper(make_chain(), reference_authorise("owner"), route_set(), counter_request_ids())
    with pytest.raises(UnknownRoute):
        wrapper.call("unlogged_route", Principal("usr_synth00001"), ObjectRef("case"), lambda: 1)
    assert route_set().gaps(["export_bundle", "unlogged_route", "other_route"]) == ["other_route", "unlogged_route"]
    assert route_set().route_ids() == ("export_bundle", "public_synthetic") or list(route_set().route_ids()) == ["export_bundle", "public_synthetic"]


def test_request_ids_are_deterministic():
    ids = counter_request_ids("x")
    assert [ids(), ids()] == ["x-1", "x-2"]
