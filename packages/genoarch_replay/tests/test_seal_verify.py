"""SX2-06, SX2-07 and SX2-08: sealing a run, verifying it without the case, the register and the advisory (acceptance tests C01 to C07)."""
from __future__ import annotations

import copy

import pytest
from genoarch_replay import (
    LookupLimitReached,
    RegisterUnreachable,
    SealError,
    SealRegister,
    compute_record_hash,
    compute_stage_hash,
    read_seal,
    seal_record,
    verify_record,
)
from genoarch_replay.register import GENESIS, RegisterError
from genoarch_replay.seal import INPUT_CLASSES, hash_scope_of
from genoarch_replay.synthetic import SYNTHETIC_ACCOUNT_KEY, run_synthetic
from genoarch_replay.verify import NOTE, VERDICTS, PinStatus

from ._helpers import resealed, sealed_run, stage_of


def verdict_of(record, register=None, **kw):
    return verify_record(record, register=register, account="acct-syn-1", now_s=1000, **kw)


def test_c01_a_sealed_synthetic_record_recomputes_and_the_platform_issued_it():
    run, sealed, register = sealed_run()
    report = verdict_of(sealed, register)
    assert report.verdict == "consistent_issued" and report.record_hash_ok and report.flagged_stages == () and report.issuer_checked
    assert report.issued_by_platform is True and report.issued_on == "2026-12-01" and report.advisory is None
    assert [s.stage_hash_ok for s in report.stages] == [True] * 5 and all(s.container_pinned for s in report.stages)
    assert sealed["seal"]["alg"] == "sha256" and sealed["seal"]["canon"] == "sorted-keys-compact-v1"
    assert read_seal(sealed).record_hash == compute_record_hash(sealed)
    assert [s.stage for s in read_seal(sealed).stages] == [s["stage"] for s in run.record["stage_runs"]]


def test_c02_one_altered_stage_output_is_flagged_at_exactly_that_stage():
    _, sealed, register = sealed_run()
    tampered = copy.deepcopy(sealed)
    stage_of(tampered, "toy_float_sum")["output_hash"] = "0" * 64
    report = verdict_of(tampered, register)
    assert report.flagged_stages == ("toy_float_sum",) and report.verdict == "inconsistent"
    assert [s.stage for s in report.stages if not s.stage_hash_ok] == ["toy_float_sum"]
    assert report.record_hash_ok  # the record hash covers the stored stage hashes, which were left alone


def test_c03_one_altered_stored_stage_hash_is_flagged_at_the_stage_and_at_the_record():
    _, sealed, register = sealed_run()
    tampered = copy.deepcopy(sealed)
    stage_of(tampered, "toy_stored_lookup")["stage_hash"] = "f" * 64
    report = verdict_of(tampered, register)
    assert report.flagged_stages == ("toy_stored_lookup",) and not report.record_hash_ok and report.verdict == "inconsistent"


def test_c04_a_forgery_with_every_hash_recomputed_passes_the_internal_checks_but_was_not_issued():
    _, sealed, register = sealed_run()
    forged = resealed(sealed, lambda r: stage_of(r, "toy_float_sum").update(output_hash="0" * 64))
    report = verdict_of(forged, register)
    assert report.verdict == "consistent_not_issued" and report.issued_by_platform is False and report.flagged_stages == () and report.record_hash_ok
    assert forged["seal"]["record_hash"] != sealed["seal"]["record_hash"]
    assert "valid" not in "".join(VERDICTS) and "verified" not in "".join(VERDICTS)
    assert NOTE.startswith("Consistent means the record matches its own hashes.") and report.to_dict()["note"] == NOTE


def test_c05_the_register_returns_only_the_issue_date_and_the_advisory_and_the_verifier_shows_it():
    _, sealed, register = sealed_run(input_class="case_derived")
    record_hash = sealed["seal"]["record_hash"]
    event = register.publish_advisory(record_hash, "open", "ADV-0001", "2026-12-20")
    assert event.to_dict() == {"action": "advisory.publish", "detail": {"token": "ADV-0001"}, "outcome": "allowed"}
    entry = register.lookup(record_hash, "acct-syn-1", 5)
    assert sorted(entry.to_dict()) == ["advisory", "issued_on", "record_hash"]  # no run id, no case reference, no stage list
    report = verdict_of(sealed, register)
    assert report.advisory == {"status": "open", "text_token": "ADV-0001", "dated": "2026-12-20"} and report.to_dict()["advisory"]["text_token"] == "ADV-0001"
    assert report.verdict == "consistent_issued"  # an advisory is information; it does not change the hash verdict


def test_c06_pins_that_cannot_be_resolved_are_flagged_not_hidden():
    _, sealed, register = sealed_run()
    report = verdict_of(sealed, register)
    states = {p["resource"]: (p["resolvable"], p["state"]) for p in report.pins}
    assert states == {"synth_release_db": (True, "retained"), "synth_archive_old": (False, "not_retained")}
    assert "pin_not_resolvable:synth_archive_old" in report.flags and report.verdict == "consistent_issued"
    custom = verdict_of(sealed, register, pin_resolver=lambda pin: PinStatus(False, "refused"))
    assert [p["state"] for p in custom.pins] == ["refused", "refused"]


def test_c07_a_container_that_is_a_tag_and_not_a_digest_is_flagged_while_the_hashes_still_agree():
    _, sealed, register = sealed_run()
    tagged = resealed(sealed, lambda r: stage_of(r, "toy_exact_hash").update(container="synthetic-image:latest"))
    register.register(tagged["seal"]["record_hash"], "2026-12-02")
    report = verdict_of(tagged, register)
    assert "container_not_pinned:toy_exact_hash" in report.flags and report.verdict == "consistent_issued"
    assert [s.stage for s in report.stages if not s.container_pinned] == ["toy_exact_hash"]


def test_an_unsealed_record_is_inconsistent_and_says_so_and_the_register_is_not_asked():
    run, _, register = sealed_run()
    report = verdict_of(run.record, register)
    assert report.verdict == "inconsistent" and "not_sealed" in report.flags and report.issued_by_platform is None and not report.issuer_checked
    with pytest.raises(SealError):
        read_seal(run.record)


def test_register_unreachable_or_over_limit_or_absent_gives_issuer_not_checked_never_issued():
    _, sealed, register = sealed_run()

    class Down:
        def lookup(self, record_hash, account, now_s):
            raise RegisterUnreachable()
    down = verdict_of(sealed, Down())
    assert down.verdict == "consistent_issuer_not_checked" and "register_unreachable" in down.flags and down.issued_by_platform is None
    none_given = verdict_of(sealed)
    assert none_given.verdict == "consistent_issuer_not_checked" and none_given.flags == ("pin_not_resolvable:synth_archive_old",)
    small = SealRegister(lookups_per_hour=2)
    small.register(sealed["seal"]["record_hash"], "2026-12-01")
    assert [verdict_of(sealed, small).verdict for _ in range(2)] == ["consistent_issued"] * 2
    limited = verdict_of(sealed, small)
    assert limited.verdict == "consistent_issuer_not_checked" and "lookup_limit_reached" in limited.flags


def test_the_lookup_limit_counts_per_account_per_hour_and_a_refused_lookup_is_not_counted():
    register = SealRegister(lookups_per_hour=3)
    register.register("a" * 64, "2026-12-01")
    for t in (0, 10, 20):
        assert register.lookup("a" * 64, "acct-1", t).issued_on == "2026-12-01"
    with pytest.raises(LookupLimitReached) as err:
        register.lookup("a" * 64, "acct-1", 30)
    assert err.value.limit == 3 and err.value.retry_after_s == 3600 - 30
    assert register.lookup("a" * 64, "acct-2", 30) is not None  # another account has its own count
    with pytest.raises(LookupLimitReached):
        register.lookup("a" * 64, "acct-1", 3599)  # still inside the hour of the first lookup
    assert register.lookup("a" * 64, "acct-1", 3600) is not None  # the first lookup has left the window; the refusals were never counted
    assert register.lookup("b" * 64, "acct-1", 3700) is None  # an unknown hash is a normal answer (and counts as a lookup)
    with pytest.raises(RegisterError):
        register.lookup("a" * 64, "", 0)


def test_the_register_keeps_the_first_registration_a_hash_chain_and_checks_its_arguments():
    register = SealRegister()
    assert register.head() == GENESIS and len(register) == 0
    assert register.register("a" * 64, "2026-12-01") and not register.register("a" * 64, "2026-12-09") and len(register) == 1
    head_one = register.head()
    assert head_one != GENESIS and register.register("b" * 64, "2026-12-02") and register.head() != head_one
    twin = SealRegister()
    twin.register("a" * 64, "2026-12-01")
    twin.register("b" * 64, "2026-12-02")
    assert twin.head() == register.head()  # the head follows the content and the order, nothing else
    assert register.lookup("a" * 64, "x", 0).issued_on == "2026-12-01"
    for bad in (("short", "2026-12-01"), ("A" * 64, "2026-12-01"), ("c" * 64, "2026-13-01"), ("c" * 64, "yesterday"), ("c" * 64, "2026-1-1")):
        with pytest.raises(RegisterError):
            register.register(*bad)
    with pytest.raises(RegisterError):
        register.publish_advisory("c" * 64, "open", "ADV-1", "2026-12-20")  # only an issued record can carry an advisory
    with pytest.raises(RegisterError):
        register.publish_advisory("a" * 64, "open", "free text with spaces", "2026-12-20")
    for bad in (0, -1, True):
        with pytest.raises(ValueError):
            SealRegister(lookups_per_hour=bad)


def test_an_advisory_replaces_an_older_one_and_carries_a_date():
    register = SealRegister()
    register.register("a" * 64, "2026-12-01")
    register.publish_advisory("a" * 64, "open", "ADV-0001", "2026-12-20")
    register.publish_advisory("a" * 64, "closed", "ADV-0002", "2026-12-21")
    assert register.lookup("a" * 64, "x", 0).advisory.to_dict() == {"status": "closed", "text_token": "ADV-0002", "dated": "2026-12-21"}


def test_sealing_is_deterministic_pure_and_stamps_scope_and_input_class():
    run, sealed, _ = sealed_run()
    before = copy.deepcopy(run.record)
    again = seal_record(run.record, input_class="synthetic")
    assert again == sealed and run.record == before and "seal" not in run.record  # the input was not touched
    assert sealed["request"]["input_class"] == "synthetic" and {s["hash_scope"] for s in sealed["stage_runs"]} == {"public"}
    assert all(s["stage_hash"] == compute_stage_hash(s) for s in sealed["stage_runs"])
    assert seal_record(sealed, input_class="synthetic") == sealed  # sealing a sealed record again is the same record
    assert seal_record(run.record, input_class="public")["seal"]["record_hash"] != sealed["seal"]["record_hash"]  # the input class is inside the hash


def test_seal_refuses_unknown_or_contradicting_classes_and_incomplete_records():
    run, sealed, _ = sealed_run()
    with pytest.raises(SealError):
        seal_record(run.record, input_class="guess")
    with pytest.raises(SealError, match="different input class"):
        seal_record(sealed, input_class="case_derived")
    with pytest.raises(SealError):
        seal_record({"run_id": "x"}, input_class="synthetic")
    with pytest.raises(SealError, match="lacks"):
        compute_record_hash({"run_id": "x"})
    assert INPUT_CLASSES == ("synthetic", "public", "case_derived")
    for bad in ({}, {"seal": "no"}, {"seal": {"record_hash": "zz"}}):
        with pytest.raises(SealError):
            read_seal(bad)


def test_a_keyed_run_is_sealed_with_scope_keyed_and_a_third_party_can_still_check_the_hashes():
    _, sealed, register = sealed_run(key=SYNTHETIC_ACCOUNT_KEY, input_class="case_derived")
    assert {s["hash_scope"] for s in sealed["stage_runs"]} == {"keyed"} and hash_scope_of("hmac-sha256") == "keyed" and hash_scope_of("sha256") == "public"
    report = verdict_of(sealed, register)  # no key is passed: the seal hashes are plain SHA-256 over the record as stored
    assert report.verdict == "consistent_issued" and {s.hash_scope for s in report.stages} == {"keyed"}
    assert SYNTHETIC_ACCOUNT_KEY.decode() not in repr(sealed)


def test_an_unsupported_seal_form_is_not_trusted():
    _, sealed, register = sealed_run()
    odd = copy.deepcopy(sealed)
    odd["seal"]["canon"] = "another-canonical-form"
    report = verdict_of(odd, register)
    assert report.verdict == "inconsistent" and "seal_form_unsupported" in report.flags and not report.record_hash_ok


def test_an_incomplete_record_is_reported_not_raised():
    _, sealed, register = sealed_run()
    cut = copy.deepcopy(sealed)
    del cut["environment"]
    report = verdict_of(cut, register)
    assert report.verdict == "inconsistent" and "record_incomplete" in report.flags


def test_verification_needs_only_the_record_not_the_case_and_writes_one_audit_event():
    _, sealed, register = sealed_run(input_class="case_derived")
    clean = verdict_of(sealed, register)
    assert clean.audit_event.to_dict() == {"action": "record.verify", "detail": {"n_stage": "0", "result": "clean"}, "outcome": "allowed"}
    tampered = copy.deepcopy(sealed)
    stage_of(tampered, "toy_float_sum")["credits"] = 99
    flagged = verdict_of(tampered, register)
    assert flagged.audit_event.to_dict()["detail"] == {"n_stage": "1", "result": "flagged"}
    text = repr(clean.to_dict())
    assert "SYN-0001" not in text and "case_input" not in text  # the report carries no case reference or input name


def test_two_runs_with_the_same_seed_seal_to_the_same_hash_and_a_different_seed_to_another():
    a = seal_record(run_synthetic().record, input_class="synthetic")["seal"]["record_hash"]
    assert a == seal_record(run_synthetic().record, input_class="synthetic")["seal"]["record_hash"]
    assert a != seal_record(run_synthetic(root_seed=7).record, input_class="synthetic")["seal"]["record_hash"]
    assert resealed(sealed_run()[1], lambda r: None)["seal"]["record_hash"] == a
