"""S3-10: ancestry module v0 under OD-009 option A (declared weights; a RepresentationMap; inference off unless the owner value says otherwise)."""

import copy

import genoarch_annotate_ext.ancestry as an
import pytest
from genoarch_annotate import S03Input
from genoarch_annotate.codes import RARE_RESOLVED, UNRESOLVED_ANCESTRY
from genoarch_annotate_ext.decisions import AncestryPolicy

from ._helpers import fixture

REP = an.RepresentationMap.from_dict(fixture("representation_map.synthetic.json"))
PROJECTION = an.Projection.from_dict(fixture("projection.synthetic.json"))
LOCAL = AncestryPolicy(mode="local_inference")


def test_declared_weights_become_the_s03_ancestry_input_and_s03_reads_it():
    result = an.declare_weights({"nfe": 0.7, "mid": 0.3})
    assert result.to_s03() == {"source": "self", "weights": {"mid": 0.3, "nfe": 0.7}}
    assert an.declare_weights({}).source == "unknown"
    assert S03Input.from_dict(_trio(result.to_s03())).ancestry is not None  # the R12 input reader takes this shape


def _trio(ancestry):
    from pathlib import Path

    import genoarch_annotate

    path = Path(genoarch_annotate.__file__).resolve().parent.parent / "examples" / "s03_trio_input.synthetic.json"
    return dict(__import__("json").loads(path.read_text(encoding="utf-8")), ancestry=ancestry)


def test_weights_outside_zero_to_one_or_with_odd_group_names_are_refused():
    for bad in ({"nfe": 1.5}, {"nfe": -0.1}, {"NFE": 0.5}, {"nfe": True}, {"n f e": 0.5}, {"nfe": "0.5"}):
        with pytest.raises(an.AncestryError):
            an.declare_weights(bad)


def test_the_map_rejects_unknown_coverage_duplicates_and_files_without_the_notice():
    raw = fixture("representation_map.synthetic.json")
    for broken in (dict(raw, synthetic_notice="real"), {k: v for k, v in raw.items() if k != "synthetic_notice"}):
        with pytest.raises(an.AncestryError):
            an.RepresentationMap.from_dict(broken)
    bad = copy.deepcopy(raw)
    bad["entries"][0]["coverage"] = "excellent"
    with pytest.raises(an.AncestryError):
        an.RepresentationMap.from_dict(bad)
    dup = copy.deepcopy(raw)
    dup["entries"].append(dict(dup["entries"][0]))
    with pytest.raises(an.AncestryError):
        an.RepresentationMap.from_dict(dup)


def test_labels_are_mapped_summed_and_the_weakest_coverage_is_kept():
    result = an.declare_labels({"SYN_LABEL_A": 0.6, "SYN_LABEL_C": 0.4}, REP)
    assert result.source == "self" and result.weights["nfe"] == pytest.approx(0.6)
    assert result.weights["sas"] == pytest.approx(0.2) and result.weights["eas"] == pytest.approx(0.2)
    assert result.coverage == {"eas": "proxy", "nfe": "direct", "sas": "proxy"}


def test_a_label_that_the_map_does_not_hold_is_counted_never_echoed():
    odd_label = "some_unmapped_fine_label"
    result = an.declare_labels({odd_label: 1.0}, REP)
    assert result.source == "unknown" and result.weights == {}
    text = repr(result) + repr(result.to_dict(AncestryPolicy()))
    assert odd_label not in text and "1 declared label(s)" in text


def test_declared_ancestry_is_preferred_over_a_projection():
    out = an.resolve_ancestry(declared_weights={"nfe": 1.0}, projection=PROJECTION, policy=LOCAL)
    assert out.source == "self" and out.weights == {"nfe": 1.0} and any("preferred" in n for n in out.notes)


def test_under_the_default_a_projection_is_not_used():
    out = an.resolve_ancestry(projection=PROJECTION)
    assert out.source == "unknown" and any("inference is off" in n for n in out.notes)


def test_another_owner_value_turns_local_inference_on_and_changes_the_output():
    off = an.resolve_ancestry(projection=PROJECTION, policy=AncestryPolicy())
    on = an.resolve_ancestry(projection=PROJECTION, policy=LOCAL)
    assert (off.source, on.source) == ("unknown", "inferred") and on.weights == {"mid": 0.95, "nfe": 0.05}
    assert on.to_dict(LOCAL)["default_assumed"][0]["label"] == "OWNER_VALUE_NOT_THE_DEFAULT"
    assert off.to_dict(AncestryPolicy())["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"


@pytest.mark.parametrize(
    "present, top, source",
    [(80, 0.9, "inferred"), (79, 0.9, "unknown"), (80, 0.8999, "unknown"), (100, 1.0, "inferred"), (0, 0.99, "unknown")],
)
def test_both_inference_gates_include_their_boundaries_on_both_sides(present, top, source):
    projection = an.Projection(100, present, {"mid": top, "nfe": round(1 - top, 4)})
    assert an.infer(projection, LOCAL).source == source


def test_the_gates_are_the_owner_values_of_the_policy_not_constants_in_the_code():
    projection = an.Projection(100, 85, {"mid": 0.95})
    assert an.infer(projection, AncestryPolicy(mode="local_inference", min_site_fraction=0.9)).source == "unknown"
    assert an.infer(projection, AncestryPolicy(mode="local_inference", min_site_fraction=0.85)).source == "inferred"


def test_a_projection_needs_the_notice_and_sane_counts():
    raw = fixture("projection.synthetic.json")
    broken_inputs = (
        dict(raw, synthetic_notice="x"),
        dict(raw, sites_present=101),
        dict(raw, sites_total=0),
        dict(raw, sites_total=True),
        dict(raw, probabilities={"mid": 2}),
    )
    for broken in broken_inputs:
        with pytest.raises(an.AncestryError):
            an.Projection.from_dict(broken)


def test_the_output_says_nothing_is_stored_and_holds_no_fine_label():
    out = an.resolve_ancestry(declared_labels={"SYN_LABEL_B": 1.0}, rep_map=REP).to_dict(AncestryPolicy())
    assert out["stored"] is False and "syn_label_b" not in str(out).lower() and out["ancestry"]["weights"] == {"mid": 1.0}


def test_labels_without_a_map_are_refused():
    with pytest.raises(an.AncestryError):
        an.resolve_ancestry(declared_labels={"SYN_LABEL_B": 1.0})


def test_the_representation_gate_withholds_rarity_where_a_required_group_is_not_directly_covered():
    proxy = an.declare_labels({"SYN_LABEL_C": 1.0}, REP)  # sas and eas at weight 0.5, coverage proxy
    assert an.representation_gate(RARE_RESOLVED, proxy)[0] == UNRESOLVED_ANCESTRY
    direct = an.declare_labels({"SYN_LABEL_A": 1.0}, REP)
    assert an.representation_gate(RARE_RESOLVED, direct) == (RARE_RESOLVED, None)


def test_the_representation_gate_can_only_lower_a_verdict():
    proxy = an.declare_labels({"SYN_LABEL_C": 1.0}, REP)
    for state in ("COMMON", "UNRESOLVED_NO_DATA", UNRESOLVED_ANCESTRY, "RARE_PROVISIONAL"):
        assert an.representation_gate(state, proxy) == (state, None)


def test_a_group_below_the_required_weight_does_not_trigger_the_gate():
    mixed = an.declare_labels({"SYN_LABEL_A": 0.85, "SYN_LABEL_D": 0.15}, REP)  # afr is covered "none" but weighs 0.15 < 0.2
    assert an.required_groups(mixed) == ["nfe"] and an.representation_gate(RARE_RESOLVED, mixed)[0] == RARE_RESOLVED
    heavier = an.declare_labels({"SYN_LABEL_A": 0.8, "SYN_LABEL_D": 0.2}, REP)
    assert an.representation_gate(RARE_RESOLVED, heavier)[0] == UNRESOLVED_ANCESTRY  # the weight 0.2 is included


def test_unknown_ancestry_has_no_required_groups_and_the_gate_passes():
    assert an.required_groups(an.UNKNOWN) == [] and an.representation_gate(RARE_RESOLVED, an.UNKNOWN) == (RARE_RESOLVED, None)
