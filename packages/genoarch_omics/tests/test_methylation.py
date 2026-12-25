"""Sub-step 7d: episignature matching against the injected SYNTHETIC registry, both release modes, every gate code, the grid of sensitivities and as-of mode."""

import copy
from datetime import date

import pytest
from genoarch_omics import (
    AsOfRefused,
    BundleInvalid,
    RegistryError,
    cp_lower,
    cp_upper,
    lane_verdict_from_7d,
    lint_tree,
    load_methylation_case,
    load_registry,
    run_7d,
)
from genoarch_omics.messages import CAUSES_7D, COST_CLASS, ENUM_7D, FRAME_7D, RESOLVES_7D
from helpers import EXAMPLES, FIXTURES, read_json

KEYS = ("candidate_id", "outcome", "label", "strength", "lr", "calibrated", "code", "discriminates_gene")


def registry_raw():
    return read_json(EXAMPLES / "M7D_registry.synthetic.json")


def case_raw():
    return read_json(EXAMPLES / "M7D_case.synthetic.json")


def run(calibrated, reg=None, case=None, **kw):
    registry = load_registry(copy.deepcopy(reg or registry_raw()), allow_synthetic_header=True)
    case = load_methylation_case(copy.deepcopy(case or case_raw()), allow_synthetic_header=True)
    return run_7d(registry, case, calibration_release=calibrated, **kw)


@pytest.mark.parametrize(("mode", "release"), [("calibrated", True), ("v1", False)])
def test_records_equal_the_expected_files(mode, release):
    expected = read_json(FIXTURES / "expected_7d.synthetic.json")[mode]
    got = run(release)
    assert len(got) == len(expected) == 14
    for record, want in zip(got, expected):
        assert {key: record[key] for key in KEYS} == {key: want[key] for key in KEYS}, record["candidate_id"]


def test_every_code_is_exercised():
    codes = {record["code"] for release in (True, False) for record in run(release)}
    assert {"NOSIG", "SCOPE", "ROW", "TISSUE", "PLATFORM", "VERSION", "REF", "QC", "POWER", "UNCAL"} <= codes  # the example file leaves INCONC to the next test


def test_an_inconclusive_call_abstains_with_the_exact_message():
    case = case_raw()
    case["rows"][0]["call"] = "inconclusive"
    first = run(True, case=case)[0]
    assert (first["code"], first["lr"], first["outcome"], first["resolves_with"]) == ("INCONC", 1.0, "not_testable", "classifier_rerun_with_signature")
    assert first["message"] == (
        "S07D-ABSTAIN-INCONC: The classifier returned an inconclusive call for SIG-SYN-A. This is not evidence for or against GENEA; its rank is "
        "unchanged. Evidence that would resolve this: classifier_rerun_with_signature. Research use only."
    )


def test_hit_lr_is_s_lo_over_f_hi_and_capped():
    reg = registry_raw()
    sig = next(s for s in reg["signatures"] if s["signature_id"] == "SIG-SYN-A")
    s_lo, f_hi = 0.1 ** (1 / 40), 1 - 0.1 ** (1 / 60)  # closed forms for 40 of 40 and 0 of 60
    assert (sig["sens_k"], sig["sens_n"], sig["fp_k"], sig["controls_n"]) == (40, 40, 0, 60)
    assert s_lo / f_hi > 18.7  # 25.1 before the cap
    first = run(True)[0]
    assert (first["lr"], first["strength"], first["s_lo"], first["f_hi"]) == (18.7, "strong", round(s_lo, 4), round(f_hi, 4))
    assert run(False)[0]["lr"] == 4.3  # v1: capped at 4.3, whatever the counts
    shared = next(r for r in run(True) if r["candidate_id"] == "c03")
    sig3 = next(s for s in reg["signatures"] if s["signature_id"] == shared["signature_id"])
    assert shared["lr"] == round(min(cp_lower(sig3["sens_k"], sig3["sens_n"]) / cp_upper(sig3["fp_k"], sig3["controls_n"]), 18.7), 2)
    assert shared["discriminates_gene"] is False and shared["shared_with"]


def grid_registry(sens_k, sens_n=100):
    reg = registry_raw()
    reg["signatures"] = [dict(reg["signatures"][0], sens_k=sens_k, sens_n=sens_n, fp_k=0, controls_n=100)]
    return reg


def grid_case():
    case = case_raw()
    case["candidates"] = [case["candidates"][0]]
    case["rows"] = [dict(case["rows"][0], call="no_match")]
    return case


def test_sensitivity_grid_for_a_non_match():
    f_hi = 1 - 0.1 ** (1 / 100)
    for sens_k in range(0, 101):
        record = run(True, grid_registry(sens_k), grid_case())[0]
        s_lo = cp_lower(sens_k, 100)
        if s_lo < 0.5:  # the calibrated-power rule: below the gate the candidate keeps its rank and the message says so
            assert (record["code"], record["lr"], record["outcome"]) == ("POWER", 1.0, "not_testable")
            assert record["message"].startswith("S07D-ABSTAIN-POWER: ") and record["resolves_with"] == "episignature_registry_update"
            continue
        want = round(max((1 - s_lo) / (1 - f_hi), 1 / 18.7), 3)
        assert record["lr"] == pytest.approx(want, abs=1e-3) and record["code"] is None
        if s_lo < 0.8:
            assert record["label"] in ("weakly_against", "uninformative")  # never contradicted below the 0.8 bound
        elif want <= 0.48:
            assert record["label"] == "contradicted"
    low = run(True, grid_registry(35), grid_case())[0]  # 35 of 100 is below 40 percent observed, so the bound is under 0.5
    assert low["code"] == "POWER" and low["label"] == "uninformative"


def test_v1_never_down_ranks_and_never_exceeds_the_cap():
    for sens_k in range(0, 101, 5):
        record = run(False, grid_registry(sens_k), grid_case())[0]
        assert record["lr"] == 1.0 and record["code"] == "UNCAL" and record["calibrated"] is False
    for record in run(False):
        assert 1.0 <= record["lr"] <= 4.3


def test_calibrated_needs_counts_of_at_least_thirty_in_both_arms():
    reg = grid_registry(29, 29)
    reg["signatures"][0].update(sens_k=29, sens_n=29, controls_n=100)
    case = grid_case()
    case["rows"][0]["call"] = "match"
    assert run(True, reg, case)[0]["calibrated"] is False and run(True, reg, case)[0]["lr"] <= 4.3
    reg["signatures"][0].update(sens_k=30, sens_n=30)
    assert run(True, reg, case)[0]["calibrated"] is True
    reg["signatures"][0].update(controls_n=29, fp_k=0)
    assert run(True, reg, case)[0]["calibrated"] is False


def test_messages_equal_the_spec_frames_verbatim():
    spec = read_json(FIXTURES / "messages.synthetic.json")
    assert FRAME_7D == spec["frame_7d"] and dict(CAUSES_7D) == spec["causes_7d"] and dict(RESOLVES_7D) == spec["resolves_with_7d"]
    assert list(ENUM_7D) == spec["enum_7d"] and set(RESOLVES_7D.values()) <= set(ENUM_7D) and set(COST_CLASS) >= set(RESOLVES_7D.values())
    assert set(COST_CLASS.values()) <= {"C0", "C1", "C2", "C3", "C4"}
    for release in (True, False):
        for record in run(release):
            if record["code"] is None:
                assert record["message"] is None
                continue
            assert record["message"].startswith(f"S07D-ABSTAIN-{record['code']}: ") and record["message"].endswith("Research use only.")
            assert f"This is not evidence for or against {record['gene']}; its rank is unchanged." in record["message"]
            assert record["resolves_with"] == RESOLVES_7D[record["code"]] and "{" not in record["message"]
            assert record["outcome"] in ("not_testable", "no_hit") and record["lr"] == 1.0  # an abstention never moves a rank


def test_one_exact_message_is_written_out_by_hand():
    nosig = next(r for r in run(True) if r["code"] == "NOSIG")
    want = (
        f"S07D-ABSTAIN-NOSIG: No episignature in registry release syn-0.1 covers {nosig['gene']} as of 2026-12-23. This is not evidence for or against "
        f"{nosig['gene']}; its rank is unchanged. Evidence that would resolve this: episignature_registry_update. Research use only."
    )
    assert nosig["message"] == want


def test_output_never_uses_forbidden_wording():
    for release in (True, False):
        assert lint_tree(run(release)) == []


def test_as_of_mode_hides_signatures_published_later_and_refuses_later_assays():
    first = registry_raw()["signatures"][0]
    assert first["published_at"] == "2023-05-01"
    early = case_raw()
    early.update(knowledge_asof="2023-04-30", assay_date="2023-04-01")
    assert run(True, case=early)[0]["code"] == "NOSIG"  # a signature published after D does not exist at D
    assert run(True, case=early, asof=date(2023, 5, 1))[0]["code"] is None and run(True, case=early, asof=date(2023, 5, 1))[0]["outcome"] == "hit"
    case = case_raw()
    case["assay_date"] = "2026-12-24"
    with pytest.raises(AsOfRefused) as caught:
        run(True, case=case)
    assert caught.value.reason == "input_out_of_domain"


def test_registry_loader_refuses_ambiguity_and_bad_entries():
    reg = registry_raw()
    clone = dict(reg["signatures"][0], signature_id="SIG-SYN-DUP")
    reg["signatures"].append(clone)
    with pytest.raises(RegistryError) as caught:
        load_registry(reg, allow_synthetic_header=True)
    assert caught.value.code == "AMBIGUOUS"
    for bad in ({"sens_k": 50}, {"published_at": "2023-13-45"}, {"source_doi": "not-a-doi"}, {"unexpected": 1}, {"genes": []}):
        reg = registry_raw()
        reg["signatures"][0].update(bad)
        with pytest.raises(BundleInvalid):
            load_registry(reg, allow_synthetic_header=True)
    reg = registry_raw()
    reg["signatures"][0].pop("source")
    with pytest.raises(BundleInvalid):
        load_registry(reg, allow_synthetic_header=True)
    reg = registry_raw()
    reg["signatures"][0].pop("source")
    reg["signatures"][0]["source_doi"] = "10.0000/synthetic.0007"  # the contract's field name is accepted too
    assert load_registry(reg, allow_synthetic_header=True).signatures[0].source_doi == "10.0000/synthetic.0007"


def test_case_refuses_beta_values_and_array_files():
    for extra in ({"beta_values": [0.1, 0.2]}, {"idat_path": "x"}, {"read_name": "r"}):
        case = case_raw()
        case["rows"][0].update(extra)
        with pytest.raises(BundleInvalid) as caught:
            load_methylation_case(case, allow_synthetic_header=True)
        assert caught.value.code == "S07-BUNDLE-INVALID"
        assert not any(value in str(caught.value) for value in ("0.1", "idat", "read_name"))  # the refusal reports where, never what
    case = case_raw()
    case["rows"].append(dict(case["rows"][0]))
    with pytest.raises(BundleInvalid):
        load_methylation_case(case, allow_synthetic_header=True)


def test_records_become_s07_lane_verdicts():
    for record in run(True):
        verdict, abstention = lane_verdict_from_7d(record)
        assert verdict.lane == "methylation" and verdict.lr == record["lr"]
        assert (abstention is None) is (record["code"] is None)
        if abstention is not None:
            assert abstention.code == f"S07D-ABSTAIN-{record['code']}" and abstention.detail == record["message"]
            assert abstention.reason in ("below_threshold", "no_evidence_found", "input_out_of_domain")
