"""VER18-010: an output that a DEFAULT_ASSUMED pick shaped carries the label and the decision id beside the data (TH17, TH18 and D-S16-4; TH13 already did).

The label never changes a value: each test below compares the data fields with what the unlabelled call gave before, and the golden file keeps every other byte.
"""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

from genoarch_evidence import assess
from genoarch_handoff_chain import (
    DEFAULT_PERMIT_POLICY,
    PermitPolicy,
    SegregationPolicy,
    build_s04_input,
    build_s05_input,
    case_id_for,
    chain_build,
    draft_from_segregation,
    drafts_from_curation,
    drafts_from_mito,
    permit_gate,
    s04_variants,
)
from genoarch_handoff_chain.example import render, run_example
from handoff_chain_helpers import load

PACKAGE_DIR = Path(__file__).resolve().parent.parent
INPUT = PACKAGE_DIR / "examples" / "chain_input.synthetic.json"
GOLDEN = PACKAGE_DIR / "examples" / "chain_output.golden.json"
TH17, TH18, D_S16_4 = "DEFAULT_ASSUMED TH17 (UNVERIFIED)", "DEFAULT_ASSUMED TH18 (UNVERIFIED)", "DEFAULT_ASSUMED D-S16-4 (UNVERIFIED)"
MODELS = {"de_novo": [{"gene": "G1"}], "mt": [{"gene": "G4"}], "ad_inherited": [{"gene": "G5"}]}
ALL_GRANTED = {"singleton": True, "recessive": True, "denovo": True, "segregation": True, "mito": True}
VARIANT = "3-300000300-T-C"


def example_input():
    return json.loads(INPUT.read_text(encoding="utf-8"))


def test_the_permit_gate_names_the_th17_pick_even_when_it_drops_nothing():
    dropped = permit_gate(MODELS, {**ALL_GRANTED, "mito": "n/a"})
    assert dropped.dropped == (("mt", "mito"),) and dropped.default_assumed == (TH17,)
    nothing = permit_gate(MODELS, ALL_GRANTED)
    assert nothing.dropped == () and nothing.default_assumed == (TH17,)


def test_the_s04_variant_list_names_the_th18_pick():
    chosen = s04_variants(load("s03_output.synthetic.json"))
    assert chosen.notes == ("COMMON_VARIANT_KEPT_FOR_S04",) and chosen.default_assumed == (TH18,)


def test_a_segregation_draft_names_the_d_s16_4_pick_and_so_does_a_held_one():
    batch = draft_from_segregation(VARIANT, dict(load("s16_segregation.synthetic.json")["segregation"]))
    assert batch.drafts[0].strength == "moderate" and batch.default_assumed == (D_S16_4,)
    held = draft_from_segregation(VARIANT, {**load("s16_segregation.synthetic.json")["segregation"], "model": {"mode": "AR"}})
    assert held.drafts == () and held.held == (("S16", "SEGREGATION_MODE_NOT_SANCTIONED"),) and held.default_assumed == (D_S16_4,)


def test_the_label_is_read_from_the_pick_object_so_one_edit_changes_the_output():
    renamed = dataclasses.replace(DEFAULT_PERMIT_POLICY, decision="TH17x")
    assert permit_gate(MODELS, ALL_GRANTED, renamed).default_assumed == ("DEFAULT_ASSUMED TH17x (UNVERIFIED)",)
    assert permit_gate(MODELS, ALL_GRANTED, PermitPolicy(label="OWNER_SET")).default_assumed == ("OWNER_SET TH17 (UNVERIFIED)",)
    jarvik = draft_from_segregation(VARIANT, load("s16_segregation.synthetic.json")["segregation"], policy=SegregationPolicy(strength_source="jarvik"))
    assert jarvik.default_assumed == ("CALLER_SET D-S16-4 (UNVERIFIED)",)  # VER27-006: a pick the caller changed no longer reads DEFAULT_ASSUMED


def test_a_batch_that_no_pick_shaped_carries_no_label():
    mito = drafts_from_mito(VARIANT, [])
    curation = drafts_from_curation({"to_s04": [], "replay": {"as_of": "2026-12-25"}})
    assert mito.default_assumed == () and curation.default_assumed == ()


def test_the_s05_build_names_the_th17_pick_only_when_the_permit_gate_ran():
    data = example_input()
    s03 = data["s03_output"]
    case_id, build = case_id_for(data["case_label"]), chain_build(data["build_tag"])
    s04_input, _ = build_s04_input(s03, case_id=case_id, build=build.build)
    s04_output = assess(s04_input)
    call = dict(case_id=case_id, knowledge_asof=data["knowledge_asof"], s04_output=s04_output, s03_output=s03, gene_context=data["gene_context"])
    gated = build_s05_input(permits=data["s02"]["permits"], **call)
    free = build_s05_input(**call)
    assert gated.default_assumed == (TH17,) and free.default_assumed == () and free.dropped_families == ()


def test_the_example_output_labels_each_block_that_a_pick_shaped():
    out = run_example(example_input())
    assert out["permits"]["default_assumed"] == [TH17]
    assert out["s04"]["default_assumed"] == [TH18]
    assert out["s16_evidence"]["default_assumed"] == [D_S16_4]
    assert {entry["reason_origin"] for entry in out["abstentions"] if entry["stage"] == "S03"} >= {"DEFAULT_ASSUMED TH13 (UNVERIFIED)"}


def test_the_golden_file_names_all_four_decisions_and_nothing_else_moved():
    text = GOLDEN.read_text(encoding="utf-8")
    assert sorted(set(re.findall(r"TH\d\d|D-S16-4", text))) == ["D-S16-4", "TH13", "TH17", "TH18"]  # the reviewer's probe of VER18-010
    assert render(run_example(example_input())) == text
    out = json.loads(text)
    assert out["permits"]["dropped_families"] == [["mt", "mito"]] and out["s04"]["flags"]["2-200000200-G-A"]["bs1_candidate"] is True
    assert out["s16_evidence"]["item"]["strength"] == "moderate" and "default_assumed" not in out["s16_evidence"]["item"]
