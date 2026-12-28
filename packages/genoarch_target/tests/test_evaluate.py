"""The evaluation harness skeleton (S09 section 8, AT1 to AT6) on synthetic inputs: it computes what it can and says `not_scored` where a labelled
set is missing."""

import copy

import pytest
from genoarch_target import evaluate
from genoarch_target.assess import assess_bundle, assess_target
from genoarch_target.models import CaseBundle

from ._helpers import AS_OF, RUN_UTC, bundle, bundle_dict, make_slice, make_target


def outputs():
    return [a.output for a in assess_bundle(bundle())]


def test_at1_the_rule_check_runs_over_all_eight_subsets():
    assert evaluate.at1_rules() == {"subsets": 8, "subsets_checked": 8, "violations": 0}


def test_at2_a_class_with_fewer_than_fifty_genes_is_not_scored_and_the_band_is_the_spec_formula():
    report = evaluate.at2_band(0.1, {"LoF": (212, 200), "GoF": (61, 50), "DN": (48, 48)})
    assert report["classes"]["DN"] == {"n": 48, "status": "not_scored"}
    lof = report["classes"]["LoF"]
    assert lof["status"] == "pass" and lof["floor"] == pytest.approx(1 - 0.1 - 2 * (0.1 * 0.9 / 212) ** 0.5)
    assert report["classes"]["GoF"]["status"] == "fail" and report["failed"] == ["GoF"]
    assert evaluate.at2_band(0.1, {})["classes"]["LoF"]["status"] == "not_scored"


def test_at3_needs_both_sets_and_compares_abstain_and_singleton_rates():
    real = outputs()
    assert evaluate.at3_rates([], real)["status"] == "not_scored"
    abstained = [o for o in real if o["decision"] == "abstain"]
    verdict = evaluate.at3_rates(real, abstained)
    assert verdict["abstain_rate_permuted"] == 1.0 and verdict["status"] == "pass"
    assert evaluate.at3_rates(real, [o for o in real if o["decision"] != "abstain"])["status"] == "fail"


def test_at4_fault_injection_gives_no_confirmed_absent_and_a_planted_defect_is_caught():
    def run(fault):
        slice_ = {
            "http_error": make_slice(status="error"),
            "empty_body": make_slice(status="empty"),
            "probe_tractability_conflict": make_slice(chemical_probes=[], tractability_flags={"approved_drug": True}),
        }[fault]
        target = make_target("stop_gained", nmd="predicted")
        from genoarch_target.models import EvidenceRowIn

        rows = [EvidenceRowIn(datasource="gene2phenotype", asserted=["LoF"])]
        if fault == "http_error":
            return assess_target(target, case_id="SYNTH-TEST-001", alpha=0.1, params=bundle().input.params, as_of=AS_OF, run_utc=RUN_UTC, ot=slice_).output
        slice_ = slice_.model_copy(update={"evidence_rows": rows})
        return assess_target(target, case_id="SYNTH-TEST-001", alpha=0.1, params=bundle().input.params, as_of=AS_OF, run_utc=RUN_UTC, ot=slice_).output

    assert evaluate.at4_fault_injection(run)["status"] == "pass"

    def planted(fault):
        out = copy.deepcopy(run(fault))
        out["negative_evidence"][0]["status"] = "CONFIRMED_ABSENT"
        return out

    assert evaluate.at4_fault_injection(planted)["status"] == "fail"


def test_at5_repeats_give_one_distinct_output():
    first = bundle().input.targets[0]

    def run():
        b = bundle()
        return assess_target(
            first,
            case_id=b.input.case_id,
            alpha=b.input.alpha,
            params=b.input.params,
            as_of=AS_OF,
            run_utc=RUN_UTC,
            ot=b.open_targets[first.gene.ensembl],
            sub=b.substeps,
        ).output

    assert evaluate.at5_determinism(run, repeats=3) == {"repeats": 3, "distinct_outputs": 1, "status": "pass"}
    counter = iter(range(10))
    assert evaluate.at5_determinism(lambda: {**run(), "case_id": f"SYNTH-{next(counter)}"})["status"] == "fail"


def test_at6_taint_and_direction_safety_and_summary():
    items = outputs()
    assert evaluate.at6_taint(items) == {"findings": [], "status": "pass"}
    assert evaluate.direction_safety(items)["status"] == "pass"
    broken = copy.deepcopy(items[0])
    broken["modalities"]["supported"].append("total_reduction")
    assert evaluate.direction_safety([broken])["status"] == "fail"
    summary = evaluate.summary(items)
    assert (
        summary["n"] == 4
        and summary["decisions"] == {"abstain": 2, "proceed_with_flags": 2}
        and set(summary["abstention_codes"]) == {"VALIDITY_CONFLICT", "MECHANISM_CONFLICT"}
    )


def test_the_bundle_still_validates_after_a_roundtrip():
    assert CaseBundle.model_validate(bundle_dict()).run_id == "SYNTH-RUN-0100"
