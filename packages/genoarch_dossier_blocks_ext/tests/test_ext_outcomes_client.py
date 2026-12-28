"""SB12-05: the ClinicalTrials.gov study client, tested on replay fixtures only (no live call exists in this package)."""

import json

import pytest
from genoarch_connectors import ReplayTransport
from genoarch_connectors.errors import InvalidArgumentError
from genoarch_connectors.wire import Response
from genoarch_dossier_blocks_ext import fixed_clock
from genoarch_dossier_blocks_ext.base import UNVERIFIED_RE
from genoarch_dossier_blocks_ext.outcomes_client import (
    MAX_TRIES,
    SPACING_SECONDS,
    STUDIES_URL,
    CtgovStudyAdapter,
    failed_block,
    fetch_outcomes,
    outcome_block,
    replay_transport_for,
)
from genoarch_translation import AggregateOutputRefused, Egress, OutboundRefused

CLOCK = fixed_clock("2026-12-23T12:00:00Z")


class StatusTransport:
    """A transport that answers every request with the next status of a list (the last one repeats)."""

    def __init__(self, statuses, headers=()):
        self.statuses, self.headers, self.calls = list(statuses), headers, 0

    def send(self, request):
        status = self.statuses[min(self.calls, len(self.statuses) - 1)]
        self.calls += 1
        return Response(status, self.headers, b"{}")


def ids_of(data):
    return [s["id"] for s in data.snapshot["studies"]]


def test_each_distinct_id_is_fetched_once_in_sorted_order_with_spacing(data, case):
    ids, sleeps = ids_of(data), []
    transport = replay_transport_for(data.snapshot["studies"])
    run = fetch_outcomes(list(reversed(ids)) + ids, transport, case=case, clock=CLOCK, sleep=sleeps.append)
    assert run.status == "SUCCEEDED" and run.attempts == {i: 1 for i in sorted(ids)}
    assert sleeps == run.sleeps == [SPACING_SECONDS] * (len(ids) - 1)
    assert [s.id for s in run.snapshot.studies] == sorted(ids)


def test_the_request_is_a_plain_get_of_one_study(data):
    request = CtgovStudyAdapter().build_request(nct_id="SYNTH-NCT00000001")
    assert request.method == "GET" and request.url == f"{STUDIES_URL}/SYNTH-NCT00000001" and not request.body


def test_credit_data_and_labels(data, case):
    run = fetch_outcomes(ids_of(data), replay_transport_for(data.snapshot["studies"]), case=case, clock=CLOCK, sleep=lambda s: None)
    assert run.credit == {"source": "ClinicalTrials.gov", "processing_date": "2026-12-23", "modifications": sorted(run.credit["modifications"])}
    assert [d.decision_id for d in run.default_assumed] == ["L02A-45"] and run.default_assumed[0].label == "DEFAULT_ASSUMED"
    assert run.unverified and all(UNVERIFIED_RE.fullmatch(flag) for flag in run.unverified)


def test_the_block_built_from_the_run_has_the_same_shape_as_the_one_built_from_the_snapshot(data, case):
    run, block = outcome_block(case, ids_of(data), replay_transport_for(data.snapshot["studies"]), clock=CLOCK, sleep=lambda s: None)
    from genoarch_translation.builders import build_s15b
    from genoarch_translation.inputs import CtgovSnapshot

    direct = build_s15b(case, CtgovSnapshot.model_validate(data.snapshot))
    assert (len(block.rows), len(block.groups)) == (len(direct.rows), len(direct.groups)) == (9, 7)
    assert run.summary()["n_studies"] == 5


def test_back_off_doubles_and_the_run_fails_after_the_last_try_with_no_partial_list(data, case):
    sleeps = []
    transport = StatusTransport([503])
    run = fetch_outcomes(["SYNTH-NCT00000001"], transport, case=case, clock=CLOCK, sleep=sleeps.append, max_tries=4)
    assert run.status == "FAILED" and run.snapshot is None and run.failed == {"SYNTH-NCT00000001": "upstream_unavailable"}
    assert transport.calls == 4 and run.attempts["SYNTH-NCT00000001"] == 4 and sleeps == [2.0, 4.0, 8.0]


def test_the_default_number_of_tries_is_five():
    assert MAX_TRIES == 5


def test_a_retry_after_header_is_honoured(data, case):
    sleeps = []
    run = fetch_outcomes(["SYNTH-NCT00000001"], StatusTransport([429], (("retry-after", "7"),)), case=case, clock=CLOCK, sleep=sleeps.append, max_tries=3)
    assert run.status == "FAILED" and sleeps == [7.0, 7.0]


def test_a_study_that_is_not_found_is_not_retried(data, case):
    transport = StatusTransport([404])
    run = fetch_outcomes(["SYNTH-NCT00000001"], transport, case=case, clock=CLOCK, sleep=lambda s: None)
    assert run.failed == {"SYNTH-NCT00000001": "not_found"} and transport.calls == 1


def test_a_failed_lookup_gives_a_failed_block_without_rows_or_a_message(data, case):
    run, block = outcome_block(case, ["SYNTH-NCT00000001"], StatusTransport([503]), clock=CLOCK, sleep=lambda s: None)
    assert run.status == "FAILED" and block.status == "FAILED" and block.rows == [] and block.abstentions == []
    assert any("lookup_failed" in flag for flag in block.unverified)
    assert failed_block(case).status == "FAILED"


def test_a_body_without_an_nct_id_is_refused_as_aggregate_output(data, case):
    body = Response(200, (("content-type", "application/json"),), json.dumps({"studies": [{"title": "aggregate"}]}).encode("utf-8"))
    adapter = CtgovStudyAdapter()
    with pytest.raises(AggregateOutputRefused):
        adapter.parse_response(adapter.build_request(nct_id="SYNTH-NCT00000001"), body, retrieved_at="2026-12-23T00:00:00Z")


def test_an_id_that_is_not_an_nct_id_never_leaves(data, case):
    egress = Egress()
    with pytest.raises((OutboundRefused, InvalidArgumentError)):
        fetch_outcomes(["free text about a person"], ReplayTransport([]), case=case, clock=CLOCK, sleep=lambda s: None, egress=egress)
    assert egress.sent == []
    with pytest.raises(InvalidArgumentError):
        CtgovStudyAdapter().build_request(nct_id="SYNTH-NCT1")


def test_only_the_id_key_is_recorded_as_sent(data, case):
    egress = Egress()
    fetch_outcomes(ids_of(data), replay_transport_for(data.snapshot["studies"]), case=case, clock=CLOCK, sleep=lambda s: None, egress=egress)
    assert len(egress.sent) == 5 and all(item.keys == ["nct_id"] for item in egress.sent)


@pytest.mark.parametrize("ids", [[], (), set(), iter(())])
def test_no_identifiers_is_a_skipped_run_with_a_reason_and_nothing_is_sent(case, ids):
    # VER23-017: fetch_outcomes([]) returned SUCCEEDED with an empty snapshot, as if the registry had been searched and nothing found.
    egress, sleeps = Egress(), []
    run = fetch_outcomes(ids, ReplayTransport([]), case=case, clock=CLOCK, sleep=sleeps.append, egress=egress)
    assert (run.status, run.reason) == ("SKIPPED", "no_identifiers")
    assert run.snapshot is None and run.failed == {} and run.attempts == {} and run.sleeps == sleeps == [] and egress.sent == []
    assert run.credit == {} and run.default_assumed == [] and run.unverified == []  # nothing was read, so nothing is credited or flagged
    assert (run.summary()["status"], run.summary()["reason"], run.summary()["n_studies"]) == ("SKIPPED", "no_identifiers", 0)


def test_a_skipped_run_gives_a_skipped_block_not_a_failed_one_and_not_a_search_that_found_nothing(case):
    run, block = outcome_block(case, [], ReplayTransport([]), clock=CLOCK, sleep=lambda s: None)
    assert run.status == "SKIPPED" and block.status == "SKIPPED" and block.skipped_reason == "no_case"
    assert block.rows == [] and block.groups == [] and block.abstentions == []
    assert not any("lookup_failed" in flag for flag in block.unverified)


def test_a_run_with_identifiers_has_no_reason_and_its_summary_keeps_its_shape(data, case):
    run = fetch_outcomes(ids_of(data), replay_transport_for(data.snapshot["studies"]), case=case, clock=CLOCK, sleep=lambda s: None)
    assert run.status == "SUCCEEDED" and run.reason is None and "reason" not in run.summary()
