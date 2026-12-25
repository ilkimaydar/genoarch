"""`authorize` fails closed for an operation that declares no credential rule (VER19-014). It used to raise AttributeError for a value that is not a mapping
and answer 200 for a mapping with no `security` entry, so a missing key opened the route. Every operation here is SYNTHETIC."""

import pytest
from genoarch_interop_ext import authorize, build_document, operations
from genoarch_interop_ext.api_rules import PROBLEM_TYPE_BASE

CANARY = "CANARY-OPERATION-9"


@pytest.mark.parametrize("operation", [{}, {"operationId": "x"}, {"security": None}, {"security": "apiKeyAuth"}, {"security": {"apiKeyAuth": []}}])
def test_an_operation_without_a_security_list_is_denied_to_both_credential_kinds(operation):
    for kind in ("api_key", "session"):
        status, doc = authorize(operation, kind)
        assert status == 403 and doc["status"] == 403 and doc["type"] == PROBLEM_TYPE_BASE + "security-undeclared"


@pytest.mark.parametrize("operation", ["createAttestation", None, 7, ["security"], ("security", [])])
def test_a_value_that_is_not_a_mapping_is_denied_without_raising(operation):
    assert authorize(operation, "api_key")[0] == 403 and authorize(operation, "session")[0] == 403


def test_no_credential_still_answers_401_first_and_the_refusal_repeats_nothing():
    assert authorize({}, None)[0] == 401 and authorize("x", "cookie")[0] == 401
    _, doc = authorize({"operationId": CANARY}, "session")
    assert CANARY not in repr(doc)


def test_an_explicit_empty_security_list_is_the_public_marker_and_is_still_allowed():
    assert authorize({"security": []}, "api_key") == (200, None) and authorize({"security": []}, "session") == (200, None)


def test_every_generated_operation_declares_a_security_list():
    ops = {name: o["operation"] for name, o in operations(build_document()).items()}
    assert ops and all(isinstance(op.get("security"), list) for op in ops.values())
    assert all(authorize(op, "session") == (200, None) for op in ops.values())
