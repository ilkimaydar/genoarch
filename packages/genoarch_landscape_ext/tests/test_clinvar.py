"""B10: gene-level ClinVar list through the connectors (SYNTHETIC replay), local join of several variants, cut-offs from the settings (D-S21-7)."""

import json
from datetime import datetime, timezone

import pytest
from genoarch_connectors import LiveTransport, ReplayTransport
from genoarch_landscape import frame as r12_frame
from genoarch_landscape.engine import run_population
from genoarch_landscape.sources import ReplaySources, SourceError
from genoarch_landscape_ext import clinvar
from genoarch_landscape_ext.audit import QueryAuditTransport, audit_requests
from genoarch_landscape_ext.clinvar import ClinVarTransportSources, classify, fetch_gene_list, frame_for_target, gene_term
from genoarch_landscape_ext.defaults import Settings

from .helpers import base, r12_fixture, synthetic

CLOCK = lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)  # noqa: E731
RECORDS = r12_fixture()["clinvar"]


def _transport():
    return synthetic.clinvar_transport(RECORDS)


@pytest.mark.parametrize("symbol", ["GENE_B", "GENE_D", "GENE_E"])
def test_the_gene_list_through_the_connectors_equals_the_r12_rows(symbol):
    got = fetch_gene_list(symbol, _transport(), CLOCK)
    assert (got.status, got.truncated, got.n_requests) == ("ASSESSED", False, 2)
    expected = sorted((r["record_id"], r["variant_id"], r["consequence"], r["classification"]) for r in RECORDS[symbol]["rows"])
    assert sorted((r.record_id, r.variant_id, r.consequence, r.classification) for r in got.rows) == expected


def test_the_engine_gives_the_same_node_2_outputs_over_the_transport_as_over_the_fixture():
    fixture = r12_fixture()
    over_transport = run_population(base.population_input(), ClinVarTransportSources(fixture, _transport(), CLOCK))
    over_fixture = run_population(base.population_input(), ReplaySources(fixture))
    assert [o.to_plain() for o in over_transport.outputs] == [o.to_plain() for o in over_fixture.outputs]


def test_one_gene_costs_at_most_two_requests_and_only_the_symbol_leaves():
    audited = QueryAuditTransport(_transport())
    fetch_gene_list("GENE_B", audited, CLOCK)
    assert len(audited.log) == 2
    assert dict(audited.log[0]["params"])["term"] == "GENE_B[gene]"
    assert audit_requests(audited.log, ["SYNTH-VAR-1", "SYNTH-CASE-0001"]) == []


def test_a_truncated_list_is_not_assessable_and_flagged():
    transport = ReplayTransport(synthetic.clinvar_fixtures("GENE_T", RECORDS["GENE_B"]["rows"], 5_000_000, total_count=500))
    got = fetch_gene_list("GENE_T", transport, CLOCK)
    assert (got.truncated, got.status, got.n_total) == (True, "NOT_ASSESSABLE", 500)
    assert len(got.rows) > 0  # rows are returned, but the engine will not count them


def test_an_empty_list_is_not_assessable_never_a_zero():
    transport = ReplayTransport(synthetic.clinvar_fixtures("GENE_Z", [], 6_000_000))
    got = fetch_gene_list("GENE_Z", transport, CLOCK)
    assert (got.status, got.rows, got.n_requests) == ("NOT_ASSESSABLE", (), 1)


def test_a_gene_with_no_recorded_answer_is_a_typed_error():
    with pytest.raises(SourceError) as err:
        fetch_gene_list("GENE_UNKNOWN", _transport(), CLOCK)
    assert err.value.status == "NOT_ASSESSED_ERROR"


def test_the_live_transport_refuses_unless_the_environment_allows_it(monkeypatch):
    monkeypatch.delenv("GENOARCH_ALLOW_NETWORK", raising=False)
    with pytest.raises(SourceError) as err:
        fetch_gene_list("GENE_B", LiveTransport(), CLOCK)
    assert err.value.status == "NOT_ASSESSED_ERROR"


@pytest.mark.parametrize("bad", ["c.123A>G", "GENE B", "GENE_B OR x", "", "a" * 41, "NM_000138.5:c.1A>T", "[gene]", None, 7])
def test_only_a_plain_symbol_becomes_a_term(bad):
    with pytest.raises(ValueError):
        gene_term(bad)  # type: ignore[arg-type]


def test_a_plain_symbol_becomes_the_documented_term():
    assert gene_term("FBN1") == "FBN1[gene]" and gene_term("HLA-A") == "HLA-A[gene]"


def test_value_spellings_follow_the_recorded_clinvar_words():
    assert clinvar.normalise_value("Likely pathogenic") == "likely_pathogenic"
    assert clinvar.normalise_value("missense variant") == "missense_variant"
    assert clinvar.normalise_classification("Pathogenic/Likely pathogenic") == "likely_pathogenic"
    assert clinvar.normalise_classification("Uncertain significance") == "uncertain_significance"


def test_default_cutoffs_equal_the_r12_classifier_over_a_grid():
    for group in ("variant", "mechanism_group", None):
        for count in [None, *range(0, 25)]:
            assert classify(group, count, count) == r12_frame.classify(group, count, count)


def test_another_cutoff_changes_the_label_d_s21_7():
    assert classify("variant", 4, None)[0] == "cluster"
    assert classify("variant", 4, None, Settings().with_values(cluster_max=3))[0] == "broader"
    assert classify("variant", 2, None, Settings().with_values(individualized_max=1))[0] == "cluster"


def _rows():
    return tuple(fetch_gene_list("GENE_B", _transport(), CLOCK).rows)


def _fetch(status="ASSESSED", rows=None):
    return clinvar.GeneListFetch("GENE_B", status, status != "ASSESSED", 3, tuple(_rows() if rows is None else rows), 2)


def test_several_variants_are_joined_from_one_fetch_and_the_largest_lower_bound_labels_the_target():
    variants = [("SYNTH-VAR-1", "missense_variant"), ("SYNTH-CV-B-01", "missense_variant"), ("SYNTH-NOT-IN-LIST", "frameshift_variant")]
    frame = frame_for_target("GENE_B", "SYNTH:DIS_B", ["allele_selective_reduction"], variants, _fetch(), "2026-12-23")
    assert [v.n_variant_observations for v in frame.per_variant] == [4, 1, 0]
    assert (frame.label, frame.n_used, frame.status, frame.group_definition) == ("cluster", 4, "ASSESSED", "variant")
    assert frame.hints[0]["code"] == "HAPLOSPECIFIC_MAY_WIDEN_POOL"


def test_the_mechanism_group_counts_distinct_pathogenic_variants_with_the_same_consequence():
    frame = frame_for_target("GENE_B", "SYNTH:DIS_B", ["augment_or_replace"], [("SYNTH-VAR-1", "missense_variant")], _fetch(), "2026-12-23")
    assert (frame.group_definition, frame.n_used, frame.label, frame.hints) == (
        "mechanism_group",
        11,
        "broader",
        (),
    )  # the case variant plus 10 others, all pathogenic or likely pathogenic with that consequence


def test_the_target_frame_never_carries_a_local_variant_or_a_case_id():
    frame = frame_for_target("GENE_B", "SYNTH:DIS_B", ["allele_selective_reduction"], [("SYNTH-VAR-1", "missense_variant")], _fetch(), "2026-12-23")
    text = json.dumps(frame.to_plain())
    assert "SYNTH-VAR" not in text and "SYNTH-CASE" not in text and "missense" not in text


@pytest.mark.parametrize(
    "case",
    [
        ("no modality", [], [("v", "c")], "ASSESSED"),
        ("no variant", ["allele_selective_reduction"], [], "ASSESSED"),
        ("truncated list", ["allele_selective_reduction"], [("SYNTH-VAR-1", "missense_variant")], "NOT_ASSESSABLE"),
    ],
    ids=lambda c: c[0],
)
def test_missing_input_gives_not_assessable_and_never_a_zero(case):
    _, modalities, variants, status = case
    frame = frame_for_target("GENE_B", "SYNTH:DIS_B", modalities, variants, _fetch(status), "2026-12-23")
    assert (frame.label, frame.status, frame.rule_id, frame.basis, frame.n_used) == ("not_assessable", "NOT_ASSESSABLE", "F0.no_count", "no_count", None)
    assert frame.per_variant == ()


def test_an_empty_row_list_is_not_assessable_even_when_the_status_says_assessed():
    frame = frame_for_target(
        "GENE_B", "SYNTH:DIS_B", ["allele_selective_reduction"], [("SYNTH-VAR-1", "missense_variant")], _fetch("ASSESSED", rows=[]), "2026-12-23"
    )
    assert (frame.label, frame.status, frame.n_used) == ("not_assessable", "NOT_ASSESSABLE", None)
