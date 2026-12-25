"""A negative test for every validation rule: the models refuse what section 2 and section 5 forbid."""

from __future__ import annotations

import copy

import pytest
from genoarch_safety import Params, S14Input, S14Output, Subject
from pydantic import ValidationError

from .helpers import good_output, worked_result


def rejects(mutate, index=0) -> bool:
    data = good_output(index)
    mutate(data)
    try:
        S14Output.model_validate(data)
    except ValidationError:
        return True
    return False


def test_the_worked_outputs_round_trip_through_the_models():
    for out in worked_result().outputs:
        assert S14Output.model_validate(out.to_dict()) == out


BROKEN = {
    "status ABSTAINED": (lambda o: o.update(status="ABSTAINED"), 0),
    "abstentions key present": (lambda o: o.update(abstentions=[]), 0),
    "alpha_spent set": (lambda o: o["risk_ledger"].update(alpha_spent=0.1), 0),
    "guarantee claimed": (lambda o: o["risk_ledger"].update(guarantee="class_conditional"), 0),
    "score field on a flag": (lambda o: o["flags"][0].update(score=0.7), 0),
    "probability field on a flag": (lambda o: o["flags"][0].update(probability=0.2), 0),
    "incidence field on a flag": (lambda o: o["flags"][3].update(incidence=0.01), 1),
    "rank field on a flag": (lambda o: o["flags"][0].update(rank=1), 0),
    "verdict field on the output": (lambda o: o.update(verdict="clear"), 0),
    "LoF constraint applied to increase": (lambda o: o["flags"][0].update(applies_to="increase"), 0),
    "boxed warning at EV3": (lambda o: o["flags"][0].update(evidence_level="EV3"), 1),
    "boxed warning with target scope": (lambda o: o["flags"][0].update(scope="target"), 1),
    "unknown kind": (lambda o: o["flags"][0].update(kind="toxicity_prediction"), 0),
    "class C row in flags": (lambda o: o["flags"][0].update(licence_class="C"), 0),
    "class D flag persisted": (lambda o: o["flags"][4].update(persist=True), 0),
    "flag without pin": (lambda o: o["flags"][0].pop("pin"), 0),
    "flag with empty pin": (lambda o: o["flags"][0].update(pin=""), 0),
    "FAERS flag without counts": (lambda o: o["flags"][3].pop("counts"), 1),
    "flag id shape": (lambda o: o["flags"][0].update(id="X1"), 0),
    "statement over 300 characters": (lambda o: o["flags"][0].update(statement="x" * 301), 0),
    "statement says safe": (lambda o: o["flags"][0].update(statement="This target is safe to pursue."), 0),
    "severity text says cleared": (lambda o: o["flags"][1].update(severity={"basis": "source_stated", "text": "cleared"}), 0),
    "severity basis graded": (lambda o: o["flags"][1].update(severity={"basis": "graded"}), 0),
    "ASSESSED coverage without pin": (lambda o: o["coverage"][0].pop("pin"), 0),
    "ASSESSED coverage without rows": (lambda o: o["coverage"][0].pop("n_rows"), 0),
    "gap without reason": (lambda o: o["coverage"][3].pop("reason"), 0),
    "gap without message": (lambda o: o["coverage"][3].pop("message"), 0),
    "gap message not the template": (lambda o: o["coverage"][3].update(message="Not assessed."), 0),
    "unknown coverage status": (lambda o: o["coverage"][0].update(status="PASSED"), 0),
    "no coverage block": (lambda o: o.update(coverage=[]), 0),
    "share-alike panel not quarantined": (
        lambda o: o.update(share_alike_panel={"licence_class": "C", "excluded_from_verdict": False, "licence_label": "x", "rows": []}),
        0,
    ),
    "notice changed": (lambda o: o.update(notice="Research use only."), 0),
    "headline changed": (lambda o: o["summary"].update(headline="Nothing was found; the target is safe."), 0),
    "summary count changed": (lambda o: o["summary"].update(n_flags=9), 0),
    "summary level count changed": (lambda o: o["summary"]["by_level"].update(EV1=4), 0),
    "sources_assessed changed": (lambda o: o["summary"].update(sources_assessed=4), 0),
    "handoff flag ids changed": (lambda o: o["handoff"]["s15"].update(flag_ids=["F01"]), 0),
    "handoff gaps changed": (lambda o: o["handoff"]["s15"].update(coverage_gaps=[]), 0),
    "flags ordered by counts": (lambda o: o["flags"].reverse(), 1),
    "duplicate flag id": (lambda o: o["flags"][1].update(id=o["flags"][0]["id"]), 0),
    "a flag both kept and not applicable": (
        lambda o: o["not_applicable_flags"].append(
            {"id": "F01", "kind": "lof_constraint", "applies_to": "decrease", "subject_direction": "x", "reason": "direction_mismatch"}
        ),
        0,
    ),
    "not-applicable reason other": (lambda o: o["not_applicable_flags"][0].update(reason="weak_evidence"), 0),
    "missing direction note": (lambda o: o.pop("direction_note"), 2),
    "direction note on a decrease subject": (
        lambda o: o.update(
            direction_note="Direction of effect is not established for GENE_C, so flags that apply to one direction are shown for both; none were dropped."
        ),
        0,
    ),
    "context without the population label": (lambda o: o["context_panel"][0].update(statement="Safety stops were more common."), 0),
    "context kind changed": (lambda o: o["context_panel"][0].update(kind="subject_rate"), 0),
    "partial knowledge without an as-of date": (lambda o: o.update(knowledge_asof="partial"), 0),
    "extra top-level field": (lambda o: o.update(graph_edges=[]), 0),
    "negative row count": (lambda o: o["coverage"][0].update(n_rows=-1), 0),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_the_model_rejects(name):
    mutate, index = BROKEN[name]
    assert rejects(mutate, index), name


def test_at_least_forty_broken_outputs_are_tested():
    assert len(BROKEN) >= 40


def test_a_count_with_a_non_finite_number_is_refused():
    assert rejects(lambda o: o["flags"][3]["counts"].update(reports=float("inf")), 1)


def test_an_output_without_the_optional_fields_stays_without_them():
    out = good_output(2)
    assert "context_panel" not in out and "share_alike_panel" not in out and out["as_of"] is None and out["risk_ledger"]["alpha_spent"] is None


# ------------------------------------------------------------ input


def base_input() -> dict:
    return copy.deepcopy({"case_id": "SYNTH-CASE-0001", "subjects": [{"kind": "target", "gene": {"ensembl": "SYNTH:GENE_C", "symbol": "GENE_C"}}]})


def test_a_minimal_input_validates_with_the_spec_defaults():
    inp = S14Input.model_validate(base_input())
    p = inp.params
    assert (p.loeuf_tolerance_min, p.expr_min_tpm, p.phewas_mlogp_min, p.faers_min_reports, p.vital_panel, p.share_alike_panel) == (
        0.6,
        1.0,
        7.3,
        3,
        "v1",
        False,
    )
    assert inp.subjects[0].effective_direction == "undetermined" and inp.alpha is None


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda d: d["subjects"][0].pop("gene"), "target without gene"),
        (lambda d: d.update(subjects=[{"kind": "compound"}]), "compound without block"),
        (lambda d: d.update(subjects=[{"kind": "compound", "compound": {"names": ["X"]}, "direction": "decrease"}]), "compound with direction"),
        (lambda d: d.update(subjects=[{"kind": "compound", "compound": {"names": []}}]), "empty names"),
        (lambda d: d.update(subjects=[]), "no subjects"),
        (lambda d: d.update(as_of="2026-02-30"), "impossible date"),
        (lambda d: d.update(as_of="26-02-03"), "bad date shape"),
        (lambda d: d["subjects"][0]["gene"].update(ensembl="GENE_C"), "gene id shape"),
        (lambda d: d["subjects"][0].update(direction="up"), "direction word"),
        (lambda d: d.update(params={"vital_panel": "v2"}), "unknown panel"),
        (lambda d: d.update(params={"faers_min_reports": True}), "bool as integer"),
        (lambda d: d.update(params={"expr_min_tpm": -1}), "negative threshold"),
        (lambda d: d.update(params={"unknown_switch": 1}), "unknown parameter"),
        (lambda d: d.update(case_id="someone" + "@" + "example.org"), "email-shaped case id"),
        (lambda d: d.update(notes="free text"), "unknown field"),
        (lambda d: d["subjects"][0]["gene"].update(symbol="GENE C"), "symbol with a space"),
    ],
)
def test_the_input_rejects(change, why):
    data = base_input()
    change(data)
    with pytest.raises(ValidationError):
        S14Input.model_validate(data)


def test_alpha_is_accepted_and_ignored_and_never_reaches_an_output():
    data = base_input()
    data["alpha"] = 0.05
    assert S14Input.model_validate(data).alpha == 0.05
    assert "alpha" not in worked_result().outputs[0].to_dict() and worked_result().outputs[0].risk_ledger.alpha_spent is None


def test_a_validation_error_does_not_echo_the_rejected_value():
    data = base_input()
    data["case_id"] = "someone" + "@" + "example.org"
    with pytest.raises(ValidationError) as caught:
        S14Input.model_validate(data)
    assert "example.org" not in str(caught.value)


def test_params_and_subject_are_immutable():
    with pytest.raises(ValidationError):
        Params().expr_min_tpm = 5.0  # type: ignore[misc]
    with pytest.raises(ValidationError):
        Subject.model_validate({"kind": "target", "gene": {"ensembl": "SYNTH:G", "symbol": "G"}}).kind = "compound"  # type: ignore[misc]
