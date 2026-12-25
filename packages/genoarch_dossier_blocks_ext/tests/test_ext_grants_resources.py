"""SB12-19 (Grants.gov client, SB12-D10) and SB12-23 (resource record readers, SB12-D9)."""

import json

import pytest
from genoarch_connectors import ReplayTransport
from genoarch_connectors.errors import EgressRefusedError
from genoarch_connectors.wire import Response
from genoarch_dossier_blocks_ext import DefaultSettings, fixed_clock
from genoarch_dossier_blocks_ext.base import UNVERIFIED_RE
from genoarch_dossier_blocks_ext.grants_client import GENERIC_PHRASE, SEARCH_URL, SPACING_SECONDS, GrantsSearchAdapter, fetch_grants, replay_transport_for
from genoarch_dossier_blocks_ext.resources_ext import ProbeRecord, ReaderRefused, read_resource_records
from genoarch_translation.egress import MAX_PAGE_SIZE, outbound_findings
from genoarch_translation.vocab import STALE_AFTER_DAYS, STALE_FORECAST_DAYS
from pydantic import ValidationError

CLOCK = fixed_clock("2026-12-23T12:30:00Z")


def pages(data):
    records = data.grants["records"]
    return {"SYNTH syndrome 1": records, GENERIC_PHRASE: records[:2]}


class Down:
    calls = 0

    def send(self, request):
        type(self).calls += 1
        return Response(503, (), b"{}")


def test_two_queries_spaced_and_deduplicated(data, case):
    sleeps = []
    run, block = fetch_grants(case, replay_transport_for(pages(data)), clock=CLOCK, sleep=sleeps.append)
    assert (run.status, run.n_calls, run.n_records, run.sleeps) == ("SUCCEEDED", 2, 5, [SPACING_SECONDS]) and sleeps == [SPACING_SECONDS]
    assert len(block.rows) == 4 and run.release == "Later"
    assert run.default_assumed[0].decision_id == "SB12-D10" and run.default_assumed[1].decision_id == "LICENCE:grants.gov"
    assert all(UNVERIFIED_RE.fullmatch(flag) for flag in run.unverified) and "UNVERIFIED:15f:reporter_not_built" in run.unverified


def test_the_request_is_one_post_to_the_search_url_and_the_body_has_only_the_four_fixed_keys(data):
    adapter = GrantsSearchAdapter()
    request = adapter.build_request(keyword="SYNTH syndrome 1", statuses=("forecasted", "posted"), free_text_about_a_person="ignored")
    assert request.method == "POST" and request.url == SEARCH_URL
    assert sorted(json.loads(request.body)) == ["keyword", "oppStatuses", "rows", "startRecordNum"]
    assert b"ignored" not in request.body


@pytest.mark.parametrize(
    "params",
    [
        {"keyword": "ACGT" * 5},
        {"keyword": "c.123A>G"},
        {"keyword": "ok", "rows": MAX_PAGE_SIZE + 1},
        {"keyword": "ok", "rows": 0},
        {"keyword": "ok", "statuses": ("archived",)},
        {"keyword": "ok", "start": -1},
    ],
)
def test_a_payload_that_may_not_leave_is_refused_before_any_request_exists(params):
    with pytest.raises(EgressRefusedError):
        GrantsSearchAdapter().build_request(**params)


def test_the_largest_allowed_page_size_is_accepted():
    assert json.loads(GrantsSearchAdapter().build_request(keyword="ok", rows=MAX_PAGE_SIZE).body)["rows"] == MAX_PAGE_SIZE


def test_an_as_of_date_before_the_run_date_skips_the_block_and_calls_nothing(data):
    case = data.block_case(knowledge_asof="2026-06-30")
    run, block = fetch_grants(case, ReplayTransport([]), clock=CLOCK, sleep=lambda s: None)
    assert run.status == "SKIPPED" and run.n_calls == 0 and block.status == "SKIPPED"


def test_an_unavailable_service_fails_the_block_at_once_with_the_connector_message_and_no_retry(case):
    Down.calls = 0
    run, block = fetch_grants(case, Down(), clock=CLOCK, sleep=lambda s: None)
    assert run.status == "FAILED" and run.n_calls == 1 and Down.calls == 1 and run.message
    assert block.status == "FAILED" and block.rows == [] and block.abstentions == []


def test_a_forecast_changes_flags_at_the_stale_boundary_only(data, case):
    from datetime import timedelta

    from genoarch_translation.builders import build_s15f
    from genoarch_translation.inputs import GrantsResponse

    flags = {}
    for days in (STALE_FORECAST_DAYS - 1, STALE_FORECAST_DAYS, STALE_FORECAST_DAYS + 1):
        doc = json.loads(json.dumps(data.grants))
        for record in doc["records"]:
            if record["number"] == "FOR-XX-26-009":
                record["openDate"], record["closeDate"] = (case.run_date - timedelta(days=days)).strftime("%m/%d/%Y"), None
        row = next(r for r in build_s15f(case, GrantsResponse.model_validate(doc)).rows if r.number == "FOR-XX-26-009")
        flags[days] = "stale_forecast" in row.flags
    assert flags == {STALE_FORECAST_DAYS - 1: False, STALE_FORECAST_DAYS: False, STALE_FORECAST_DAYS + 1: True} and STALE_AFTER_DAYS == 90


def test_the_page_size_ceiling_is_exact_in_the_sibling_egress_guard():
    assert outbound_findings({"page_size": MAX_PAGE_SIZE}) == [] and MAX_PAGE_SIZE == 1000
    assert outbound_findings({"page_size": MAX_PAGE_SIZE + 1}) == [("page_size", "value_shape")]
    assert outbound_findings({"page_size": 0}) == [("page_size", "value_shape")] and outbound_findings({"page_size": True}) == [("page_size", "value_shape")]


def test_reporter_is_not_built_and_says_why(case):
    with pytest.raises(NotImplementedError, match="UNVERIFIED"):
        fetch_grants(case, ReplayTransport([]), clock=CLOCK, sleep=lambda s: None, settings=DefaultSettings(d10_funding_release="r2_plus_reporter"))


def test_r2_grants_only_changes_the_release_label_and_the_label_kind(data, case):
    run, _ = fetch_grants(
        case, replay_transport_for(pages(data)), clock=CLOCK, sleep=lambda s: None, settings=DefaultSettings(d10_funding_release="r2_grants_only")
    )
    assert run.release == "R2" and run.default_assumed[0].label == "OWNER_SETTING"


RECORDS = [
    {"db": "Cellosaurus", "kind": "cell_line_record", "id": "SYNTH-CVCL-1"},
    {"db": "hPSCreg", "kind": "ipsc_line_record", "id": "SYNTH-HPSC-1"},
    {"db": "IMPC", "kind": "existing_allele_record", "id": "SYNTH-IMPC-1"},
    {"db": "ChemicalProbesPortal", "kind": "probe_record", "id": "SYNTH-PROBE-1"},
]


def test_the_default_keeps_probes_out_and_counts_them():
    out = read_resource_records({"records": RECORDS})
    assert [(r.db, r.licence) for r in out.refs] == [("Cellosaurus", "UNVERIFIED"), ("IMPC", "UNVERIFIED"), ("hPSCreg", "not_stated")]
    assert out.probes == [] and out.n_probes_excluded == 1 and out.export_taint == [] and out.default_assumed[0].label == "DEFAULT_ASSUMED"


def test_another_d9_value_admits_probes_with_the_share_alike_taint():
    out = read_resource_records({"records": RECORDS}, DefaultSettings(d9_probes="included_share_alike"))
    assert out.probes == [ProbeRecord(record_id="SYNTH-PROBE-1")] and out.n_probes_excluded == 0 and out.export_taint == ["CC-BY-SA-4.0"]
    assert out.default_assumed[0].label == "OWNER_SETTING"


@pytest.mark.parametrize(
    "record, reason",
    [
        ({"db": "Cellosaurus", "kind": "cell_line_record", "id": "X", "licence": "CC0"}, "a fixture cannot supply a licence"),
        ({"db": "Cellosaurus", "kind": "cell_line_record", "id": "X", "taint": "none"}, "a fixture cannot supply a licence"),
        ({"db": "Cellosaurus", "kind": "cell_line_record", "id": "has space"}, "id_shape"),
        ({"db": "SomethingElse", "kind": "cell_line_record", "id": "X"}, "db_not_in_list"),
        ({"db": "hPSCreg", "kind": "cell_line_record", "id": "X"}, "kind_not_allowed_for_db"),
    ],
)
def test_a_reader_refuses_a_record_that_breaks_a_rule_and_names_the_rule(record, reason):
    with pytest.raises(ReaderRefused, match=reason):
        read_resource_records({"records": [record]})


def test_a_share_alike_reference_cannot_exist_without_its_taint():
    from genoarch_translation.models import ResourceRef

    with pytest.raises(ValidationError):
        ResourceRef(db="Cellosaurus", kind="cell_line_record", id="X", licence="BY-SA-4.0")


def test_the_register_licence_of_each_reader_matches_the_sibling_table(examples_dir):
    from genoarch_dossier_blocks_ext.resources_ext import READERS
    from genoarch_translation.builders import LICENCE_BY_DB

    for db, (_kinds, licence, _note) in READERS.items():
        assert LICENCE_BY_DB[db] == licence
