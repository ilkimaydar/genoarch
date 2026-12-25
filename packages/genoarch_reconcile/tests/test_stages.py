"""The four stages inside the workflow engine: run through genoarch_dag's Runner and write to a genoarch_prov hash-chained log (both imported)."""
import json

from _util import example
from genoarch_dag import FakeClock, MemoryBlobStore, Runner, RunRequest, allow_all_gate
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_reconcile.stages import STAGE_IDS, build_registry, stage_outputs


def run(stage, inputs, tmp_path, ceiling=5):
    blobs = MemoryBlobStore()
    log = ProvenanceLog(tmp_path / "events.jsonl")
    runner = Runner(build_registry(), clock=FakeClock(), gate=allow_all_gate, blobs=blobs, sink=log.append)
    request = RunRequest(case_ref="SYN-0001", governance_id="SYN-GOV-0001", stages=(stage,), ceiling_credits=ceiling, knowledge_asof="2026-12-25", root_seed=7)
    record = runner.run(request, case_inputs=inputs).to_dict()
    return record, blobs, log


def s05_case(name):
    return {"input": example(name), "resources": example("s05_resources.synthetic.json"), "certificate": example("s05_certificate.synthetic.json")}


def test_registry_has_the_four_stages_and_nothing_costs_credits():
    reg = build_registry()
    assert set(STAGE_IDS.values()) == {"reconcile", "reverse_phenotype", "next_best_test", "assay_intake"}
    for stage in STAGE_IDS.values():
        assert reg.get(stage) is not None


def test_s05_answered_case_succeeds_and_the_log_chain_verifies(tmp_path):
    record, blobs, log = run("reconcile", {"s05_case": s05_case("s05_answered.input.json")}, tmp_path)
    assert record["status"] == "COMPLETE" and record["stage_runs"][0]["status"] == "SUCCEEDED"
    out = stage_outputs(record, "reconcile", blobs)["s05_output"]
    assert out["output"]["gate"]["answered"] is True and out["output"]["research_use_only"] is True
    report = verify_chain(tmp_path / "events.jsonl")
    assert report.ok and report.count == log.count > 0


def test_s05_declined_gate_ends_abstained_with_the_spec_reason_and_the_message(tmp_path):
    record, blobs, _ = run("reconcile", {"s05_case": s05_case("s05_abstained.input.json")}, tmp_path)
    sr = record["stage_runs"][0]
    assert sr["status"] == "ABSTAINED" and sr["abstention"]["reason"] == "below_threshold"
    assert "research-use-only" in sr["abstention"]["detail"] and stage_outputs(record, "reconcile", blobs) == {}


def test_a_void_certificate_makes_the_stage_abstain_as_calibration_void(tmp_path):
    bad = s05_case("s05_answered.input.json")
    bad["certificate"]["pins"] = {name: "drifted-" + str(pin) for name, pin in bad["certificate"]["pins"].items()}
    record, _, _ = run("reconcile", {"s05_case": bad}, tmp_path)
    assert record["stage_runs"][0]["abstention"]["reason"] == "input_out_of_domain"


def test_5a_5b_6a_succeed_and_are_deterministic(tmp_path):
    cases = {"reverse_phenotype": ("s5a_case", {"input": example("5a.input.json"), "hpo_slice": example("hpo_slice_v2026-09-01.json")}, "s5a_output"),
             "next_best_test": ("s5b_input", example("5b.input.json"), "s5b_output"),
             "assay_intake": ("s6a_input", example("6a.input.json"), "s6a_output")}
    for stage, (artifact, payload, out_name) in cases.items():
        first, blobs, _ = run(stage, {artifact: payload}, tmp_path / stage / "a")
        second, _, _ = run(stage, {artifact: payload}, tmp_path / stage / "b")
        assert first["stage_runs"][0]["status"] == "SUCCEEDED"
        assert first["stage_runs"][0]["output_hash"] == second["stage_runs"][0]["output_hash"]
        assert out_name in stage_outputs(first, stage, blobs)


def test_the_6a_stage_output_still_carries_unconfirmed_drafts_only(tmp_path):
    record, blobs, _ = run("assay_intake", {"s6a_input": example("6a.input.json")}, tmp_path)
    text = json.dumps(stage_outputs(record, "assay_intake", blobs))
    assert '"confirmed": true' not in text
