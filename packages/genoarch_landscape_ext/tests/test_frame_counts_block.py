"""VER23-011: the frame of a target states its count unit and that the count is a lower bound (S21 section 2, `counts`).

`TargetFrame.to_plain()` gave per-variant counts, `n_used` and the combination rule, but not the contract block that says what is counted and that the number
is a lower bound. The block is written with the same rule as the label: the largest lower bound among the variants of the target. Everything is SYNTHETIC.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from genoarch_landscape_ext import clinvar
from genoarch_landscape_ext.clinvar import fetch_gene_list, frame_for_target

from .helpers import r12_fixture, synthetic

CLOCK = lambda: datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)  # noqa: E731
SPEC_SCHEMA = Path(__file__).resolve().parents[2] / "genoarch_landscape" / "tests" / "spec_examples" / "s21_output.schema.json"
THREE = [("SYNTH-VAR-1", "missense_variant"), ("SYNTH-CV-B-01", "missense_variant"), ("SYNTH-NOT-IN-LIST", "frameshift_variant")]


def _fetch(status="ASSESSED"):
    rows = tuple(fetch_gene_list("GENE_B", synthetic.clinvar_transport(r12_fixture()["clinvar"]), CLOCK).rows)
    return clinvar.GeneListFetch("GENE_B", status, status != "ASSESSED", 3, rows, 2)


def _plain(modalities, variants, status="ASSESSED"):
    return frame_for_target("GENE_B", "SYNTH:DIS_B", modalities, variants, _fetch(status), "2026-12-23").to_plain()


def test_the_frame_names_the_unit_and_says_that_the_count_is_a_lower_bound():
    counts = _plain(["allele_selective_reduction"], THREE)["counts"]
    assert counts["unit"] == "independent_reported_observations"
    assert counts["lower_bound"] is True
    assert set(counts) == {"status", "unit", "lower_bound", "n_variant_observations", "n_group_variants"}


def test_one_variant_gives_its_own_counts_as_in_the_contract():
    plain = _plain(["augment_or_replace"], [THREE[0]])
    assert plain["counts"] == {
        "status": "ASSESSED",
        "unit": "independent_reported_observations",
        "lower_bound": True,
        "n_variant_observations": 4,
        "n_group_variants": 11,
    }
    assert plain["counts"]["n_group_variants"] == plain["n_used"]  # the group definition here is the mechanism group


def test_several_variants_give_the_largest_lower_bound_of_each_count_like_the_label():
    plain = _plain(["allele_selective_reduction"], THREE)
    assert [(v["n_variant_observations"], v["n_group_variants"]) for v in plain["per_variant"]] == [(4, 11), (1, 11), (0, 0)]
    assert (plain["counts"]["n_variant_observations"], plain["counts"]["n_group_variants"]) == (4, 11)
    assert plain["combination_rule"] == "largest_lower_bound"
    assert plain["counts"]["n_variant_observations"] == plain["n_used"]  # the group definition here is the exact variant


@pytest.mark.parametrize(
    "case",
    [
        ("no modality", [], THREE, "ASSESSED"),
        ("no variant", ["allele_selective_reduction"], [], "ASSESSED"),
        ("truncated list", ["allele_selective_reduction"], THREE, "NOT_ASSESSABLE"),
    ],
    ids=lambda c: c[0],
)
def test_a_frame_that_cannot_be_assessed_keeps_the_flag_and_has_no_numbers_never_a_zero(case):
    _, modalities, variants, status = case
    counts = _plain(modalities, variants, status)["counts"]
    assert counts == {
        "status": "NOT_ASSESSABLE",
        "unit": "independent_reported_observations",
        "lower_bound": True,
        "n_variant_observations": None,
        "n_group_variants": None,
    }


def test_the_counts_block_carries_no_local_variant_and_no_case_id():
    text = json.dumps(_plain(["allele_selective_reduction"], THREE)["counts"])
    assert "SYNTH-VAR" not in text and "SYNTH-CV" not in text and "SYNTH-CASE" not in text and "missense" not in text


@pytest.mark.skipif(not SPEC_SCHEMA.exists(), reason="needs the unchanged copy of the S21 output schema in packages/genoarch_landscape/tests/spec_examples")
def test_the_block_fits_the_counts_definition_of_the_spec_schema_apart_from_the_sources_list():
    schema = json.loads(SPEC_SCHEMA.read_text(encoding="utf-8"))["$defs"]["population"]["properties"]["counts"]
    counts = _plain(["allele_selective_reduction"], THREE)["counts"]
    assert set(counts) <= set(schema["properties"])
    assert set(schema["required"]) - set(counts) == {"sources"}  # the engine of the R12 package adds the sources list; this frame has no retrieval time
    assert counts["unit"] == schema["properties"]["unit"]["const"]
    assert counts["lower_bound"] is schema["properties"]["lower_bound"]["const"]
    assert schema["additionalProperties"] is False
