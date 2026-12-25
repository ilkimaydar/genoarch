"""F1c and SX1-01: the audit registry with the SX1 additions, token-only rows, the hash chain and the fail-closed sink."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from genoarch_entry import AuditLog, AuditRowRefused, AuditUnavailable, MemorySink, UnavailableSink, registry, verify_rows
from genoarch_entry.audit import GENESIS_HASH, RUN_START_EXTRA_KEYS, SF2_ACTIONS, SX1_ADDITIONS

AT = "2026-12-23T12:00:00Z"


def _log_with_rows(n=3):
    log = AuditLog()
    batch = log.batch(AT)
    for i in range(n):
        batch.append("consent.event", actor_type="user", case_id="case_synth00002", object_id="ce_synth%02d" % i, kind="withdrawn", version=str(i + 4))
    log.commit(batch)
    return log


def test_the_registry_grows_from_28_names_and_11_classes_to_33_names_and_12_classes():
    reg = registry()
    assert len(SF2_ACTIONS) == 28 and len({v[0] for v in SF2_ACTIONS.values()}) == 11
    assert len(reg) == 33 and len({v[0] for v in reg.values()}) == 12
    assert set(SX1_ADDITIONS) == {"consent.event", "consent.propagate", "scope_guard.deny", "lint.refuse", "scope_guard.reinstate"}
    assert {"policy", "spec"} <= reg["run.start"][1] and RUN_START_EXTRA_KEYS == {"policy", "spec"} and "tier" in reg["run.start"][1]
    assert reg["consent.event"] == ("consent", frozenset({"kind", "version"}))
    assert reg["consent.propagate"][1] == frozenset({"kind", "artefact", "result"})


def test_the_registry_reproduces_the_sf2_draft_sql_when_the_specification_folder_is_available():
    spec_dir = os.environ.get("GENOARCH_SPEC_DIR")
    path = Path(spec_dir) / "SF2_examples" / "sf2_governance.draft.sql" if spec_dir else None
    if path is None or not path.exists():
        pytest.skip("GENOARCH_SPEC_DIR is not set: the SF2 draft SQL is not available to compare")
    text = path.read_text(encoding="utf-8")
    block = text[text.index("INSERT INTO gov.audit_action") : text.index("CREATE TABLE gov.audit_head")]
    rows = re.findall(r"\('([a-z_.]+)','([a-z_]+)','\{([a-z_,]*)\}'\)", block)
    found = {name: (cls, frozenset(k for k in keys.split(",") if k)) for name, cls, keys in rows}
    assert found == dict(SF2_ACTIONS)


@pytest.mark.parametrize(
    "call",
    [
        dict(action="consent.event", detail={"kind": "withdrawn", "version": "4", "note": "free text"}),
        dict(action="consent.event", detail={"kind": "withdrawn", "version": "has spaces in it"}),
        dict(action="consent.event", detail={"kind": "x" * 65, "version": "4"}),
        dict(action="consent.unknown", detail={"kind": "withdrawn"}),
        dict(action="consent.event", detail={"kind": "name" + chr(64) + "host", "version": "4"}),
        dict(action="consent.event", detail={"kind": "withdrawn", "version": 4}),
        dict(action="consent.event", detail={"kind": "", "version": "4"}),
        dict(action="consent.event", detail={"kind": "withdrawn", "version": "4"}, actor_type="admin"),
        dict(action="consent.event", detail={"kind": "withdrawn", "version": "4"}, outcome="maybe"),
        dict(action="consent.event", detail={"kind": "withdrawn", "version": "4"}, object_id="free text here"),
    ],
)
def test_a_row_with_free_text_a_long_or_empty_value_an_address_or_an_unregistered_name_is_refused(call):
    log = AuditLog()
    batch = log.batch(AT)
    detail = call.pop("detail")
    with pytest.raises(AuditRowRefused) as info:
        batch.append(call.pop("action"), actor_type=call.pop("actor_type", "user"), **call, **detail)
    assert "name" + chr(64) not in str(info.value)  # the message never repeats the value
    assert log.rows == () and batch.rows == []


def test_rows_chain_from_the_genesis_hash_and_verify():
    log = _log_with_rows(3)
    assert [r["seq"] for r in log.rows] == [1, 2, 3]
    assert log.rows[0]["prev_hash"] == GENESIS_HASH and log.rows[1]["prev_hash"] == log.rows[0]["row_hash"] and log.head_hash == log.rows[2]["row_hash"]
    assert verify_rows(log.rows) == []


def test_a_second_batch_continues_the_sequence_and_the_chain():
    log = _log_with_rows(2)
    batch = log.batch(AT)
    assert batch.append("auth.denied", actor_type="user", outcome="denied", reason="needs_mfa") == 3
    log.commit(batch)
    assert [r["seq"] for r in log.rows] == [1, 2, 3] and verify_rows(log.rows) == []


def test_tampering_with_a_row_a_link_or_the_order_is_found():
    rows = [dict(r) for r in _log_with_rows(3).rows]
    edited = [dict(r) for r in rows]
    edited[1] = dict(edited[1], outcome="denied")
    assert "bad_hash:1" in verify_rows(edited)
    removed = [rows[0], rows[2]]
    assert any(p.startswith("bad_seq") for p in verify_rows(removed)) and any(p.startswith("bad_link") for p in verify_rows(removed))
    assert verify_rows([rows[1], rows[0], rows[2]])


def test_a_sink_that_is_down_leaves_the_log_unchanged_and_raises_unavailable():
    log = AuditLog(UnavailableSink())
    batch = log.batch(AT)
    batch.append("auth.denied", actor_type="user", outcome="denied", reason="needs_mfa")
    with pytest.raises(AuditUnavailable):
        log.commit(batch)
    assert log.rows == () and log.head_hash == GENESIS_HASH


def test_any_failure_inside_a_sink_is_reported_as_unavailable():
    class Broken:
        def write(self, rows):
            raise OSError("disk")

    log = AuditLog(Broken())
    batch = log.batch(AT)
    batch.append("auth.denied", actor_type="user", outcome="denied", reason="x")
    with pytest.raises(AuditUnavailable):
        log.commit(batch)
    assert log.rows == ()


def test_the_memory_sink_receives_the_chained_rows():
    sink = MemorySink()
    log = AuditLog(sink)
    batch = log.batch(AT)
    batch.append("auth.denied", actor_type="worker", outcome="denied", reason="needs_human_session")
    log.commit(batch)
    assert len(sink.rows) == 1 and sink.rows[0]["row_hash"] == log.head_hash
