"""Sub-step 7e: long-read evidence against the injected pipeline registry; the strict phase rule, the three gates, no score and the hand-offs."""

import copy

import pytest
from genoarch_omics import BundleInvalid, LongReadCase, lint_tree, load_long_read_case, phase_call, run_7e, run_s07
from genoarch_omics.longread import LRCall
from genoarch_omics.messages import CAUSES_7E, COST_CLASS, ENUM_7E, FRAME_7E, RESOLVES_7E
from helpers import EXAMPLES, FIXTURES, example_calibration_raw, load_bundle, load_calibration, read_json


def case_raw():
    return read_json(EXAMPLES / "L7E_case.synthetic.json")


def load(raw=None) -> LongReadCase:
    return load_long_read_case(copy.deepcopy(raw or case_raw()), allow_synthetic_header=True)


def call(gt, ps=None, chrom="1", pos=100):
    return LRCall.model_validate({"id": "x", "chrom": chrom, "pos": pos, "ref": "A", "alt": "C", "gene": "GENEA", "class": "snv", "gt": gt, "ps": ps})


def test_example_equals_the_expected_file():
    expected = read_json(FIXTURES / "expected_7e.synthetic.json")
    got = run_7e(load())
    assert len(got) == len(expected["sets"]) == 5
    for record, want in zip(got, expected["sets"]):
        assert record["set_id"] == want["set_id"] and record["state"] == want["state"]
        assert record["p_calibrated"] is None and record["guarantee"] == "none"  # no score, no guarantee
        if want["state"] == "compared":
            assert [(c["candidate_id"], c["concordance"]) for c in record["candidates"]] == [(c["candidate_id"], c["concordance"]) for c in want["candidates"]]
            assert [(p["pair_id"], p["phase"]) for p in record["pairs"]] == [(p["pair_id"], p["phase"]) for p in want["pairs"]]
        else:
            assert record["code"] == want["code"]


def test_phase_rule_is_strict():
    assert phase_call(call("0|1", 7), call("1|0", 7))[0] == "trans_confirmed" and phase_call(call("1|0", 7), call("0|1", 7))[0] == "trans_confirmed"
    assert phase_call(call("0|1", 7), call("0|1", 7))[0] == "cis" and phase_call(call("1|0", 7), call("1|0", 7))[0] == "cis"
    for first, second in (
        (call("0|1", 7), call("1|0", 8)),  # different phase sets
        (call("0/1", None), call("1/0", None)),  # unphased
        (call("0|1", None), call("1|0", None)),  # phased but no phase set
        (call("1|1", 7), call("0|1", 7)),  # homozygous
        (call("0|2", 7), call("2|0", 7)),  # a multi-allelic genotype is not read as trans
        (call(".|1", 7), call("1|.", 7)),
        (call("0|1", 7, chrom="2"), call("1|0", 7)),  # different chromosomes
        (None, call("1|0", 7)),
        (call("0|1", 7), None),
    ):
        assert phase_call(first, second)[0] == "unknown", (first, second)


def test_example_phases():
    sets = {record["set_id"]: record for record in run_7e(load())}
    phases = {pair["pair_id"]: pair["phase"] for pair in sets["LR-1"]["pairs"]}
    assert phases["p1"] == "trans_confirmed" and phases["p2"] == "cis" and {phases["p3"], phases["p4"], phases["p5"]} == {"unknown"}
    assert len(sets["LR-1"]["long_read_only"]) == 2 and all(item["hand_off"] in ("S20", "S02", "4a") for item in sets["LR-1"]["long_read_only"])


def test_gate_order_and_exact_messages():
    sets = {record["set_id"]: record for record in run_7e(load())}
    for set_id, code in (("LR-2", "PIPE"), ("LR-3", "BUILD"), ("LR-4", "ID"), ("LR-5", "BUILD")):
        record = sets[set_id]
        assert record["state"] == "abstained" and record["code"] == code
        assert record["message"].startswith(f"S07E-ABSTAIN-{code}: ") and record["message"].endswith("Research use only.")
        assert "short-read results and ranks are unchanged" in record["message"]
        assert record["resolves_with"] == RESOLVES_7E[code] and record["resolves_with"] in ENUM_7E and "{" not in record["message"]
    assert "Pipeline" in sets["LR-2"]["message"] and "build" in sets["LR-3"]["message"] and "concordance" in sets["LR-4"]["message"]


def test_messages_equal_the_spec_frames_verbatim():
    spec = read_json(FIXTURES / "messages.synthetic.json")
    assert FRAME_7E == spec["frame_7e"] and dict(CAUSES_7E) == spec["causes_7e"] and dict(RESOLVES_7E) == spec["resolves_with_7e"]
    assert list(ENUM_7E) == spec["enum_7e"] and set(COST_CLASS) >= set(ENUM_7E)


def test_concordance_labels_are_a_closed_set_and_no_rank_is_touched():
    for record in run_7e(load()):
        assert lint_tree(record) == []
        for item in record.get("candidates", []):
            assert item["concordance"] in ("concordant", "short_read_only", "long_read_only", "not_comparable")
        assert "rank" not in " ".join(record) and "lr" not in record and "posterior" not in record


def test_long_read_only_calls_are_new_events_not_candidates():
    case = load()
    record = next(r for r in run_7e(case) if r["set_id"] == "LR-1")
    first = next(s for s in case.long_read_sets if s.set_id == "LR-1")
    candidate_ids = {c["candidate_id"] for c in record["candidates"] if c["concordance"] == "concordant"}
    assert len(candidate_ids) == 12
    assert {item["call_id"] for item in record["long_read_only"]} <= {call.id for call in first.calls}
    assert all(
        set(item) == {"call_id", "gene", "class", "hand_off"} for item in record["long_read_only"]
    )  # a new event for S02 or S20, never a candidate or a rank


def test_extra_fields_refuse_the_whole_case():
    for where, extra in (("case", {"read_name": "r1"}), ("call", {"cigar": "10M"}), ("set", {"bam": "x.bam"})):
        raw = case_raw()
        target = raw if where == "case" else raw["long_read_sets"][0]["calls"][0] if where == "call" else raw["long_read_sets"][0]
        target.update(extra)
        with pytest.raises(BundleInvalid) as caught:
            load(raw)
        assert not any(value in str(caught.value) for value in ("r1", "10M", "x.bam"))
    raw = case_raw()
    raw["candidates"].append(dict(raw["candidates"][0]))
    with pytest.raises(BundleInvalid):
        load(raw)


def test_a_chrM_deletion_is_handed_to_the_mitochondrial_step():
    raw = case_raw()
    raw["long_read_sets"][0]["calls"].append(
        {"id": "m1", "chrom": "chrM", "pos": 8000, "end": 13000, "svtype": "DEL", "gene": "MTGENE", "class": "sv", "gt": "0/1"}
    )
    raw["long_read_sets"][0]["callable"].append(["chrM", 1, 16569])
    raw["genes_of_interest"] = list(raw.get("genes_of_interest", [])) + ["MTGENE"]  # only calls in candidate genes or genes of interest are reported
    record = next(r for r in run_7e(load(raw)) if r["set_id"] == "LR-1")
    assert any(item["call_id"] == "m1" and item["hand_off"] == "4a" for item in record["long_read_only"])


def test_the_evidence_slot_of_the_s07_output_holds_the_records_and_changes_no_rank():
    records = run_7e(load())
    bundle, calibration = load_bundle(), load_calibration(example_calibration_raw())
    without, with_slot = run_s07(bundle, calibration), run_s07(bundle, calibration, long_read_evidence=records)
    assert without.long_read_evidence == [] and with_slot.long_read_evidence == records
    assert [(c.lr, c.posterior, c.posterior_rank) for c in with_slot.candidates] == [(c.lr, c.posterior, c.posterior_rank) for c in without.candidates]
    assert with_slot.risk_ledger == without.risk_ledger and with_slot.nota_posterior == without.nota_posterior
    assert all(item["p_calibrated"] is None and item["guarantee"] == "none" for item in with_slot.long_read_evidence)
    assert lint_tree(with_slot.to_json_dict()) == []
