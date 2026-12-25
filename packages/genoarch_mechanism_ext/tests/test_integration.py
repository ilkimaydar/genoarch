"""Composition by import: IMP28's engine feeds the S06 abstention adapter, and the ext lanes run through IMP37's engine."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from genoarch_mechanism_ext import envelopes
from genoarch_mechanism_ext.example import run_example
from genoarch_omics import S07Input, parse_model, run_s07
from helpers import CASE, EXAMPLES, PACKAGE, case

IMP28 = PACKAGE.parent / "genoarch_mechanism" / "examples"


@pytest.mark.skipif(not (IMP28 / "case_scenario1.synthetic.json").exists(), reason="IMP28 examples folder is not present")
def test_imp28_engine_abstentions_all_convert():
    from genoarch_connectors import ReplayTransport
    from genoarch_mechanism import CalibrationTables, RunContext, S06Input, load_bundle, run_s06
    from genoarch_mechanism.reference import load_json

    context = RunContext(
        transport=ReplayTransport.from_directory(IMP28 / "fixtures"),
        clock=lambda: datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc),
        bundle=load_bundle(IMP28 / "reference" / "reference.synthetic.json"),
        tables=CalibrationTables.model_validate(load_json(IMP28 / "reference" / "calibration.synthetic.json")),
        min_null_size=20,
    )
    out = run_s06(S06Input.model_validate(load_json(IMP28 / "case_scenario1.synthetic.json")), context)
    seen = 0
    for verdict in out.verdicts:
        for env in envelopes(verdict.abstentions):
            seen += 1
            assert (env.abstention is None) != (env.denial is None)
            shown = env.abstention.detail if env.abstention else env.denial.detail
            assert len(shown) <= 300
    assert seen >= 2


def test_ext_lanes_reach_the_omics_engine_and_the_k_tests_match():
    golden = run_example(CASE, EXAMPLES)
    engine, prep = golden["s07"]["engine"], golden["s07"]["prep"]["manifest"]
    assert engine["k_tests"] == prep["k_tests"] == 4
    lanes = {(c["id"], lane["lane"]) for c in engine["candidates"] for lane in c["lanes"]}
    assert ("c1", "protein") in lanes and ("c1", "metabolite") in lanes


def test_a_dropped_protein_lane_removes_its_rows_from_the_engine_run():
    from genoarch_mechanism_ext.example import _s07

    full = case()
    full["s07"]["protein"]["reference"]["n_ref"] = 5  # too small: the lane abstains
    result = _s07(full)
    assert result["protein"]["status"] == "abstained"
    assert all(lane["lane"] != "protein" for c in result["engine"]["candidates"] for lane in c["lanes"])


def test_the_engine_output_hash_is_stable_across_runs():
    from genoarch_mechanism_ext.example import _s07

    assert _s07(case())["engine"]["output_hash"] == _s07(case())["engine"]["output_hash"]


def test_the_omics_engine_reads_the_prepared_bundle_directly():
    from genoarch_mechanism_ext import prepare

    result = prepare(case()["s07"]["local"])
    out = run_s07(parse_model(S07Input, result.bundle))
    assert out.k_tests == result.manifest["k_tests"] and out.research_use_only is True


def test_the_s07_input_refuses_an_unknown_field_without_echoing_it():
    from genoarch_omics import BundleInvalid

    bundle = dict(__import__("genoarch_mechanism_ext").prepare(case()["s07"]["local"]).bundle)
    bundle["lab_note"] = "SENTINEL-NOTE-77"
    with pytest.raises(BundleInvalid) as err:
        parse_model(S07Input, bundle)
    assert "SENTINEL-NOTE-77" not in str(err.value)


def test_an_mt_variant_is_handled_without_echoing_the_value():
    """VER13-012 and VER13-013: mitochondrial ids are refused or accepted depending on the base branch's omics model; either way no value is echoed."""
    from genoarch_mechanism_ext import prepare
    from genoarch_omics import BundleInvalid

    record = case()["s07"]["local"]
    record["candidates"][0]["variant"] = "MT-3243-A-G"
    try:
        prepare(record)
    except BundleInvalid as err:
        assert "MT-3243" not in str(err)


GENES = [{"id": "c1", "gene_symbol": "GENE_A", "prior": 0.5, "variant": "5-500000501-A-G"}, {"id": "c2", "gene_symbol": "GENE_B", "prior": 0.3}]


def test_the_handoff_takes_the_mechanism_from_the_callers_map_only():
    from genoarch_mechanism_ext import s07_candidates

    result = s07_candidates(GENES, {"GENE_A": "splice"})
    assert [c.mechanism for c in result.candidates] == ["splice", "unknown"] and result.unknown == ("c2",)
    assert "LR of 1" in result.note and result.labels[0]["decision_id"] == "TH20"


def test_the_handoff_without_a_map_lists_every_candidate_as_unknown():
    from genoarch_mechanism_ext import s07_candidates

    result = s07_candidates(GENES)
    assert result.unknown == ("c1", "c2") and {c.mechanism for c in result.candidates} == {"unknown"}


@pytest.mark.parametrize("value", ["", "splicing", "lof_nmd", "unknown2", "dosage "])
def test_the_handoff_refuses_a_mechanism_outside_the_six_values_by_place(value):
    from genoarch_mechanism_ext import s07_candidates
    from genoarch_omics import BundleInvalid

    with pytest.raises(BundleInvalid) as err:
        s07_candidates(GENES, {"GENE_A": value})
    assert "GENE_A" in str(err.value) and (value == "" or value not in str(err.value))


def test_the_handoff_candidates_run_through_the_omics_engine():
    from genoarch_mechanism_ext import s07_candidates

    result = s07_candidates(GENES, {"GENE_A": "splice", "GENE_B": "LoF_other"})
    bundle = {
        "case_id": "SYN-1",
        "knowledge_asof": "2026-12-23",
        "assay_date": "2026-10-01",
        "tissue": "cultured_fibroblast",
        "nota_prior": 0.2,
        "candidates": [c.model_dump(mode="json") for c in result.candidates],
        "lanes": [],
    }
    out = run_s07(parse_model(S07Input, bundle))
    assert {c.id for c in out.candidates} == {"c1", "c2"}
