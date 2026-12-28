"""Mode L second-read files (backlog task 8; SL08 4.3): a request and a response travel as files bound by hash; the platform sends nothing."""

import copy
import json

import pytest
from genoarch_review import (
    import_response,
    make_second_read_request,
    make_second_read_response,
    verify_request,
    verify_response,
)
from genoarch_review.bundle import FILE_LABEL
from genoarch_schema import sha256_hex

from ._helpers import AGREE, ANALYST, OTHER_HUMAN, REVIEWER, drafted, submitted


def test_a_request_file_is_labelled_carries_the_bound_hash_and_leaks_no_class_d_value():
    store, version, review = submitted()
    request = make_second_read_request(review, store.items(version.version_id))
    assert request["label"] == FILE_LABEL and request["notice"].startswith("Research use only") and request["bound_sha256"] == review.bound_hash
    assert verify_request(request) == [] and request["reviewer"] == REVIEWER and "notes" not in request
    assert json.loads(json.dumps(request)) == request


def test_a_request_is_made_only_from_a_submitted_review():
    _, _, review = drafted()
    with pytest.raises(ValueError, match="RQ-01"):
        make_second_read_request(review, [])


def test_an_altered_request_is_found_by_its_own_hash_or_by_the_bound_hash():
    store, version, review = submitted()
    request = make_second_read_request(review, store.items(version.version_id))
    edited = copy.deepcopy(request)
    edited["items"][0]["subject"] = "SYNTHG9"
    assert verify_request(edited) == ["REQUEST_HASH_MISMATCH"]
    deeper = copy.deepcopy(request)
    deeper["decisions"][0]["decision"] = "reject"
    deeper["decisions"][0]["reason_code"] = "phenotype_mismatch"
    resealed = {k: v for k, v in deeper.items() if k != "request_sha256"}
    resealed["request_sha256"] = sha256_hex({k: v for k, v in resealed.items()})
    assert "BOUND_HASH_MISMATCH" in verify_request(resealed)
    assert verify_request({"request_sha256": "x"}) and "REQUEST_MALFORMED" in verify_request({**{k: v for k, v in request.items() if k != "policy"}})


def test_a_response_file_endorses_the_submitted_review_and_the_reviewer_is_not_the_author():
    store, version, review = submitted()
    request = make_second_read_request(review, store.items(version.version_id))
    response = make_second_read_response(request, reviewer=REVIEWER, outcome="endorse", verdicts=AGREE, statement_sha256="b" * 64, at="2026-12-09T10:00:00Z")
    assert verify_response(response) == [] and response["label"] == FILE_LABEL
    out = import_response(review, response, session=OTHER_HUMAN, request_id="req_import")
    assert out.ok and review.state == "ENDORSED"
    again = import_response(review, response, session=OTHER_HUMAN, request_id="req_import")
    assert again.replayed
    author = make_second_read_response(request, reviewer=ANALYST, outcome="endorse", verdicts=AGREE, statement_sha256="b" * 64, at="2026-12-09T10:00:00Z")
    store2, version2, review2 = submitted()
    refused = import_response(review2, author, session=OTHER_HUMAN, request_id="req_import2")
    assert not refused.ok and refused.code == "REVIEWER_NOT_ASSIGNED"


def test_a_response_with_changes_moves_the_review_to_changes_requested():
    store, version, review = submitted()
    request = make_second_read_request(review, store.items(version.version_id))
    verdicts = {"SYNTHG1": "agree", "SYNTHG2": "disagree"}
    response = make_second_read_response(
        request, reviewer=REVIEWER, outcome="changes", verdicts=verdicts, statement_sha256="c" * 64, at="2026-12-09T10:00:00Z", reason="phenotype_mismatch"
    )
    assert import_response(review, response, session=OTHER_HUMAN, request_id="req_changes").ok and review.state == "CHANGES_REQUESTED"


def test_an_altered_response_or_one_for_other_evidence_is_refused():
    store, version, review = submitted()
    request = make_second_read_request(review, store.items(version.version_id))
    response = make_second_read_response(request, reviewer=REVIEWER, outcome="endorse", verdicts=AGREE, statement_sha256="b" * 64, at="2026-12-09T10:00:00Z")
    forged = {**response, "reviewer": "acct_someone_else"}
    assert verify_response(forged) == ["RESPONSE_HASH_MISMATCH"]
    out = import_response(review, forged, session=OTHER_HUMAN, request_id="req_x")
    assert not out.ok and out.code == "BOUND_HASH_MISMATCH" and review.state == "SUBMITTED"
    stale = {**response, "bound_sha256": "0" * 64}
    stale = {**{k: v for k, v in stale.items() if k != "response_sha256"}}
    stale["response_sha256"] = sha256_hex(stale)
    out2 = import_response(review, stale, session=OTHER_HUMAN, request_id="req_y")
    assert not out2.ok and out2.code == "BOUND_HASH_MISMATCH"
    with pytest.raises(ValueError, match="RS-01"):
        make_second_read_response(request, reviewer=REVIEWER, outcome="approve", verdicts=AGREE, statement_sha256="b" * 64, at="2026-12-09T10:00:00Z")
