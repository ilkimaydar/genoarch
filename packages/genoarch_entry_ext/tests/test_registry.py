"""SX1-01 / TH25: the merged audit registry, its mapping table (one test per row) and the unified log."""

import pytest
from genoarch_entry import audit as entry_audit
from genoarch_entry.audit import AuditRowRefused
from genoarch_entry_ext.registry import (
    CONFLICTS,
    REPLAY_KEYS,
    UnifiedAuditLog,
    check_mapping_table,
    mapping_table,
    unified_registry,
)
from genoarch_replay import make_event
from genoarch_runpolicy import audit as runpolicy_audit
from genoarch_runpolicy import review_state, settings_tried

AT = "2026-12-25T10:00:00Z"
ROWS = mapping_table()


def test_the_merged_registry_has_41_actions():
    reg = unified_registry()
    assert len(reg) == 41
    assert len(entry_audit.registry()) == 33 and len(runpolicy_audit.registry()) == 34
    assert set(entry_audit.registry()) <= set(reg) and set(runpolicy_audit.registry()) <= set(reg)


def test_the_mapping_table_has_one_row_per_action_and_holds():
    assert [r.action for r in ROWS] == sorted(unified_registry())
    assert check_mapping_table() == []


@pytest.mark.parametrize("row", ROWS, ids=[r.action for r in ROWS])
def test_each_row_of_the_mapping_table(row):
    reg = unified_registry()
    assert reg[row.action] == (row.cls, frozenset(row.detail_keys))
    assert row.defined_in and row.chain_event_kind is None  # audit actions stay outside the provenance chain (TH25 option a)
    log = UnifiedAuditLog()
    detail = {k: "tok" for k in row.detail_keys}
    seq = log.append(row.action, at=AT, **detail)
    assert seq == 1 and log.verify() == []
    with pytest.raises(AuditRowRefused):
        log.append(row.action, at=AT, **dict(detail, not_a_registered_key="x"))


def test_the_one_class_conflict_is_listed_and_resolved_to_guard():
    assert entry_audit.registry()["scope_guard.reinstate"][0] == "admin"
    assert runpolicy_audit.registry()["scope_guard.reinstate"][0] == "guard"
    assert unified_registry()["scope_guard.reinstate"][0] == "guard"
    assert [c["action"] for c in CONFLICTS] == ["scope_guard.reinstate"]
    for action in set(entry_audit.registry()) & set(runpolicy_audit.registry()):
        if action != "scope_guard.reinstate":
            assert entry_audit.registry()[action] == runpolicy_audit.registry()[action]


def test_the_seven_replay_actions_are_registered_with_their_keys():
    reg = unified_registry()
    for action, keys in REPLAY_KEYS.items():
        assert reg[action][1] == keys
    assert set(REPLAY_KEYS) == {"cohort.create", "cohort.resume", "cohort.cancel", "record.verify", "replay.start", "usage.export", "advisory.publish"}


def test_free_text_and_unknown_actions_are_refused_and_nothing_is_written():
    log = UnifiedAuditLog()
    with pytest.raises(AuditRowRefused):
        log.append("not.an.action", at=AT)
    with pytest.raises(AuditRowRefused):
        log.append("lint.refuse", at=AT, stage="S01", rule="R-DOSE-UNIT", target="a sentence with spaces", library="lib")
    with pytest.raises(ValueError):
        log.append("audit.read", at="yesterday", scope="x")
    assert log.rows == ()


def test_a_replay_event_and_foreign_rows_join_one_verified_chain():
    log = UnifiedAuditLog()
    log.append_event(make_event("cohort.create", "allowed", n=50, tier="lab"), at=AT, actor_type="user")
    foreign = runpolicy_audit.AuditLog()
    foreign.append("lint.refuse", at=AT, stage="S01", rule="R-DIRECTIVE", target="out", library="guard-lib-0.1")
    assert log.adopt(foreign.rows) == (2,)
    assert [r["action"] for r in log.rows] == ["cohort.create", "lint.refuse"]
    assert log.verify() == []
    tampered = [dict(r) for r in log.rows]
    tampered[0]["outcome"] = "denied"
    assert entry_audit.verify_rows(tampered) != []


def test_runpolicy_functions_read_unified_rows():
    log = UnifiedAuditLog()
    for hour in (1, 2, 3):
        log.append("scope_guard.deny", at="2026-12-25T0%d:00:00Z" % hour, stage="S11", rule="R-1", target="out", library="lib")
    assert review_state(log.rows, "2026-12-25T10:00:00Z")["review_required"] is True
    log.append("run.start", at=AT, case_id="case_synth0001", tier="lab", policy="p1", spec="s1")
    log.append("run.start", at=AT, case_id="case_synth0001", tier="lab", policy="p1", spec="s1")
    log.append("run.start", at=AT, case_id="case_synth0001", tier="lab", policy="p2", spec="s1")
    assert settings_tried(log.rows, "case_synth0001") == 2
