"""Model tests: every validation rule has a failing case; the Literals match the vocabularies; the golden output round-trips."""

from __future__ import annotations

import copy
import json
from typing import get_args

import pytest
from genoarch_mechanism import constants as C
from genoarch_mechanism import models as M
from mech_helpers import EXAMPLES, load_case
from pydantic import ValidationError


def fam(**kw):
    return {"name": "expression", "llr": 1.0, "ci80": [0.5, 1.5], "n_cal": 10, **kw}


def abst(code="INCONCLUSIVE"):
    return {"code": code, "message": "A message that is long enough to pass."}


def verdict(**kw):
    base = {"gene": "GENE_X", "verdict": "unassessable", "llr": None, "llr_ci80": None, "families": [], "abstentions": [abst()]}
    base.update(kw)
    return base


def plausible(**kw):
    base = {"gene": "GENE_X", "verdict": "plausible", "llr": 3.0, "llr_ci80": [1.0, 5.0], "families": [fam(), fam(name="network")], "abstentions": []}
    base.update(kw)
    return base


def test_literals_match_constants():
    assert get_args(M.VerdictOut.model_fields["verdict"].annotation) == C.VERDICTS
    assert get_args(M.FamilyOut.model_fields["name"].annotation) == C.FAMILIES
    assert get_args(M.AbstentionOut.model_fields["code"].annotation) == C.ABSTENTION_CODES
    assert get_args(M.S06Input.model_fields["operator_profile"].annotation) == C.OPERATOR_PROFILES
    assert get_args(M.S06Input.model_fields["build"].annotation) == C.BUILDS
    assert get_args(M.RiskLedger.model_fields["guarantee"].annotation) == C.GUARANTEES
    assert get_args(M.ResourceStamp.model_fields["licence_class"].annotation) == C.LICENCE_CLASSES


def test_defaults_follow_section_2():
    p = M.Params()
    assert (p.alpha6, p.min_families, p.lr_plausible) == (0.05, 2, 4.0)
    assert M.S06Input.model_validate(load_case()).operator_profile == "commercial"
    case = load_case()
    del case["operator_profile"]
    assert M.S06Input.model_validate(case).operator_profile == "commercial"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c.update(build="hg19"),
        lambda c: c.update(as_of="2026-02-30"),
        lambda c: c.update(as_of="26-12-23"),
        lambda c: c.update(operator_profile="academic"),
        lambda c: c.update(unknown_field=1),
        lambda c: c["phenotype"].update(absent=["HP:0001250"]),
        lambda c: c["phenotype"].update(present=["HPO:1"]),
        lambda c: c["candidates"][0]["variants"][0].update(id="chr7:100000100:C:T"),
        lambda c: c["candidates"][0]["variants"].append(dict(c["candidates"][0]["variants"][0])),
        lambda c: c["candidates"].append(copy.deepcopy(c["candidates"][0])),
        lambda c: c["candidates"][0].update(prior=1.5),
        lambda c: c["params"].update(alpha6=0.0),
        lambda c: c["params"].update(alpha6=1.0),
        lambda c: c["params"].update(min_families=0),
        lambda c: c["params"].update(min_families=5),
        lambda c: c["params"].update(lr_plausible=1.0),
        lambda c: c.update(tissue_override={"uberon": ["not-an-id"]}),
        lambda c: c["candidates"][0]["gene"].update(symbol="bad symbol"),
        lambda c: c["candidates"][0]["variants"][0].update(splice_dist=-1),
    ],
)
def test_input_rejects(mutate):
    case = load_case()
    mutate(case)
    with pytest.raises(ValidationError):
        M.S06Input.model_validate(case)


def test_input_is_frozen():
    inp = M.S06Input.model_validate(load_case())
    with pytest.raises(ValidationError):
        inp.case_id = "other"  # type: ignore[misc]


def test_evidence_rules():
    base = {"source": "GTEx", "version": "v8", "key": "k", "value": 1.0}
    assert M.Evidence.model_validate(base).value == 1.0
    with pytest.raises(ValidationError):
        M.Evidence.model_validate({**base, "persisted": False})  # class D value not persisted
    with pytest.raises(ValidationError):
        M.Evidence.model_validate({"source": "GTEx", "version": "v8", "value": 1.0})  # value needs key
    with pytest.raises(ValidationError):
        M.Evidence.model_validate({**base, "value": float("inf")})
    with pytest.raises(ValidationError):
        M.Evidence.model_validate({**base, "payload_sha256": "ABC"})
    ok = M.Evidence.model_validate({"source": "GTEx", "version": "v8", "persisted": False, "payload_sha256": "a" * 64, "_prov": 3})
    assert ok.prov == 3 and ok.value is None


@pytest.mark.parametrize(
    "kw",
    [
        {"llr": None, "ci80": [0.0, 1.0], "reason": "x"},
        {"llr": None, "ci80": None},
        {"llr": 1.0, "ci80": None},
        {"llr": 1.0, "ci80": [2.0, 3.0]},
        {"llr": 1.0, "ci80": [1.5, 0.5]},
        {"name": "structure"},
    ],
)
def test_family_rejects(kw):
    with pytest.raises(ValidationError):
        M.FamilyOut.model_validate(fam(**kw))


def test_family_accepts_null_llr_with_reason():
    out = M.FamilyOut.model_validate({"name": "network", "llr": None, "reason": "no seed genes"})
    assert out.llr is None


@pytest.mark.parametrize(
    "kw",
    [
        {"llr": 1.0},  # llr without interval
        {"llr_ci80": [0.0, 1.0]},
        {"families": [fam(), fam()]},  # one entry per family
        {"abstentions": []},  # unassessable names its reason
        {"abstentions": [abst("LICENCE_GATE")]},  # a licence gate alone is not a reason
        {"verdict": "plausible", "llr": 3.0, "llr_ci80": [1.0, 5.0], "abstentions": [abst("INCONCLUSIVE")]},
        {"verdict": "plausible", "llr": None, "llr_ci80": None, "abstentions": []},
        {"verdict": "plausible", "llr": 3.0, "llr_ci80": [-0.1, 5.0], "abstentions": [], "families": [fam()]},  # lower bound must exceed 0
        {"verdict": "plausible", "llr": 3.0, "llr_ci80": [1.0, 5.0], "abstentions": [], "families": [fam(name="network")]},  # network alone
        {"verdict": "implausible", "llr": 0.5, "llr_ci80": [0.1, 0.9], "abstentions": []},
        {"verdict": "unassessable", "abstentions": [abst("IMPLAUSIBLE_WITHHELD")], "llr": -2.0, "llr_ci80": [-3.0, -1.0]},  # allowed: checked below
    ],
)
def test_verdict_rejects(kw):
    if kw.get("abstentions") and kw["abstentions"][0]["code"] == "IMPLAUSIBLE_WITHHELD":
        M.VerdictOut.model_validate(verdict(**kw))  # unassessable with a withheld verdict is the legal shape
        with pytest.raises(ValidationError):
            M.VerdictOut.model_validate(verdict(**{**kw, "verdict": "implausible", "abstentions": [abst("IMPLAUSIBLE_WITHHELD")]}))
        return
    base = plausible() if kw.get("verdict") in ("plausible", "implausible") else verdict()
    with pytest.raises(ValidationError):
        M.VerdictOut.model_validate({**base, **kw})


def test_verdict_accepts_the_legal_shapes():
    """Each legal shape is built and keeps its verdict, its abstention codes and its LLR (VER13-026: the test used to assert nothing)."""
    built = [
        M.VerdictOut.model_validate(plausible()),
        M.VerdictOut.model_validate(plausible(abstentions=[abst("LICENCE_GATE")])),
        M.VerdictOut.model_validate(verdict()),
        M.VerdictOut.model_validate({**verdict(), "abstentions": [abst("FAMILY_COVERAGE_LOW"), abst("LICENCE_GATE")]}),
        M.VerdictOut.model_validate(
            {"gene": "G", "verdict": "implausible", "llr": -1.4, "llr_ci80": [-2.3, -0.4], "families": [fam(llr=-1.0, ci80=[-1.5, -0.5])], "abstentions": []}
        ),
    ]
    assert [v.verdict for v in built] == ["plausible", "plausible", "unassessable", "unassessable", "implausible"]
    assert [[a.code for a in v.abstentions] for v in built] == [[], ["LICENCE_GATE"], ["INCONCLUSIVE"], ["FAMILY_COVERAGE_LOW", "LICENCE_GATE"], []]
    assert [v.llr for v in built] == [3.0, 3.0, None, None, -1.4]


def test_ledger_rules():
    M.RiskLedger.model_validate({"guarantee": "none"})
    M.RiskLedger.model_validate({"guarantee": "stratum", "alpha_spent": 0.05, "stratum": "x", "n_cal": 140})
    with pytest.raises(ValidationError):
        M.RiskLedger.model_validate({"guarantee": "none", "alpha_spent": 0.05})
    with pytest.raises(ValidationError):
        M.RiskLedger.model_validate({"guarantee": "stratum"})
    with pytest.raises(ValidationError):
        M.RiskLedger.model_validate({"guarantee": "stratum", "alpha_spent": 1.5})


def test_stamp_and_edge_rules():
    with pytest.raises(ValidationError):
        M.ResourceStamp.model_validate({"name": "HPA", "version": "26.0", "licence_class": "E"})
    with pytest.raises(ValidationError):
        M.ResourceStamp.model_validate({"name": "HPA", "version": "26.0", "licence_class": "C", "release_date": "2026-13-01"})
    with pytest.raises(ValidationError):
        M.GraphEdge.model_validate({"from": "A", "to": "HP:0001250", "type": "x", "source": "Alliance", "date": "2026-12-32"})
    with pytest.raises(ValidationError):
        M.GraphEdge.model_validate(
            {"from": "A", "to": "HP:0001250", "type": "ortholog_model_phenotype_concordant", "source": "Alliance", "date": "2026-12-23", "stage": "S05"}
        )


def test_output_rules():
    notice = "Research use only. Not a clinical report and not medical advice."
    base = {
        "notice": notice,
        "affected": {"tissues": ["UBERON:0000955"], "stage": "x_stage", "coverage_weight": {"GTEx": 1.0}},
        "verdicts": [verdict()],
        "risk_ledger": {"guarantee": "none"},
    }
    M.S06Output.model_validate(base)
    with pytest.raises(ValidationError):
        M.S06Output.model_validate({**base, "verdicts": [verdict(), verdict()]})  # one verdict per gene
    imp = {"gene": "G", "verdict": "implausible", "llr": -1.4, "llr_ci80": [-2.3, -0.4], "families": [], "abstentions": []}
    with pytest.raises(ValidationError):
        M.S06Output.model_validate({**base, "verdicts": [imp]})  # implausible needs a guarantee in the ledger
    M.S06Output.model_validate({**base, "verdicts": [imp], "risk_ledger": {"guarantee": "stratum", "alpha_spent": 0.05, "stratum": "s", "n_cal": 120}})
    with pytest.raises(ValidationError):
        M.S06Output.model_validate({**base, "notice": "short"})


def test_prune_keeps_contract_nulls_only():
    node = {"a": None, "llr": None, "b": {"value": None, "alpha_spent": None, "c": None}, "d": [{"llr_ci80": None, "e": None}]}
    assert M.prune(node) == {"llr": None, "b": {"value": None, "alpha_spent": None}, "d": [{"llr_ci80": None}]}


def test_golden_round_trips_through_the_model():
    golden = json.loads((EXAMPLES / "golden_scenario1.synthetic.json").read_text(encoding="utf-8"))
    out = M.S06Output.model_validate(golden)
    assert M.to_jsonable(out) == golden
