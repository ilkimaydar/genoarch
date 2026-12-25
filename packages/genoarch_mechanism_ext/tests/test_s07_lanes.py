"""S07 tasks 7 and 8: the protein lane and the metabolite lane that feed `genoarch_omics.run_s07`."""

from __future__ import annotations

import math

import pytest
from genoarch_mechanism_ext import ASSUMED, ExpectationTable, Feature, ProteinCall, ProteinInput, build_metabolite_lane, build_protein_lane, non_rna_reference
from genoarch_mechanism_ext.s07_metabolite import normal_tail, stouffer, z_score
from genoarch_mechanism_ext.s07_protein import MIN_OBSERVED_FRACTION, lane_summary, tool_status
from genoarch_omics import Candidate
from pydantic import ValidationError


def reference(n=60):
    return non_rna_reference("byo", n, "SYNTHETIC", "D", "synthetic_tissue")


def protein(calls, n_ref=60, mode="results", tool="synthetic-tool"):
    return ProteinInput(mode=mode, pipeline={"tool": tool, "version": "1", "params_sha256": "SYNTHETIC"}, reference=reference(n_ref), calls=calls)


def call(cid="c1", p=0.01, ratio=-1.0, seen=10, of=10):
    return ProteinCall(candidate_id=cid, p=p, log2_ratio=ratio, n_observed=seen, n_samples=of)


@pytest.mark.parametrize(
    "bad",
    [
        {"p": 1.5},
        {"p": -0.1},
        {"log2_ratio": math.nan},
        {"log2_ratio": math.inf},
        {"n_samples": 0},
        {"n_observed": -1},
        {"n_observed": 11},
        {"candidate_id": ""},
        {"extra": 1},
    ],
)
def test_protein_call_validation(bad):
    with pytest.raises(ValidationError) as err:
        ProteinCall(**{"candidate_id": "c1", "p": 0.01, "log2_ratio": -1.0, "n_observed": 10, "n_samples": 10, **bad})
    assert "input_value" not in str(err.value)


def test_a_protein_lane_is_built_from_results():
    lane, report = build_protein_lane(protein([call("c2"), call("c1")]))
    assert report.status == "built" and [r.candidate_id for r in lane.rows] == ["c1", "c2"] and lane.lane == "protein"
    assert lane.qc["observed_fraction_min"] == 1.0


def test_rows_with_too_many_missing_values_are_dropped_with_a_reason():
    lane, report = build_protein_lane(protein([call("c1"), call("c2", seen=4, of=10)]))
    assert report.used == ("c1",) and report.dropped[0][0] == "c2" and "UNVERIFIED" in report.dropped[0][1]


def test_the_missing_value_cut_off_is_a_labelled_pick():
    assert MIN_OBSERVED_FRACTION == 0.5
    kept_lane, kept = build_protein_lane(protein([call("c1", seen=6, of=10)]))
    assert kept.used == ("c1",) and [r.candidate_id for r in kept_lane.rows] == ["c1"]  # 0.6 observed passes the default cut-off of 0.5
    lane, report = build_protein_lane(protein([call("c1", seen=6, of=10)]), min_observed=0.7)
    # the same call is dropped at 0.7; no row remains, so the lane abstains with a reason instead of being built empty (VER21-018, test_protein_lane_no_rows.py)
    assert lane is None and report.used == () and [d[0] for d in report.dropped] == ["c1"] and report.status == "abstained"


def test_a_small_reference_abstains_as_out_of_domain():
    lane, report = build_protein_lane(protein([call()], n_ref=10))
    assert lane is None and report.status == "abstained" and "input_out_of_domain" in report.reason


def test_managed_mode_with_the_unverified_tool_is_a_denial():
    lane, report = build_protein_lane(protein([call()], mode="managed", tool="PROTRIDER"))
    assert lane is None and report.status == "denied" and report.denial.code == "licence_forbids"


def test_results_mode_with_the_unverified_tool_is_accepted():
    assert build_protein_lane(protein([call()], tool="PROTRIDER"))[1].status == "built"


@pytest.mark.parametrize("tool, status", [("OUTRIDER", "MIT"), ("FRASER", "MIT"), ("PROTRIDER", "UNVERIFIED"), ("some-other-tool", "UNVERIFIED")])
def test_tool_status(tool, status):
    assert tool_status(tool) == status


def test_lane_summary_is_plain_data_with_labels():
    lane, report = build_protein_lane(protein([call()]))
    summary = lane_summary(lane, report)
    assert summary["rows"] == 1 and {x["decision_id"] for x in summary["default_assumed"]} == {"OD-028", "OD-031"}


def feature(fid, value, mean=5.0, sd=1.0, n=60):
    return Feature(feature_id=fid, value=value, ref_mean=mean, ref_sd=sd, n_ref=n)


TABLE = ExpectationTable.model_validate(
    {
        "label": "SYNTHETIC expectation table",
        "genes": {
            "GENE_A": [
                {"feature_id": "F1", "direction": "up", "pathway": "P1", "source": "Reactome"},
                {"feature_id": "F2", "direction": "down", "pathway": "P1", "source": "Rhea"},
            ]
        },
    }
)
CANDIDATES = [Candidate(id="c1", gene_symbol="GENE_A", prior=0.5, mechanism="LoF_NMD"), Candidate(id="c2", gene_symbol="GENE_B", prior=0.3, mechanism="splice")]


def metabolite(features, table=TABLE, n=60, settings=ASSUMED):
    return build_metabolite_lane(
        CANDIDATES, features, table, reference(n), {"tool": "t", "version": "1", "params_sha256": "SYNTHETIC"}, {"normalised": True}, settings
    )


@pytest.mark.parametrize("value, mean, sd, expected", [(7.0, 5.0, 1.0, 2.0), (3.0, 5.0, 2.0, -1.0), (5.0, 5.0, 1.0, 0.0)])
def test_z_score(value, mean, sd, expected):
    assert z_score(feature("F", value, mean, sd)) == pytest.approx(expected)


@pytest.mark.parametrize("zs, expected", [([2.0], 2.0), ([1.0, 1.0], 2**0.5), ([3.0, -3.0], 0.0), ([0.0, 0.0, 0.0], 0.0)])
def test_stouffer(zs, expected):
    assert stouffer(zs) == pytest.approx(expected)


@pytest.mark.parametrize("z, p", [(0.0, 0.5), (1.6448536, 0.05), (-1.6448536, 0.95), (3.0, 0.0013499)])
def test_normal_tail(z, p):
    assert normal_tail(z) == pytest.approx(p, abs=1e-5)


def test_a_lane_has_signed_z_per_expected_feature_and_a_combined_p():
    lane, report = metabolite([feature("F1", 8.0), feature("F2", 2.0)])
    call_ = report.calls[0]
    assert (
        call_.z_signed == (3.0, 3.0)
        and call_.p < 0.001
        and lane.rows[0].candidate_id == "c1"
        and report.pathways == {"P1": pytest.approx(3 * 2**0.5, abs=1e-3)}
    )


def test_a_direction_that_disagrees_gives_a_negative_signed_z():
    _, report = metabolite([feature("F1", 2.0), feature("F2", 2.0)])
    assert report.calls[0].z_signed[0] < 0 < report.calls[0].z_signed[1]


def test_unmeasured_and_small_reference_features_are_skipped_with_reasons():
    _, report = metabolite([feature("F1", 8.0, n=10)])
    reasons = dict(report.skipped)
    assert "fewer than 30" in reasons["c1:F1"] and reasons["c1:F2"] == "not measured" and reasons["c1"].startswith("not_testable")


def test_a_candidate_with_no_expectation_row_is_not_testable_not_negative():
    lane, report = metabolite([feature("F1", 8.0), feature("F2", 2.0)])
    assert {c.candidate_id for c in report.calls} == {"c1"} and ("c2", "not_testable: no expected feature was usable") in report.skipped


def test_a_small_reference_stops_the_whole_lane():
    lane, report = metabolite([feature("F1", 8.0)], n=10)
    assert lane is None and "input_out_of_domain" in report.skipped[0][1]


def test_unread_pathway_sources_follow_od031():
    table = ExpectationTable.model_validate(
        {"label": "SYNTHETIC expectation table", "genes": {"GENE_A": [{"feature_id": "F1", "direction": "up", "pathway": "P1", "source": "ChEBI"}]}}
    )
    lane, report = metabolite([feature("F1", 8.0)], table)
    assert lane is not None  # class D by default: usable, request-scoped
    lane, report = metabolite([feature("F1", 8.0)], table, settings=ASSUMED.with_option("OD-031", "B"))
    assert lane is None and "terms unread" in report.skipped[0][1]
    lane, report = metabolite([feature("F1", 8.0)], table, settings=ASSUMED.with_option("OD-031", "C"))
    assert lane is None and "excluded while unread" in report.skipped[0][1]


@pytest.mark.parametrize("bad", [{"ref_sd": 0.0}, {"ref_sd": -1.0}, {"value": math.nan}, {"n_ref": -1}, {"feature_id": ""}])
def test_feature_validation(bad):
    with pytest.raises(ValidationError):
        Feature(**{"feature_id": "F1", "value": 1.0, "ref_mean": 1.0, "ref_sd": 1.0, "n_ref": 60, **bad})


def test_the_non_rna_reference_uses_labelled_placeholders():
    ref = reference()
    assert (ref.build, ref.annotation, ref.strand, ref.paired, ref.library) == ("not_applicable", "not_applicable", "not_applicable", False, "polyA")


def test_a_lane_that_the_s07_model_refuses_is_refused_by_place_not_by_value():
    """The protein pipeline must hold exactly tool, version and params_sha256; the refusal names the place and repeats no value (VER13-006, library path)."""
    from genoarch_omics import BundleInvalid

    bad = ProteinInput(pipeline={"tool": "SENTINEL-TOOL-55", "version": "1"}, reference=reference(), calls=[call()])
    with pytest.raises(BundleInvalid) as err:
        build_protein_lane(bad)
    assert "SENTINEL-TOOL-55" not in str(err.value) and "pipeline" in str(err.value)
