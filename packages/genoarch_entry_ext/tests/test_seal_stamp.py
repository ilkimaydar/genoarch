"""SX2-06 / SX2-D1: the policy stamp on the run seal and one run.start per child."""

import copy

import pytest
from genoarch_entry_ext import seal_stamp as S
from genoarch_entry_ext.registry import UnifiedAuditLog
from genoarch_replay import compute_record_hash
from genoarch_replay.synthetic import run_synthetic
from genoarch_runpolicy import parse_policy, record_addendum, settings_tried

from ._data import AT

POLICY = parse_policy({"policy_name": "Baseline", "alpha": "0.10"})
ADD = record_addendum(POLICY, tried_version=1, tried_case=2)


def base():
    return run_synthetic().record


def test_a_stamped_seal_passes_and_carries_the_policy_and_the_counters():
    sealed = S.seal_stamped(base(), ADD, input_class="synthetic")
    assert S.check_stamp(sealed) == [] and sealed["settings_tried"] == {"version": 1, "case": 2} and sealed["policy_hash"] == POLICY.policy_hash
    assert sealed["seal"]["record_hash"] == compute_record_hash(sealed)
    assert S.labels() == ["DEFAULT_ASSUMED SX2-D1(b)"]


def test_a_changed_counter_is_caught_by_the_stamp_even_while_the_record_hash_may_not_move():
    sealed = S.seal_stamped(base(), ADD, input_class="synthetic")
    forged = copy.deepcopy(sealed)
    forged["settings_tried"]["version"] = 0  # a researcher hides the second setting
    assert "stamp_digest_mismatch" in S.check_stamp(forged)
    # whether the shipped record hash covers the stamp is reported, not assumed (PATCH_NOTES: proposed change in genoarch_replay)
    assert isinstance(S.record_hash_covers_stamp(sealed), bool)
    if not S.record_hash_covers_stamp(sealed):
        assert compute_record_hash(forged) == sealed["seal"]["record_hash"]


def test_a_missing_stamp_or_block_and_a_wrong_policy_hash_are_named():
    record = base()
    assert S.check_stamp(record) == ["stamp_missing"]
    sealed = S.seal_stamped(record, ADD, input_class="synthetic")
    no_block = {k: v for k, v in sealed.items() if k != S.STAMP_BLOCK}
    assert S.check_stamp(no_block) == ["stamp_block_missing"]
    other = copy.deepcopy(sealed)
    other["request"]["profile_hash"] = "f" * 64
    assert "policy_hash_not_profile_hash" in S.check_stamp(other)


def test_the_stamp_is_never_overwritten_and_the_counters_are_integers():
    sealed = S.seal_stamped(base(), ADD, input_class="synthetic")
    with pytest.raises(ValueError):
        S.seal_stamped(sealed, ADD, input_class="synthetic")
    bad = dict(ADD, settings_tried={"version": True, "case": 2})
    with pytest.raises(ValueError):
        S.seal_stamped(base(), bad, input_class="synthetic")
    mismatched = base()
    mismatched["request"] = dict(mismatched["request"], profile_hash="e" * 64)
    with pytest.raises(ValueError):
        S.seal_stamped(mismatched, ADD, input_class="synthetic")


def test_another_counter_changes_the_stamp_digest():
    other = record_addendum(POLICY, tried_version=2, tried_case=2)
    assert S.stamp_digest(ADD) != S.stamp_digest(other)


def test_one_run_start_row_per_child_and_a_retry_adds_none():
    log = UnifiedAuditLog()
    once = S.RunStartOnce(log)
    kw = dict(at=AT, case_id="case_synth0001", tier="lab", spec="spec_synth_v1")
    assert once.start("child_1", POLICY, **kw) is True
    assert once.start("child_1", POLICY, **kw) is False  # the retry (same attempt group)
    other = parse_policy({"policy_name": "Other", "alpha": "0.20"})
    assert once.start("child_2", other, **kw) is True
    assert len(log.rows) == 2 and settings_tried(log.rows, "case_synth0001") == 2 and log.verify() == []
