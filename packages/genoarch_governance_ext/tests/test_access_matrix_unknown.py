"""VER19-012: the reference evaluator denies an unknown principal or action with a coded denial instead of raising KeyError with the token.

The evaluator is a reference over a closed vocabulary (SF2 AT-1), so an unknown word is a denial, never a grant and never an exception that carries the word.
"""

from __future__ import annotations

import ast
import inspect

import pytest
from genoarch_governance_ext import Context, decide, grant_allowed, reference_authorise, refine_code
from genoarch_governance_ext import access_matrix as am

SENTINEL = "zzz-sentinel-token"
UNKNOWN_NAMES = [SENTINEL, "", "OWNER", "owner ", None, 7, ["owner"], ("owner",)]  # the last three are unhashable or not text


@pytest.mark.parametrize("principal", UNKNOWN_NAMES, ids=[repr(v) for v in UNKNOWN_NAMES])
def test_an_unknown_principal_is_denied_with_its_own_code(principal):
    assert decide(principal, "see_case_content") == (False, "unknown_principal")
    assert decide(principal, "see_case_content", Context(aal=1, human=False, expired=True)) == (False, "unknown_principal")


@pytest.mark.parametrize("action", UNKNOWN_NAMES, ids=[repr(v) for v in UNKNOWN_NAMES])
def test_an_unknown_action_is_denied_with_its_own_code(action):
    assert decide("owner", action) == (False, "unknown_action")
    assert decide("anonymous", action) == (False, "unknown_action")


def test_when_both_are_unknown_the_principal_is_named_first_and_no_code_repeats_the_token():
    assert decide(SENTINEL, SENTINEL) == (False, "unknown_principal")
    for who, what in ((SENTINEL, "see_case_content"), ("owner", SENTINEL)):
        assert SENTINEL not in decide(who, what)[1]


def test_every_known_pair_is_decided_as_before():
    cells, mismatches = am.sweep()
    assert cells == 4928 and mismatches == []
    assert decide("owner", "see_case_content") == (True, "ok")
    assert decide("viewer", "export_bundle") == (False, "no_grant")


def test_the_helpers_of_the_evaluator_also_deny_an_unknown_principal():
    assert grant_allowed(SENTINEL, frozenset({"see"})) is False
    assert refine_code(SENTINEL, "export_bundle", "unknown_principal") == "unknown_principal"
    assert refine_code("viewer", "export_bundle", "no_grant") == "no_export_right"


def test_the_authorise_callable_denies_an_unknown_action_and_an_unknown_principal_name():
    assert reference_authorise("viewer")(None, SENTINEL, None) == (False, "unknown_action")
    assert reference_authorise(SENTINEL)(None, "see_case_content", None) == (False, "unknown_principal")
    assert reference_authorise("viewer")(None, "see_case_content", None) == (True, "ok")


def test_every_public_function_of_the_module_has_a_return_annotation():
    tree = ast.parse(inspect.getsource(am))
    missing = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_") and node.returns is None]
    assert missing == []
    assert inspect.signature(reference_authorise).return_annotation is not inspect.Signature.empty
