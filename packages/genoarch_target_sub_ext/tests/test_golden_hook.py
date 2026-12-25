"""SB9-10: the golden-set hook and the H1, H2, H3 counts. Agreement is not scored until a reviewer has read rows; no accuracy is claimed."""

from __future__ import annotations

import dataclasses
import json

import pytest
from genoarch_target.models import S4cOutput
from genoarch_target_sub_ext import golden_hook
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS

from ._helpers import EXAMPLES, example_doc, load

DOC = example_doc()
S4C = S4cOutput.model_validate(load(EXAMPLES / DOC["files"]["s4c"]))
AS_OF = DOC["run"]["as_of"]
ROWS = golden_hook.load_golden_set(DOC["golden_set"])


def test_the_golden_set_needs_the_synthetic_notice():
    bad = dict(DOC["golden_set"])
    bad.pop("synthetic_notice")
    with pytest.raises(ValueError):
        golden_hook.load_golden_set(bad)


def test_the_hook_reports_counts_and_no_accuracy_claim():
    out = golden_hook.run_hook(ROWS, S4C, AS_OF)
    assert out["rows"] == 6 and out["accuracy_claimed"] is False and out["agreement"]["status"] == "not_scored"
    assert out["h1"]["floor"] == golden_hook.H1_FLOOR == 0.9 and out["h1"]["share"] == 1.0 and out["h1"]["meets_floor"] is True
    assert out["h2_hold_rate"] == {"holds": 2, "pairs": 7, "rate": 2 / 7}
    assert {r["gate"] for r in out["results"]} <= set(golden_hook.GATES)
    assert out["wording_state"] == "unreviewed"
    json.dumps(out)


def test_agreement_is_counted_only_for_rows_a_reviewer_has_read_and_carries_no_threshold():
    read = [dataclasses.replace(r, reviewer_role="expert_reviewer", expected_gate="hold") for r in ROWS[:2]] + list(ROWS[2:])
    out = golden_hook.run_hook(read, S4C, AS_OF)["agreement"]
    assert out["status"] == "counted" and out["reviewed"] == 2 and out["agree"] + out["disagree"] == 2 and out["threshold"] is None


def test_an_expected_gate_outside_the_four_gate_words_is_refused():
    bad = json.loads(json.dumps(DOC["golden_set"]))
    bad["rows"][0]["expected_gate"] = "safe"
    with pytest.raises(ValueError):
        golden_hook.load_golden_set(bad)


def test_the_assessor_agreement_counts_the_same_and_the_different_answers_and_sets_no_threshold():
    out = golden_hook.assessor_agreement({"a": "met", "b": "not_met", "c": "unclear"}, {"a": "met", "b": "met", "c": "unclear"})
    assert out == {"records": 3, "agree": 2, "differ": ["b"], "threshold": None}
    with pytest.raises(ValueError):
        golden_hook.assessor_agreement({"a": "met"}, {"b": "met"})


def test_the_h1_share_counts_genes_whose_hi3_pair_is_usable_and_the_hold_rate_counts_held_pairs():
    assert golden_hook.hi3_share(S4C)["genes_hi3"] >= 1 and 0 <= golden_hook.hold_rate(S4C)["rate"] <= 1


def test_the_wording_label_follows_od_055():
    out = golden_hook.run_hook(ROWS, S4C, AS_OF, DEFAULT_SETTINGS.with_values(od_055_review_recorded=True))
    assert out["wording_state"] == "review_recorded" and out["assumptions"][0]["label"] == "CALLER_CHOICE"
