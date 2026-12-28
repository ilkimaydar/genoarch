"""VER13-020: one negative test for each validator rule that had none (calibration x2, long-read x3, methylation x2, models x1). SYNTHETIC data only.

Every test checks the message of the rule itself, not only that something was refused: `parse_model` reports places and never messages, so a test through it
cannot tell which rule fired. Each also builds the nearest accepted input, so a rule that refuses too much fails too.
"""

import copy

import pytest
from genoarch_omics import CalibrationCell, CalibrationTable, Lane, LongReadCase
from genoarch_omics.longread import LRCandidate
from genoarch_omics.methylation import Methylation7dCase, SignatureRegistry
from helpers import EXAMPLES, read_json, single_lane_input
from pydantic import ValidationError

HEADER_KEYS = ("_label", "_synthetic", "synthetic")


def without_header(raw):
    return {key: copy.deepcopy(value) for key, value in raw.items() if key not in HEADER_KEYS}


def refused_with(message, build):
    with pytest.raises(ValidationError) as caught:
        build()
    assert message in str(caught.value)


# --- calibration.py
CELL = {"cell_id": "expr|LoF_NMD|cultured_fibroblast", "xs": 4, "ns": 4, "xf": 10, "nf": 10}


def test_a_calibration_count_above_its_total_is_refused_on_either_side():
    assert CalibrationCell.model_validate(CELL).xs == 4  # a count equal to its total is fine
    refused_with("a count exceeds its total", lambda: CalibrationCell.model_validate(dict(CELL, xs=5)))
    refused_with("a count exceeds its total", lambda: CalibrationCell.model_validate(dict(CELL, xf=11)))


def test_duplicate_calibration_cell_ids_are_refused():
    other = dict(CELL, cell_id="expr|LoF_other|cultured_fibroblast")
    assert len(CalibrationTable.model_validate({"version": "syn", "released": False, "cells": [CELL, other]}).cells) == 2
    refused_with("duplicate cell ids", lambda: CalibrationTable.model_validate({"version": "syn", "released": False, "cells": [CELL, dict(CELL)]}))


# --- longread.py
SNV = {"id": "v1", "chrom": "chr1", "pos": 100, "ref": "A", "alt": "T", "gene": "GENEA", "class": "snv"}
SV = {"id": "v2", "chrom": "chr1", "pos": 100, "end": 200, "svtype": "DEL", "gene": "GENEA", "class": "sv"}


def without(raw, key):
    return {k: v for k, v in raw.items() if k != key}


def test_an_snv_needs_both_ref_and_alt():
    assert LRCandidate.model_validate(SNV).kind == "snv"
    refused_with("an snv needs ref and alt", lambda: LRCandidate.model_validate(without(SNV, "ref")))
    refused_with("an snv needs ref and alt", lambda: LRCandidate.model_validate(without(SNV, "alt")))


@pytest.mark.parametrize(
    "broken",
    [without(SV, "end"), without(SV, "svtype"), dict(SV, end=100), dict(SV, end=99)],
    ids=["no_end", "no_svtype", "end_is_pos", "end_before_pos"],
)
def test_an_sv_needs_a_type_and_an_end_after_its_start(broken):
    assert LRCandidate.model_validate(SV).kind == "sv" and LRCandidate.model_validate(dict(SV, end=101)).end == 101
    refused_with("an sv needs svtype and an end after pos", lambda: LRCandidate.model_validate(broken))


def test_a_pair_that_names_an_unknown_candidate_is_refused_on_either_side():
    raw = without_header(read_json(EXAMPLES / "L7E_case.synthetic.json"))
    assert LongReadCase.model_validate(raw).pairs
    for side in ("a", "b"):
        broken = copy.deepcopy(raw)
        broken["pairs"][0][side] = "no_such_candidate"
        refused_with("a pair names an unknown candidate", lambda: LongReadCase.model_validate(broken))


# --- methylation.py
def test_duplicate_signature_ids_are_refused():
    raw = without_header(read_json(EXAMPLES / "M7D_registry.synthetic.json"))
    assert len(SignatureRegistry.model_validate(raw).signatures) == len(raw["signatures"])
    broken = copy.deepcopy(raw)
    broken["signatures"].append(copy.deepcopy(broken["signatures"][0]))
    refused_with("duplicate signature ids", lambda: SignatureRegistry.model_validate(broken))


def test_duplicate_methylation_candidate_ids_are_refused():
    raw = without_header(read_json(EXAMPLES / "M7D_case.synthetic.json"))
    assert Methylation7dCase.model_validate(raw).candidates
    broken = copy.deepcopy(raw)
    broken["candidates"].append(copy.deepcopy(broken["candidates"][0]))
    refused_with("duplicate candidate ids", lambda: Methylation7dCase.model_validate(broken))


# --- models.py
PIPELINE = {"tool": "synthetic-tool", "version": "v2 (build 3)", "params_sha256": "SYNTHETIC"}


@pytest.mark.parametrize("field, value", [("tool", "a;b"), ("version", "<script>"), ("params_sha256", ""), ("tool", "-leading dash"), ("version", "x" * 81)])
def test_a_pipeline_value_must_be_a_short_plain_label(field, value):
    lane = copy.deepcopy(single_lane_input()["lanes"][0])
    lane["pipeline"] = dict(PIPELINE)
    assert Lane.model_validate(lane).pipeline["version"] == "v2 (build 3)"  # brackets and spaces are plain
    lane["pipeline"][field] = value
    refused_with("pipeline values must be short plain labels", lambda: Lane.model_validate(lane))
