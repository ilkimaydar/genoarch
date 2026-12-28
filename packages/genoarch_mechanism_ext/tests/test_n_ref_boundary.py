"""VER21-019: a reference with exactly the minimum sample count is enough for the protein and metabolite lanes; one sample fewer is out of domain."""

from __future__ import annotations

from genoarch_mechanism_ext import ASSUMED, ExpectationTable, Feature, ProteinCall, ProteinInput, build_metabolite_lane, build_protein_lane, non_rna_reference
from genoarch_omics import Candidate
from genoarch_omics.rules import N_REF_MIN

PIPELINE = {"tool": "synthetic-tool", "version": "1", "params_sha256": "SYNTHETIC"}
TABLE = ExpectationTable.model_validate(
    {"label": "SYNTHETIC expectation table", "genes": {"GENE_A": [{"feature_id": "F1", "direction": "up", "pathway": "P1", "source": "Reactome"}]}}
)
CANDIDATES = [Candidate(id="c1", gene_symbol="GENE_A", prior=0.5, mechanism="LoF_NMD")]


def reference(n):
    return non_rna_reference("byo", n, "SYNTHETIC", "D", "synthetic_tissue")


def protein(n_ref):
    calls = [ProteinCall(candidate_id="c1", p=0.01, log2_ratio=-1.0, n_observed=10, n_samples=10)]
    return ProteinInput(mode="results", pipeline=PIPELINE, reference=reference(n_ref), calls=calls)


def metabolite(n_ref, feature_n_ref=60):
    features = [Feature(feature_id="F1", value=8.0, ref_mean=5.0, ref_sd=1.0, n_ref=feature_n_ref)]
    return build_metabolite_lane(CANDIDATES, features, TABLE, reference(n_ref), PIPELINE, {"normalised": True}, ASSUMED)


def test_the_protein_lane_is_built_at_the_minimum_reference_size_and_abstains_one_sample_below():
    lane, report = build_protein_lane(protein(N_REF_MIN))
    assert lane is not None and report.status == "built"
    lane, report = build_protein_lane(protein(N_REF_MIN - 1))
    assert lane is None and report.status == "abstained" and "input_out_of_domain" in report.reason


def test_the_metabolite_lane_is_built_at_the_minimum_reference_size_and_stops_one_sample_below():
    lane, report = metabolite(N_REF_MIN)
    assert lane is not None and [c.candidate_id for c in report.calls] == ["c1"]
    lane, report = metabolite(N_REF_MIN - 1)
    assert lane is None and "input_out_of_domain" in report.skipped[0][1]


def test_a_metabolite_feature_is_used_at_the_minimum_reference_size_and_skipped_one_sample_below():
    _, report = metabolite(60, feature_n_ref=N_REF_MIN)
    assert [c.candidate_id for c in report.calls] == ["c1"] and not any("fewer than" in reason for _, reason in report.skipped)
    _, report = metabolite(60, feature_n_ref=N_REF_MIN - 1)
    assert any("fewer than" in reason for _, reason in report.skipped)
