"""SX2-09 and SX2-12: replay of a sealed record on synthetic input, with refusals (acceptance tests C08 to C12 and C16)."""
from __future__ import annotations

from datetime import date

import pytest
from genoarch_dag import KeyedHasher
from genoarch_replay import (
    FOOTER,
    PolicyResolution,
    ReplayGate,
    ReplayQuota,
    ReplayRequest,
    ReplayRequestError,
    render,
)
from genoarch_replay.synthetic import SYNTHETIC_ACCOUNT_KEY, RefusingTransport, build_registry, run_synthetic, synthetic_pins
from genoarch_resources.errors import NoSnapshotError, OfflineMissError

from ._helpers import load_json, resealed, sealed_run, stage_of

DAY = "2026-12-25"
POLICY_REF = "sha256:" + "a" * 64


def asked(sealed, origin="synthetic", **kw):
    return ReplayRequest(sealed["seal"]["record_hash"], origin, **kw)


def make_gate(run, *, reverse=False, transport=None, **kw):
    return ReplayGate(build_registry(reverse_sum=reverse, transport=transport or RefusingTransport()), run.blobs, **kw)


def go(gate, sealed, run, request=None, account="acct-syn-1", day=DAY):
    return gate.replay(sealed, request or asked(sealed), account=account, day=day, case_inputs=run.case_inputs)


def by_stage(result):
    return {r.stage: r for r in result.stages}


def test_c08_each_stage_is_classified_by_its_determinism_class_and_no_service_is_called():
    run, sealed, _ = sealed_run()
    transport = RefusingTransport()
    result = go(make_gate(run, reverse=True, transport=transport), sealed, run)
    rows = by_stage(result)
    assert {k: v.outcome for k, v in rows.items()} == {
        "toy_exact_hash": "identical", "toy_pinned_lookup": "cannot_replay", "toy_seeded_pick": "identical",
        "toy_float_sum": "within_tolerance", "toy_stored_lookup": "stored_output_reread"}
    floats = rows["toy_float_sum"]
    assert floats.bound == {"rel": 1e-12} and 0 < floats.max_rel_diff <= 1e-12  # the order of the sum changed the last digits only
    assert result.outputs_comparable and not result.determinism_check_only and result.stages_started == 3 and result.credits_charged == 0
    assert result.footer == FOOTER == "Reproduced is not valid: a match shows the run can be repeated, not that its result is right."
    assert transport.attempts == 0  # the stored-output stage was re-read, never fetched
    assert result.audit_event.to_dict() == {"action": "replay.start", "detail": {"n": "5"}, "outcome": "allowed"}


def test_c08_the_same_registry_reproduces_the_float_stage_exactly():
    run, sealed, _ = sealed_run()
    rows = by_stage(go(make_gate(run), sealed, run))
    assert rows["toy_float_sum"].outcome == "identical" and rows["toy_float_sum"].max_rel_diff == 0.0


def test_c08_a_stage_on_a_retired_pin_cannot_replay_and_says_what_to_supply():
    run, sealed, _ = sealed_run()
    row = by_stage(go(make_gate(run), sealed, run))["toy_pinned_lookup"]
    pin = next(p for p in sealed["resource_pins"] if p["resource"] == "synth_archive_old")
    assert row.outcome == "cannot_replay" and row.code == "REPLAY_IMPOSSIBLE"
    assert row.detail == render("REPLAY_IMPOSSIBLE", resource="synth_archive_old", release="v2019-01-01", prefix=pin["sha256"][:12])
    assert row.detail.startswith("This stored run cannot be re-run exactly.") and "The stored result is unchanged." in row.detail
    kept = sealed_run(pins=synthetic_pins(archive_retained=True))
    assert by_stage(go(make_gate(kept[0]), kept[1], kept[0]))["toy_pinned_lookup"].outcome == "identical"


def test_c08_a_changed_stored_hash_is_reported_as_differs_not_hidden():
    run, sealed, _ = sealed_run()
    forged = resealed(sealed, lambda r: stage_of(r, "toy_exact_hash").update(output_hash="0" * 64))
    rows = by_stage(go(make_gate(run), forged, run))
    assert rows["toy_exact_hash"].outcome == "differs" and rows["toy_seeded_pick"].outcome == "identical" and rows["toy_exact_hash"].detail


def test_c09_a_case_derived_run_is_refused_with_the_stated_message_and_nothing_starts():
    run, sealed, _ = sealed_run(input_class="case_derived")
    gate = make_gate(run)
    result = go(gate, sealed, run, asked(sealed, "synthetic"))
    assert result.refused.code == "REPLAY_CASE_UNAVAILABLE"
    assert result.refused.message == "This run used a case you do not have. Verify the record, or replay on a public or synthetic input."
    assert (result.stages, result.stages_started, result.credits_charged, result.outputs_comparable) == ((), 0, 0, False) and result.footer == FOOTER
    assert result.audit_event.to_dict() == {"action": "replay.start", "detail": {"code": "REPLAY_CASE_UNAVAILABLE"}, "outcome": "denied"}
    assert gate.quota.used("acct-syn-1", DAY) == 0  # a refusal uses none of the day's replays
    assert go(gate, sealed, run, asked(sealed, "public")).refused.code == "REPLAY_CASE_UNAVAILABLE"


def test_c10_a_substitute_input_examines_run_to_run_determinism_only_and_never_claims_reproduction():
    run, sealed, _ = sealed_run(input_class="case_derived")
    stable = {"toy_exact_hash": "a", "toy_pinned_lookup": "b", "toy_seeded_pick": "c", "toy_float_sum": "d", "toy_stored_lookup": "e"}
    calls = []

    def runner():
        calls.append(1)
        return dict(stable)
    result = go(make_gate(run, substitute_runner=runner), sealed, run, asked(sealed, "substitute"))
    assert result.refused is None and result.determinism_check_only and not result.outputs_comparable and len(calls) == 2
    assert {r.outcome for r in result.stages} == {"not_comparable_input_differs"} and {r.run_to_run for r in result.stages} == {"identical"}
    assert result.footer == FOOTER and result.stages_started == 5 and "substitute" in result.stages[0].detail

    flip = iter(range(100))
    wobbly = go(make_gate(run, substitute_runner=lambda: {**stable, "toy_float_sum": str(next(flip))}), sealed, run, asked(sealed, "substitute"))
    assert {r.stage: r.run_to_run for r in wobbly.stages}["toy_float_sum"] == "differs"

    partial = go(make_gate(run, substitute_runner=lambda: {"toy_exact_hash": "a"}), sealed, run, asked(sealed, "substitute"))
    assert {r.stage: r.run_to_run for r in partial.stages} == {
        "toy_exact_hash": "identical", "toy_pinned_lookup": "not_examined", "toy_seeded_pick": "not_examined",
        "toy_float_sum": "not_examined", "toy_stored_lookup": "not_examined"}

    unexamined = go(make_gate(run), sealed, run, asked(sealed, "substitute"))
    assert unexamined.stages_started == 0 and {r.run_to_run for r in unexamined.stages} == {"not_examined"} and unexamined.determinism_check_only


def test_c11_an_f5_refusal_for_another_policy_passes_through_unchanged_and_uses_no_replay():
    run, sealed, _ = sealed_run()
    error = NoSnapshotError("synth_release_db", date(2026, 1, 1), "on_or_before", date(2026, 11, 30))

    def refuse(ref):
        raise error
    gate = make_gate(run, policy_resolver=refuse)
    result = go(gate, sealed, run, asked(sealed, policy_ref=POLICY_REF))
    assert result.refused.code == "ASOF_NO_SNAPSHOT" and result.refused.message == str(error) and result.stages == () and result.stages_started == 0
    assert "nothing was substituted" in result.refused.message and gate.quota.used("acct-syn-1", DAY) == 0

    def offline(ref):
        raise OfflineMissError("ab" * 32, "synth_release_db")
    other = go(make_gate(run, policy_resolver=offline), sealed, run, asked(sealed, policy_ref=POLICY_REF))
    assert other.refused.code == "REPLAY_IMPOSSIBLE" and other.refused.message.startswith("REPLAY_IMPOSSIBLE: no verified copy of synth_release_db")

    def broken(ref):
        raise RuntimeError("a bug in the resolver, with no code")
    with pytest.raises(RuntimeError):
        go(make_gate(run, policy_resolver=broken), sealed, run, asked(sealed, policy_ref=POLICY_REF))


def test_c11_another_policy_with_the_same_date_lists_the_pin_differences_first_and_replays_on_the_record():
    run, sealed, _ = sealed_run()
    resolution = PolicyResolution("2026-12-01", {"synth_release_db": "v2026-12-15", "synth_archive_old": "v2019-01-01"})
    result = go(make_gate(run, policy_resolver=lambda ref: resolution), sealed, run, asked(sealed, policy_ref=POLICY_REF))
    assert result.pin_changes == ({"kind": "pin", "resource": "synth_release_db", "from": "v2026-11-30", "to": "v2026-12-15"},)
    assert result.to_dict()["pin_changes"][0]["resource"] == "synth_release_db" and result.refused is None and result.outputs_comparable


def test_c11_another_as_of_date_is_a_new_run_through_the_callers_rerun_and_is_compared_by_output_hash():
    run, sealed, _ = sealed_run()
    seen = []

    def rerun(record, resolution):
        seen.append(resolution.asof)
        return run_synthetic(asof=resolution.asof, pins=synthetic_pins(release="v2026-10-30")).record
    resolution = PolicyResolution("2026-11-01", {"synth_release_db": "v2026-10-30", "synth_archive_old": "v2019-01-01"})
    result = go(make_gate(run, policy_resolver=lambda ref: resolution, rerun=rerun), sealed, run, asked(sealed, policy_ref=POLICY_REF))
    rows = by_stage(result)
    assert seen == ["2026-11-01"] and rows["toy_exact_hash"].outcome == "differs" and rows["toy_stored_lookup"].outcome == "identical"
    assert result.pin_changes[0]["to"] == "v2026-10-30" and result.stages_started == 5 and result.credits_charged == 0


def test_c11_another_as_of_date_without_a_rerun_is_a_caller_error_and_uses_no_replay():
    run, sealed, _ = sealed_run()
    gate = make_gate(run, policy_resolver=lambda ref: PolicyResolution("2026-11-01", {}))
    with pytest.raises(ReplayRequestError, match="rerun"):
        go(gate, sealed, run, asked(sealed, policy_ref=POLICY_REF))
    assert gate.quota.used("acct-syn-1", DAY) == 0
    with pytest.raises(ReplayRequestError, match="policy resolver"):
        go(make_gate(run), sealed, run, asked(sealed, policy_ref=POLICY_REF))


def test_c11_a_stage_that_gives_no_output_under_the_other_policy_cannot_be_replayed():
    run, sealed, _ = sealed_run()

    def rerun(record, resolution):
        fresh = run_synthetic(asof=resolution.asof).record
        stage_of(fresh, "toy_float_sum").update(status="DENIED", output_hash=None, denial={"code": "GOV_SYNTHETIC"})
        fresh["stage_runs"] = [s for s in fresh["stage_runs"] if s["stage"] != "toy_stored_lookup"]
        return fresh
    gate = make_gate(run, policy_resolver=lambda ref: PolicyResolution("2026-11-01", {}), rerun=rerun)
    rows = by_stage(go(gate, sealed, run, asked(sealed, policy_ref=POLICY_REF)))
    assert (rows["toy_float_sum"].outcome, rows["toy_float_sum"].code) == ("cannot_replay", "GOV_SYNTHETIC")
    assert rows["toy_stored_lookup"].outcome == "cannot_replay" and rows["toy_stored_lookup"].code is None


def test_c16_the_sixth_replay_of_a_day_is_refused_with_its_text_and_other_days_and_accounts_are_separate():
    run, sealed, _ = sealed_run()
    gate = make_gate(run)
    assert [go(gate, sealed, run).refused for _ in range(5)] == [None] * 5
    sixth = go(gate, sealed, run)
    assert sixth.refused.code == "REPLAY_QUOTA" and sixth.refused.message == "Replay limit reached for today (5 per day). Try again after 00:00 UTC."
    assert sixth.stages_started == 0 and sixth.credits_charged == 0 and gate.quota.used("acct-syn-1", DAY) == 5
    assert go(gate, sealed, run, day="2026-12-26").refused is None and go(gate, sealed, run, account="acct-syn-2").refused is None
    fixture = load_json("messages.synthetic.json")["templates"]["REPLAY_QUOTA"]
    assert fixture.replace("{limit}", "5").replace("{reset}", "00:00 UTC") == sixth.refused.message


def test_the_replay_quota_checks_without_using_and_validates_its_limit():
    quota = ReplayQuota(2)
    assert quota.check("a", DAY) is None and quota.used("a", DAY) == 0
    assert quota.take("a", DAY) is None and quota.take("a", DAY) is None
    assert quota.check("a", DAY).code == "REPLAY_QUOTA" and quota.take("a", DAY).code == "REPLAY_QUOTA" and quota.used("a", DAY) == 2
    for bad in (0, -1, True):
        with pytest.raises(ValueError):
            ReplayQuota(bad)


def test_a_request_must_name_this_record_and_a_known_origin():
    run, sealed, _ = sealed_run()
    gate = make_gate(run)
    with pytest.raises(ReplayRequestError, match="another record"):
        go(gate, sealed, run, ReplayRequest("f" * 64, "synthetic"))
    with pytest.raises(ReplayRequestError, match="input_origin"):
        go(gate, sealed, run, asked(sealed, "my_own_case"))
    with pytest.raises(ReplayRequestError, match="seal"):
        gate.replay(run.record, asked(sealed), account="acct-syn-1", day=DAY)  # an unsealed record cannot be replayed through the gate
    assert gate.quota.used("acct-syn-1", DAY) == 0


def test_a_keyed_run_cannot_be_recomputed_without_the_key_and_replays_with_it():
    run, sealed, _ = sealed_run(key=SYNTHETIC_ACCOUNT_KEY)
    keyless = go(make_gate(run), sealed, run)
    assert {r.outcome for r in keyless.stages} == {"not_comparable_input_differs"} and not keyless.outputs_comparable
    assert all("account key" in r.detail for r in keyless.stages)
    keyed = go(make_gate(run, hasher=KeyedHasher(SYNTHETIC_ACCOUNT_KEY)), sealed, run)
    assert by_stage(keyed)["toy_exact_hash"].outcome == "identical" and keyed.outputs_comparable


def test_replay_results_are_plain_data_and_carry_no_case_reference():
    run, sealed, _ = sealed_run()
    data = go(make_gate(run), sealed, run).to_dict()
    assert sorted(data) == ["credits_charged", "determinism_check_only", "footer", "outputs_comparable", "stages", "stages_started"]
    assert "SYN-0001" not in repr(data) and "refused" not in data
