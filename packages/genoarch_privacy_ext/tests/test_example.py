"""The worked example of the README, run offline and compared with its golden file byte for byte."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from genoarch_privacy_ext import example

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "examples" / "case_synth00201.synthetic.json"
GOLDEN = ROOT / "tests" / "golden" / "worked_example.synthetic.json"


@pytest.fixture(scope="module")
def result():
    return example.run_example(INPUT)


def test_the_output_equals_the_golden_file_byte_for_byte(result):
    assert example.to_json(result) == GOLDEN.read_text(encoding="utf-8")


def test_the_story_is_abstain_then_a_proposal_then_refused_as_entered_then_sent_after_the_change(result):
    assert result["step_1_assess"]["abstain_code"] == "PRIV_PROFILE_UNCOVERED"
    assert result["step_1_assess"]["label"] == "identifiable"
    assert result["step_2_generalisation"]["status"] == "proposed" and result["step_2_generalisation"]["level"] == "g1"
    assert [op["kind"] for op in result["step_2_generalisation"]["ops"]] == ["drop_gene"]
    assert result["step_3_egress_as_entered"] == {"bodies_sent": 0, "code": "PRIV_PROFILE_UNCOVERED", "decision": "refused"}
    assert result["step_4_egress_after_the_change"]["decision"] == "sent"
    assert result["step_4_egress_after_the_change"]["bodies_sent"] == 1


def test_the_body_that_leaves_holds_terms_only_and_none_of_the_note(result):
    sent = json.dumps(result["step_4_egress_after_the_change"]["body"])
    for word in ("Testcase", "555-0100", "2026-03-14", "KMT2D", "Pat"):
        assert word not in sent
    assert result["step_4_egress_after_the_change"]["body"]["body"]["genes"] == []


def test_the_example_says_which_decisions_it_assumed(result):
    assert result["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-1", "D-SF3-2", "D-SF3-6"]}


def test_an_input_without_the_synthetic_notice_is_refused(tmp_path):
    doc = json.loads(INPUT.read_text(encoding="utf-8"))
    del doc["synthetic_notice"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        example.run_example(bad)


def test_the_change_helper_applies_drop_gene_only():
    doc = json.loads(INPUT.read_text(encoding="utf-8"))["request"]
    changed = example.apply_drop_gene(doc, SimpleNamespace(ops=[SimpleNamespace(kind="drop_gene")]))
    assert "interpretations" not in changed["fields"]["phenopacket"] and changed["dest"]["payload"] == "hpo"
    assert "interpretations" in doc["fields"]["phenopacket"]  # the original is not edited
    with pytest.raises(ValueError):
        example.apply_drop_gene(doc, SimpleNamespace(ops=[SimpleNamespace(kind="replace_term")]))
