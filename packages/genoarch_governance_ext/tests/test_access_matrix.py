"""The reference access matrix (SF2 AT-1): both encodings agree on every cell, escalation is refused, the six invariants hold."""

from __future__ import annotations

import csv
import io

import pytest
from genoarch_governance_ext import (
    ACCESS_ACTIONS,
    ACTION_REGISTRY,
    PRINCIPALS,
    SYNTHETIC_NOTICE,
    Context,
    audit_names_missing,
    decide,
    escalation_disagreements,
    grant_allowed,
    invariants,
    refine_code,
    sweep,
)

from tests._helpers import FIXTURES, read


def test_sweep_has_4928_cells_and_no_mismatch():
    cells, mismatches = sweep()
    assert cells == 4928 == 14 * 11 * 32 and mismatches == []


def test_escalation_pairs_agree():
    pairs, disagreements = escalation_disagreements()
    assert pairs == 704 and disagreements == 0


def test_six_named_invariants_hold():
    result = invariants()
    assert len(result) == 6 and all(result.values()), result


def test_every_action_names_audit_events_the_registry_holds():
    assert audit_names_missing() == []
    assert all(row["audit_on_allow"] in ACTION_REGISTRY and row["audit_on_deny"] in ACTION_REGISTRY for row in ACCESS_ACTIONS)


def test_csv_fixture_is_the_action_table():
    text = read(FIXTURES / "access_actions.synthetic.csv")
    first, _, rest = text.partition("\n")
    assert first == SYNTHETIC_NOTICE
    rows = list(csv.DictReader(io.StringIO(rest)))
    assert [{k: v for k, v in r.items() if k != "note"} for r in rows] == [{k: v for k, v in r.items() if k != "note"} for r in ACCESS_ACTIONS]


@pytest.mark.parametrize(
    ("principal", "action", "ctx", "expected"),
    [
        ("owner", "export_bundle", Context(), (True, "ok")),
        ("viewer", "export_bundle", Context(), (False, "no_grant")),
        ("anonymous", "see_case_content", Context(), (False, "unauthenticated")),
        ("owner", "delete_case", Context(aal=1), (False, "needs_mfa")),
        ("owner", "delete_case", Context(human=False), (False, "needs_human_session")),
        ("owner", "see_case_content", Context(expired=True), (False, "no_grant")),
        ("owner", "see_case_content", Context(purged=True), (False, "case_purged")),
        ("analyst", "use_other_key", Context(), (False, None)),
        ("operator", "operator_read_content", Context(), (False, None)),
        ("operator", "operator_read_content", Context(break_glass=True), (True, "ok")),
    ],
)
def test_decide(principal, action, ctx, expected):
    allowed, code = decide(principal, action, ctx)
    assert allowed is expected[0]
    if expected[1] is not None:
        assert code == expected[1]


def test_a_principal_never_grants_a_flag_it_does_not_hold():
    assert grant_allowed("owner", frozenset({"see", "run"}))
    assert not grant_allowed("analyst", frozenset({"see", "run", "share"}))
    assert not grant_allowed("viewer", frozenset({"see"}))  # a grant needs the share capability


def test_refine_code_maps_the_reference_words_to_the_section_2_list():
    assert refine_code("anonymous", "see_case_content", "unauthenticated") == "no_grant"
    assert refine_code("viewer", "export_bundle", "no_grant") == "no_export_right"
    assert refine_code("stranger", "export_bundle", "no_grant") == "no_grant"
    assert len(PRINCIPALS) == 11
