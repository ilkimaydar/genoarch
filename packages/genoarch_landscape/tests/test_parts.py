"""Triage, matching, resolver and as-of helpers (tasks B3, B4, B5, B7, B11)."""

import itertools

import pytest
from genoarch_landscape import asof, matching, resolver, triage
from genoarch_landscape.matching import Ontology, QueueItem
from genoarch_landscape.resolver import Alignment
from genoarch_landscape.triage import RouteResult

# ----- triage ----------------------------------------------------------------------------------------------------------------------------------


def _row(route="treatable_seed", level="M1"):
    return triage.therapy_row(route, level, "SYNTH:ROW_1", source_level="SYNTH-2", source_date="2021-01")


def test_triage_found_in_any_assessed_route_even_when_another_is_unavailable():
    routes = [RouteResult("oopd_approved", "NOT_ASSESSED_ERROR"), RouteResult("treatable_seed", "ASSESSED", (_row(),))]
    got = triage.triage(routes, "2026-12-23")
    assert got["status"] == "THERAPY_FOUND" and len(got["rows"]) == 1
    assert got["scope"] == {"sources": ["treatable_seed"], "searched_on": "2026-12-23"}
    assert got["manifestation_directed"] == "NOT_ASSESSED"


def test_triage_none_found_only_when_every_requested_route_was_assessed():
    done = triage.triage(
        [RouteResult("oopd_approved", "ASSESSED"), RouteResult("treatable_seed", "ASSESSED"), RouteResult("drugcentral", "NOT_APPLICABLE")], "2026-12-23"
    )
    assert done["status"] == "NO_THERAPY_FOUND_IN_SCOPE" and done["rows"] == []
    assert done["scope"]["sources"] == ["fda_oopd_approved_products", "treatable_seed"] or len(done["scope"]["sources"]) == 2


@pytest.mark.parametrize("unavailable", ["NOT_ASSESSED_ERROR", "NOT_ASSESSED_LICENCE", "NOT_ASSESSABLE"])
def test_an_unavailable_route_is_never_worded_as_none_found(unavailable):
    got = triage.triage([RouteResult("oopd_approved", "ASSESSED"), RouteResult("treatable_seed", unavailable)], "2026-12-23")
    assert got["status"] == unavailable
    assert got["status"] != "NO_THERAPY_FOUND_IN_SCOPE"


def test_worst_unavailable_status_names_an_empty_result():
    routes = [
        RouteResult("oopd_approved", "NOT_ASSESSABLE"),
        RouteResult("openfda_label", "NOT_ASSESSED_LICENCE"),
        RouteResult("treatable_seed", "NOT_ASSESSED_ERROR"),
    ]
    assert triage.triage(routes, "2026-12-23")["status"] == "NOT_ASSESSED_ERROR"
    assert triage.triage(routes[:2], "2026-12-23")["status"] == "NOT_ASSESSED_LICENCE"


def test_no_route_requested_is_not_assessable_and_conflict_is_never_produced():
    assert triage.triage([RouteResult("oopd_approved", "NOT_APPLICABLE")], "2026-12-23")["status"] == "NOT_ASSESSABLE"
    seen = set()
    states = ("ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "NOT_APPLICABLE")
    for left, right in itertools.product(states, repeat=2):
        for rows in ((), (_row(),)):
            seen.add(
                triage.triage([RouteResult("oopd_approved", left, rows if left == "ASSESSED" else ()), RouteResult("treatable_seed", right)], "2026-12-23")[
                    "status"
                ]
            )
    assert "CONFLICT" not in seen and "THERAPY_FOUND" in seen


def test_manifestation_only_match_is_not_a_therapy_row():
    with pytest.raises(ValueError, match="M3"):
        triage.therapy_row("treatable_seed", "M3", "SYNTH:ROW_1")


def test_rows_keep_the_source_scale_verbatim_and_follow_route_order():
    row = triage.therapy_row("treatable_seed", "M2", "SYNTH:ROW_9", source_level="SYNTH-3", source_date="2021-01")
    assert row["source_level"] == "SYNTH-3" and row["match_level"] == "M2" and row["pointer"] == "SYNTH:ROW_9"
    got = triage.triage([RouteResult("treatable_seed", "ASSESSED", (row,)), RouteResult("oopd_approved", "ASSESSED", (_row("oopd_approved"),))], "2026-12-23")
    assert [r["source"] for r in got["rows"]] == [triage.THERAPY_SOURCE_NAMES["oopd_approved"][0], triage.THERAPY_SOURCE_NAMES["treatable_seed"][0]]


# ----- matching --------------------------------------------------------------------------------------------------------------------------------


def test_text_normalisation_is_case_space_and_punctuation_insensitive():
    assert matching.normalise_text("  Synthetic   Disorder, TYPE-1. ") == matching.normalise_text("synthetic disorder type-1")
    assert matching.normalise_text("A\tB\nC") == "a b c"


def test_text_maps_by_exact_synonym_only():
    synonyms = {"synthetic disorder z": ("SYNTH:ORPHA_9",), "twin": ("SYNTH:ORPHA_1", "SYNTH:ORPHA_2"), "dup": ("SYNTH:ORPHA_3", "SYNTH:ORPHA_3")}
    assert matching.map_text("Synthetic Disorder Z", synonyms) == ("SYNTH:ORPHA_9", None)
    assert matching.map_text("Twin", synonyms) == (None, "ambiguous_synonym")
    assert matching.map_text("Synthetic Disorder", synonyms) == (None, "unmapped_text")  # a partial text is not guessed
    assert matching.map_text("dup", synonyms) == ("SYNTH:ORPHA_3", None)  # the same id twice is one id


def test_match_levels_m1_m2_m3_and_none():
    onto = Ontology(parents={"A": frozenset({"G"}), "G": frozenset({"H"})}, manifestation_of={"X": frozenset({"A"})})
    assert matching.match_level("A", {"A"}, onto) == "M1"
    assert matching.match_level("G", {"A"}, onto) == "M2"
    assert matching.match_level("H", {"A"}, onto) == "M2"  # transitive
    assert matching.match_level("X", {"A"}, onto) == "M3"
    assert matching.match_level("Z", {"A"}, onto) is None
    assert matching.match_level("A", {"A", "B"}, onto) == "M1"


def test_ontology_cycle_cannot_loop():
    onto = Ontology(parents={"A": frozenset({"B"}), "B": frozenset({"A"})})
    assert onto.ancestors("A") == frozenset({"A", "B"})
    assert matching.match_level("B", {"A"}, onto) == "M2"


def test_queue_item_is_data():
    assert QueueItem("SYNTH:OOPD_9", "text", "unmapped_text").reason == "unmapped_text"


# ----- resolver --------------------------------------------------------------------------------------------------------------------------------


def al(a, b, relation="exact", via="orphadata_alignment"):
    return Alignment(a, b, relation, via)


def test_resolver_rules():
    known = frozenset({"SYNTH:ORPHA_1"})
    assert resolver.resolve("SYNTH:ORPHA_9", [], known).status == "none"  # R-M1
    only = resolver.resolve("SYNTH:ORPHA_1", [], known)  # R-M2
    assert only.status == "exact" and only.orpha == ("SYNTH:ORPHA_1",)
    one = resolver.resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_1"), al("SYNTH:DIS_A", "SYNTH:MONDO_A", via="open_targets_dbxref")], known)  # R-M3
    assert one.status == "exact" and one.ids == ("SYNTH:ORPHA_1", "SYNTH:MONDO_A") and one.via == ("orphadata_alignment", "open_targets_dbxref")
    two = resolver.resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_1"), al("SYNTH:DIS_A", "SYNTH:ORPHA_2")], known)
    assert two.status == "ambiguous"
    broad = resolver.resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_5", "broader")], known)  # R-M4
    assert broad.status == "broader" and broad.orpha == ("SYNTH:ORPHA_5",)
    many = resolver.resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_5", "narrower"), al("SYNTH:DIS_A", "SYNTH:ORPHA_6", "narrower")], known)
    assert many.status == "ambiguous"
    mixed = resolver.resolve("SYNTH:DIS_A", [al("SYNTH:DIS_A", "SYNTH:ORPHA_1"), al("SYNTH:DIS_A", "SYNTH:ORPHA_5", "broader")], known)
    assert mixed.status == "exact" and mixed.orpha == ("SYNTH:ORPHA_1",)  # an exact alignment wins over a broader one


def test_alignment_rejects_unknown_relation_and_route():
    with pytest.raises(ValueError):
        Alignment("A", "B", "similar", "orphadata_alignment")
    with pytest.raises(ValueError):
        Alignment("A", "B", "exact", "guess")


def test_system_of():
    assert resolver.system_of("ORPHA:558") == "orpha"
    assert resolver.system_of("MONDO:0000001") == "mondo"
    assert resolver.system_of("SYNTH:ORPHA_1") == "orpha"
    assert resolver.system_of("SYNTH:MONDO_1") == "mondo"


# ----- as-of -----------------------------------------------------------------------------------------------------------------------------------


def test_asof_mode_boundary():
    assert asof.asof_mode("2026-12-23", "2026-12-23") == "live"
    assert asof.asof_mode("2026-12-24", "2026-12-23") == "live"
    assert asof.asof_mode("2026-12-22", "2026-12-23") == "replay"


def test_release_pin_must_not_be_later_than_the_date():
    assert asof.release_month_ok("2026-07", "2026-07-01") and asof.release_month_ok("2026-07", "2026-12-31")
    assert not asof.release_month_ok("2026-07", "2026-06-30")
    assert not asof.release_month_ok(None, "2026-12-31") and not asof.release_month_ok("", "2026-12-31")
    releases = [{"released": "2026-07", "version": "a"}, {"released": "2026-12", "version": "b"}, {"released": "2025-01", "version": "c"}]
    assert asof.select_release(releases, "2026-09-01")["version"] == "a"
    assert asof.select_release(releases, "2026-12-01")["version"] == "b"
    assert asof.select_release(releases, "2024-01-01") is None


def test_trial_rows_first_posted_after_the_date_are_dropped_and_undated_rows_too():
    rows = [
        {"nct_id": "A", "first_posted": "2020-01-01"},
        {"nct_id": "B", "first_posted": "2022-06-01"},
        {"nct_id": "C", "first_posted": "2022-06-02"},
        {"nct_id": "D"},
    ]
    assert [r["nct_id"] for r in asof.filter_trials(rows, "2022-06-01")] == ["A", "B"]


def test_designation_rows_after_the_date_are_dropped_and_a_later_approval_is_hidden():
    rows = [
        {"row_id": "1", "designated": "2019-01-01", "approved": "2023-01-01"},
        {"row_id": "2", "designated": "2024-01-01", "approved": None},
        {"row_id": "3", "designated": "2019-01-01", "approved": "2020-01-01"},
    ]
    kept = asof.filter_designations(rows, "2021-01-01")
    assert [r["row_id"] for r in kept] == ["1", "3"]
    assert kept[0]["approved"] is None and kept[1]["approved"] == "2020-01-01"
    assert rows[0]["approved"] == "2023-01-01"  # the input is not changed


def test_literature_by_year_is_cumulative_to_the_year_of_the_date():
    by_year = {"2019": 60, "2021": 80, "2023": 90}
    assert asof.literature_as_of(by_year, "2021-06-01") == 140
    assert asof.literature_as_of(by_year, "2018-12-31") == 0
    assert asof.literature_as_of(None, "2021-06-01") is None and asof.literature_as_of({}, "2021-06-01") is None


def test_seed_guard_starts_in_february_2021():
    assert not asof.seed_allowed("2021-01-31") and asof.seed_allowed("2021-02-01") and asof.seed_allowed("2026-12-25")
    assert asof.seed_cutoff().isoformat() == "2021-02-01"
