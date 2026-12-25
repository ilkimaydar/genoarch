"""SB5-12 (6a upload intake, mapping check, attestation gate, 4g hand-off; D5) and SB5-13 (score snapshot, licence gate; D6)."""

import json
from datetime import date

import pytest
from _ext_util import EXAMPLES, load
from genoarch_reconcile.models_sb5 import Attestations
from genoarch_reconcile_ext import defaults, intake6a, mavedb
from hypothesis import HealthCheck, given, seed, settings
from hypothesis import strategies as st

CSV = (EXAMPLES / "assay_upload.synthetic.csv").read_text(encoding="utf-8")
ALL_TRUE = Attestations(human_confirmed=True, mechanism_match=True, assay_class_applicable=True, controls_independent=True)
PROP = settings(max_examples=50, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
CASE = {"case_id": "CASE-1", "knowledge_asof": date(2026, 12, 23), "case_transcript": "NM_SYNTH0002.1", "case_hgvs_p": "p.Arg123Cys"}


def inp(**kw):
    rows, _ = intake6a.parse_upload(CSV)
    return intake6a.build_input(rows, **{**CASE, **kw})


def test_parse_upload_reads_rows_by_column_name_and_skips_the_notice():
    rows, flags = intake6a.parse_upload(CSV)
    assert [r["assay_id"] for r in rows] == ["SYNTH-U1", "SYNTH-U2", "SYNTH-U3"] and flags == []
    assert rows[0]["citation"] == "SYNTH report, doi:10.0000/synth.0001"  # a quoted comma is kept


def test_a_missing_column_is_named_and_a_value_never_appears_in_the_message():
    bad = CSV.replace("n_p_abnormal", "n_p_abnorma1")
    with pytest.raises(intake6a.UploadError) as ei:
        intake6a.parse_upload(bad)
    assert "n_p_abnormal" in str(ei.value) and "SYNTH-U1" not in str(ei.value)
    with pytest.raises(intake6a.UploadError):
        intake6a.parse_upload("")


def test_attestation_columns_in_a_file_are_ignored_and_flagged_never_read():
    lines = CSV.splitlines()
    forged = "\n".join([lines[0], lines[1] + ",human_confirmed", *[ln + ",true" for ln in lines[2:]]]) + "\n"
    rows, flags = intake6a.parse_upload(forged)
    assert flags == ["ATTESTATION_COLUMNS_IGNORED"] and all("human_confirmed" not in r for r in rows)
    built = intake6a.build_input(rows, **CASE)
    assert all(a.attest.human_confirmed is False for a in built.assays)


def test_a_bad_count_or_flag_is_named_by_row_and_column_only():
    rows, _ = intake6a.parse_upload(CSV)
    rows[1] = {**rows[1], "n_p_abnormal": "eleven", "plate_negative": "maybe"}
    with pytest.raises(intake6a.UploadError) as ei:
        intake6a.build_input(rows, **CASE)
    assert "row 2" in str(ei.value) and "eleven" not in str(ei.value)
    rows[1] = {**rows[1], "plate_negative": "yes", "n_p_abnormal": "-1"}
    with pytest.raises(intake6a.UploadError):
        intake6a.build_input(rows, **CASE)


@pytest.mark.parametrize(
    ("a_tx", "a_var", "c_tx", "c_var", "status"),
    [
        ("NM_SYNTH0002.1", "p.Arg123Cys", "NM_SYNTH0002.1", "p.Arg123Cys", "exact"),
        ("NM_SYNTH0002.1", "p.Arg123Cys", "NM_SYNTH0002.2", "p.Arg123Cys", "approximate"),
        ("NM_SYNTH0002.1", "p.Arg123Cys", "NM_SYNTH0099.1", "p.Arg123Cys", "none"),
        ("NM_SYNTH0002.1", "p.Arg123Ser", "NM_SYNTH0002.1", "p.Arg123Cys", "none"),
        ("NM_SYNTH0002.1", "p.R123C", "NM_SYNTH0002.1", "p.R123C", "none"),
        ("NM_SYNTH0002.1", "p.Arg123Cys", "NM_SYNTH0002.1", "c.367C>T", "none"),
        ("bad accession!", "p.Arg123Cys", "NM_SYNTH0002.1", "p.Arg123Cys", "none"),
    ],
)
def test_mapping_check(a_tx, a_var, c_tx, c_var, status):
    assert intake6a.check_mapping(a_tx, a_var, c_tx, c_var).status == status


def test_without_attestations_every_assay_awaits_a_person_and_nothing_counts():
    res = intake6a.run_intake(inp())
    assert res.output.drafts == [] and res.pending == []
    assert all(a.abstained for a in res.output.assessments)
    assert res.research_use_only is True


def test_with_a_persons_attestations_and_the_all_entered_flag_one_draft_goes_to_the_pending_lane_unconfirmed():
    att = {"SYNTH-U1": ALL_TRUE}
    res = intake6a.run_intake(inp(attestations=att, all_results_entered=True))
    assert [a.abstained for a in res.output.assessments] == [False, True, True]
    assert [a.code for a in res.output.assessments][1:] == ["VARIANT_NOT_MAPPABLE", "VARIANT_NOT_MAPPABLE"]
    assert len(res.output.drafts) == 1 and len(res.pending) == 1
    p = res.pending[0]
    assert (
        p.lane == "pending" and p.draft.confirmed is False and p.draft.label == "user-supplied, not recomputed" and p.citation_ref == "doi:10.0000/synth.0001"
    )


def test_decision_d5_none_lane_returns_assessments_without_drafts():
    att = {"SYNTH-U1": ALL_TRUE}
    none = defaults.DEFAULT_SETTINGS.model_copy(update={"draft_lane": "none"})
    res = intake6a.run_intake(inp(attestations=att, all_results_entered=True), none)
    assert res.output.drafts == [] and res.pending == [] and [a.abstained for a in res.output.assessments] == [False, True, True]
    assert {d["decision_id"]: d["label"] for d in res.default_assumed}["SB5-D5"] == "CALLER_SET"


def test_a_draft_that_is_also_a_4d_candidate_is_marked_a_duplicate():
    att = {"SYNTH-U1": ALL_TRUE}
    ref = intake6a.citation_ref("SYNTH report, doi:10.0000/synth.0001")
    dup = intake6a.run_intake(inp(attestations=att, all_results_entered=True), known_4d=[("1-2000300-T-C", ref)])
    fresh = intake6a.run_intake(inp(attestations=att, all_results_entered=True), known_4d=[("1-2000300-T-C", "doi:10.0000/other")])
    assert dup.pending[0].duplicate_of_4d is True and fresh.pending[0].duplicate_of_4d is False


def test_citation_ref_prefers_the_doi_in_lower_case_and_falls_back_to_a_digest_of_the_text():
    assert intake6a.citation_ref("see doi:10.1186/ABC.1)") == "doi:10.1186/abc.1"
    assert intake6a.citation_ref("see 10.1186/ABC.1.") == "doi:10.1186/abc.1"
    t = intake6a.citation_ref("Some  Lab, unpublished")
    assert t.startswith("text:") and t == intake6a.citation_ref("some lab, unpublished") and len(t) == 5 + 16


@seed(20261225)
@PROP
@given(st.from_regex(r"[A-Za-z0-9 ,.;:()/-]{0,60}", fullmatch=True))
def test_property_citation_ref_is_deterministic_and_case_blind(text):
    assert intake6a.citation_ref(text) == intake6a.citation_ref(text)
    assert intake6a.citation_ref(text.upper()) == intake6a.citation_ref(text.lower())


# ---------------------------------------------------------------------------------------------------------------- snapshot
def snap(**kw):
    d = load("score_snapshot.synthetic.json")
    d.update(kw)
    return mavedb.parse_snapshot(json.dumps({"synthetic_notice": "SYNTHETIC, not a real person", **d}))


def test_snapshot_parses_and_marks_the_fixture():
    s = snap()
    assert s.fixture and s.licence_status == "UNVERIFIED" and s.sets[0].calibration.refitted is False
    raw = json.dumps({k: v for k, v in load("score_snapshot.synthetic.json").items()})
    assert mavedb.parse_snapshot(raw).fixture is False


def test_bad_snapshot_text_names_fields_not_values():
    with pytest.raises(mavedb.SnapshotError) as ei:
        mavedb.parse_snapshot('{"snapshot_date": "2026-13-45", "sets": []}')
    assert "snapshot_date" in str(ei.value) and "2026-13-45" not in str(ei.value)
    with pytest.raises(mavedb.SnapshotError):
        mavedb.parse_snapshot("[1, 2]")
    with pytest.raises(mavedb.SnapshotError):
        mavedb.parse_snapshot("{not json")


def test_select_snapshot_is_on_or_before_and_never_later():
    a, b = snap(snapshot_date="2026-06-01"), snap(snapshot_date="2026-11-01")
    ch, got = mavedb.select_snapshot([a, b], date(2026, 12, 23))
    assert ch.mode == "approximate" and got.snapshot_date == date(2026, 11, 1) and ch.snapshot_gap_days == 52
    ch, got = mavedb.select_snapshot([a, b], date(2026, 11, 1))
    assert ch.mode == "exact" and ch.snapshot_gap_days == 0
    ch, got = mavedb.select_snapshot([a, b], date(2026, 5, 31))
    assert ch.mode == "refused" and got is None and ch.reason


def test_decision_d6_default_blocks_snapshot_lookups_and_the_other_value_allows_a_fixture():
    s = snap()
    assert mavedb.gate(s).allowed is False and "upload" in mavedb.gate(s).reasons[0]
    on = defaults.DEFAULT_SETTINGS.model_copy(update={"mavedb_path": "snapshot"})
    assert mavedb.gate(s, on).allowed is True and mavedb.gate(s, on).default_assumed[0]["label"] == "CALLER_SET"


def test_the_licence_gate_blocks_real_looking_data_until_an_owner_marks_it_cleared():
    on = defaults.DEFAULT_SETTINGS.model_copy(update={"mavedb_path": "snapshot"})
    real = mavedb.parse_snapshot(json.dumps({k: v for k, v in load("score_snapshot.synthetic.json").items()}))
    assert mavedb.gate(real, on).allowed is False and any("licence" in r for r in mavedb.gate(real, on).reasons)
    cleared = real.model_copy(update={"licence_status": "CLEARED_BY_OWNER"})
    assert mavedb.gate(cleared, on).allowed is True


def test_lookup_classes_by_the_supplied_thresholds_and_never_guesses():
    s = snap().sets[0]
    assert mavedb.lookup(s, "p.Arg123Cys").result == "abnormal"
    assert mavedb.lookup(s, "p.Arg123Ser").result == "normal"
    assert mavedb.lookup(s, "p.Gly45Asp").result == "indeterminate"
    miss = mavedb.lookup(s, "p.Gly99Asp")
    assert miss.result == "not_in_set" and miss.score is None
    nocal = mavedb.lookup(s.model_copy(update={"calibration": None}), "p.Arg123Cys")
    assert nocal.result == "indeterminate" and nocal.calibration_provenance is None
    assert mavedb.lookup(s, "p.Arg123Cys").source_label == "snapshot value, not a live lookup"
    on = defaults.DEFAULT_SETTINGS.model_copy(update={"mavedb_path": "snapshot"})
    assert (
        mavedb.lookup(s, "p.Arg123Cys").default_assumed[0]["decision_id"] == "SB5-D6"
        and mavedb.lookup(s, "p.Arg123Cys", on).default_assumed[0]["label"] == "CALLER_SET"
    )
    assert mavedb.lookup(s, "p.Gly99Asp").default_assumed[0]["label"] == "DEFAULT_ASSUMED"


@seed(20261225)
@PROP
@given(st.floats(-5, 5, allow_nan=False), st.floats(-5, 5, allow_nan=False))
def test_property_classification_is_monotone_in_the_score(x, y):
    cal = mavedb.Calibration(provenance="p", abnormal_at_or_below=-0.5, normal_at_or_above=0.5)
    order = {"abnormal": 0, "indeterminate": 1, "normal": 2}
    lo, hi = sorted((x, y))
    assert order[mavedb.classify(lo, cal)] <= order[mavedb.classify(hi, cal)]


def test_a_snapshot_row_feeds_the_intake_and_still_needs_a_persons_attestation():
    s = snap().sets[0]
    found = mavedb.lookup(s, "p.Arg123Cys")
    row = mavedb.to_upload_row(s, found, assay_id="SYNTH-M1", case_variant="1-2000300-T-C", transcript="NM_SYNTH0002.1", result_date=date(2026, 6, 1))
    built = intake6a.build_input([row], **CASE)
    assert built.assays[0].origin == "mavedb" and built.assays[0].attest.human_confirmed is False
    res = intake6a.run_intake(built)
    assert res.output.assessments[0].abstained is True and res.pending == []


def test_no_row_for_a_missing_score_or_for_a_set_without_thresholds():
    s = snap().sets[0]
    with pytest.raises(ValueError):
        mavedb.to_upload_row(
            s, mavedb.lookup(s, "p.Gly99Asp"), assay_id="A", case_variant="1-2000300-T-C", transcript="NM_SYNTH0002.1", result_date=date(2026, 6, 1)
        )
    nocal = s.model_copy(update={"calibration": None})
    with pytest.raises(ValueError):
        mavedb.to_upload_row(
            nocal, mavedb.lookup(nocal, "p.Arg123Cys"), assay_id="A", case_variant="1-2000300-T-C", transcript="NM_SYNTH0002.1", result_date=date(2026, 6, 1)
        )


def test_a_calibration_cannot_claim_to_be_refitted():
    with pytest.raises(Exception):
        mavedb.Calibration(provenance="p", abnormal_at_or_below=0, normal_at_or_above=1, refitted=True)


def test_sets_for_gene_and_field_map():
    assert [x.set_id for x in mavedb.sets_for_gene(snap(), "SYNTHG2")] == ["SYNTH-SET-0001"] and mavedb.sets_for_gene(snap(), "OTHER") == []
    assert set(mavedb.field_map()) == set(mavedb.FIELD_MAP)


def test_snapshot_choice_carries_the_d6_label_and_follows_the_setting():
    a = snap(snapshot_date="2026-06-01")
    ch, _ = mavedb.select_snapshot([a], date(2026, 12, 23))
    refused, none = mavedb.select_snapshot([a], date(2026, 1, 1))
    on = defaults.DEFAULT_SETTINGS.model_copy(update={"mavedb_path": "snapshot"})
    ch_on, _ = mavedb.select_snapshot([a], date(2026, 12, 23), settings=on)
    assert ch.default_assumed[0]["label"] == "DEFAULT_ASSUMED" and refused.default_assumed[0]["decision_id"] == "SB5-D6" and none is None
    assert ch_on.default_assumed[0]["label"] == "CALLER_SET"
