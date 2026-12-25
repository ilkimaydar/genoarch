"""Task 12 and the composition with the sibling packages: licence class and taint, the consumer check, pins, provenance events and stage results."""

import hashlib
from datetime import date

import pytest
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_resources import LicenceClass
from genoarch_schema import AbstentionReason, PinRef, sha256_hex
from genoarch_schema.runs import Denial
from genoarch_structure.config import DEFAULT_CONFIG
from genoarch_structure.contract import Gate, S10Output
from genoarch_structure.harness import load_case, run_case
from genoarch_structure.licence import SITE_BASIS_SOURCE, SOURCE_CLASS, combine, consumer_denial, may_persist, taints_for
from genoarch_structure.pipeline import S10Result, run_s10
from genoarch_structure.provenance import build_pins, build_provenance, record_events, sequence_digest
from genoarch_structure.select import select_structure
from genoarch_structure.stagebridge import DENIAL_REASONS, REASONS, to_stage_results

from ._helpers import EXAMPLES, SEQ, afdb, evidence, make_input, pdb, query, registry, row


def case(name):
    return load_case(EXAMPLES / f"{name}.synthetic.json")


# ----------------------------------------------------------------- licence class and taint
def test_source_classes_are_read_from_the_resource_package_not_copied():
    assert SOURCE_CLASS["pdb"] == LicenceClass.OPEN_CC0.platform_class == "A"
    assert SOURCE_CLASS["afdb"] == LicenceClass.OPEN_CC_BY.platform_class == "B"
    assert SOURCE_CLASS["user_upload"] == "D"  # spec section 2: a user structure is always class D
    assert set(SITE_BASIS_SOURCE) == {"observed_ligand", "uniprot_curated"}


@pytest.mark.parametrize(
    ("classes", "expected"),
    [(["A"], "A"), (["A", "B"], "B"), (["B", "A", "D"], "D"), (["A", "C"], "C"), ([], "B")],
)
def test_the_class_of_an_output_is_the_most_restrictive_class_it_used(classes, expected):
    assert combine(classes) == expected


def test_taints_follow_the_origin_and_only_the_origins_the_spec_names():
    assert taints_for("alphafold_server") == ["no_docking_screening"]
    assert taints_for("af3_weights") == ["no_docking_screening", "no_healthcare_decisions"]
    for origin in ("experimental", "alphafold_db", "boltz", "chai", "openfold3", "esmfold", "other_predictor", "unknown"):
        assert taints_for(origin) == []  # the spec names no taint for these (their terms are UNVERIFIED)


def test_a_returned_taint_list_cannot_change_the_table():
    taints_for("af3_weights").append("x")
    assert taints_for("af3_weights") == ["no_docking_screening", "no_healthcare_decisions"]


def test_class_d_is_never_persisted_or_cached():
    assert [may_persist(c) for c in "ABCD"] == [True, True, True, False]


def test_a_taint_makes_the_downstream_step_return_licence_forbids_before_anything_is_sent():
    denial = consumer_denial(["no_docking_screening"], "docking")
    assert isinstance(denial, Denial) and denial.code == "licence_forbids" and "no request was sent" in denial.detail
    assert [r.action for r in denial.resolves_with] == ["supply_own_structure"]
    assert consumer_denial(["no_docking_screening"], "s12_screening") is not None
    assert consumer_denial(["no_healthcare_decisions"], "healthcare_decision") is not None


def test_a_taint_does_not_forbid_steps_it_does_not_name():
    assert consumer_denial(["no_docking_screening"], "report") is None
    assert consumer_denial(["no_docking_screening"], "healthcare_decision") is None
    assert consumer_denial([], "docking") is None


# ----------------------------------------------------------------- provenance record
def test_the_sequence_digest_is_sha256_of_the_reference_sequence_text():
    assert sequence_digest(SEQ) == hashlib.sha256(SEQ.encode("ascii")).hexdigest()
    assert len(sequence_digest(SEQ)) == 64


def test_provenance_of_a_model_run_records_versions_dates_and_the_predictor_cutoff():
    inp = make_input([query(75)])
    ev = evidence(afdb_candidates=[afdb()])
    prov = build_provenance(inp, ev, select_structure(inp, ev, DEFAULT_CONFIG), [], ["detectors_not_run"])
    assert prov.afdb_version == 6 and prov.afdb_model_created == date(2025, 8, 1) and prov.licence_class == "B"
    assert prov.predictor_training_cutoff == date(2018, 4, 30)  # AF2 cutoff, spec section 6
    assert prov.asof_exact is True and prov.contamination_flags == ["detectors_not_run"]
    assert prov.uniprot_seq_sha256 == sequence_digest(SEQ)


def test_a_model_trained_after_the_as_of_date_is_flagged_as_contamination_risk():
    # a structure of the target was released after the as-of date but before the predictor's cutoff (2018-04-30): the predictor may have seen it
    inp = make_input([query(75)], asof=date(2017, 6, 1))
    ev = evidence(afdb_candidates=[afdb(created=date(2017, 1, 1), plddt=lambda i: 97.0)], pdb_candidates=[pdb(released=date(2018, 1, 1), rows=[row(75)])])
    assert "predictor_postdates_asof" in run_s10(inp, ev, registry()).output.provenance.contamination_flags
    later = evidence(afdb_candidates=[afdb(created=date(2017, 1, 1), plddt=lambda i: 97.0)], pdb_candidates=[pdb(released=date(2018, 6, 1), rows=[row(75)])])
    assert "predictor_postdates_asof" not in run_s10(inp, later, registry()).output.provenance.contamination_flags


# ----------------------------------------------------------------- pins
def test_pins_are_numbered_from_one_in_a_fixed_order_and_validate_as_pinrefs():
    result = run_case(case("case07_asof_filter_and_model"))
    inp, ev = case("case07_asof_filter_and_model").inp, case("case07_asof_filter_and_model").ev
    pins = build_pins(ev, select_structure(inp, ev, DEFAULT_CONFIG), result.calibrators_used)
    assert [p.pin_id for p in pins] == list(range(1, len(pins) + 1))
    assert all(isinstance(p, PinRef) for p in pins)
    assert [p.resource_id for p in pins][:1] == ["uniprot_rest"]
    assert pins[0].sha256 == sequence_digest(ev.uniprot.sequence)
    assert "alphafold_db" in [p.resource_id for p in pins] and pins[-1].resource_id == "s10_calibrator"


def test_a_calibrator_pin_carries_the_digest_of_the_artefact():
    case_ = case("case02_stop_low_confidence_model")
    result = run_case(case_)
    cal = result.calibrators_used[0]
    pins = build_pins(case_.ev, select_structure(case_.inp, case_.ev, DEFAULT_CONFIG), result.calibrators_used)
    assert pins[-1].version_label == cal.calibration_id and pins[-1].sha256 == sha256_hex(cal.model_dump(mode="json"))


# ----------------------------------------------------------------- provenance events
def test_stage_events_are_written_to_a_hash_chained_log_that_verifies(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    record_events(
        log, run_id="run-0001", at="2026-12-25T06:00:00.000Z", stage="structure_resolve", status="succeeded", output_hash="a" * 64, params_hash="b" * 64
    )
    record_events(
        log,
        run_id="run-0001",
        at="2026-12-25T06:00:01.000Z",
        stage="site_detect",
        status="abstained",
        output_hash="c" * 64,
        params_hash="d" * 64,
        detail={"detail_code": "no_site_above_threshold"},
    )
    record_events(log, run_id="run-0001", at="2026-12-25T06:00:02.000Z", stage="docking", status="denied", output_hash="e" * 64, params_hash="f" * 64)
    report = verify_chain(tmp_path / "prov.jsonl")
    assert report.ok and report.count == 6
    assert [e["kind"] for e in log.events()] == [
        "stage_started",
        "stage_succeeded",
        "stage_started",
        "stage_abstained",
        "stage_started",
        "stage_denied",
    ]


def test_an_unknown_status_is_refused_and_writes_nothing(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    with pytest.raises(KeyError):
        record_events(
            log, run_id="run-0001", at="2026-12-25T06:00:00.000Z", stage="structure_resolve", status="maybe", output_hash="a" * 64, params_hash="b" * 64
        )
    assert log.count == 0


# ----------------------------------------------------------------- stage results and denials
def test_an_answered_run_becomes_two_payload_stage_results_whose_hashes_verify():
    case_ = case("case01_answered_experimental")
    result = run_case(case_)
    pins = build_pins(case_.ev, select_structure(case_.inp, case_.ev, DEFAULT_CONFIG), result.calibrators_used)
    stages = to_stage_results(result, case_.inp, pins)
    assert set(stages) == {"structure_resolve", "site_detect"}
    for item in stages.values():
        assert not item.abstained and item.verify_output_hash() and item.payload is not None
    assert stages["site_detect"].payload["gate"]["answered"] is True


def test_a_structure_stop_is_an_abstention_with_the_statistic_and_the_site_stage_abstains_upstream():
    case_ = case("case02_stop_low_confidence_model")
    result = run_case(case_)
    stages = to_stage_results(result, case_.inp, [])
    first, second = stages["structure_resolve"], stages["site_detect"]
    assert first.abstained and first.abstention.reason == AbstentionReason.BELOW_THRESHOLD and first.abstention.code == "low_structural_confidence"
    assert first.abstention.statistic == {"p": 0.12, "p_lower": 0.04, "one_minus_alpha": 0.9}
    assert second.abstained and second.abstention.reason == AbstentionReason.UPSTREAM_ABSTAINED
    assert first.verify_output_hash() and second.verify_output_hash()


def test_a_site_stop_keeps_the_structure_payload_and_abstains_only_the_site_stage():
    case_ = case("case05_stop_no_site_above_threshold")
    stages = to_stage_results(run_case(case_), case_.inp, [])
    assert not stages["structure_resolve"].abstained and stages["site_detect"].abstained
    assert stages["site_detect"].abstention.code == "no_site_above_threshold"


def test_every_reason_the_spec_lists_is_either_an_abstention_reason_or_a_denial_code():
    assert set(REASONS) | set(DENIAL_REASONS) == {
        "below_threshold",
        "no_evidence_found",
        "ambiguous_mapping",
        "input_out_of_domain",
        "sequence_too_long",
        "licence_forbids",
        "insufficient_credits",
    }


@pytest.mark.parametrize("reason", DENIAL_REASONS)
def test_licence_and_credit_stops_come_out_as_denials_not_abstentions(reason):
    case_ = case("case01_answered_experimental")
    gate = Gate(
        answered=False, stopped_at="structure", reason=reason, detail_code="use_restricted_input", message="stopped. Research use only; not clinical advice."
    )
    result = S10Result(S10Output(gate=gate, provenance=run_case(case_).output.provenance), {"subject": "SYNG1"})
    stages = to_stage_results(result, case_.inp, [])
    assert all(isinstance(v, Denial) and v.code == reason for v in stages.values())
