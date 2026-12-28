"""S15 task 8: the ClinicalTrials.gov client behind an injected transport. Every page is a SYNTHETIC replay; no request leaves the process."""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from genoarch_connectors.errors import ConnectorError, UpstreamUnavailableError
from genoarch_connectors.wire import Response
from genoarch_dossier_core_ext import ctgov
from genoarch_dossier_core_ext.assumptions import Assumptions
from genoarch_translation.egress import OutboundRefused
from genoarch_translation.landscape import build_trial_landscape

from ._support import ASOF, case

PAGES = case()["ctgov"]["pages"]
CLOCK = datetime(2026, 12, 23, 11, 58, tzinfo=timezone.utc)


def run(transport=None, pages=None, a=Assumptions(), genes=("GENE_A",), terms=("SYNTH disease 1",), seeds=("SYNTH-NCT00000002",)):
    ticks = {"t": 0.0}
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        ticks["t"] += seconds

    replay = transport if transport is not None else ctgov.PageReplay(copy.deepcopy(PAGES if pages is None else pages))
    result = ctgov.fetch_snapshot(
        replay,
        clock=lambda: CLOCK,
        pin_id=90,
        gene_symbols=genes,
        disease_terms=terms,
        seed_ids=seeds,
        assumptions=a,
        sleep=sleep,
        monotonic=lambda: ticks["t"],
    )
    return result, replay, slept


def test_three_pages_in_two_plans_are_read_in_order_and_paced():
    result, replay, slept = run()
    assert (result.status, result.requests, slept) == ("queried", 3, [0.5, 0.5])
    assert [p[1] for r in replay.requests for p in r.params if p[0] == "pageToken"] == ["tok2"]
    assert result.snapshot.mode == "snapshot" and result.snapshot.api_docs_verified is False
    assert [s.id for s in result.snapshot.studies] == ["SYNTH-NCT00000002", "SYNTH-NCT00000011", "SYNTH-NCT00000012", "SYNTH-NCT00000013"]
    assert result.snapshot.query == {"cond": ["SYNTH disease 1"], "term": ["GENE_A", "SYNTH-NCT00000002"]}


def test_the_request_uses_the_parameter_table_and_no_case_data():
    _, replay, _ = run()
    first = dict(replay.requests[0].params)
    assert first[ctgov.PARAM_NAMES["gene_symbol"]] == "GENE_A" and first[ctgov.PARAM_NAMES["disease_term"]] == "SYNTH disease 1"
    assert first[ctgov.PARAM_NAMES["page_size"]] == "50"
    assert replay.requests[0].url == ctgov.BASE_URL and replay.requests[0].method == "GET"
    assert not any(k not in set(ctgov.PARAM_NAMES.values()) for k, _ in replay.requests[0].params)


def test_a_variant_shaped_term_is_refused_before_any_request():
    for bad in ("chr1-12345-A-G", "g.123A>G", "NM_000123.4", "rs123456"):
        replay = ctgov.PageReplay(PAGES)
        with pytest.raises(OutboundRefused):
            run(transport=replay, genes=(bad,))
        assert replay.requests == []


def test_contacts_sites_and_eligibility_are_never_copied_and_their_names_are_reported():
    result, _, _ = run()
    dumped = json.dumps(result.snapshot.model_dump(mode="json"))
    assert "SYNTH contact" not in dumped and "SYNTH city" not in dumped and "never copied" not in dumped
    assert result.left_out == ("contacts", "eligibility", "locations")


def test_an_odd_field_name_is_reported_as_other_field_not_echoed():
    pages = copy.deepcopy(PAGES)
    pages[0]["studies"][0]["give GENE_A 50 mg daily"] = "x"
    result, _, _ = run(pages=pages)
    assert "other_field" in result.left_out and not any("mg" in n for n in result.left_out)


def test_the_request_budget_is_shared_and_a_cut_is_marked_truncated():
    result, replay, _ = run(a=Assumptions(ctgov_max_requests=1))
    assert result.requests == 1 and len(replay.requests) == 1 and result.snapshot.truncated is True
    assert len(PAGES) == 3


def test_the_pause_is_a_choice():
    _, _, slept = run(a=Assumptions(ctgov_min_interval_s=0.0))
    assert slept == []
    _, _, slept = run(a=Assumptions(ctgov_min_interval_s=2.0))
    assert slept == [2.0, 2.0]


def test_the_default_transport_refuses_and_the_service_being_down_is_a_state_not_an_error():
    result, _, _ = run(transport=ctgov.RefusingTransport())
    assert (result.status, result.snapshot, result.error_class) == ("not_queried", None, "NetworkDisabledError")

    class Down:
        def send(self, request):
            raise UpstreamUnavailableError("ctgov.studies", 503)

    result, _, _ = run(transport=Down())
    assert result.status == "not_queried" and result.error_class == "UpstreamUnavailableError"
    assert issubclass(UpstreamUnavailableError, ConnectorError)


def test_a_record_that_does_not_fit_is_a_parse_state_not_a_guess():
    pages = copy.deepcopy(PAGES)
    pages[0]["studies"][0]["first_posted"] = "not a date"
    result, _, _ = run(pages=pages)
    assert result.status == "not_queried" and result.error_class == "ParseError"


def test_a_page_with_a_non_json_body_is_a_parse_state():
    class Junk:
        def send(self, request):
            return Response(200, (), b"<html>", "replay:SYNTHETIC")

    result, _, _ = run(transport=Junk())
    assert result.status == "not_queried" and result.error_class == "ParseError"


def test_a_live_origin_marks_the_snapshot_live():
    class Live(ctgov.PageReplay):
        def send(self, request):
            r = super().send(request)
            return Response(r.status, r.headers, r.body, "live")

    result, _, _ = run(transport=Live(PAGES))
    assert result.snapshot.mode == "live"


def test_the_first_posted_filter_drops_later_rows_and_agrees_with_the_dossier_core():
    result, _, _ = run()
    kept, dropped = ctgov.apply_first_posted_filter(result.snapshot, ASOF)
    assert dropped == ("SYNTH-NCT00000013",) and "SYNTH-NCT00000013" not in [s.id for s in kept.studies]
    landscape = build_trial_landscape(result.snapshot, ASOF, ASOF, None, [], {})
    assert landscape.excluded_by_asof is not None and landscape.excluded_by_asof.value == len(dropped)
    assert date(2026, 12, 30) > ASOF


def test_the_policy_labels_the_source_and_keeps_unread_terms_unverified():
    policy = ctgov.POLICY
    assert policy.licence_class == "B" and policy.min_interval_s == 0.5 and policy.unverified
    flags = ctgov._unverified_flags()
    assert all(f.startswith("UNVERIFIED:ctgov_") for f in flags) and len(flags) == 4
    assert ctgov.HOST == "clinicaltrials.gov" and ctgov.BASE_URL.startswith("https://clinicaltrials.gov/")


def test_the_result_carries_the_label_and_decision_id():
    result, _, _ = run()
    assert result.assumed["label"] == "DEFAULT_ASSUMED"
    assert {c["choice"] for c in result.assumed["choices"]} == {"ctgov_licence_class", "ctgov_max_requests", "ctgov_min_interval_s", "ctgov_page_size"}


def test_a_study_first_posted_on_the_as_of_day_is_kept_and_the_next_day_is_dropped():
    """VER23-008: the filter keeps first_posted up to and including the as-of day; the boundary is pinned on both sides."""
    result, _, _ = run()
    base = result.snapshot.studies[0]
    studies = [
        base.model_copy(update={"id": "SYNTH-NCT00000101", "first_posted": ASOF - timedelta(days=1)}),
        base.model_copy(update={"id": "SYNTH-NCT00000102", "first_posted": ASOF}),
        base.model_copy(update={"id": "SYNTH-NCT00000103", "first_posted": ASOF + timedelta(days=1)}),
    ]
    kept, dropped = ctgov.apply_first_posted_filter(result.snapshot.model_copy(update={"studies": studies}), ASOF)
    assert [s.id for s in kept.studies] == ["SYNTH-NCT00000101", "SYNTH-NCT00000102"]
    assert dropped == ("SYNTH-NCT00000103",)
