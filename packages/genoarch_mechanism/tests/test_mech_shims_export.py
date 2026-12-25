"""Integration shims, the JSON Schemas, the stage envelope and the cascade check (interop)."""

from __future__ import annotations

import json

import pytest
from genoarch_interop import check_cascade, export_stage_entries
from genoarch_mechanism import S06Input, export, shims
from genoarch_mechanism.abstain import A10_REASON
from genoarch_mechanism.constants import STAGE_NAME
from genoarch_schema.stage import A10_STAGE_NAMES
from mech_helpers import load_case, run
from pydantic import ValidationError


def test_the_stage_name_is_an_a10_stage():
    assert STAGE_NAME == "mechanism_context" and STAGE_NAME in A10_STAGE_NAMES


def test_json_schemas_cover_the_contract_names():
    schemas = export.json_schemas()
    assert set(schemas) == {"S06Input", "S06Output"}
    props = schemas["S06Input"]["properties"]
    assert {"case_id", "as_of", "build", "phenotype", "tissue_override", "candidates", "operator_profile", "params"} <= set(props)
    out_props = schemas["S06Output"]["properties"]
    assert {"affected", "verdicts", "resources", "run_flags", "risk_ledger", "graph_edges"} <= set(out_props)
    json.dumps(schemas)  # serialisable


def test_stage_result_envelope():
    inp = S06Input.model_validate(load_case())
    out = run(load_case())
    envelope = export.stage_result(inp, out)
    assert envelope.stage == STAGE_NAME
    assert envelope.determinism_class.value == "exact"
    assert len(envelope.provenance) == 4  # Alliance, HPA, STRING, UCSC
    assert envelope.payload["verdicts"][0]["gene"] == "GENE_A"
    assert envelope.output_hash and envelope.input_hash


def test_cascade_record_passes_the_interop_check():
    out = run(load_case())
    record = export.cascade_record(out)
    assert record["stage"] == STAGE_NAME and record["status"] == "SUCCEEDED"
    assert {i["reason"] for i in record["item_abstentions"]} == {A10_REASON["FAMILY_COVERAGE_LOW"], A10_REASON["IMPLAUSIBLE_WITHHELD"]}
    exported = export_stage_entries([record])
    assert exported.entries[0]["completeness"] == "partial"  # item-level abstentions make the entry partial
    assert check_cascade([record], exported.entries) == []


def test_cascade_check_catches_an_upgrade():
    out = run(load_case())
    record = export.cascade_record(out)
    exported = export_stage_entries([record])
    forged = [dict(exported.entries[0], completeness="complete")]
    assert any(p.startswith("CASCADE_COMPLETENESS_UP") for p in check_cascade([record], forged))


def test_s01_s03_shims_build_candidates():
    s01 = [shims.S01Candidate(gene={"symbol": "GENE_A", "hgnc": "SYNTH:A", "ensg": "ENSG_SYNTH_A"}, posterior=0.47)]
    s03 = [shims.S03Variant(gene="GENE_A", id="7-100000100-C-T", consequence="missense_variant")]
    cands = shims.build_candidates(s01, s03)
    assert cands[0].gene.symbol == "GENE_A" and cands[0].prior == 0.47 and cands[0].variants[0].id == "7-100000100-C-T"
    with pytest.raises(ValidationError):  # the S06 model refuses a variant id that is not a canonical key
        shims.build_candidates(s01, [shims.S03Variant(gene="GENE_A", id="not-a-key", consequence="missense_variant")])
    with pytest.raises(ValueError):  # a variant of a gene that is not a candidate
        shims.build_candidates(s01, [shims.S03Variant(gene="GENE_Z", id="7-100000100-C-T", consequence="missense_variant")])


def test_consumer_view_keeps_abstentions_and_carries_no_prior():
    out = run(load_case())
    view = shims.consumer_view(out)
    assert view["stage"] == STAGE_NAME and view["notice"] == out.notice and view["risk_ledger"]["guarantee"] == "none"
    by_gene = {g["gene"]: g for g in view["genes"]}
    assert by_gene["GENE_A"]["verdict"] == "plausible" and by_gene["GENE_A"]["family_llr"]["expression"] == 1.1
    assert by_gene["GENE_B"]["verdict"] == "unassessable" and by_gene["GENE_B"]["llr"] is None
    assert "FAMILY_COVERAGE_LOW" in by_gene["GENE_B"]["abstention_codes"]
    assert "prior" not in json.dumps(view)  # the S01 posterior is passed in, never out or combined


def test_dump_json_is_sorted_and_ends_with_a_newline():
    text = export.dump_json({"b": 1, "a": [2, 1]})
    assert text == '{\n  "a": [\n    2,\n    1\n  ],\n  "b": 1\n}\n'
