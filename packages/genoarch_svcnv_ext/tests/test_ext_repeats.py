"""The repeat module (S20-13): catalogue, caller import, threshold status, phenotype gate, gnomAD size view."""

import pytest
from genoarch_svcnv_ext import DEFAULT_SETTINGS, assess_repeats, load_loci, parse_repeat_calls, repeat_status, scan_object, str_distribution
from genoarch_svcnv_ext.fixtures import read_json
from genoarch_svcnv_ext.repeats import MAX_CALLS, POSITIVE, RepeatError, RepeatLocus

N = "SYNTHETIC, not a real person"


def locus(**kw):
    base = {
        "locus_id": "L1",
        "gene": "G",
        "pathogenic_min": 40,
        "benign_max": 26,
        "intermediate_min": 27,
        "inheritance": "AD",
        "disease": "d",
        "disease_hpo": ["HP:0001250"],
    }
    return load_loci({"synthetic_notice": N, "loci": [{**base, **kw}]})["L1"]


@pytest.fixture(scope="module")
def catalogue():
    return load_loci(read_json("repeat_catalogue.synthetic.json"))


@pytest.fixture(scope="module")
def calls():
    return parse_repeat_calls(read_json("repeat_calls.synthetic.json"))


@pytest.mark.parametrize(
    "size,status",
    [(0, "within_normal"), (26, "within_normal"), (27, "intermediate_range"), (39, "intermediate_range"), (40, "pathogenic_range"), (41, "pathogenic_range")],
)
def test_status_edges_against_the_worked_example_bounds(size, status):
    assert repeat_status(size, locus()) == status


def test_the_gap_and_missing_bounds_have_their_own_words():
    assert repeat_status(28, locus(benign_max=26, intermediate_min=30)) == "unassessable"  # a size between the benign maximum and the intermediate minimum
    assert repeat_status(35, locus(intermediate_min=None)) == "intermediate_range"  # no intermediate bound: the grey zone below the pathogenic minimum
    assert repeat_status(5, locus(benign_max=None, intermediate_min=None, pathogenic_min=None)) == "unassessable"
    assert repeat_status(5, locus(benign_max=None, intermediate_min=None)) == "unassessable"
    for bad in (-1, True, 3.5, "9"):
        with pytest.raises(RepeatError):
            repeat_status(bad, locus())


def test_catalogue_validation():
    with pytest.raises(RepeatError):
        load_loci({"loci": []})  # no notice
    with pytest.raises(RepeatError):
        load_loci({"synthetic_notice": N, "loci": []})
    with pytest.raises(RepeatError):
        locus(benign_max=50)  # benign above pathogenic
    with pytest.raises(RepeatError):
        locus(benign_max=30, intermediate_min=30)
    with pytest.raises(RepeatError):
        locus(pathogenic_min=-3)
    with pytest.raises(RepeatError):
        load_loci({"synthetic_notice": N, "loci": [{"locus_id": "A"}, {"locus_id": "A"}]})


def test_caller_import_drops_bad_calls_and_counts_them(calls):
    parsed, dropped = calls
    assert [c["locus_id"] for c in parsed] == ["SYN_STR1", "SYN_STR2", "SYN_STR3", "SYN_STR9"] and dropped == 1
    ok = {
        "synthetic_notice": N,
        "calls": [
            {"locus_id": "A", "alleles": [{"size": 5, "ci": [6, 9]}]},
            {"locus_id": "B", "alleles": [{"size": 1}, {"size": 2}, {"size": 3}]},
            {"locus_id": "", "alleles": [{"size": 1}]},
            {"alleles": []},
            7,
        ],
    }
    assert parse_repeat_calls(ok) == ([], 5)
    with pytest.raises(RepeatError):
        parse_repeat_calls({"calls": []})
    with pytest.raises(RepeatError):
        parse_repeat_calls({"synthetic_notice": N, "calls": [{}] * (MAX_CALLS + 1)})


def test_worked_example_row_matches_the_s20_example(calls, catalogue):
    out = assess_repeats(calls[0], catalogue, ["HP:0001250"])
    assert [r["locus"] for r in out["repeats"]] == ["SYN_STR1"]
    row = out["repeats"][0]
    assert row["threshold_status"] == ["within_normal", "pathogenic_range"] and row["phenotype_flag"] is True and row["needs_confirmation"] is True
    assert row["catalogue"]["pathogenic_min"] == 40 and row["message"].startswith("Caller estimate only")
    assert (out["hidden_count"], out["no_catalogue_row"]) == (2, 1) and out["abstentions"] == []
    assert out["default_assumed"][0]["decision"] == "D-S20-4" and out["label"] == "research triage" and scan_object(out) == []


def test_hidden_loci_are_not_named_and_opt_in_lists_them(calls, catalogue):
    out = assess_repeats(calls[0], catalogue, ["HP:0001250"])
    assert "SYN_STR2" not in str(out) and "GENE_S" not in str(out)
    opted = assess_repeats(calls[0], catalogue, ["HP:0001250"], opt_in_all=True)
    assert [r["locus"] for r in opted["repeats"]] == ["SYN_STR1", "SYN_STR2", "SYN_STR3"] and opted["hidden_count"] == 0
    flags = {r["locus"]: (r["phenotype_flag"], r["opted_in"]) for r in opted["repeats"]}
    assert flags == {"SYN_STR1": (True, False), "SYN_STR2": (False, True), "SYN_STR3": (False, True)}


def test_an_ancestor_map_widens_the_phenotype_match_and_a_locus_without_bounds_is_not_positive(calls, catalogue):
    out = assess_repeats(calls[0], catalogue, ["HP:0001250"], ancestors={"HP:0001250": ["HP:0000118"]})
    rows = {r["locus"]: r for r in out["repeats"]}
    assert set(rows) == {"SYN_STR1", "SYN_STR2"} and rows["SYN_STR2"]["matched_terms"] == ["HP:0000118"]
    third = assess_repeats(calls[0], catalogue, ["HP:0001263"])["repeats"][0]
    assert third["threshold_status"] == ["unassessable", "unassessable"] and third["needs_confirmation"] is False and third["message"] is None
    assert set(POSITIVE) == {"pathogenic_range", "intermediate_range"}


def test_only_within_normal_alleles_need_no_confirmation(catalogue):
    out = assess_repeats([{"locus_id": "SYN_STR1", "alleles": [{"size": 10}, {"size": 12}]}], catalogue, ["HP:0001250"])
    assert out["repeats"][0]["needs_confirmation"] is False


def test_a_worker_route_is_refused_under_the_default_and_the_other_value_changes_the_output(calls, catalogue):
    refused = assess_repeats(calls[0], catalogue, ["HP:0001250"], route="worker")
    assert refused["repeats"] == [] and refused["abstentions"][0]["code"] == "LICENCE_DENIED" and refused["route"]["executes"] is False
    other = DEFAULT_SETTINGS.with_value("D-S20-4", "worker_v5")
    still = assess_repeats(calls[0], catalogue, ["HP:0001250"], route="worker", settings=other)
    assert still["repeats"] == [] and still["default_assumed"][0]["label"] == "NON_DEFAULT_ASSUMED"  # no recorded decision: still closed
    opened = assess_repeats(calls[0], catalogue, ["HP:0001250"], route="worker", settings=other, decisions={"expansionhunter": "D-S20-4"})
    assert opened["repeats"] and opened["route"]["allowed"] is True and opened["route"]["executes"] is False


def test_gnomad_str_view_counts_by_ancestry_and_makes_no_frequency_claim():
    rows = [
        {"locus_id": "L1", "ancestry": "grp_b", "size": 12, "n_alleles": 90},
        {"locus_id": "L1", "ancestry": "grp_b", "size": 41, "n_alleles": 2},
        {"locus_id": "L1", "ancestry": "grp_a", "size": 20, "n_alleles": 10},
        {"locus_id": "L2", "ancestry": "grp_a", "size": 99, "n_alleles": 5},
    ]
    view = str_distribution(rows, locus())
    assert list(view) == ["grp_a", "grp_b"] and view["grp_b"] == {"n_alleles": 92, "max_size": 41, "n_at_or_above_pathogenic_min": 2}
    assert str_distribution([], locus()) == {}
    with pytest.raises(RepeatError):
        str_distribution([{"locus_id": "L1", "ancestry": "g", "size": -1, "n_alleles": 1}], locus())
    assert isinstance(locus(), RepeatLocus)
