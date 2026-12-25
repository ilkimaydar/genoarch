"""SB2-13: the PanelApp adapter, HELD under SB2-D5 (GenCC-derived and uploaded panels only until a person records the terms decision). SYNTHETIC replay
only."""

import json

import pytest
from genoarch_annotate.codes import SB2_MESSAGES
from genoarch_annotate_ext import panelapp as pa
from genoarch_annotate_ext.decisions import PanelSelectionPolicy, PanelSourcePolicy
from genoarch_annotate_ext.tiering import run_tiering
from genoarch_connectors.errors import InvalidArgumentError
from genoarch_connectors.wire import Response

from ._helpers import NOW, fixture

PANEL = fixture("panelapp_panel.synthetic.json")
GENES = fixture("synthetic_reference.json")["genes"]
HGNC = {g["symbol"]: g["hgnc_id"] for g in GENES}
CASE = fixture("case_3c_input.json")
RECORDED = PanelSourcePolicy(terms_decision_recorded=True)


class CountingTransport:
    def __init__(self, body=None, status=200):
        self.requests = []
        self._body, self._status = body if body is not None else PANEL, status

    def send(self, request):
        self.requests.append(request)
        return Response(self._status, (("content-type", "application/json"),), json.dumps(self._body).encode("utf-8"), "replay:SYNTHETIC")


def fetch(transport, settings=None, panel_id=9001):
    return pa.fetch_panel(transport, panel_id, settings=settings, clock=lambda: NOW, hgnc_ids=HGNC)


def test_under_the_default_the_adapter_is_held_and_no_request_is_even_built():
    transport = CountingTransport()
    with pytest.raises(pa.PanelHeld) as caught:
        fetch(transport)
    assert transport.requests == [] and caught.value.code == "PANEL_TERMS_REFUSED"
    row = caught.value.abstention
    assert row["code"] == "PANEL_TERMS_REFUSED" and row["panel"] == "PANELAPP-9001"
    assert row["message"] == SB2_MESSAGES["PANEL_TERMS_REFUSED"].format(panel="PANELAPP-9001")  # the exact text of SB2 section 5


def test_a_recorded_terms_decision_changes_the_output_and_the_request_goes_to_the_replay_transport():
    transport = CountingTransport()
    snapshot = fetch(transport, RECORDED)
    assert len(transport.requests) == 1 and transport.requests[0].url.endswith("/panels/9001/versions/") and transport.requests[0].method == "GET"
    assert snapshot["terms_recorded"] is True and snapshot["panel_id"] == "PANELAPP-9001"
    assert RECORDED.stamp()["label"] == "OWNER_VALUE_NOT_THE_DEFAULT" and PanelSourcePolicy().stamp()["label"] == "DEFAULT_ASSUMED"


def test_the_snapshot_is_class_u_with_history_none_and_a_content_digest_of_its_entries():
    snapshot = fetch(CountingTransport(), RECORDED)
    assert (snapshot["licence_class"], snapshot["history"], snapshot["export"]) == ("U", "none", "hash_only")
    assert snapshot["term_map"] == pa.LEGACY_TERM_MAP and len(snapshot["content_sha256"]) == 64
    assert snapshot["origin"] == "replay:SYNTHETIC"
    other = dict(PANEL, genes=PANEL["genes"][:2])
    assert fetch(CountingTransport(other), RECORDED)["content_sha256"] != snapshot["content_sha256"]


def test_a_symbol_without_a_hgnc_id_is_left_out_not_guessed():
    snapshot = fetch(CountingTransport(), RECORDED)
    assert [e["symbol"] for e in snapshot["entries"]] == ["SYNGENE1", "SYNGENE2", "SYNGENE3", "SYNGENE6"]  # SYNGENE9 has no id in the table
    assert [e["hgnc_id"] for e in snapshot["entries"]] == sorted(e["hgnc_id"] for e in snapshot["entries"])


def test_the_snapshot_runs_through_the_r12_engine_and_an_unmapped_term_is_reported_not_guessed():
    snapshot = fetch(CountingTransport(), RECORDED)
    out = run_tiering([snapshot], GENES, CASE, use=[snapshot["panel_id"]], run_utc="2026-12-25T00:00:00Z")
    assert out["counts"]["in"] == 10 and out["verdict"] == "complete"
    assert out["panel_stamp"][0]["unmapped_terms"] == ["Provisional"]  # the legacy map is UNVERIFIED and holds three terms only


def test_the_same_snapshot_without_the_recorded_flag_is_refused_by_the_engine():
    snapshot = fetch(CountingTransport(), RECORDED)
    unrecorded = dict(snapshot, terms_recorded=False)
    out = run_tiering([unrecorded], GENES, CASE, use=[snapshot["panel_id"]], run_utc="2026-12-25T00:00:00Z")
    assert any(a["code"] == "PANEL_TERMS_REFUSED" for a in out["abstentions"]) and out["counts"]["P1"] == 0


@pytest.mark.parametrize("bad", [0, -1, True, "9001", 10**10, None, 1.5])
def test_a_panel_id_that_is_not_a_positive_integer_is_refused(bad):
    with pytest.raises(InvalidArgumentError):
        pa.PanelAppAdapter().build_request(panel_id=bad)


@pytest.mark.parametrize(
    "body",
    [
        {"id": 1, "genes": []},
        {"version": "1", "genes": []},
        {"id": 1, "version": "1", "genes": [{"confidence_level": "High"}]},
        {"id": 1, "version": "1", "genes": "x"},
        [],
    ],
)
def test_a_response_in_an_unexpected_shape_is_a_parse_error(body):
    from genoarch_connectors.errors import ParseError

    with pytest.raises(ParseError):
        fetch(CountingTransport(body), RECORDED)


def test_the_adapter_policy_is_class_d_with_the_terms_unverified_and_the_shape_unverified():
    assert pa.POLICY.licence_class == "D" and pa.POLICY.egress_level == "E0"
    assert any("endpoint path" in item for item in pa.POLICY.unverified) and any("terms of use" in item.lower() for item in pa.POLICY.unverified)
    assert pa.POLICY.licence_taint == "restricted_terms_unverified"
    assert "non-commercial" in pa.POLICY.terms_note


def test_a_panel_held_in_selection_policy_terms_is_a_separate_setting_from_the_selection_mode():
    assert PanelSelectionPolicy().mode == "tier" and PanelSourcePolicy().terms_decision_recorded is False
