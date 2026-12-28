"""S15 tasks 10 and 12: orphan-register lookups and expert-centre options, both read from labelled fixtures only."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_dossier_core_ext import options, orphan
from genoarch_dossier_core_ext.assumptions import Assumptions

from ._support import ASOF, case

CASE = case()
FDA, EU = CASE["orphan"]


def test_a_dated_fixture_is_queried_and_class_d_keeps_id_link_and_digest_only():
    out = orphan.read_orphan_fixture(FDA, asof=ASOF, run_date=ASOF)
    assert out.status == "queried" and out.licence_class == "D" and out.jurisdiction == "US"
    (row,) = out.rows
    assert row.title is None and row.status_text is None
    assert row.record_id == "SYNTH-US-0001" and row.link and row.row_digest.startswith("sha256:")
    assert orphan.ABSENCE_NOTE in out.notes and orphan.DIVERGENCE_NOTE in out.notes
    assert out.assumed["label"] == "DEFAULT_ASSUMED"


def test_a_readable_class_keeps_the_text_as_quoted_source_text():
    out = orphan.read_orphan_fixture(FDA, asof=ASOF, run_date=ASOF, assumptions=Assumptions(orphan_licence_class="A"))
    (row,) = out.rows
    assert row.title is not None and row.status_text is not None
    assert out.assumed["label"] == "OWNER_VALUE"


@pytest.mark.parametrize("drop", ["read_on", "retrieved_at"])
def test_a_row_without_its_date_stamps_is_not_queried_and_never_dated_by_a_guess(drop):
    fixture = {k: v for k, v in FDA.items() if k != drop}
    out = orphan.read_orphan_fixture(fixture, asof=ASOF, run_date=ASOF)
    assert out.status == "not_queried" and out.rows == ()


def test_an_as_of_date_before_the_run_date_is_not_queried_because_the_registers_cannot_be_replayed():
    out = orphan.read_orphan_fixture(FDA, asof=date(2026, 12, 1), run_date=ASOF)
    assert out.status == "not_queried" and out.rows == ()


def test_an_unknown_source_is_a_caller_error():
    with pytest.raises(ValueError):
        orphan.read_orphan_fixture(dict(FDA, source="elsewhere"), asof=ASOF, run_date=ASOF)


def test_the_two_registers_stay_apart_and_one_missing_source_keeps_the_block_honest():
    both = orphan.combine([orphan.read_orphan_fixture(f, asof=ASOF, run_date=ASOF) for f in (EU, FDA)])
    assert both["status"] == "queried" and [s["source"] for s in both["sources"]] == ["fda_orphan_database", "eu_orphan_register"]
    one = orphan.combine([orphan.read_orphan_fixture(FDA, asof=ASOF, run_date=ASOF)])
    assert one["status"] == "not_queried" and one["not_read"] == ["eu_orphan_register"]
    assert orphan.SOURCES["eu_orphan_register"]["address"] is None


def test_the_orphan_flags_say_the_terms_and_format_are_unread():
    out = orphan.read_orphan_fixture(FDA, asof=ASOF, run_date=ASOF)
    assert out.unverified and all(f.startswith("UNVERIFIED:orphan_") for f in out.unverified)


def test_expert_centres_are_sorted_dated_and_carry_the_attribution_line():
    result = options.read_expert_centres(CASE["expert_centres"], pin_id=91)
    assert [c.id for c in result["file"].rows] == ["SYNTH-EC-001", "SYNTH-EC-002"]
    assert result["licence_class"] == "B" and "CC BY 4.0" in result["attribution"] and "UNVERIFIED" in result["attribution"]
    assert [c.id for c in options.centres_for(result["file"], ["SYNTH:DIS_2"])] == ["SYNTH-EC-002"]
    assert options.centres_for(result["file"], ["SYNTH:NONE"]) == []


@pytest.mark.parametrize("drop,code", [("release", "OPTIONS-RELEASE"), ("retrieved_at", "OPTIONS-TIME")])
def test_a_file_without_a_release_or_a_retrieval_time_is_refused(drop, code):
    with pytest.raises(options.OptionsRefused) as caught:
        options.read_expert_centres({k: v for k, v in CASE["expert_centres"].items() if k != drop}, pin_id=91)
    assert caught.value.code == code


def test_the_options_panel_prepares_only_what_s08_prepared_and_never_sends():
    panel = options.matchmaking_panel(CASE["stage_records"]["S08"])
    by_kind = {o.kind: o for o in panel}
    assert by_kind["phenopacket"].status == "prepared_not_sent" and by_kind["mme"].status == "prepared_not_sent"
    assert by_kind["genematcher"].status == "not_prepared" and by_kind["genematcher"].artefact_id is None
    assert by_kind["registry_catalogue_lookup"].status == "not_prepared"
    assert all("human_submission" in o.requires for o in panel)
    assert not any(o.status == "sent" for o in panel)


@pytest.mark.parametrize("status", ["ABSTAINED", "DENIED", "SKIPPED"])
def test_a_stopped_s08_prepares_nothing(status):
    panel = options.matchmaking_panel({"status": status, "exports": {"phenopacket": "artefact:SYN-1"}})
    assert {o.status for o in panel} == {"not_prepared"} and all(o.artefact_id is None for o in panel)
