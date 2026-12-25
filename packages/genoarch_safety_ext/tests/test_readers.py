"""Readers of this package: the ClinGen table (B5), the openFDA read policy (B4), PheWAS locus context and the organ table (B6), and the trial stop
ledger (B10). Every input is a SYNTHETIC fixture or a constructed value; no test reads a network."""

from __future__ import annotations

import dataclasses
from datetime import date, timedelta

import pytest
from genoarch_safety import SourceOutcome, rules
from genoarch_safety.sources import SOURCES
from genoarch_safety_ext import (
    ASSUMED_LABEL,
    DEFAULTS,
    LIMITS,
    SET_LABEL,
    ClinGenRecord,
    ClinGenTableReader,
    ColumnMap,
    OrganTable,
    OrganTableReader,
    RawSearchReader,
    Settings,
    TableError,
    locus_context,
    make_quota,
    parse_table,
    plan_quota,
    review_sample,
    shown_not_flagged,
    stop_reason_ledger,
    summarise_review,
    window_query,
)
from genoarch_safety_ext import fixtures as F
from genoarch_safety_ext.openfda import REASON_HARMONISED_ABSENT, daily_cap, harmonised_present, needs_raw_search
from genoarch_safety_ext.phewas import EMPTY_ORGAN_TABLE

from .helpers import clock, example_input, run

TABLE = F.clingen_table_text()


class Scripted:
    """An inner reader that answers from a table keyed by the source key and records the keys it was asked for."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def read(self, spec, subject, *, as_of):
        self.calls.append(spec.key)
        return self.answers[spec.key]


def named(name):
    return next(s for s in example_input().subjects if s.name == name)


def reading_of(key):
    return next(r for r in run().base.readings if r.source_key == key)


def with_blocks(key, blocks, **changes):
    return dataclasses.replace(reading_of(key), blocks=blocks, **changes)


# ------------------------------------------------------------------------------------------------------------------------------- ClinGen table (B5)


def test_the_example_table_parses_to_three_records_a_header_date_and_a_digest():
    table = parse_table(TABLE)
    assert table.header_date == "2026-12-23"
    assert [r.symbol for r in table.records] == ["GENE_C", "GENE_E", "GENE_P"]
    assert len(table.text_digest) == 64 and table.pin.startswith("ClinGen gene curation list dated 2026-12-23")
    assert table.lookup("GENE_E").hi_score == 30
    assert table.lookup("NOT_IN_THE_TABLE") is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: t.replace("#header_date: 2026-12-23\n", ""),
        lambda t: t.replace("2026-12-23", "soon"),
        lambda t: t.replace("ts_score", "ts_value"),
        lambda t: t.replace("hgnc_id\thi_score", "hgnc_id\thgnc_id"),
        lambda t: t + "GENE_C\tSYNTH:HGNC_C2\t0\t0\t\t\n",
        lambda t: t + "GENE_Q\tSYNTH:HGNC_Q\t0\n",
        lambda t: t + "\tSYNTH:HGNC_Q\t0\t0\t\t\n",
        lambda t: t.replace("\t30\t", "\tthirty\t"),
        lambda t: "#header_date: 2026-12-23\n",
    ],
    ids=["no_header_date", "bad_header_date", "missing_column", "repeated_column", "repeated_gene", "short_row", "empty_symbol", "bad_score", "no_header_row"],
)
def test_a_table_that_breaks_a_rule_is_refused_and_the_message_repeats_no_cell(mutate):
    with pytest.raises(TableError) as caught:
        parse_table(mutate(TABLE))
    assert "thirty" not in str(caught.value) and "GENE_" not in str(caught.value)


def test_a_column_map_is_the_only_place_that_names_the_columns():
    renamed = TABLE
    for old, new in (
        ("gene_symbol", "Gene"),
        ("hgnc_id", "HGNC"),
        ("hi_score", "HI"),
        ("ts_score", "TS"),
        ("hi_disease_label", "HIL"),
        ("ts_disease_id", "TSD"),
    ):
        renamed = renamed.replace(old, new)
    columns = ColumnMap("Gene", "HGNC", "HI", "TS", "HIL", "TSD")
    assert parse_table(renamed, columns).records == parse_table(TABLE).records
    with pytest.raises(TableError):
        parse_table(renamed)


def test_shown_not_flagged_covers_30_40_and_a_zero_beside_a_disease_id_and_nothing_else():
    table = parse_table(TABLE)
    rows = shown_not_flagged(table.lookup("GENE_E"))
    assert [(r["side"], r["source_value"]) for r in rows] == [("haploinsufficiency", "30"), ("triplosensitivity", "0")]
    assert rows[0]["shown_as"] == rules.CLINGEN_SHOWN_NOT_FLAGGED[30]
    assert rows[1]["shown_as"].startswith("not graded")
    only_ts = shown_not_flagged(table.lookup("GENE_P"))  # a zero with no disease label on the HI side is not shown
    assert [(r["side"], r["source_value"]) for r in only_ts] == [("triplosensitivity", "0")]
    assert shown_not_flagged(table.lookup("GENE_C")) == []  # scores 3 and 2 are flags in the base package, never "shown, not flagged"
    assert shown_not_flagged(ClinGenRecord("GENE_Q", "SYNTH:HGNC_Q", 40, None, "", ""))[0]["shown_as"] == rules.CLINGEN_SHOWN_NOT_FLAGGED[40]
    assert shown_not_flagged(ClinGenRecord("GENE_Q", "SYNTH:HGNC_Q", None, None, "", "")) == []


def test_the_table_reader_answers_only_the_clingen_source_and_passes_everything_else_through():
    inner = Scripted({"ot_target": SourceOutcome("ot_target", "NOT_ASSESSABLE", "inner")})
    reader = ClinGenTableReader(inner, parse_table(TABLE), clock)
    found = reader.read(SOURCES["clingen"], named("GENE_E"), as_of=None)
    assert (found.status, found.reading.total_rows, inner.calls) == ("ASSESSED", 1, [])
    missing = reader.read(SOURCES["clingen"], named("GENE_D"), as_of=None)
    assert (missing.status, missing.reading.total_rows) == ("ASSESSED", 0)  # zero rows; the base module turns this into a typed gap
    assert reader.read(SOURCES["ot_target"], named("GENE_E"), as_of=None).reason == "inner"
    assert inner.calls == ["ot_target"]


def test_the_table_reader_has_no_historical_release_before_its_header_date():
    reader = ClinGenTableReader(Scripted({}), parse_table(TABLE), clock)
    before = reader.read(SOURCES["clingen"], named("GENE_E"), as_of="2026-12-22")
    assert (before.status, before.reason, before.reading) == ("NOT_ASSESSABLE", "no_historical_release", None)
    assert reader.read(SOURCES["clingen"], named("GENE_E"), as_of="2026-12-24").status == "ASSESSED"


# ------------------------------------------------------------------------------------------------------------------------------ openFDA policy (B4)


def test_the_limits_are_the_figures_of_s14_3_and_the_cap_follows_the_key_setting():
    assert (LIMITS.per_minute, LIMITS.per_day_unkeyed, LIMITS.per_day_keyed) == (240, 1000, 120000)
    assert daily_cap(DEFAULTS) == 1000
    assert daily_cap(Settings(openfda_platform_key=True)) == 120000


def test_the_quota_plan_compares_requests_with_the_cap_and_carries_the_decision_label():
    plan = plan_quota(70, 14, DEFAULTS)
    assert (plan.requests_needed, plan.cap, plan.fits, plan.compounds_per_day) == (980, 1000, True, 71)
    assert (plan.decision_id, plan.label) == ("S14:O2", ASSUMED_LABEL)
    assert plan_quota(80, 14, DEFAULTS).fits is False
    keyed = plan_quota(80, 14, Settings(openfda_platform_key=True))
    assert (keyed.fits, keyed.cap, keyed.label) == (True, 120000, SET_LABEL)
    assert plan.to_dict()["decision_id"] == "S14:O2"


@pytest.mark.parametrize("args", [(-1, 14), (True, 14), (5, 0), (5, True), (5, 1.5), ("5", 3)])
def test_the_quota_plan_refuses_an_input_that_is_not_a_count(args):
    with pytest.raises(ValueError):
        plan_quota(*args, DEFAULTS)


def test_the_counter_stops_at_the_cap_and_starts_again_on_the_next_date():
    today = [date(2026, 12, 23)]
    quota = make_quota(DEFAULTS, lambda: today[0])
    assert quota.limit == 1000
    assert all(quota.try_consume() for _ in range(1000))
    assert quota.try_consume() is False and quota.used == 1000
    today[0] += timedelta(days=1)
    assert quota.try_consume() is True and quota.used == 1
    assert make_quota(Settings(openfda_platform_key=True), lambda: today[0]).limit == 120000


def test_the_as_of_window_is_written_in_the_s14_6_notation_and_a_bad_date_is_refused():
    assert window_query("2022-01-01") == "receivedate:[* TO 2022-01-01]"
    assert window_query(None) is None
    for bad in ("not-a-date", "2026-02-30", "2026-13-01"):
        with pytest.raises(ValueError):
            window_query(bad)


def test_a_second_read_is_needed_in_the_three_cases_of_s14_7_and_in_no_other():
    label = reading_of("fda_label")
    assert harmonised_present(label)
    assert not needs_raw_search(SourceOutcome("fda_label", "ASSESSED", "", label))
    stripped = dataclasses.replace(label, blocks={"labels": [{"set_id": "SYNTH:SET_1"}]})
    assert not harmonised_present(stripped) and needs_raw_search(SourceOutcome("fda_label", "ASSESSED", "", stripped))
    empty_name_only = dataclasses.replace(label, join="name_only", total_rows=0, blocks={"labels": []})
    assert needs_raw_search(SourceOutcome("fda_label", "ASSESSED", "", empty_name_only))
    assert needs_raw_search(SourceOutcome("fda_label", "NOT_ASSESSABLE", "x"))
    assert not needs_raw_search(SourceOutcome("fda_label", "NOT_ASSESSED_ERROR", "HTTP 500"))
    assert not needs_raw_search(SourceOutcome("fda_label", "NOT_ASSESSED_LICENCE", "gated"))


def test_the_raw_search_read_is_used_when_it_gives_a_harmonised_block_and_logs_codes_only():
    label = reading_of("fda_label")
    stripped = dataclasses.replace(label, blocks={"labels": [{"set_id": "SYNTH:SET_1"}]})
    inner = Scripted(
        {
            "fda_label": SourceOutcome("fda_label", "ASSESSED", "", stripped),
            "fda_label_raw": SourceOutcome("fda_label_raw", "ASSESSED", "", dataclasses.replace(label, source_key="fda_label_raw")),
        }
    )
    reader = RawSearchReader(inner)
    out = reader.read(SOURCES["fda_label"], named("SYNTHAMIDE"), as_of=None)
    assert inner.calls == ["fda_label", "fda_label_raw"]
    assert (out.status, out.reading.source_key) == ("ASSESSED", "fda_label")
    assert reader.log == [{"first_read": "ASSESSED", "raw_read": "ASSESSED", "result": "used"}]
    assert "SYNTHAMIDE" not in repr(reader.log)


def test_a_label_that_stays_without_the_block_is_not_assessable_and_never_no_label():
    label = reading_of("fda_label")
    stripped = dataclasses.replace(label, blocks={"labels": [{"set_id": "SYNTH:SET_1"}]})
    for raw in (SourceOutcome("fda_label_raw", "ASSESSED", "", stripped), SourceOutcome("fda_label_raw", "NOT_ASSESSED_ERROR", "HTTP 500")):
        inner = Scripted({"fda_label": SourceOutcome("fda_label", "ASSESSED", "", stripped), "fda_label_raw": raw})
        reader = RawSearchReader(inner)
        out = reader.read(SOURCES["fda_label"], named("SYNTHAMIDE"), as_of=None)
        assert (out.status, out.reason) == ("NOT_ASSESSABLE", REASON_HARMONISED_ABSENT)
        assert reader.log[0]["result"] == "not_usable"
    assert "no label" in REASON_HARMONISED_ABSENT and "not the same" in REASON_HARMONISED_ABSENT


def test_the_raw_search_reader_leaves_a_good_first_read_and_every_other_source_alone():
    label = reading_of("fda_label")
    inner = Scripted({"fda_label": SourceOutcome("fda_label", "ASSESSED", "", label), "faers": SourceOutcome("faers", "NOT_ASSESSABLE", "x")})
    reader = RawSearchReader(inner)
    assert reader.read(SOURCES["fda_label"], named("SYNTHAMIDE"), as_of=None).reading is label
    assert reader.read(SOURCES["faers"], named("SYNTHAMIDE"), as_of=None).status == "NOT_ASSESSABLE"
    assert inner.calls == ["fda_label", "faers"] and reader.log == []


# ------------------------------------------------------------------------------------------------------------------------- PheWAS context (B6)


def gwas_reading(rows, context=None):
    return with_blocks("gwas", {"associations": rows}, context={"gene_start": 100_000, "gene_end": 120_000} if context is None else context)


def test_locus_context_keeps_what_the_flag_rule_sets_aside_and_never_a_flag_row():
    rows = [
        {"variant": "SYNTH:V1", "trait": "t1", "pos": 110_000, "mlogp": 8.0},  # inside and strong: a flag of the base package, not context
        {"variant": "SYNTH:V2", "trait": "t2", "pos": 110_500, "mlogp": 5.0},
        {"variant": "SYNTH:V3", "trait": "t3", "pos": 135_000, "mlogp": 9.0},
        {"variant": "SYNTH:V4", "trait": "t4", "pos": 40_000, "mlogp": 9.0},
        {"variant": "SYNTH:V5", "trait": "t5", "pos": 400_000, "mlogp": 9.0},
        {"variant": "SYNTH:V3", "trait": "t3", "pos": 135_000, "mlogp": 9.0},  # a repeat is listed once
        {"variant": "SYNTH:V6", "trait": "t6", "pos": "x", "mlogp": 9.0},  # not a position: skipped
        {"variant": "SYNTH:V7", "trait": "t7", "pos": 110_000, "mlogp": True},  # not a number: skipped
    ]
    out = locus_context(gwas_reading(rows), example_input().params, catalogue="GWAS Catalog")
    by = {r["variant"]: r for r in out}
    assert sorted(by) == ["SYNTH:V2", "SYNTH:V3", "SYNTH:V4", "SYNTH:V5"] and len(out) == 4
    assert (by["SYNTH:V2"]["reason"], by["SYNTH:V2"]["distance_bp"]) == ("below_threshold", 0)
    assert (by["SYNTH:V3"]["distance_bp"], by["SYNTH:V3"]["within_region"]) == (15_000, True)
    assert by["SYNTH:V4"]["distance_bp"] == 60_000
    assert (by["SYNTH:V5"]["distance_bp"], by["SYNTH:V5"]["within_region"]) == (280_000, False)
    assert all("not a flag" in r["note"] for r in out) and [r["variant"] for r in out] == sorted(by)


@pytest.mark.parametrize("context", [{}, {"gene_start": True, "gene_end": 5}, {"gene_start": 10, "gene_end": 5}, {"gene_start": "1", "gene_end": 5}])
def test_locus_context_is_empty_when_the_gene_bounds_are_not_usable(context):
    rows = [{"variant": "SYNTH:V3", "trait": "t3", "pos": 135_000, "mlogp": 9.0}]
    assert locus_context(gwas_reading(rows, context), example_input().params, catalogue="GWAS Catalog") == []


def test_an_organ_table_matches_a_trait_text_exactly_and_refuses_bad_rows():
    table = OrganTable.from_pairs({" Synthetic  Endpoint B ": "liver"})
    assert table.label_for("synthetic endpoint b") == "liver"
    assert table.label_for("synthetic endpoint") is None  # no similarity matching
    for bad in ({"a": "x", "A ": "y"}, {"": "liver"}, {"t": " "}, {"t": "x" * 81}):
        with pytest.raises(ValueError):
            OrganTable.from_pairs(bad)
    assert EMPTY_ORGAN_TABLE.pairs == {}


def test_the_organ_reader_fills_a_missing_organ_for_listed_traits_in_the_two_catalogues_only():
    rows = [
        {"variant": "SYNTH:V1", "trait": "synthetic endpoint B", "pos": 1, "mlogp": 9.0},
        {"variant": "SYNTH:V2", "trait": "an unlisted trait", "pos": 1, "mlogp": 9.0},
        {"variant": "SYNTH:V3", "trait": "synthetic endpoint B", "pos": 1, "mlogp": 9.0, "organ": "kidney"},
    ]
    reading = gwas_reading(rows)
    outcome = SourceOutcome("gwas", "ASSESSED", "", reading)
    inner = Scripted({"gwas": outcome, "finngen": outcome, "ot_target": SourceOutcome("ot_target", "ASSESSED", "", reading)})
    reader = OrganTableReader(inner, OrganTable.from_pairs({"synthetic endpoint B": "liver"}))
    for key in ("gwas", "finngen"):
        got = reader.read(SOURCES[key], named("GENE_E"), as_of=None).reading.blocks["associations"]
        assert [r.get("organ") for r in got] == ["liver", None, "kidney"]
    assert reader.read(SOURCES["ot_target"], named("GENE_E"), as_of=None).reading is reading
    assert OrganTableReader(inner, EMPTY_ORGAN_TABLE).read(SOURCES["gwas"], named("GENE_E"), as_of=None).reading is reading


def test_the_organ_reader_passes_a_gap_through():
    gap = SourceOutcome("gwas", "NOT_ASSESSED_ERROR", "HTTP 500")
    reader = OrganTableReader(Scripted({"gwas": gap}), OrganTable.from_pairs({"t": "liver"}))
    assert reader.read(SOURCES["gwas"], named("GENE_E"), as_of=None) is gap


# ----------------------------------------------------------------------------------------------------------------------- trial stop ledger (B10)


def trial_reading(studies):
    return with_blocks("ctgov", {"studies": studies})


def example_studies():
    return F._trials_body()["blocks"]["studies"]


def test_the_ledger_counts_every_stopped_trial_and_lists_the_ones_no_rule_placed():
    ledger = stop_reason_ledger(trial_reading(example_studies()))
    assert (ledger.n_studies, ledger.n_stopped) == (5, 4)
    assert dict(ledger.by_class) == {"safety": 1, "efficacy": 0, "business": 1, "other": 1}
    assert ledger.unclassified_ids == ("SYNTH:NCT_E",) and ledger.no_reason_ids == ("SYNTH:NCT_D",)
    assert sum(ledger.by_class.values()) + len(ledger.no_reason_ids) == ledger.n_stopped
    data = ledger.to_dict()
    assert "UNVERIFIED" in data["status"] and "not found fine" in data["note"]


def test_the_ledger_counts_result_groups_with_events_and_ignores_malformed_rows():
    studies = [
        {"nctId": "SYNTH:NCT_G", "overallStatus": "COMPLETED", "resultsGroups": [{"affected": 3}, {"affected": 0}, {"affected": "x"}, "y"]},
        "not a row",
        {"nctId": "SYNTH:NCT_H", "overallStatus": "TERMINATED", "whyStopped": "   "},
    ]
    ledger = stop_reason_ledger(trial_reading(studies))
    assert (ledger.n_groups_with_events, ledger.n_stopped, ledger.no_reason_ids) == (1, 1, ("SYNTH:NCT_H",))


def test_the_review_sample_is_deterministic_holds_only_stopped_trials_with_a_reason_and_starts_unjudged():
    reading = trial_reading(example_studies())
    first = review_sample(reading, 10, salt="s")
    assert first == review_sample(reading, 10, salt="s")
    assert sorted(i["nct"] for i in first) == ["SYNTH:NCT_A", "SYNTH:NCT_C", "SYNTH:NCT_E"]  # no completed trial, no stopped trial without a reason
    assert all(i["review_result"] is None for i in first)
    assert len(review_sample(reading, 2, salt="s")) == 2 and review_sample(reading, 0, salt="s") == []
    orders = {tuple(i["nct"] for i in review_sample(reading, 3, salt=s)) for s in ("a", "b", "c", "d", "e", "f", "g", "h")}
    assert len(orders) > 1  # the salt decides the order


@pytest.mark.parametrize("n", [-1, True, 1.5, "2"])
def test_the_review_sample_refuses_a_size_that_is_not_a_count(n):
    with pytest.raises(ValueError):
        review_sample(trial_reading(example_studies()), n, salt="s")


def test_a_review_summary_says_unreviewed_until_a_person_judges_and_never_gives_an_accuracy_figure():
    sample = review_sample(trial_reading(example_studies()), 3, salt="s")
    none = summarise_review(sample, {})
    assert (none["status"], none["n_reviewed"], none["n_sampled"]) == ("UNREVIEWED", 0, 3)
    some = summarise_review(sample, {"SYNTH:NCT_A": "agree", "SYNTH:NCT_E": "disagree"})
    assert (some["n_reviewed"], some["agree"], some["disagree"], some["unsure"]) == (2, 1, 1, 0)
    assert some["status"] == "2 of 3 read by a person; not a measure of accuracy"
    assert not any(isinstance(v, float) for v in some.values())
    for bad in ({"SYNTH:NCT_A": "maybe"}, {"SYNTH:NOT_SAMPLED": "agree"}):
        with pytest.raises(ValueError):
            summarise_review(sample, bad)
