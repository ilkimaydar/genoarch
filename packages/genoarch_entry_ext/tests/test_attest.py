"""SX1-02 / SX1-D3: the question attestation (default a, one click per run in a human session)."""

import pytest
from genoarch_entry import AllowList, ReplayStepClient
from genoarch_entry.consent import Actor
from genoarch_entry_ext import attest as A
from genoarch_entry_ext.registry import UnifiedAuditLog

from ._data import AT, entry_example

DATA = entry_example("question_run.input.synthetic.json")
ALLOW = AllowList.from_mapping(DATA["allowlist"])
HUMAN = Actor(type="human_session", aal=2, caps=("admin",))
SCRIPT = Actor(type="service", aal=1, caps=("admin",))


def run(question=None, *, actor=HUMAN, run_key="rk_1", clicked=True, ledger=None, log=None, mode=A.ATTEST_MODE, account="acct_1"):
    ledger = ledger if ledger is not None else A.AttestationLedger()
    log = log if log is not None else UnifiedAuditLog()
    out = A.run_attested_question(
        question or DATA["question"],
        ALLOW,
        DATA["gate_records"],
        "owner",
        ReplayStepClient(),
        actor=actor,
        account=account,
        run_key=run_key,
        at=AT,
        clicked=clicked,
        ledger=ledger,
        log=log,
        mode=mode,
    )
    return out, ledger, log


def test_the_default_is_option_a_and_the_label_says_so():
    assert A.ATTEST_MODE == "per_run"
    out, _, _ = run()
    assert out.attest.labels == ("DEFAULT_ASSUMED SX1-D3(a)",)


def test_a_human_click_writes_one_token_only_audit_row_and_runs_the_question():
    out, ledger, log = run()
    assert out.ok and out.attest.attestation.audit_seq == 1
    rows = A.attestation_rows(log)
    assert len(rows) == 1 and rows[0]["detail"] == {"scope": "no_patient_data", "basis": "public_data_no_review", "version": "1"}
    assert rows[0]["object_id"] == "q_synth00001" and log.verify() == []
    assert out.summary()["envelopes"] == {"S06": "SUCCEEDED", "S09": "SUCCEEDED", "S11": "DENIED", "S14": "SUCCEEDED"}  # the IMP31 worked example


def test_no_click_means_nothing_runs():
    out, _, log = run(clicked=False)
    assert out.attest.code == "ATTEST_REQUIRED" and out.run is None and log.rows == ()


def test_a_script_cannot_attest_even_with_a_click():
    out, _, log = run(actor=SCRIPT)
    assert out.attest.code == "needs_human_session" and out.run is None and log.rows == ()


def test_one_click_binds_one_run_key():
    out, ledger, log = run()
    again, _, _ = run(ledger=ledger, log=log)
    assert again.attest.code == "ATTEST_RUN_KEY_USED" and again.run is None
    assert len(A.attestation_rows(log)) == 1


def test_option_b_changes_the_output_for_a_second_run_without_a_click():
    first, ledger, log = run(mode="per_account")
    assert first.ok
    second, _, _ = run(run_key="rk_2", clicked=False, ledger=ledger, log=log, mode="per_account")
    assert second.ok and second.attest.reused and second.attest.attestation is None
    assert len(A.attestation_rows(log)) == 1
    # the same two calls under the default (a) are refused
    first_a, ledger_a, log_a = run()
    second_a, _, _ = run(run_key="rk_2", clicked=False, ledger=ledger_a, log=log_a)
    assert not second_a.ok and second_a.attest.code == "ATTEST_REQUIRED"


def test_option_b_still_needs_a_first_click():
    out, _, _ = run(clicked=False, mode="per_account")
    assert out.attest.code == "ATTEST_REQUIRED"


def test_option_c_is_not_built():
    with pytest.raises(ValueError):
        run(mode="none")


def test_an_invalid_question_is_answered_by_the_validator_and_the_audit_row_holds_no_raw_value():
    bad = dict(DATA["question"], variants=[{"note": "x"}])
    out, _, log = run(bad)
    assert out.attest.ok and out.run.check.code == "QS_VARIANT_R1" and out.run.dossier is None
    assert all(" " not in str(v) for r in log.rows for v in r["detail"].values())


def test_a_bad_token_is_refused_before_anything_is_written():
    with pytest.raises(ValueError):
        run(run_key="has a space")
