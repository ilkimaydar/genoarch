"""S16-08: the compute route (browser first, worker fallback; owner decisions D-S16-6 and D-S16-8)."""

import pytest
from genoarch_pedigree import engine as pedigree_engine
from genoarch_pedigree import run
from genoarch_report_ext import s16_worker
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import ExtRefused

from .helpers import s16_request

ATTESTED = Settings(s16_relatives_data="worker_transfer_attested")


def attestation(digest, **over):
    record = {
        "actor_type": "human_session",
        "scope": "worker_transfer",
        "attester_ref": "acct-synth-01",
        "request_digest": digest,
        "decided_at": "2026-12-25T10:00:00Z",
    }
    record.update(over)
    return record


@pytest.fixture
def tight_scope(monkeypatch):
    """Make the in-process engine refuse the 9-person family, as it would refuse a much larger looped one."""
    monkeypatch.setattr(pedigree_engine, "MAX_ELIMINATION_SCOPE", 1)


def test_a_small_family_runs_in_the_browser_tier_with_the_labels():
    decision = s16_worker.decide_route(s16_request())
    assert decision.route == "browser" and decision.reasons == ("WITHIN_BROWSER_TIER",) and decision.n_persons == 9
    labels = {row["decision_id"]: row["label"] for row in decision.to_dict()["default_assumed"]}
    assert labels == {"D-S16-6": "DEFAULT_ASSUMED", "D-S16-8": "DEFAULT_ASSUMED"}


def test_the_size_cap_refuses_and_a_different_cap_changes_the_route():
    req = s16_request()
    assert s16_worker.decide_route(req, settings=Settings(s16_size_cap=5)).route == "refused"
    assert s16_worker.decide_route(req, settings=Settings(s16_size_cap=5)).reasons == ("ABOVE_SIZE_CAP",)
    assert s16_worker.decide_route(req, settings=Settings(s16_size_cap=9)).route == "browser"


def test_an_unreadable_family_is_refused_with_a_reason():
    req = s16_request()
    req["family"] = {"format": "ped", "body": "not a pedigree"}
    assert s16_worker.decide_route(req).reasons == ("PEDIGREE_UNREADABLE",)
    assert s16_worker.decide_route({}).route == "refused"
    with pytest.raises(ExtRefused) as caught:
        s16_worker.decide_route([])  # type: ignore[arg-type]
    assert caught.value.code == "S16_REQUEST_TYPE"


def test_a_request_that_does_not_fit_is_blocked_until_a_person_attests(tight_scope):
    decision = s16_worker.decide_route(s16_request())
    assert decision.route == "blocked" and decision.reasons == ("ENGINE_SCOPE_EXCEEDED", "WORKER_NOT_ATTESTED")
    assert decision.needs == ("record_transfer_attestation",)
    assert len(decision.to_dict()["messages"]) == 1  # the one reason that has a fixed sentence


def test_an_attested_request_goes_to_the_worker_and_the_worker_answer_matches_the_in_process_run(monkeypatch):
    req = s16_request()
    digest = s16_worker.request_digest(req)
    with pytest.raises(ExtRefused):
        s16_worker.decide_route(
            req, settings=Settings(s16_compute_tier="worker_only", s16_relatives_data="worker_transfer_attested"), attestation=attestation("0" * 64)
        )
    decision = s16_worker.decide_route(
        req, settings=Settings(s16_compute_tier="worker_only", s16_relatives_data="worker_transfer_attested"), attestation=attestation(digest)
    )
    assert decision.route == "worker" and decision.reasons == ("WORKER_ONLY_TIER",)
    job = s16_worker.build_job(req, decision, settings=ATTESTED)
    assert job["contains_relatives_data"] is True and job["request_digest"] == digest
    result = s16_worker.submit(job, s16_worker.LocalWorker())
    from genoarch_report_ext.s16_links import driver_request

    assert result["output"] == run(driver_request(req), max_persons=12)
    assert len(result["output_digest"]) == 64


def test_a_tight_engine_runs_the_job_on_the_stand_in_worker_and_the_limit_is_restored(tight_scope):
    req = s16_request()
    digest = s16_worker.request_digest(req)
    decision = s16_worker.decide_route(req, settings=ATTESTED, attestation=attestation(digest))
    assert decision.route == "worker" and decision.reasons == ("ENGINE_SCOPE_EXCEEDED",)
    result = s16_worker.submit(s16_worker.build_job(req, decision, settings=ATTESTED), s16_worker.LocalWorker())
    assert result["output"]["verdict"] in {"complete", "partial", "abstained"}
    assert pedigree_engine.MAX_ELIMINATION_SCOPE == 1


def test_the_scope_limit_is_restored_after_an_error():
    before = pedigree_engine.MAX_ELIMINATION_SCOPE
    with pytest.raises(RuntimeError):
        with s16_worker.raised_scope(before + 5):
            assert pedigree_engine.MAX_ELIMINATION_SCOPE == before + 5
            raise RuntimeError("probe")
    assert pedigree_engine.MAX_ELIMINATION_SCOPE == before


@pytest.mark.parametrize("over", [{"actor_type": "service"}, {"scope": "other"}, {"attester_ref": ""}, {"request_digest": "x"}, {"decided_at": "yesterday"}])
def test_an_attestation_must_be_a_persons_record_for_this_request(over):
    req = s16_request()
    digest = s16_worker.request_digest(req)
    with pytest.raises(ExtRefused) as caught:
        s16_worker.check_attestation(attestation(digest, **over), digest)
    assert caught.value.code == "ATTESTATION_INVALID"
    with pytest.raises(ExtRefused):
        s16_worker.check_attestation("record", digest)


def test_a_job_exists_only_for_the_worker_route_and_the_default_transport_refuses():
    req = s16_request()
    browser = s16_worker.decide_route(req)
    with pytest.raises(ExtRefused) as caught:
        s16_worker.build_job(req, browser)
    assert caught.value.code == "JOB_NEEDS_WORKER_ROUTE"
    with pytest.raises(ExtRefused) as refused:
        s16_worker.submit({"request_digest": "d"})
    assert refused.value.code == "NO_LIVE_WORKER"
    with pytest.raises(ExtRefused) as wrong:
        s16_worker.submit({"request_digest": "d"}, lambda job: {"request_digest": "other", "output": {}})
    assert wrong.value.code == "WORKER_RESULT_DIGEST"


def test_the_option_that_stores_relatives_data_is_not_built(tight_scope):
    with pytest.raises(ExtRefused) as caught:
        s16_worker.decide_route(s16_request(), settings=Settings(s16_relatives_data="store_pseudonymous_pedigree"))
    assert caught.value.code == "OPTION_NOT_BUILT"
