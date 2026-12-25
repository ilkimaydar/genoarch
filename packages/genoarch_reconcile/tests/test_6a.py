"""6a functional assay intake: Table 3 bands, OddsPath, rule order, fault injection, stacking, drafts, label shuffling."""
import copy
import math
from datetime import date

import numpy as np
import pytest
from _util import example, spec_output
from genoarch_reconcile import S6aInput, assess_assay, oddspath_band, oddspath_values, run_6a, stack
from genoarch_reconcile._base import dump
from genoarch_reconcile.models_sb5 import AssayControls, S04UserEvidenceDraft, S6aAssay
from pydantic import ValidationError

ASOF = date(2026, 12, 23)


def assay(index=0, **changes):
    base = copy.deepcopy(example("6a.input.json")["assays"][index])
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key].update(value)
        else:
            base[key] = value
    return S6aAssay(**base)


def test_spec_example_reproduces():
    assert dump(run_6a(S6aInput(**example("6a.input.json")))) == spec_output("example_6a.output.json")


@pytest.mark.parametrize(("x", "expected"), [
    (0.052, ("BS3", "Strong")), (0.053, ("BS3", "Moderate")), (0.229, ("BS3", "Moderate")), (0.23, ("BS3", "Supporting")), (0.479, ("BS3", "Supporting")),
    (0.48, (None, "none")), (1.0, (None, "none")), (2.1, (None, "none")), (2.2, ("PS3", "Supporting")), (4.3, ("PS3", "Supporting")),
    (4.31, ("PS3", "Moderate")),
    (18.7, ("PS3", "Moderate")), (18.71, ("PS3", "Strong")), (350.0, ("PS3", "Strong")), (351.0, ("PS3", "Very Strong")),
])
def test_table_3_band_edges(x, expected):
    assert oddspath_band(x) == expected


def test_oddspath_hand_values_and_the_ratio_of_posterior_to_prior_odds():
    c = AssayControls(plate_negative=True, plate_positive=True, replicates=True, n_p_abnormal=11, n_p_normal=1, n_b_abnormal=1, n_b_normal=17)
    plain, conservative = oddspath_values(c, "abnormal")
    assert (round(plain, 4), round(conservative, 4)) == (16.5, 8.25)
    p1, p2 = 12 / 30, 11 / 12
    assert plain == pytest.approx((p2 / (1 - p2)) / (p1 / (1 - p1)))
    normal_plain, normal_cons = oddspath_values(c, "normal")
    assert (round(normal_plain, 4), round(normal_cons, 4)) == (0.0882, 0.1765)
    assert oddspath_values(c, "indeterminate") == (None, None)


def test_the_example_assay_gives_a_moderate_draft_that_is_unconfirmed_and_labelled():
    out = run_6a(S6aInput(**example("6a.input.json")))
    (draft,) = out.drafts
    assert (draft.code, draft.strength, draft.confirmed, draft.label) == ("PS3", "Moderate", False, "user-supplied, not recomputed")
    with pytest.raises(ValidationError):
        S04UserEvidenceDraft(variant="1-2000300-T-C", code="PS3", strength="Moderate", citation="x", confirmed=True)


def test_no_draft_until_a_person_attests_that_every_result_was_entered():
    out = run_6a(S6aInput(**{**example("6a.input.json"), "all_results_entered": False}))
    assert out.drafts == [] and "RESULTS_NOT_ALL_ENTERED" in out.stacked["flags"] and out.stacked["strength"] == "Moderate"


FAULTS = [
    ("NO_VALIDATED_CONTROLS", {"controls": {"replicates": False}}), ("NO_VALIDATED_CONTROLS", {"controls": {"plate_negative": False}}),
    ("NO_VALIDATED_CONTROLS", {"controls": {"plate_positive": False}}),
    ("NO_VALIDATED_CONTROLS", {"controls": {"n_p_abnormal": 0, "n_p_normal": 0, "n_b_abnormal": 0, "n_b_normal": 0}}),
    ("CIRCULAR_CONTROLS", {"attest": {"controls_independent": False}}), ("MECHANISM_MISMATCH", {"attest": {"mechanism_match": False}}),
    ("ASSAY_CLASS_NOT_APPLICABLE", {"attest": {"assay_class_applicable": False}}), ("AWAITING_ATTESTATION", {"attest": {"human_confirmed": False}}),
    ("VARIANT_NOT_MAPPABLE", {"mapping": {"status": "none"}}), ("VARIANT_NOT_MAPPABLE", {"mapping": {"status": "approximate"}}),
    ("RESULT_AFTER_ASOF", {"result_date": "2026-12-24"}), ("ODDSPATH_MISMATCH", {"oddspath_supplied": 30.0}),
]


@pytest.mark.parametrize(("code", "change"), FAULTS)
def test_every_fault_abstains_with_its_code_and_never_over_claims(code, change):
    a = assay(**change)
    out = assess_assay(a, ASOF)
    assert out.abstained and out.code == code and out.strength == "none" and out.direction is None
    assert run_6a(S6aInput(case_id="SYNTH", knowledge_asof=ASOF, all_results_entered=True, assays=[a])).drafts == []


def test_licence_gate_applies_only_to_a_hosted_copy():
    a = assay(licence="CC-BY-NC-SA")
    assert assess_assay(a, ASOF, hosted_copy=True).code == "LICENCE_GATE"
    assert not assess_assay(a, ASOF, hosted_copy=False).abstained


def test_only_a_person_can_lift_the_controls_gate_by_attesting_the_dynamic_range():
    lacking = assay(controls={"replicates": False})
    assert assess_assay(lacking, ASOF).code == "NO_VALIDATED_CONTROLS"
    assert not assess_assay(assay(controls={"replicates": False, "dynamic_range_attested": True}), ASOF).abstained


def test_control_count_route_ten_is_supporting_eleven_is_moderate_and_low_concordance_is_capped():
    ten = assay(route="control_count", controls={"n_p_abnormal": 5, "n_p_normal": 0, "n_b_abnormal": 0, "n_b_normal": 5})
    eleven = assay(route="control_count", controls={"n_p_abnormal": 5, "n_p_normal": 0, "n_b_abnormal": 0, "n_b_normal": 6})
    assert assess_assay(ten, ASOF).strength == "Supporting"
    low = assay(route="control_count", controls={"n_p_abnormal": 3, "n_p_normal": 4, "n_b_abnormal": 4, "n_b_normal": 3})
    out = assess_assay(low, ASOF)
    assert out.strength == "Supporting" and "LOW_CONCORDANCE_CAP" in out.flags and out.concordance == pytest.approx(0.4286)
    assert assess_assay(eleven, ASOF).strength == "Moderate"


def test_indeterminate_result_gives_no_evidence_and_no_draft():
    out = assess_assay(assay(result="indeterminate"), ASOF)
    assert not out.abstained and out.strength == "none" and out.flags == ["INDETERMINATE_RESULT"]


def test_normal_result_from_the_same_controls_is_a_benign_direction():
    out = assess_assay(assay(result="normal", oddspath_supplied=None), ASOF)
    assert (out.direction, out.strength) == ("BS3", "Moderate") and out.oddspath.band_plain == "BS3 Moderate"


def test_abnormal_result_with_inverted_controls_gives_no_evidence():
    a = assay(controls={"n_p_abnormal": 1, "n_p_normal": 11, "n_b_abnormal": 17, "n_b_normal": 1}, oddspath_supplied=None)
    out = assess_assay(a, ASOF)
    assert out.strength == "none" and out.flags == ["ODDSPATH_DIRECTION_MISMATCH"]


def stacked(*assays):
    return stack([assess_assay(a, ASOF) for a in assays])


def test_stacking_never_adds_and_a_conflict_at_equal_strength_is_unusable():
    one = assay(route="control_count")
    two = assay(route="control_count", assay_id="SYNTH-A9")
    s = stacked(one, two)
    assert s["strength"] == "Moderate" and "NO_ADDITIVE_STACKING" in s["flags"]
    counts = {"n_p_abnormal": 5, "n_p_normal": 0, "n_b_abnormal": 0, "n_b_normal": 6}
    conflict = stacked(one, assay(route="control_count", assay_id="SYNTH-A9", result="normal", controls=counts))
    assert conflict["direction"] is None and conflict["flags"] == ["CONFLICTING_ASSAYS"]
    assert stack([]) == {"direction": None, "strength": "none", "assay_ids": [], "flags": []}


def test_a_stronger_assay_overrides_a_weaker_contradiction_with_a_review_flag():
    strong = assay(route="control_count")
    weak = assay(route="control_count", assay_id="SYNTH-A9", result="normal", controls={"n_p_abnormal": 3, "n_p_normal": 0, "n_b_abnormal": 0, "n_b_normal": 3})
    s = stacked(strong, weak)
    assert (s["direction"], s["strength"], s["assay_ids"]) == ("PS3", "Moderate", ["SYNTH-A1"]) and "OVERRIDES_WEAKER_CONFLICT_NEEDS_REVIEW" in s["flags"]


def test_label_shuffling_of_the_controls_over_claims_at_moderate_or_more_in_at_most_one_percent():
    rng = np.random.default_rng(20261223)
    outcomes = np.array([1] * 12 + [0] * 18)  # 12 abnormal, 18 normal, as in the example
    labels = np.array([1] * 12 + [0] * 18)  # 12 pathogenic, 18 benign
    base = assay()
    hits = 0
    n = 1500
    for _ in range(n):
        perm = rng.permutation(labels)
        p_ab, p_no = int((perm[outcomes == 1] == 1).sum()), int((perm[outcomes == 0] == 1).sum())
        c = {"n_p_abnormal": p_ab, "n_p_normal": p_no, "n_b_abnormal": 12 - p_ab, "n_b_normal": 18 - p_no}
        out = assess_assay(base.model_copy(update={"controls": base.controls.model_copy(update=c), "oddspath_supplied": None}), ASOF)
        hits += out.strength in ("Moderate", "Strong", "Very Strong")
    assert hits / n <= 0.01


def test_oddspath_with_a_perfect_class_is_infinite_and_reported_as_null_not_nan():
    c = AssayControls(plate_negative=True, plate_positive=True, replicates=True, n_p_abnormal=12, n_p_normal=0, n_b_abnormal=0, n_b_normal=18)
    plain, conservative = oddspath_values(c, "abnormal")
    assert math.isinf(plain) and math.isfinite(conservative)
    out = assess_assay(assay(controls=c.model_dump(), oddspath_supplied=None), ASOF)
    assert out.oddspath.plain is None and out.oddspath.band_plain == "PS3 Very Strong" and out.strength in ("Strong", "Very Strong", "Moderate")
