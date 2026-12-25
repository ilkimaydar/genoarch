"""S19 to S05 (layer L4): the intake requests as NextEvidence items, their order, and the gap in S05's own source list."""
import random
from typing import Literal, get_args

import pytest
from genoarch_intake_ext import AdapterPolicy, S19NextEvidence, merge_before_assays, to_next_evidence
from genoarch_intake_ext.l4 import to_s05_model
from genoarch_intake_ext.policy import AdapterAbstention
from genoarch_reconcile.constants import ALL_NEXT_KINDS
from genoarch_reconcile.models_s05 import NextEvidence
from genoarch_schema.intake import TriageRequest

from ._helpers import example_models, held

S05_HAS_S19 = "S19" in get_args(NextEvidence.model_fields["source"].annotation)


def request(code: str, priority: str) -> TriageRequest:
    return TriageRequest(item_code=code, rule="R05", priority=priority, effect=f"effect of {code}")


def test_the_items_follow_the_requests_with_their_effect_as_detail():
    _case, _intake, result = example_models()
    items = to_next_evidence(result.requests).items
    assert [i.detail for i in items] == [f"{r.item_code}: {r.effect}" for r in result.requests]
    assert all(i.kind == "intake_item" and i.source == "S19" and i.gain is None and i.target_ranks == [] for i in items)


def test_the_order_is_high_then_medium_then_low_and_stable_within_a_class():
    requests = [request("ASK_B", "LOW"), request("ASK_A", "MEDIUM"), request("ASK_C", "HIGH"), request("ASK_D", "MEDIUM"), request("ASK_E", "HIGH")]
    assert [i.detail.split(":")[0] for i in to_next_evidence(requests).items] == ["ASK_C", "ASK_E", "ASK_A", "ASK_D", "ASK_B"]


@pytest.mark.parametrize("seed", range(8))
def test_any_shuffle_comes_out_in_priority_order_and_loses_nothing(seed):
    requests = [request(f"ASK_{n}", p) for n, p in enumerate(["HIGH", "MEDIUM", "LOW"] * 4)]
    random.Random(seed).shuffle(requests)
    codes = [i.detail.split(":")[0] for i in to_next_evidence(requests).items]
    rank = {r.item_code: {"HIGH": 0, "MEDIUM": 1, "LOW": 2}[r.priority] for r in requests}
    assert [rank[c] for c in codes] == sorted(rank.values()) and sorted(codes) == sorted(rank)


def test_a_held_intake_still_lists_the_gate_request_first():
    _case, _intake, result = held()
    items = to_next_evidence(result.requests).items
    assert items and items[0].detail.startswith("ASK_F1_GATE")


def test_intake_items_come_before_assay_items():
    items = to_next_evidence([request("ASK_A", "LOW")]).items
    assert merge_before_assays(items, ["assay one", "assay two"]) == [*items, "assay one", "assay two"]
    assert merge_before_assays([], ["x"]) == ["x"] and merge_before_assays(items, []) == list(items)


def test_declining_to_propose_the_new_values_returns_no_items():
    _case, _intake, result = example_models()
    out = to_next_evidence(result.requests, AdapterPolicy(s05_new_values="REFUSE"))
    assert out.items == [] and out.abstention is not None and out.abstention.code == "ADAPT_S05_VALUES_NOT_PROPOSED"
    assert to_next_evidence(result.requests).items


def test_the_kind_is_already_in_s05s_extended_list():
    assert "intake_item" in ALL_NEXT_KINDS


@pytest.mark.skipif(S05_HAS_S19, reason="S05 lists S19 as a source (the edit proposed in PATCH_NOTES is applied); the next test covers the shipped model")
def test_s05s_source_list_does_not_hold_s19_yet_so_the_adapter_abstains_until_it_is_widened():
    item = S19NextEvidence(detail="ASK_ONSET: effect")
    answer = to_s05_model(item)
    assert isinstance(answer, AdapterAbstention) and answer.code == "ADAPT_S05_SOURCE_NOT_ACCEPTED"


@pytest.mark.skipif(not S05_HAS_S19, reason="S05 does not list S19 as a source yet; the test above covers the shipped model")
def test_once_s05_lists_s19_the_shipped_model_accepts_the_item():
    accepted = to_s05_model(S19NextEvidence(detail="ASK_ONSET: effect"))
    assert isinstance(accepted, NextEvidence) and (accepted.kind, accepted.source) == ("intake_item", "S19")


def test_a_widened_s05_model_accepts_the_item_as_shaped():
    class Widened(NextEvidence):
        source: Literal["S01", "S03", "S04", "S05", "5a", "5b", "6a", "S19"]

    item = S19NextEvidence(detail="ASK_ONSET: effect")
    accepted = to_s05_model(item, Widened)
    assert isinstance(accepted, Widened) and (accepted.kind, accepted.source, accepted.gain) == ("intake_item", "S19", None)
